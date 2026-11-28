import sys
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
    tmp = tmp_path / "phase2.db"
    orig = database.DB_PATH
    database.DB_PATH = tmp
    database.init_db()
    try:
        yield tmp
    finally:
        database.DB_PATH = orig


def test_6_heroes_6_allies_and_portraits():
    assert set(game_data.HEROES.keys()) == {"tanya", "rita", "liza", "artem", "jenya", "ruslan"}
    assert set(game_data.ALLIES.keys()) == {"tanya", "rita", "liza", "artem", "jenya", "ruslan"}

    tanya_ult = game_data.HEROES["tanya"]["ult"]
    assert tanya_ult["hits"] == 4 and abs(tanya_ult["effect_chance"] - 0.33) < 1e-6
    assert game_data.HEROES["ruslan"].get("extra_legendary_slots") == 1
    ruslan_ult = game_data.HEROES["ruslan"]["ult"]
    assert ruslan_ult["penalty"] == 5 and ruslan_ult["ally_cd_reduce"] == 2
    assert ruslan_ult["summon"]["atk"] == 7 and ruslan_ult["summon"]["hp"] == 18
    liza_candle = next(s for s in game_data.ALLIES["liza"]["skills"] if s["id"] == "liza_candle")
    assert liza_candle.get("cleanse_one") == 1

    for hid, h in game_data.HEROES.items():
        assert len(h["unique_cards"]) == 2, f"Expected 2 unique cards for {hid}"
        rel = h["avatar"].replace("/game/", "", 1)
        assert (BOT_DIR / "static" / "game" / rel).exists(), f"Missing hero portrait: {rel}"

    for aid, al in game_data.ALLIES.items():
        assert len(al["skills"]) == 4, f"Expected 4 skills for ally {aid}"
        assert al["ult"] and al["ult"]["id"]


def test_ally_xp_and_loadout_mutual_exclusion(isolated_db):
    uid = 888001
    allies = database.get_player_allies(uid)
    assert len(allies) == 6
    assert all(a["level"] == 1 for a in allies.values())

    # Cannot pick locked hero
    bad_h = database.set_active_loadout(uid, "artem", ["liza", "rita"])
    assert not bad_h["ok"]

    # Unlock Artem & pick Artem as Hero while trying to keep Artem in allies -> excluded!
    database.add_tugriki(uid, 2000)
    assert database.unlock_hero(uid, "artem")["ok"]
    ok_l = database.set_active_loadout(uid, "artem", ["artem", "jenya", "ruslan"])
    assert ok_l["ok"]
    assert ok_l["profile"]["active_hero"] == "artem"
    assert "artem" not in ok_l["profile"]["active_allies"]
    assert ok_l["profile"]["active_allies"] == ["jenya", "ruslan"]

    # No battle win / no enemy killed -> no ally XP
    database.award_run_rewards(uid, damage=1200, mode="story", won=True, stage=8)
    after = database.get_player_allies(uid)
    assert after["jenya"]["level"] == 1 and after["jenya"]["xp"] == 0
    assert after["ruslan"]["level"] == 1 and after["ruslan"]["xp"] == 0

    # Creep win = +5 XP, boss win = +20 XP (spec §4.2.5)
    database.award_run_rewards(uid, damage=1000, mode="story", won=False, stage=1, battle_won=True, enemy_kind="creep")
    after = database.get_player_allies(uid)
    assert after["jenya"]["level"] == 1 and after["jenya"]["xp"] == 5
    database.award_run_rewards(uid, damage=1000, mode="story", won=False, stage=1, battle_won=True, enemy_kind="boss")
    after = database.get_player_allies(uid)
    assert after["jenya"]["xp"] == 25, "Boss must add +20 XP"
    database.award_run_rewards(uid, damage=1000, mode="story", won=False, stage=1, battle_won=True, enemy_kind="boss")
    after = database.get_player_allies(uid)
    assert after["jenya"]["level"] == 2 and after["jenya"]["xp"] == 15, "45 XP must reach Lv.2 (30 required)"
    # Event stage win = +30 XP
    database.award_run_rewards(uid, damage=1000, mode="event_active", won=True, stage=0, battle_won=True, enemy_kind="event")
    after = database.get_player_allies(uid)
    assert after["jenya"]["level"] == 2 and after["jenya"]["xp"] == 45, "Event win must add +30 XP"
    # Only active allies are awarded; liza was never active
    assert after["liza"]["level"] == 1 and after["liza"]["xp"] == 0


def test_artem_free_unlock(isolated_db):
    uid = 888003
    before = database.get_or_create_meta_profile(uid)
    assert before["tugriki"] == 0
    res = database.unlock_hero(uid, "artem", free=True)
    assert res["ok"] and "artem" in res["profile"]["unlocked_heroes"]
    assert res["profile"]["tugriki"] == 0, "Event hero must not cost Tugriki"
    again = database.unlock_hero(uid, "artem", free=True)
    assert not again["ok"], "Free unlock must stay idempotent"


@pytest.mark.asyncio
async def test_loadout_http_endpoint(isolated_db):
    uid = 888002
    database.add_tugriki(uid, 2000)
    database.unlock_hero(uid, "ruslan")
    tok = game_data.sign_game_token({"uid": uid, "un": "p2test", "fn": "Тест П2"})
    app = web.Application()
    register_web_routes(app)

    async with TestClient(TestServer(app)) as client:
        r = await client.post("/api/game/meta/loadout", json={"token": tok, "hero_id": "ruslan", "allies": ["ruslan", "artem", "jenya"]})
        assert r.status == 200
        d = await r.json()
        assert d["ok"]
        assert d["profile"]["active_hero"] == "ruslan"
        assert d["profile"]["active_allies"] == ["artem", "jenya"]


@pytest.mark.asyncio
async def test_final_clear_awards_when_damage_already_posted(isolated_db):
    uid = 888004
    tok = game_data.sign_game_token({"uid": uid, "un": "p2final", "fn": "Final Clear"})
    app = web.Application()
    register_web_routes(app)
    base = {
        "token": tok,
        "score": 100,
        "stage": 1,
        "won": False,
        "turns": 5,
        "damage": 500,
        "run_id": "final-clear-test",
        "mode": "story",
    }

    async with TestClient(TestServer(app)) as client:
        r = await client.post("/api/game/score", json={**base, "battle_won": True, "enemy_kind": "creep"})
        assert r.status == 200
        d = await r.json()
        assert d["meta_rewards"]["ally_xp"] == 5

        # Final damage was already posted by the boss-win sync, delta is 0 now.
        final = {**base, "score": 500, "stage": 8, "won": True, "battle_won": False, "enemy_kind": ""}
        r = await client.post("/api/game/score", json=final)
        assert r.status == 200
        d = await r.json()
        assert d["meta_rewards"] is not None, "final clear must not be skipped on zero damage delta"
        assert d["meta_rewards"]["gained_tugriki"] > 0
        prof = database.get_or_create_meta_profile(uid)
        assert prof["story_cleared_tanya"] is True
        assert prof["stats"].get("story_wins") == 1

        # Repeated final post for the same run must not pay twice.
        r = await client.post("/api/game/score", json=final)
        assert r.status == 200
        d = await r.json()
        assert d["meta_rewards"] is None


def test_award_ally_battle_xp_helper(isolated_db):
    from routes.web_api import _award_ally_battle_xp

    uid = 888005
    res = _award_ally_battle_xp(uid, True, "creep")
    assert res["xp"] == 5
    assert res["allies"]["liza"]["xp"] == 5
    assert res["allies"]["rita"]["xp"] == 5
    res = _award_ally_battle_xp(uid, True, "boss")
    assert res["allies"]["liza"]["xp"] == 25
    assert _award_ally_battle_xp(uid, False, "boss") is None
    assert _award_ally_battle_xp(uid, True, "unknown") is None


@pytest.mark.asyncio
async def test_final_boss_win_awards_ally_xp_once(isolated_db):
    uid = 888006
    tok = game_data.sign_game_token({"uid": uid, "un": "p2finalboss", "fn": "Final Boss"})
    app = web.Application()
    register_web_routes(app)
    payload = {
        "token": tok,
        "score": 500,
        "stage": 12,
        "won": True,
        "turns": 10,
        "damage": 1000,
        "run_id": "final-boss-test",
        "mode": "story",
        "battle_won": True,
        "enemy_kind": "boss",
    }

    async with TestClient(TestServer(app)) as client:
        r = await client.post("/api/game/score", json=payload)
        assert r.status == 200
        d = await r.json()
        assert d["meta_rewards"]["ally_xp"] == 20
        assert d["meta_rewards"]["allies"]["liza"]["xp"] == 20
        assert d["meta_rewards"]["gained_tugriki"] > 0
        assert database.get_or_create_meta_profile(uid)["stats"].get("act2_cleared") == 1

        r = await client.post("/api/game/score", json=payload)
        assert r.status == 200
        d = await r.json()
        assert d["meta_rewards"] is None
