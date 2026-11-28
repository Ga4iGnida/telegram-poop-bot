import os
import sys
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN_FOR_UNIT_TESTS")
os.environ.pop("DATABASE_URL", None)

import database as db
import main as m
from routes.web_api import register_web_routes
from game_data import sign_game_token, get_admin_settings, normalize_maintenance_testers


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    test_db = tmp_path / "test_admin_menu.db"
    monkeypatch.setattr(db.core, "DB_PATH", test_db)
    monkeypatch.setattr(db, "DB_PATH", test_db, raising=False)
    with db._CACHE_LOCK:
        db._SETTINGS_CACHE.clear()
        db._PROFILES_CACHE.clear()
        db._CHAT_MEMBERS_CACHE.clear()
        db._LOADED_MEMBER_CHATS.clear()
    db.init_db()
    return test_db


def _all_callbacks(kb) -> list[str]:
    out = []
    for row in kb.inline_keyboard:
        for btn in row:
            if btn.callback_data:
                out.append(btn.callback_data)
    return out


def test_normalize_and_toggle_maintenance_testers(isolated_db):
    assert normalize_maintenance_testers(["@TesterOne", 12345, {"uid": 12345, "username": "dup"}]) == [
        {"uid": None, "username": "testerone", "label": "@testerone"},
        {"uid": 12345, "username": "", "label": "id:12345"},
    ]

    added, lst = m._toggle_maintenance_tester(uid=777, username="QA_Girl", label="@QA_Girl")
    assert added is True
    assert len(lst) == 1
    assert m.is_maintenance_tester(777, "") is True
    assert m.is_maintenance_tester(None, "qa_girl") is True
    assert m.has_maintenance_access(777, "") is True
    assert m._is_admin_identity(777, "qa_girl") is False

    removed, lst2 = m._toggle_maintenance_tester(uid=777, username="qa_girl", label="@QA_Girl")
    assert removed is False
    assert lst2 == []
    assert m.is_maintenance_tester(777, "qa_girl") is False


def test_maintenance_tester_web_api_bypass(isolated_db):
    ov = db.get_game_overrides()
    ov["settings"] = {
        "maintenance": True,
        "maintenance_msg": "Идут техработы",
        "maintenance_testers": [{"uid": 5001, "username": "tester_bob", "label": "@tester_bob"}],
    }
    db.save_game_overrides(ov)

    app = web.Application()
    register_web_routes(app)

    async def _run():
        async with TestClient(TestServer(app)) as client:
            tok_tester = sign_game_token({"uid": 5001, "un": "tester_bob", "fn": "Bob"})
            tok_user = sign_game_token({"uid": 5002, "un": "regular_joe", "fn": "Joe"})

            r_cfg = await client.get(f"/api/game/config?token={tok_tester}")
            assert r_cfg.status == 200
            cfg_data = await r_cfg.json()
            assert cfg_data["player"]["is_tester"] is True
            assert cfg_data["player"]["is_admin"] is False

            r_cfg_u = await client.get(f"/api/game/config?token={tok_user}")
            assert r_cfg_u.status == 200
            cfg_u = await r_cfg_u.json()
            assert cfg_u["player"]["is_tester"] is False

            r_save_t = await client.post("/api/game/save", json={"token": tok_tester, "save": {"stage": 1}})
            assert r_save_t.status == 200

            r_save_u = await client.post("/api/game/save", json={"token": tok_user, "save": {"stage": 1}})
            assert r_save_u.status == 503
            assert (await r_save_u.json())["error"] == "maintenance"

    asyncio.run(_run())


def test_set_active_event_switching(isolated_db):
    assert db.get_active_event_id() == "sonya_syphilis"

    assert db.set_active_event("vlad_husband") is True
    assert db.get_active_event_id() == "vlad_husband"
    assert db.get_raid_event("vlad_husband")["active"] is True
    assert db.get_raid_event("sonya_syphilis")["active"] is False

    assert db.set_active_event("sonya_syphilis") is True
    assert db.get_active_event_id() == "sonya_syphilis"
    assert db.get_raid_event("sonya_syphilis")["active"] is True
    assert db.get_raid_event("vlad_husband")["active"] is False

    assert db.set_active_event("nonexistent_event") is False


def test_v2_meta_endless_and_renderers(isolated_db):
    db.submit_game_run(101, "tanya_fan", "Таня Фан", 1200, 12, True, 18, 450)
    db.submit_game_run(101, "tanya_fan", "Таня Фан", 3400, 0, False, 25, 900, mode="endless", endless_wave=9)
    db.get_or_create_meta_profile(101)
    db.admin_update_meta(101, "tugriki", 2500)
    msg = db.admin_meta_action(101, "all_cosmetics")
    assert "Выдана вся косметика" in msg

    agg = db.get_game_aggregate_stats()
    assert agg["endless_players"] == 1
    assert agg["max_endless_wave"] == 9
    assert agg["top_endless_score"] == 3400

    meta_agg = db.get_meta_aggregate_stats()
    assert meta_agg["meta_players"] >= 1
    assert meta_agg["total_tugriki"] >= 2500

    solo_st = db.get_event_solo_stats("sonya_syphilis")
    assert solo_st == {"players": 0, "completions": 0}

    screens = [
        m._render_gadmin_home(),
        m._render_gadmin_settings(),
        m._render_gadmin_testers(0),
        m._render_gadmin_raid("vlad_husband"),
        m._render_gadmin_raid("sonya_syphilis"),
        m._render_gadmin_endless(0),
        m._render_gadmin_players(0),
        m._render_gadmin_player_detail(101),
        m._render_gadmin_player_meta(101),
        m._render_gadmin_stats(),
    ]
    for text, kb in screens:
        assert isinstance(text, str) and len(text) > 10
        for cb in _all_callbacks(kb):
            assert len(cb.encode("utf-8")) <= 64, f"Callback too long: {cb}"
