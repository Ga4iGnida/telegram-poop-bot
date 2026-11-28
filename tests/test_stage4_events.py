import asyncio
import json
import sys
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import database
import game_data
from db import events as db_events
from routes import web_api


@pytest.fixture
def isolated_db(tmp_path):
    tmp = tmp_path / "stage4.db"
    orig = database.DB_PATH
    database.DB_PATH = tmp
    database.init_db()
    try:
        yield tmp
    finally:
        database.DB_PATH = orig


class _FakeReq:
    """Минимальный aiohttp-request для прямого вызова роутов (без живого сервера)."""

    def __init__(self, payload=None, query=None):
        self._payload = payload or {}
        self.query = query or {}
        self.content_length = None

    async def json(self):
        return self._payload


def _fake_identity(uid):
    return {"uid": uid, "un": "tester", "fn": "Тестер"}


def _vlad_rows():
    return database._db_run(
        "SELECT user_id FROM raid_participants WHERE event_id = 'vlad_husband';",
        "SELECT user_id FROM raid_participants WHERE event_id = 'vlad_husband';",
        (),
        fetch=True,
    ) or []


def _seed_vlad_participants():
    """Ставит Топ-участников Владососа и откатывает ивент в «доV2» состояние, затем гоняет миграцию."""
    database._db_run(
        "UPDATE raid_events SET status = 'active', active = 1, hall_of_fame = '[]' WHERE event_id = 'vlad_husband';",
        "UPDATE raid_events SET status = 'active', active = 1, hall_of_fame = '[]' WHERE event_id = 'vlad_husband';",
        (),
    )
    for uid, uname, total, best in (
        (1001, "low", 500, 500),
        (1002, "top", 900, 900),
        (1003, "tie_b", 700, 300),
        (1004, "tie_a", 700, 400),
    ):
        database._db_run(
            """
                INSERT OR REPLACE INTO raid_participants
                    (event_id, user_id, username, display_name, best_run_damage, total_damage, runs_count)
                VALUES (%s, %s, %s, %s, %s, %s, 1);
            """,
            """
                INSERT OR REPLACE INTO raid_participants
                    (event_id, user_id, username, display_name, best_run_damage, total_damage, runs_count)
                VALUES (?, ?, ?, ?, ?, ?, 1);
            """,
            ("vlad_husband", uid, uname, uname.title(), best, total),
        )
    database.init_db()


def test_archive_migration_freezes_top3(isolated_db):
    # Симулируем доV2-базу: Владосос активен, Зал Славы пуст.
    _seed_vlad_participants()

    sonya = database.get_raid_event("sonya_syphilis")
    assert sonya["status"] == "active"
    assert sonya["max_hp"] == 5000000 and sonya["current_hp"] == 5000000

    vlad = database.get_raid_event("vlad_husband")
    assert vlad["status"] == "archived" and vlad["active"] is False
    assert [h["user_id"] for h in vlad["hall_of_fame"]] == [1002, 1004, 1003]
    assert [h["rank"] for h in vlad["hall_of_fame"]] == [1, 2, 3]
    assert vlad["hall_of_fame"][0]["username"] == "top"

    # Повторный init_db не дублирует участников и не перезамораживает Top-3.
    database.init_db()
    assert len(_vlad_rows()) == 4
    vlad2 = database.get_raid_event("vlad_husband")
    assert vlad2["hall_of_fame"] == vlad["hall_of_fame"]

    # Админ-сброс рейда не должен перемораживать Зал Славы на следующем рестарте.
    database.reset_raid_event("vlad_husband")
    database.init_db()
    assert database.get_raid_event("vlad_husband")["hall_of_fame"] == vlad["hall_of_fame"]


def test_solo_run_lifecycle(isolated_db, monkeypatch):
    uid = 990002
    run = database.start_raid_solo_run(uid, "vlad_husband")
    assert run["run_state"] == {"kents_killed": 0, "phase_index": 0, "boss_hp": None, "hero_hp": None, "items": [], "closed": False}
    assert run["completions_count"] == 0

    monkeypatch.setattr(web_api, "verify_game_token", lambda token: _fake_identity(uid))
    valid_item = game_data.ITEMS[0]["id"]

    # Роут-валидация режет всё, что выходит за конфиг соло-архива.
    resp = asyncio.run(web_api.game_raid_solo_progress_api(_FakeReq({
        "token": "t", "event_id": "vlad_husband",
        "kents_killed": 99, "phase_index": 99, "boss_hp": 10 ** 9,
        "hero_hp": -5, "items": [valid_item, valid_item, "nope"],
    })))
    body = json.loads(resp.text)
    assert body["ok"] is True
    state = body["run"]["run_state"]
    assert state["kents_killed"] == 5 and state["phase_index"] == 5
    assert state["boss_hp"] == 1800 and state["hero_hp"] == 0
    assert state["items"] == [valid_item, valid_item]

    # Чекпойнт с прогрессом → start возвращает его же (resume).
    resumed = database.start_raid_solo_run(uid, "vlad_husband")
    assert resumed["run_state"]["kents_killed"] == 5

    # Добиваем босса: серверный чекпойнт подтверждает phase_index=5 и boss_hp=0.
    asyncio.run(web_api.game_raid_solo_progress_api(_FakeReq({
        "token": "t", "event_id": "vlad_husband", "kents_killed": 5, "phase_index": 5, "boss_hp": 0, "hero_hp": 40,
    })))
    resp = asyncio.run(web_api.game_raid_solo_finish_api(_FakeReq({
        "token": "t", "event_id": "vlad_husband", "won": True, "damage": 10 ** 9,
    })))
    body = json.loads(resp.text)
    assert body["ok"] is True and body["completions_count"] == 1
    assert body["rewards"]["xp"] > 0
    assert body["rewards"]["tugriki"] >= 700 and body["rewards"]["clear_bonus"] == 700
    assert database.get_raid_solo_run(uid, "vlad_husband")["run_state"]["kents_killed"] == 0

    prof = database.get_or_create_meta_profile(uid)
    assert prof["stats"]["vlad_solo_wins"] == 1
    rows = database._db_run(
        "SELECT progress FROM player_achievements WHERE user_id = %s AND achievement_id = 'ach_event_vlad_solo';",
        "SELECT progress FROM player_achievements WHERE user_id = ? AND achievement_id = 'ach_event_vlad_solo';",
        (uid,),
        fetch=True,
    )
    assert rows and int(rows[0][0]) == 1

    # Второе закрытие: новый забег через start, на следующий день (дневной кап наград не мешает).
    monkeypatch.setattr("db.events._raid_today_key", lambda: "2099-01-02")
    database.start_raid_solo_run(uid, "vlad_husband")
    asyncio.run(web_api.game_raid_solo_progress_api(_FakeReq({
        "token": "t", "event_id": "vlad_husband", "kents_killed": 5, "phase_index": 5, "boss_hp": 0, "hero_hp": 50,
    })))
    resp = asyncio.run(web_api.game_raid_solo_finish_api(_FakeReq({
        "token": "t", "event_id": "vlad_husband", "won": True, "damage": 2895,
    })))
    assert json.loads(resp.text)["completions_count"] == 2
    assert database.get_or_create_meta_profile(uid)["stats"]["vlad_solo_wins"] == 2
    rows = database._db_run(
        "SELECT progress FROM player_achievements WHERE user_id = %s AND achievement_id = 'ach_event_vlad_solo';",
        "SELECT progress FROM player_achievements WHERE user_id = ? AND achievement_id = 'ach_event_vlad_solo';",
        (uid,),
        fetch=True,
    )
    assert int(rows[0][0]) == 2


def test_active_event_is_sonya_after_migration(isolated_db):
    assert database.get_active_event_id() == "sonya_syphilis"


def test_all_raid_events_get_solo_config(isolated_db):
    from game_data import RAID_EVENTS

    for eid, cfg in RAID_EVENTS.items():
        solo = cfg.get("solo_config") or {}
        assert int(solo.get("hp") or 0) > 0, f"{eid}: соло-перепрохождение не запустится"
        assert int(solo.get("kent_count") or 0) == len(cfg.get("kents") or []), eid


def test_solo_config_defaults_when_event_has_none(isolated_db):
    from game_data.events import DEFAULT_SOLO_CONFIG, build_solo_config

    cfg = {"kents": [{"id": "a"}, {"id": "b"}]}
    solo = build_solo_config(cfg)
    assert solo["hp"] == DEFAULT_SOLO_CONFIG["hp"]
    assert solo["clear_tugriki"] == DEFAULT_SOLO_CONFIG["clear_tugriki"]
    assert solo["kent_count"] == 2
    assert "solo_win_metric" not in solo
    assert cfg["solo_config"] == solo


def test_solo_config_keeps_event_overrides(isolated_db):
    from game_data.events import build_solo_config

    cfg = {"kents": [{}], "solo_config": {"hp": 2500, "clear_tugriki": 100}}
    solo = build_solo_config(cfg)
    assert solo["hp"] == 2500
    assert solo["clear_tugriki"] == 100
    assert solo["kent_count"] == 1
    assert solo["min_boss_hp"] == 0


def test_events_hub_binds_every_archive_solo_button():
    js = (BOT_DIR / "static/game/js/events_hub.js").read_text(encoding="utf-8")
    assert 'id="events-solo-btn"' not in js, "несколько архивных карточек не должны делить один id"
    assert 'querySelectorAll("#events-hub-body .js-events-solo")' in js


def test_fresh_solo_run_starts_at_full_hero_hp():
    js = (BOT_DIR / "static/game/js/raid.js").read_text(encoding="utf-8")
    assert "savedHeroHp > 0" in js, "null/0 hero_hp из свежего забега не должен давать 1 HP"
    assert "Number.isFinite(Number(runData.hero_hp))" not in js


def test_events_hub_payload(isolated_db, monkeypatch):
    _seed_vlad_participants()
    uid = 990004
    database.finish_raid_solo_run(uid, "sonya_syphilis", True)
    monkeypatch.setattr(web_api, "verify_game_token", lambda token: _fake_identity(uid))

    resp = asyncio.run(web_api.game_events_hub_api(_FakeReq(query={"token": "t"})))
    body = json.loads(resp.text)
    assert body["ok"] is True

    active = {e["event_id"]: e for e in body["active"]}
    archive = {e["event_id"]: e for e in body["archive"]}

    assert set(active) == {"sonya_syphilis"}
    sonya = active["sonya_syphilis"]
    assert "hall_of_fame" not in sonya
    assert sonya["kent_count"] == 4 and sonya["leaderboard"] == []
    assert sonya["my"]["completions_count"] == 1

    vlad = archive["vlad_husband"]
    assert len(vlad["hall_of_fame"]) == 3
    assert vlad["solo_config"] == {"hp": 1800, "kent_count": 5, "clear_tugriki": 700}
    assert vlad["my"]["completions_count"] == 0


def test_kent_order_and_unlock_step_per_event(isolated_db):
    vlad_order = db_events._generate_raid_kent_order("vlad_husband")
    sonya_order = db_events._generate_raid_kent_order("sonya_syphilis")
    assert len(vlad_order) == 20 and max(vlad_order) == 4
    assert len(sonya_order) == 16 and max(sonya_order) == 3

    assert db_events._raid_unlock_step("vlad_husband") == 5
    assert db_events._raid_unlock_step("sonya_syphilis") == 25
    assert db_events._raid_kent_limit("vlad_husband") == 19
    assert db_events._raid_kent_limit("sonya_syphilis") == 17

    # Легаси-19 у Влада валиден, а 15 записей для Сони — уже нет.
    assert db_events._parse_raid_kent_order(json.dumps([0, 1, 2, 3, 4] * 3 + [0, 1, 2, 3]), "vlad_husband")
    assert not db_events._parse_raid_kent_order(json.dumps([0, 1, 2, 3] * 3 + [0, 1, 2]), "sonya_syphilis")

    p = database.get_raid_participant("sonya_syphilis", 991111, create_if_missing=True)
    assert len(p["kent_order"]) == 16 and max(p["kent_order"]) == 3

    res = database.sync_raid_damage("sonya_syphilis", 991111, "tester", "Тестер", run_damage=50, kents_killed=3)
    assert res["kents_killed"] == 3
    assert res["unlocked_pct"] == 100 - 3 * 25

    clamped = database.sync_raid_damage("sonya_syphilis", 991111, "tester", "Тестер", run_damage=60, kents_killed=99)
    assert clamped["kents_killed"] == 17


def test_sync_damage_hits_sonya_only(isolated_db):
    sonya_before = database.get_raid_event("sonya_syphilis")["current_hp"]
    vlad_before = database.get_raid_event("vlad_husband")["current_hp"]

    res = database.sync_raid_damage(
        "sonya_syphilis", 990005, "tester", "Тестер", run_damage=1000, kents_killed=2,
    )
    assert res["delta"] == 1000
    assert res["event"]["current_hp"] == sonya_before - 1000
    assert database.get_raid_event("vlad_husband")["current_hp"] == vlad_before
