"""Волна D: хардмод сюжетки — статы ступеней, накопление модов, AP-линейка."""

import copy
import sys
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import database
import game_data
from game_data import difficulty
from game_data.story import BOSSES


@pytest.fixture
def isolated_db(tmp_path):
    tmp = tmp_path / "hardmode.db"
    orig = database.DB_PATH
    database.DB_PATH = tmp
    database.init_db()
    try:
        yield tmp
    finally:
        database.DB_PATH = orig


# --- 1. Линейка статов ---

def test_stat_ladder_is_linear_to_400_percent():
    mults = [difficulty.enemy_stat_mult(t) for t in range(0, 11)]
    assert mults == [round(1.0 + 0.3 * t, 4) for t in range(11)]
    assert mults[0] == 1.0
    assert mults[10] == 4.0
    assert difficulty.apply_score_multiplier(100, 0) == 100
    assert difficulty.apply_score_multiplier(100, 5) == 250
    assert difficulty.apply_score_multiplier(100, 10) == 400


def test_tier_10_scales_bosses_to_400_percent():
    bosses = copy.deepcopy(BOSSES)
    base_boss = copy.deepcopy(bosses[0])
    base_creep = copy.deepcopy(bosses[0]["creeps"][0])
    difficulty.apply_tier_to_enemies(bosses, 10)

    boss = bosses[0]
    assert boss["max_hp"] == max(1, round(base_boss["max_hp"] * 4.0))
    assert boss["moves"][0]["dmg"] == max(1, round(base_boss["moves"][0]["dmg"] * 4.0))
    creep = boss["creeps"][0]
    assert creep["max_hp"] == max(1, round(base_creep["max_hp"] * 4.0))
    # Очки врагов не множим: рейтинг множится на сабмите (иначе двойной счёт).
    assert boss["score_reward"] == base_boss["score_reward"]


def test_tier_0_keeps_base_stats():
    bosses = copy.deepcopy(BOSSES)
    difficulty.apply_tier_to_enemies(bosses, 0)
    assert bosses[0]["max_hp"] == BOSSES[0]["max_hp"]
    assert not bosses[0].get("mechanics")


# --- 2. Накопление модификаторов ---

def test_modifiers_accumulate():
    assert difficulty.modifiers_for_tier(0) == []
    ids1 = [m["id"] for m in difficulty.modifiers_for_tier(1)]
    ids3 = [m["id"] for m in difficulty.modifiers_for_tier(3)]
    assert len(ids1) == 1
    assert len(ids3) == 3
    assert ids3[:1] == ids1  # моды нижних ступеней остаются активными
    assert len(difficulty.modifiers_for_tier(10)) == len(difficulty.TIER_MODIFIERS) == 10
    # Моды ступеней без новых ДоТов (волна B ещё в работе): первые два включены
    assert all(m["status"] for m in difficulty.TIER_MODIFIERS)


def test_tier_modifiers_attached_as_mechanics():
    bosses = copy.deepcopy(BOSSES)
    difficulty.apply_tier_to_enemies(bosses, 3)
    labels = [m["id"] for m in bosses[0]["mechanics"]]
    assert labels == ["hardmode_tier", "atk_growth", "hm_start_shield", "hm_thorns"]


# --- 3. AP-линейка ---

def _full_clear(uid, tier):
    return database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=12, difficulty=tier)


def test_ap_pays_only_tiers_0_to_5(isolated_db):
    uid = 880001
    paid = []
    for tier in range(0, 8):
        _full_clear(uid, tier)
        paid.append(database.get_or_create_meta_profile(uid)["stats"].get("hardmode_ap", 0))
    assert paid == [2, 4, 6, 8, 10, 12, 12, 12], paid


def test_ap_replay_lower_tier_does_not_pay(isolated_db):
    uid = 880002
    for tier in range(4):
        _full_clear(uid, tier)
    stats = database.get_or_create_meta_profile(uid)["stats"]
    assert stats["hardmode_ap"] == 8  # Обычный, +1, +2, +3
    _full_clear(uid, 2)
    _full_clear(uid, 0)
    assert database.get_or_create_meta_profile(uid)["stats"]["hardmode_ap"] == 8


def test_ap_idempotent_for_same_tier(isolated_db):
    uid = 880003
    _full_clear(uid, 0)
    rew = _full_clear(uid, 0)
    prof = database.get_or_create_meta_profile(uid)
    assert prof["stats"]["hardmode_ap"] == 2
    assert rew["hardmode_ap_gained"] == 0


def test_ap_not_granted_without_full_clear(isolated_db):
    uid = 880004
    database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=8, difficulty=0)
    stats = database.get_or_create_meta_profile(uid)["stats"]
    assert stats.get("hardmode_ap", 0) == 0
    assert stats.get("hardmode_cleared") is None


def test_talents_ap_total_counts_hardmode_and_caps_at_12(isolated_db):
    uid = 880005
    for tier in range(6):
        _full_clear(uid, tier)
    prof = database.get_or_create_meta_profile(uid)
    tl = database.get_talents_state(uid)
    legacy = prof["ascendancy_points_bonus"] + (2 if prof["level"] >= 35 else 0)
    assert tl["ascendancy_points_total"] == min(12, legacy + 12)
    assert tl["ascendancy_points_total"] <= 12


def test_endless_wave20_no_longer_pays_ap(isolated_db):
    uid = 880006
    database.award_run_rewards(uid, damage=400, mode="endless", won=False, stage=1,
                               battle_won=True, enemy_kind="boss", endless_wave=20)
    prof = database.get_or_create_meta_profile(uid)
    assert prof["stats"]["endless_wave20"] == 1, "флаг вехи остаётся для существующих игроков"
    assert prof["ascendancy_points_bonus"] == 0, "волна 20 больше не платит AP (реш. 10)"


def test_hardmode_progress_and_config():
    summary = game_data.hardmode_summary()
    assert summary["max_tier"] == 10
    assert summary["ap"]["cap"] == 12
    assert summary["tiers"][10]["stat_pct"] == 400
    assert summary["tiers"][5]["score_mult"] == 2.5
    assert game_data.HARDMODE_MAX_TIER == 10
    assert game_data.HARDMODE_AP_CAP == 12


def test_leaderboard_hook_adds_difficulty(isolated_db):
    uid = 880007
    _full_clear(uid, 0)
    _full_clear(uid, 1)
    prog = database.get_hardmode_progress(uid)
    assert prog["best_tier"] == 1 and prog["ap"] == 4 and prog["next_tier"] == 2

    rows = database.enrich_leaderboard_difficulty([
        {"user_id": uid, "display_name": "Тест"},
        {"user_id": 999999, "display_name": "Никто"},
    ])
    assert rows[0]["difficulty"] == 1 and rows[0]["difficulty_label"] == "+1"
    assert rows[1]["difficulty"] == 0 and rows[1]["difficulty_label"] == "Обычный"


def test_hardmode_tier_survives_run_resume():
    """Финал +1 после релоада страницы должен уйти на сервер со ступенью +1,
    а не «Обычным» (репорт Валентина: прошёл +1 — 2 AP не дали)."""
    deck_src = (BOT_DIR / "static" / "game" / "js" / "deck.js").read_text(encoding="utf-8")
    assert "hardmodeTier: (window.HARDMODE_TIER || 0)" in deck_src, \
        "сейв забега должен сохранять ступень хардмода"
    assert "applyHardmodeToConfig(saved.hardmodeTier || 0)" in deck_src, \
        "resume должен восстанавливать window.HARDMODE_TIER до первого сабмита"
