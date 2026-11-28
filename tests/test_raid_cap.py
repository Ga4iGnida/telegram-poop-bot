import sys
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import database
from db import events as db_events


@pytest.fixture
def isolated_db(tmp_path):
    tmp = tmp_path / "raid_cap.db"
    orig = database.DB_PATH
    database.DB_PATH = tmp
    database.init_db()
    try:
        yield tmp
    finally:
        database.DB_PATH = orig


def test_contribution_formula():
    assert db_events.raid_pool_contribution(0) == 0
    assert db_events.raid_pool_contribution(100_000) == 100_000
    assert db_events.raid_pool_contribution(150_000) == 150_000
    # Эталон из issue: D = 1 393 139 -> 212 157.
    assert db_events.raid_pool_contribution(1_393_139) == 212_157
    assert db_events.raid_pool_contribution(300_000) == 157_500


def test_daily_pool_counts_sum_not_best_run(isolated_db, monkeypatch):
    monkeypatch.setattr("db.events._raid_today_key", lambda: "2099-05-01")
    event = "sonya_syphilis"
    uid = 777001
    before_hp = database.get_raid_event(event)["current_hp"]

    r1 = database.sync_raid_damage(event, uid, "u", "Игрок", run_damage=100_000)
    assert r1["delta"] == 100_000
    # Продолжение того же захода — только прирост.
    r2 = database.sync_raid_damage(event, uid, "u", "Игрок", run_damage=120_000)
    assert r2["delta"] == 20_000
    # Перепроход в тот же день — свой урон суммируется, рекорд дня остаётся по лучшему заходу.
    r3 = database.sync_raid_damage(event, uid, "u", "Игрок", run_damage=50_000)
    assert r3["today_damage"] == 170_000
    assert r3["today_contribution"] == 151_000
    assert r3["delta"] == 31_000
    assert r3["today_best_damage"] == 120_000
    assert r3["best_run_damage"] == 120_000

    part = database.get_raid_participant(event, uid)
    assert part["today_damage"] == 170_000
    assert part["today_contribution"] == 151_000
    assert part["total_damage"] == 100_000 + 20_000 + 31_000
    assert database.get_raid_event(event)["current_hp"] == before_hp - 151_000


def test_super_grinder_contribution_matches_issue(isolated_db, monkeypatch):
    monkeypatch.setattr("db.events._raid_today_key", lambda: "2099-05-02")
    event = "sonya_syphilis"
    uid = 777002
    before_hp = database.get_raid_event(event)["current_hp"]
    res = database.sync_raid_damage(event, uid, "u", "Ревор", run_damage=1_393_139)
    assert res["today_damage"] == 1_393_139
    assert res["delta"] == 212_157
    assert res["best_run_damage"] == 1_393_139
    assert res["today_best_damage"] == 1_393_139
    assert database.get_raid_event(event)["current_hp"] == before_hp - 212_157


def test_sonya_pool_upgrade_idempotent(isolated_db):
    database._db_run(
        "UPDATE raid_events SET max_hp = %s, current_hp = %s WHERE event_id = %s;",
        "UPDATE raid_events SET max_hp = ?, current_hp = ? WHERE event_id = ?;",
        (1500000, 900000, "sonya_syphilis"),
    )
    database.init_db()
    ev = database.get_raid_event("sonya_syphilis")
    assert ev["max_hp"] == 5_000_000
    assert ev["current_hp"] == 4_400_000, "Нанесённый урон должен сохраниться при апгрейде пула"

    database.init_db()
    ev_again = database.get_raid_event("sonya_syphilis")
    assert ev_again["max_hp"] == 5_000_000 and ev_again["current_hp"] == 4_400_000


def test_roulette_caps_and_repeat_decay(isolated_db, monkeypatch):
    bon = db_events._recompute_raid_bonuses
    # Повтор: каждый следующий даёт ×0.5 от предыдущего прироста (сумма сходится к 2× базы).
    assert bon(["dmg_pct_20", "dmg_pct_20", "dmg_pct_20"])["dmg_pct"] == pytest.approx(0.35)
    assert bon(["max_hp_15", "max_hp_15"])["max_hp"] == 23
    assert bon(["crit_15"] * 20)["crit"] <= 0.60
    assert bon(["start_block_5"] * 80)["turn_block"] <= 200
    # Кап-строка работает и для крупных одиночных бонусов (страховка от будущих правок таблицы).
    monkeypatch.setitem(db_events._ROULETTE_BONUS_STATS, "test_crit_big", ("crit", 1.0))
    monkeypatch.setitem(db_events._ROULETTE_BONUS_STATS, "test_block_big", ("turn_block", 500))
    assert bon(["test_crit_big"])["crit"] == 0.60
    assert bon(["test_block_big"])["turn_block"] == 200


def test_roulette_json_cannot_exceed_caps(isolated_db):
    # Античит: бонусы всегда пересчитываются из истории, поля bonuses в JSON игнорируются.
    prog = db_events._normalize_raid_progress({"roulette_history": ["crit_15"], "bonuses": {"crit": 1.0, "turn_block": 9999}})
    assert prog["bonuses"]["crit"] == pytest.approx(0.15)
    assert prog["bonuses"]["turn_block"] == 0
