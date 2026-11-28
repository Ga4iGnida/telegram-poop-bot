"""Волна 2 достижений: 25 штук, целостность каталога и синк новых метрик."""
import sys
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import database
from db.achievements import ACHIEVEMENTS, get_player_achievements, sync_achievement_metrics
from game_data.shop_cases import COSMETICS

REQUIRED_KEYS = {
    "id", "cat", "icon", "name", "desc", "metric", "target",
    "reward_tugriki", "reward_cases", "reward_cosmetic",
}
VALID_CATS = {"combat", "story", "collection", "events"}
# Метрики, которые реально пишутся в sync_achievement_metrics.
VALID_METRICS = {
    "total_damage", "synergies_triggered", "summons_spawned", "story_wins",
    "starter_lv1_story_win", "max_endless_wave", "cases_opened", "legendaries_owned",
    "cards_at_max", "heroes_unlocked", "vlad_solo_wins", "sonya_runs",
    "hardmode_best_tier", "hardmode_ap", "tugriki_earned",
}
COSMETIC_IDS = {item["id"] for pool in COSMETICS.values() for item in pool}


def test_25_achievements_unique_and_complete():
    assert len(ACHIEVEMENTS) == 25
    ids = [a["id"] for a in ACHIEVEMENTS]
    assert len(set(ids)) == 25, "id достижений должны быть уникальны"
    for ach in ACHIEVEMENTS:
        assert REQUIRED_KEYS <= set(ach), ach["id"]
        assert ach["cat"] in VALID_CATS, ach["id"]
        assert int(ach["target"]) > 0, ach["id"]
        assert int(ach["reward_tugriki"]) >= 0, ach["id"]
        assert int(ach["reward_cases"]) >= 0, ach["id"]


def test_icons_exist():
    for ach in ACHIEVEMENTS:
        icon = ach["icon"]
        assert icon.startswith("/game/assets/ach/"), ach["id"]
        path = BOT_DIR / "static" / icon.lstrip("/")
        assert path.is_file(), f"нет иконки для {ach['id']}: {path}"


def test_metrics_are_synced():
    for ach in ACHIEVEMENTS:
        assert ach["metric"] in VALID_METRICS, f"{ach['id']} -> {ach['metric']}"


def test_reward_cosmetics_valid():
    for ach in ACHIEVEMENTS:
        cos = ach["reward_cosmetic"]
        assert cos is None or cos in COSMETIC_IDS, f"{ach['id']} -> {cos}"


@pytest.fixture
def isolated_db(tmp_path):
    tmp = tmp_path / "ach_ext.db"
    orig = database.DB_PATH
    database.DB_PATH = tmp
    database.init_db()
    try:
        yield tmp
    finally:
        database.DB_PATH = orig


def test_new_metrics_sync_and_unlock(isolated_db):
    uid = 4242
    sync_achievement_metrics(
        uid,
        {"tugriki_earned": 10000},
        set_max={"hardmode_best_tier": 10, "hardmode_ap": 12},
    )
    ready = {a["id"]: a["ready"] for a in get_player_achievements(uid)}
    assert ready["ach_hardmode_1"] and ready["ach_hardmode_5"] and ready["ach_hardmode_10"]
    assert ready["ach_ap_12"]
    assert ready["ach_tugrich_10k"]


def test_claim_grants_new_cosmetic(isolated_db):
    from db.achievements import claim_achievement

    uid = 4243
    sync_achievement_metrics(uid, {}, set_max={"legendaries_owned": 5})
    res = claim_achievement(uid, "ach_all_leg")
    assert res["ok"], res
    assert "back_foil" in res["profile"]["owned_cosmetics"]
    assert res["profile"]["tugriki"] >= 700
