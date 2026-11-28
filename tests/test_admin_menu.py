import os
import sys
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from game_data.cards import CARDS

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


def test_endless_fields_editable_and_active_players(isolated_db):
    db.submit_game_run(202, "endless_kid", "Эндлесс Кид", 100, 0, False, 10, 50, mode="endless", endless_wave=4)

    res = db.admin_update_player_score(202, "endless_best_wave", 7)
    assert res["endless_best_wave"] == 7
    res = db.admin_update_player_score(202, "endless_best_score", 7777)
    assert res["endless_best_score"] == 7777

    # Недопустимое поле по-прежнему отклоняется
    import pytest
    with pytest.raises(ValueError):
        db.admin_update_player_score(202, "username", "hacked")

    agg = db.get_game_aggregate_stats()
    assert agg["active_players"] >= 0  # новое агрегатное поле присутствует


def test_admin_log_roundtrip(isolated_db):
    db.log_admin_action(1, "OwnerOne", "reset_all_scores", "players reset: 3")
    db.log_admin_action(2, "", "raid_reset", "event=vlad_husband")

    rows = db.get_recent_admin_actions(10)
    assert len(rows) >= 2
    actions = {r["action"] for r in rows}
    assert "reset_all_scores" in actions and "raid_reset" in actions
    newest = rows[0]
    assert newest["action"] == "raid_reset"


def test_admin_panel_screens(isolated_db):
    import admin_panel as ap
    import collections

    ap._DEPS.update({
        "bot_username": lambda: "test_bot",
        "log_buffer": collections.deque(["[ERROR] fake error line", "[INFO] ok"], maxlen=50),
    })

    db.submit_game_run(303, "screen_kid", "Экран Кид", 900, 5, True, 15, 300)
    db.get_or_create_meta_profile(303)
    db.log_admin_action(303, "screen_kid", "reset_player", "user_id=1")

    screens = [
        ap.render_admin_home(),
        ap.render_events(),
        ap.render_tools(),
        ap.render_db_check(),
        ap.render_errors(),
        ap.render_admin_log(),
        ap.render_config(),
    ]
    for text, kb in screens:
        assert isinstance(text, str) and len(text) > 10
        assert "BOT_TOKEN" not in text  # секреты не утекают
        for cb in _all_callbacks(kb):
            assert len(cb.encode("utf-8")) <= 64, f"Callback too long: {cb}"

    # Дашборд отражает реальные данные
    home_text, home_kb = ap.render_admin_home()
    assert "Экран Кид" not in home_text  # дашборд — агрегаты, не карточки
    assert "ГЛАВНАЯ ПАНЕЛЬ" in home_text
    cb_data = _all_callbacks(home_kb)
    assert "adm:events" in cb_data and "gadmin:players:0" in cb_data


def test_dashboard_maintenance_alert(isolated_db):
    import admin_panel as ap

    ov = db.get_game_overrides()
    ov.setdefault("settings", {})["maintenance"] = True
    db.save_game_overrides(ov)

    text, kb = ap.render_admin_home()
    assert "ВНИМАНИЕ: ИГРА НА ТЕХРАБОТАХ" in text

    ov["settings"]["maintenance"] = False
    db.save_game_overrides(ov)
    text, kb = ap.render_admin_home()
    assert "ВНИМАНИЕ" not in text


def test_wipe_all_players_full_progress(isolated_db):
    """Полный сброс: очки + мета (уровень, Тугрики, SP, герои, карты, подруги, ачивки)."""
    uid = 888001
    db.submit_game_run(uid, "wiper", "Вайпер", 2500, 9, True, 22, 700, mode="endless", endless_wave=11)
    db.get_or_create_meta_profile(uid)
    db.admin_update_meta(uid, "tugriki", 5400)
    db.admin_update_meta(uid, "level", 17)
    db.admin_meta_action(uid, "all_heroes")
    db.admin_meta_action(uid, "cards_10")

    mp_before = db.get_or_create_meta_profile(uid)
    assert int(mp_before["tugriki"]) == 5400 and int(mp_before["level"]) == 17
    assert len(db.get_player_cards(uid)) > 0

    wiped = db.reset_all_player_progress_keep_names()
    assert wiped >= 1

    st = db.get_player_game_stats(uid)
    assert st is not None and st["display_name"] == "Вайпер"  # имя осталось
    assert st["best_score"] == 0 and st["total_runs"] == 0 and st["endless_best_wave"] == 0

    mp_after = db.get_or_create_meta_profile(uid)
    assert int(mp_after["tugriki"]) == 0 and int(mp_after["level"]) == 1
    assert list(mp_after["unlocked_heroes"]) == ["tanya"]  # стартовый герой остаётся
    # после вайпа get_player_cards лениво выдаёт стартовую колоду Lv1 — пустой она быть не может
    cards_after = db.get_player_cards(uid)
    assert cards_after and all(lv == 1 for lv in cards_after.values())
    assert all(CARDS[cid].get("starter") for cid in cards_after)
    # союзники после вайпа тоже лениво выдаются заново на Lv1 — пустым набор быть не может
    allies_after = db.get_player_allies(uid)
    assert allies_after and all(a["level"] == 1 and a["xp"] == 0 for a in allies_after.values())

    # Экран подтверждения полного сброса + обычный сброс показывает identity
    text, kb = m._render_gadmin_wipe_prompt()
    assert "ПОЛНЫЙ СБРОС" in text and "БД:" in text
    for cb in _all_callbacks(kb):
        assert len(cb.encode("utf-8")) <= 64
    assert "gadmin:wipe_ok" in _all_callbacks(kb)

    rtext, rkb = m._render_gadmin_reset_scores_prompt()
    assert "БД:" in rtext
    assert "gadmin:wipe_prompt" in _all_callbacks(rkb)


def test_db_identity_has_no_secrets(isolated_db):
    import admin_panel as ap
    ident = ap.db_identity()
    assert "@" not in ident, "Учётные данные не должны попадать в идентификатор БД"
    assert "postgresql" not in ident and "postgres://" not in ident
    assert ("PostgreSQL" in ident) or ("SQLite" in ident)


def test_pending_input_survives_restart(isolated_db, tmp_path, monkeypatch):
    """Сценарий ввода 'ed' переживает рестарт: catch-all доигрывает ввод по pending-ключу."""
    import asyncio
    from unittest.mock import AsyncMock

    monkeypatch.setenv("ADMIN_ID", "1")
    monkeypatch.setenv("ADMIN_USERNAME", "owner")
    uid = 888002
    db.submit_game_run(uid, "pending_guy", "Пендинг", 900, 3, False, 11, 120)

    # Симулируем показ промпта ed: pending-ключ записан
    m.set_setting(f"pending_input:1", __import__("json").dumps(
        {"spec": f"pl:{uid}:best_score", "back": f"gadmin:pl:{uid}", "ts": int(__import__("time").time())}))

    msg = SimpleNamespace(
        from_user=SimpleNamespace(id=1, username="owner"),
        chat=SimpleNamespace(type="private", id=1),
        text="1234", reply=AsyncMock(), message_id=20,
    )
    asyncio.run(m.handle_incoming_chat_message(msg))

    assert db.get_player_game_stats(uid)["best_score"] == 1234
    reply_txt = str(msg.reply.await_args.args[0])
    assert "Сохранено в БД" in reply_txt
    # Ключ потреблён — повторная отправка не сработает как сценарий
    assert m.get_setting("pending_input:1", "x") in ("", "x")

    # Числа с пробелами («5 200 000») парсятся корректно
    m.set_setting("pending_input:1", __import__("json").dumps(
        {"spec": f"pl:{uid}:total_damage", "back": f"gadmin:pl:{uid}", "ts": int(__import__("time").time())}))
    msg_sp = SimpleNamespace(
        from_user=SimpleNamespace(id=1, username="owner"),
        chat=SimpleNamespace(type="private", id=1),
        text="5 200 000", reply=AsyncMock(), message_id=22,
    )
    asyncio.run(m.handle_incoming_chat_message(msg_sp))
    assert db.get_player_game_stats(uid)["total_damage"] == 5200000

    # Просроченный ключ (>10 мин) игнорируется
    m.set_setting("pending_input:1", __import__("json").dumps(
        {"spec": f"pl:{uid}:best_score", "back": f"gadmin:pl:{uid}", "ts": int(__import__("time").time()) - 700}))
    msg2 = SimpleNamespace(
        from_user=SimpleNamespace(id=1, username="owner"),
        chat=SimpleNamespace(type="private", id=1),
        text="5555", reply=AsyncMock(), message_id=21,
    )
    asyncio.run(m.handle_incoming_chat_message(msg2))
    assert db.get_player_game_stats(uid)["best_score"] == 1234
    assert "не найден" in str(msg2.reply.await_args.args[0])


def test_pending_input_hint_for_admin_digits(isolated_db, tmp_path, monkeypatch):
    """Осиротевший цифровой ввод админа получает объяснение вместо тишины; чужие — молчат."""
    import asyncio
    from unittest.mock import AsyncMock

    monkeypatch.setenv("ADMIN_ID", "1")
    monkeypatch.setenv("ADMIN_USERNAME", "owner")

    admin_msg = SimpleNamespace(
        from_user=SimpleNamespace(id=1, username="owner"),
        chat=SimpleNamespace(type="private", id=1),
        text="5 200 000", reply=AsyncMock(), message_id=10,
    )
    asyncio.run(m.handle_incoming_chat_message(admin_msg))
    assert "сценарий ввода" in str(admin_msg.reply.await_args.args[0])

    stranger_msg = SimpleNamespace(
        from_user=SimpleNamespace(id=999, username="stranger"),
        chat=SimpleNamespace(type="private", id=1),
        text="123", reply=AsyncMock(), message_id=11,
    )
    asyncio.run(m.handle_incoming_chat_message(stranger_msg))
    stranger_msg.reply.assert_not_awaited()


def test_dispatcher_registration_structure(isolated_db):
    """Декоратор FSM-ввода должен висеть на process_game_admin_value, а не на helpers.

    Страховка от сдвига декоратора: раньше _run_broadcast_send оказалась
    зарегистрированной как обработчик FSM-ввода и падала с TypeError на
    любом тексте админа (тишина в Telegram), а tests не видели это,
    потому что звали функции напрямую.
    """
    names = [h.callback.__name__ for h in m.dp.message.handlers]
    assert "process_game_admin_value" in names, "FSM-обработчик ввода не зарегистрирован!"
    assert "_run_broadcast_send" not in names, "Helper рассылки не должен быть обработчиком сообщений!"
    assert "handle_incoming_chat_message" in names, "Catch-all не зарегистрирован!"
    assert "cmd_start" in names


def test_reactions_clear_handlers_answer_once(isolated_db, tmp_path, monkeypatch):
    """stk_clear/trg_clear/пресеты отвечают на callback ровно один раз (без двойных answer)."""
    from unittest.mock import AsyncMock
    import asyncio

    monkeypatch.setenv("ADMIN_ID", "1")
    monkeypatch.setenv("ADMIN_USERNAME", "owner")

    db.create_target_profile("qa_target", auto_poop=False)
    db.add_profile_sticker("qa_target", "file_1")
    db.set_profile_triggers("qa_target", ["фраза"])

    cb = SimpleNamespace(
        data="stk_clear:qa_target",
        from_user=SimpleNamespace(id=1, username="owner"),
        message=SimpleNamespace(chat=SimpleNamespace(type="private", id=1), edit_text=AsyncMock(), answer=AsyncMock()),
        answer=AsyncMock(),
    )
    asyncio.run(m.cb_clear_stickers(cb))
    assert cb.answer.await_count == 1, cb.answer.await_count
    assert db.get_target_profile("qa_target")["stickers"] == []

    for data, fn in (("trg_clear:qa_target", m.cb_clear_triggers),
                     ("trg_preset_liza:qa_target", m.cb_preset_liza),
                     ("trg_preset_tanya:qa_target", m.cb_preset_tanya)):
        cb = SimpleNamespace(
            data=data,
            from_user=SimpleNamespace(id=1, username="owner"),
            message=SimpleNamespace(chat=SimpleNamespace(type="private", id=1), edit_text=AsyncMock(), answer=AsyncMock()),
            answer=AsyncMock(),
        )
        asyncio.run(fn(cb))
        assert cb.answer.await_count == 1, f"{data}: {cb.answer.await_count}"


def test_owner_setup_code_claim(isolated_db, tmp_path, monkeypatch):
    import admin_panel as ap

    # Полностью «чистый» проект: без .env-админа, без admin.json
    monkeypatch.delenv("ADMIN_ID", raising=False)
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.setattr(ap, "DEFAULT_ADMIN_ID", None)
    monkeypatch.setattr(ap, "DEFAULT_ADMIN_USERNAME", None)
    monkeypatch.setattr(ap, "ADMIN_FILE", tmp_path / "admin.json")

    assert ap.get_admin_data()["id"] is None and ap.get_admin_data()["username"] is None

    # Код выдаётся и хранится до назначения владельца
    code = ap.ensure_owner_setup_code()
    assert code and len(code) == 6
    assert ap.ensure_owner_setup_code() == code  # стабильный до использования

    user = SimpleNamespace(id=555000, username="new_owner", first_name="Новый Владелец")

    # Неправильный код не даёт права админа
    assert ap.try_claim_owner("000000", user) is False
    assert ap.get_admin_data()["id"] is None

    # Правильный код назначает владельца ровно один раз
    assert ap.try_claim_owner(code, user) is True
    data = ap.get_admin_data()
    assert data["id"] == 555000
    assert data["username"] == "new_owner"

    # После назначения код больше не выдаётся
    assert ap.ensure_owner_setup_code() == ""
    assert ap.try_claim_owner(code, SimpleNamespace(id=666000, username="intruder", first_name="X")) is False

    # Новый владелец признаётся is_admin / _is_admin_identity
    owner = SimpleNamespace(id=555000, username="new_owner")
    assert ap.is_admin(owner) is True
    assert ap._is_admin_identity(555000, "new_owner") is True
    assert ap._is_admin_identity(666000, "intruder") is False


def test_owner_claim_bruteforce_protection(isolated_db, tmp_path, monkeypatch):
    import admin_panel as ap

    monkeypatch.delenv("ADMIN_ID", raising=False)
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.setattr(ap, "DEFAULT_ADMIN_ID", None)
    monkeypatch.setattr(ap, "DEFAULT_ADMIN_USERNAME", None)
    monkeypatch.setattr(ap, "ADMIN_FILE", tmp_path / "admin.json")

    code = ap.ensure_owner_setup_code()
    intruder = SimpleNamespace(id=666000, username="intruder", first_name="X")

    # 4 неверных попытки — код ещё жив
    for _ in range(4):
        assert ap.try_claim_owner("000000", intruder) is False
    assert ap.ensure_owner_setup_code() == code

    # 5-я неверная — код отзывается
    assert ap.try_claim_owner("000000", intruder) is False
    assert ap.ensure_owner_setup_code() != code, "Old code must be invalidated, new one issued"
    assert ap.try_claim_owner(code, intruder) is False, "Old code must no longer work"

    # Новый код работает
    fresh = ap.ensure_owner_setup_code()
    assert fresh != code
    assert ap.try_claim_owner(fresh, SimpleNamespace(id=555000, username="new_owner", first_name="N")) is True
    assert ap.get_admin_data()["id"] == 555000


def test_owner_claim_code_ttl(isolated_db, tmp_path, monkeypatch):
    import admin_panel as ap
    import json as _json
    import time as _time

    monkeypatch.delenv("ADMIN_ID", raising=False)
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.setattr(ap, "DEFAULT_ADMIN_ID", None)
    monkeypatch.setattr(ap, "DEFAULT_ADMIN_USERNAME", None)
    monkeypatch.setattr(ap, "ADMIN_FILE", tmp_path / "admin.json")

    code = ap.ensure_owner_setup_code()

    # Устареваем код искусственно (ts на сутки назад)
    db.set_setting(ap.SETUP_CODE_KEY, _json.dumps({"code": code, "ts": int(_time.time()) - ap.SETUP_CODE_TTL - 10, "fails": 0}))
    assert ap.ensure_owner_setup_code() != code, "Expired code must be regenerated"
    assert ap.try_claim_owner(code, SimpleNamespace(id=666000, username="late", first_name="X")) is False


def test_adm_router_error_screen(isolated_db, tmp_path, monkeypatch):
    """Если рендер экрана упал (например, БД недоступна) — понятная ошибка, а не тишина."""
    import admin_panel as ap
    from unittest.mock import AsyncMock

    ap._DEPS.update({"bot_username": lambda: "test_bot", "log_buffer": []})
    monkeypatch.setattr(ap, "is_admin", lambda user: True)

    def boom():
        raise RuntimeError("db is down")

    monkeypatch.setattr(ap, "render_db_check", boom)

    cb = SimpleNamespace(
        data="adm:db",
        from_user=SimpleNamespace(id=1, username="owner"),
        message=SimpleNamespace(edit_text=AsyncMock()),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock())

    import asyncio
    asyncio.run(ap.cb_adm_router(cb, state))

    texts = " ".join(str(c.args[0]) for c in cb.message.edit_text.await_args_list if c.args)
    assert "временно недоступен" in texts
    assert "db is down" not in texts, "Техническая ошибка не должна светиться в интерфейсе"
    cbs = [b.callback_data for row in cb.message.edit_text.await_args.kwargs["reply_markup"].inline_keyboard for b in row if b.callback_data]
    assert "adm:db" in cbs, "Должна быть кнопка повторить"


def test_adm_router_non_admin_blocked(isolated_db, tmp_path, monkeypatch):
    """Чужой не получает ни экран, ни данные: только отказ."""
    import admin_panel as ap
    from unittest.mock import AsyncMock
    import asyncio

    ap._DEPS.update({"bot_username": lambda: "test_bot", "log_buffer": []})
    called = {"n": 0}

    def spy_render():
        called["n"] += 1
        return ("x" * 50, __import__("aiogram").types.InlineKeyboardMarkup(inline_keyboard=[]))

    monkeypatch.setattr(ap, "is_admin", lambda user: False)
    monkeypatch.setattr(ap, "render_admin_home", spy_render)

    cb = SimpleNamespace(
        data="adm",
        from_user=SimpleNamespace(id=999, username="stranger"),
        message=SimpleNamespace(edit_text=AsyncMock()),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock())
    asyncio.run(ap.cb_adm_router(cb, state))

    assert called["n"] == 0, "Рендер не должен выполняться для не-админа"
    cb.answer.assert_called_once()
    assert "Доступ" in str(cb.answer.await_args.args[0]) or cb.answer.await_args.kwargs.get("show_alert") is True


def test_broadcast_specs_and_preview_helpers(isolated_db):
    # Предпросмотр рассылки строит корректный текст по режимам
    from game_data import get_admin_settings
    st = get_admin_settings()
    assert "maintenance" in st and "patch_note_text" in st

    # Спеки endless читаются корректно
    label, cur, kind, lo, hi = m._read_spec_info("pl:202:endless_best_wave")
    assert kind == "int" and lo == 0 and hi == 999
    label, cur, kind, lo, hi = m._read_spec_info("pl:202:endless_best_score")
    assert kind == "int" and hi == 9999999
