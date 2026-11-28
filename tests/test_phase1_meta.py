import os
import sys
import tempfile
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer, TestClient

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import database
import game_data
from routes.web_api import register_web_routes


@pytest.fixture
def isolated_db(tmp_path):
    tmp = tmp_path / "phase1.db"
    orig = database.DB_PATH
    database.DB_PATH = tmp
    database.init_db()
    try:
        yield tmp
    finally:
        database.DB_PATH = orig


def test_xp_curve_and_reset_math():
    assert game_data.damage_to_xp(2000, "event_active") > game_data.damage_to_xp(2000, "event_archive")
    assert game_data.damage_to_xp(2000, "event_archive") > game_data.damage_to_xp(2000, "story")
    assert game_data.damage_to_xp(2000, "story") > game_data.damage_to_xp(2000, "endless")

    reqs = [game_data.xp_to_next_level(lv) for lv in range(1, 25)]
    assert all(reqs[i] < reqs[i + 1] for i in range(len(reqs) - 1))

    assert [game_data.skill_reset_cost(i) for i in range(5)] == [0, 100, 200, 400, 800]


def test_skill_tree_and_12_ascendancies():
    nodes = game_data.SKILL_TREE_NODES
    assert len(nodes) >= 75
    # BFS connectivity check from origin
    seen = {"origin"}
    q = ["origin"]
    while q:
        cur = q.pop(0)
        for nxt in nodes[cur]["edges"]:
            if nxt not in seen:
                seen.add(nxt)
                q.append(nxt)
    assert len(seen) == len(nodes), "Disconnected nodes in skill tree"

    ascs = game_data.HERO_ASCENDANCIES
    assert len(ascs) == 12
    assert ascs["artem_wholesale_mgr"]["name"] == "Оптовый менеджер"
    assert ascs["artem_assembler"]["name"] == "Сборщик на опте"


def test_profile_talents_reset_hero_and_cosmetics(isolated_db):
    uid = 777001
    prof = database.get_or_create_meta_profile(uid)
    assert prof["level"] == 1 and prof["unlocked_heroes"] == ["tanya"]

    # Award heavy event damage -> level up & tugriki
    rew = database.award_run_rewards(uid, damage=3500, mode="event_active", won=True)
    assert rew["leveled_up"] >= 2
    assert rew["tugriki"] > 0

    # Unlock adjacent node ok, non-adjacent rejected
    bad = database.unlock_talent_node(uid, "cr_k1")
    assert not bad["ok"]
    ok = database.unlock_talent_node(uid, "cr_1")
    assert ok["ok"] and "cr_1" in ok["talents"]["unlocked_nodes"]

    # 1st reset free, 2nd costs 100
    r1 = database.reset_talents(uid)
    assert r1["ok"] and r1["talents"]["reset_count"] == 1 and r1["talents"]["reset_cost"] == 100
    database.add_tugriki(uid, 500)
    database.unlock_talent_node(uid, "gd_1")
    r2 = database.reset_talents(uid)
    assert r2["ok"] and r2["talents"]["reset_count"] == 2 and r2["talents"]["reset_cost"] == 200

    # Hero unlock
    database.add_tugriki(uid, 2000)
    uh = database.unlock_hero(uid, "artem")
    assert uh["ok"] and "artem" in uh["profile"]["unlocked_heroes"]

    # Cosmetic purchase & equip
    cs = database.handle_cosmetic_action(uid, "frames", "frame_biysk")
    assert cs["ok"] and cs["profile"]["selected_cosmetics"]["frames"] == "frame_biysk"


def test_daily_shop_and_genshin_pity_and_max_card_refund(isolated_db):
    uid = 777002
    database.add_tugriki(uid, 50000)

    shop = database.get_daily_shop(uid)
    assert len(shop["slots"]) == 6
    buy = database.buy_daily_shop_slot(uid, 0)
    assert buy["ok"] and buy["shop"]["slots"][0]["bought"]

    rr = database.reroll_daily_shop(uid)
    assert rr["ok"] and rr["shop"]["reroll_count"] == 1

    # Elite banner hard pity: 10 opened cases MUST yield at least 1 Legendary
    seen_leg = False
    for _ in range(10):  # 10 opened cases == leg_hard_pity (10)
        res = database.open_case_banner(uid, "elite")
        assert res["ok"] and len(res["rewards"]) == 3
        if any(r["rarity"] == "legendary" for r in res["rewards"]):
            seen_leg = True
    assert seen_leg, "Elite banner failed 10-case legendary hard pity"

    # Max out a card to Lv 10 and verify duplicate converts to Tugriki
    database._db_run(
        "INSERT INTO player_cards (user_id, card_id, level) VALUES (%s, %s, 10) ON CONFLICT (user_id, card_id) DO UPDATE SET level=10;",
        "INSERT OR REPLACE INTO player_cards (user_id, card_id, level) VALUES (?, ?, 10);",
        (uid, "chair_pgvgv"),
    )
    from db.shop import _grant_card_copy
    bal_before = database.get_or_create_meta_profile(uid)["tugriki"]
    dup = _grant_card_copy(uid, "chair_pgvgv")
    assert dup["status"] == "duplicate_max" and dup["tugriki"] == 15
    assert database.get_or_create_meta_profile(uid)["tugriki"] == bal_before + 15


def test_story_reward_table_and_first_clear(isolated_db):
    uid = 777006
    database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=1)
    prof = database.get_or_create_meta_profile(uid)
    assert prof["tugriki"] == 45, "Stage 1 win must pay 45 Tugriki"
    assert prof["stats"]["story_wins"] == 1

    database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=2)
    assert database.get_or_create_meta_profile(uid)["tugriki"] == 97, "Stage 2 must add 52"

    database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=8)
    prof = database.get_or_create_meta_profile(uid)
    assert prof["tugriki"] == 97 + 135 + 600, "First stage-8 clear must add +600"
    assert prof["story_cleared_tanya"]

    database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=8)
    assert database.get_or_create_meta_profile(uid)["tugriki"] == 97 + 135 + 600 + 135, "No second first-clear bonus"


def test_act2_finale_grants_ap_once(isolated_db):
    uid = 777008
    database.award_run_rewards(uid, damage=500, mode="story", won=False, stage=8, battle_won=True, enemy_kind="boss")
    prof = database.get_or_create_meta_profile(uid)
    assert prof["story_cleared_tanya"], "Stage 8 boss kill must unlock Act II for any hero"
    assert prof["stats"].get("act2_cleared") is None
    ap_before = prof["ascendancy_points_bonus"]
    assert ap_before == 2, "Act I clear grants the +2 AP milestone"

    database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=12)
    prof = database.get_or_create_meta_profile(uid)
    assert prof["stats"]["act2_cleared"] == 1
    assert prof["ascendancy_points_bonus"] == ap_before + 2, "Act II finale must grant +2 AP"

    database.award_run_rewards(uid, damage=500, mode="story", won=True, stage=12)
    prof = database.get_or_create_meta_profile(uid)
    assert prof["ascendancy_points_bonus"] == ap_before + 2, "Act II AP milestone must be idempotent"


def test_endless_boss_chest_and_wave20_milestone(isolated_db):
    uid = 777009
    rew = database.award_run_rewards(uid, damage=400, mode="endless", won=False, stage=1,
                                     battle_won=True, enemy_kind="boss", endless_wave=5)
    assert rew["gained_tugriki"] >= 100, "Endless boss must pay a Tugriki chest"
    prof = database.get_or_create_meta_profile(uid)
    assert prof["stats"].get("endless_wave20") is None
    assert prof["ascendancy_points_bonus"] == 0

    database.award_run_rewards(uid, damage=400, mode="endless", won=False, stage=1,
                               battle_won=True, enemy_kind="boss", endless_wave=20)
    prof = database.get_or_create_meta_profile(uid)
    assert prof["stats"]["endless_wave20"] == 1
    assert prof["ascendancy_points_bonus"] == 0, "Wave 20 не платит AP (реш. 10, патч 2.1)"

    database.award_run_rewards(uid, damage=400, mode="endless", won=False, stage=1,
                               battle_won=True, enemy_kind="boss", endless_wave=25)
    assert database.get_or_create_meta_profile(uid)["ascendancy_points_bonus"] == 0, "Wave-20 AP больше не платится"


def test_achievements_claim(isolated_db):
    uid = 777003
    database.award_run_rewards(uid, damage=6000, mode="story", won=True, stage=8, is_starter_lv1=True)
    achs = {a["id"]: a for a in database.get_player_achievements(uid)}
    assert achs["ach_dmg_5k"]["ready"]
    assert achs["ach_story_clear"]["ready"]
    assert achs["ach_starter_lv1"]["ready"]

    cl = database.claim_achievement(uid, "ach_story_clear")
    assert cl["ok"]
    assert "frame_biysk" in cl["profile"]["owned_cosmetics"]
    assert cl["profile"]["stats"].get("free_standard_cases", 0) >= 1


@pytest.mark.asyncio
async def test_phase1_http_endpoints(isolated_db):
    uid = 777004
    database.add_tugriki(uid, 2000)
    tok = game_data.sign_game_token({"uid": uid, "un": "p1test", "fn": "Тест П1"})
    app = web.Application()
    register_web_routes(app)

    async with TestClient(TestServer(app)) as client:
        r = await client.get(f"/api/game/meta/state?token={tok}")
        assert r.status == 200
        d = await r.json()
        assert d["ok"] and d["profile"]["tugriki"] == 2000

        r2 = await client.post("/api/game/shop/case/open", json={"token": tok, "banner_id": "standard"})
        assert r2.status == 200
        d2 = await r2.json()
        assert d2["ok"] and len(d2["rewards"]) == 3

        r3 = await client.post("/api/game/meta/hero/unlock", json={"token": tok, "hero_id": "jenya"})
        assert r3.status == 200
        d3 = await r3.json()
        assert d3["ok"] and "jenya" in d3["profile"]["unlocked_heroes"]


def test_per_hero_ascendancy_map(isolated_db):
    uid = 777006
    database.admin_update_meta(uid, "ascendancy_points_bonus", 1)
    database.add_tugriki(uid, 200)
    r1 = database.unlock_ascendancy_node(uid, "tanya_bouncer", "tanya_bouncer_1")
    assert r1["ok"], r1
    tl = database.get_talents_state(uid)
    assert tl["ascendancy_points_spent"] == 1  # active hero (tanya) only
    assert tl["ascendancy_points_avail"] == 0  # tanya's own budget is exhausted
    no_ap = database.unlock_ascendancy_node(uid, "tanya_bouncer", "tanya_bouncer_2")
    assert not no_ap["ok"] and "Недостаточно" in no_ap["error"], "Tanya must be out of her own AP"
    # AP budget is per hero: Tanya exhausting her pool must not block another hero
    r2 = database.unlock_ascendancy_node(uid, "artem_wholesale_mgr", "artem_wholesale_mgr_1")
    assert r2["ok"], r2
    tl = database.get_talents_state(uid)
    assert set(tl["ascendancy_map"]) == {"tanya", "artem"}
    # One ascension per hero: a different Tanya ascension cannot coexist with allocated nodes
    bad = database.unlock_ascendancy_node(uid, "tanya_psych", "tanya_psych_1")
    assert not bad["ok"], "Second ascension for the same hero must be rejected"
    assert database.reset_talents(uid)["ok"]
    assert database.get_talents_state(uid)["ascendancy_map"] == {}


def test_ascendancy_stats_follow_active_hero(isolated_db):
    uid = 777007
    database.admin_update_meta(uid, "ascendancy_points_bonus", 8)
    database.unlock_hero(uid, "jenya", free=True)
    r = database.unlock_ascendancy_node(uid, "jenya_altruist", "jenya_altruist_1")
    assert r["ok"], r
    assert database.get_or_create_meta_profile(uid)["active_hero"] == "tanya"
    stats = database.get_talents_state(uid)["computed_stats"]
    assert "crit" not in stats, "Jenya ascendancy stat leaked onto Tanya"

    from db.allies import set_active_loadout
    assert set_active_loadout(uid, "jenya", ["liza", "rita"])["ok"]
    stats = database.get_talents_state(uid)["computed_stats"]
    assert stats.get("crit") == 0.12


def test_admin_meta_controls(isolated_db):
    uid = 777005
    database.admin_update_meta(uid, "tugriki", 4200)
    database.admin_update_meta(uid, "level", 10)
    database.admin_update_meta(uid, "skill_points_bonus", 5)
    database.admin_update_meta(uid, "ascendancy_points_bonus", 4)
    database.admin_update_meta(uid, "free_standard_cases", 3)

    prof = database.get_or_create_meta_profile(uid)
    tl = database.get_talents_state(uid)
    assert prof["tugriki"] == 4200
    assert prof["level"] == 10
    assert tl["skill_points_total"] == (10 - 1) + 5
    assert tl["ascendancy_points_total"] == 4
    assert prof["stats"]["free_standard_cases"] == 3

    msg_h = database.admin_meta_action(uid, "all_heroes")
    assert "6 ГГ" in msg_h
    assert len(database.get_or_create_meta_profile(uid)["unlocked_heroes"]) == 6

    msg_c = database.admin_meta_action(uid, "cards_10")
    assert "Ур. 10" in msg_c
    assert database.get_player_cards(uid)["chair_pgvgv"] == 10

    import main as bot_main
    txt, kb = bot_main._render_gadmin_player_meta(uid)
    assert "4200" in txt and "10 / 60" in txt
    ok, _ = bot_main._write_spec_value(f"meta:{uid}:tugriki", 9999)
    assert ok and database.get_or_create_meta_profile(uid)["tugriki"] == 9999
