"""Единая панель администратора проекта «Таня vs Бывшие».

Здесь живёт:
- авторизация админа/владельца (переехала из main.py, имена сохранены);
- безопасное первичное назначение владельца через setup-код из консоли;
- единый дашборд и служебные экраны (callback-префикс ``adm``).

Экраны игрока/баланса/ивентов остаются в main.py (префикс ``gadmin:``) —
дашборд связывает их в одну навигацию. Все callback-обработчики этого
модуля проверяют is_admin() на сервере.
"""

import html
import json
import logging
import os
import random
import re
import time
from pathlib import Path

from aiogram import F, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import (
    get_db_admin_data,
    save_db_admin_data,
    get_setting,
    set_setting,
    get_game_overrides,
    save_game_overrides,
    get_all_target_profiles,
    get_game_aggregate_stats,
    get_meta_aggregate_stats,
    get_raid_event,
    get_active_event_id,
    is_postgres,
    log_admin_action,
    get_recent_admin_actions,
    _db_run,
)
from game_data import (
    get_admin_settings,
    normalize_maintenance_testers,
    summarize_game_overrides,
    RAID_EVENTS,
)

ADMIN_FILE = Path(__file__).parent / "admin.json"

# Ключ settings-таблицы, где хранится одноразовый код назначения владельца.
SETUP_CODE_KEY = "owner_setup_code"
# Код действует сутки; после 5 неверных попыток отзывається и выдаётся заново.
SETUP_CODE_TTL = 24 * 3600
SETUP_CODE_MAX_FAILS = 5

# Партнёры .env имеют высший приоритет (как и раньше в main.py).
_raw_admin_id = os.getenv("ADMIN_ID", "").strip()
DEFAULT_ADMIN_ID: int | None = int(_raw_admin_id) if _raw_admin_id.isdigit() else None
DEFAULT_ADMIN_USERNAME: str | None = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@").lower() or None


# --- Проверка прав владельца (переехало из main.py без изменений логики) ---

def _env_admin_id() -> int | None:
    raw = os.getenv("ADMIN_ID", "").strip()
    if raw.isdigit():
        return int(raw)
    return DEFAULT_ADMIN_ID


def _env_admin_username() -> str | None:
    raw = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@").lower()
    return raw or DEFAULT_ADMIN_USERNAME


def get_admin_data() -> dict:
    data = {
        "id": None,
        "username": None,
        "first_name": "Владелец"
    }

    # 1. Проверяем БД PostgreSQL / SQLite
    try:
        db_admin = get_db_admin_data()
        if db_admin:
            if db_admin.get("id"):
                data["id"] = int(db_admin["id"])
            if db_admin.get("username"):
                data["username"] = str(db_admin["username"]).lower()
            if db_admin.get("first_name"):
                data["first_name"] = db_admin["first_name"]
    except Exception as e:
        logging.debug(f"Ошибка чтения админа из БД: {e}")

    # 2. Проверяем локальный admin.json
    if ADMIN_FILE.exists():
        try:
            with open(ADMIN_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    if saved.get("id"):
                        data["id"] = int(saved["id"])
                    if saved.get("username"):
                        data["username"] = str(saved["username"]).lower()
                    if saved.get("first_name"):
                        data["first_name"] = saved.get("first_name")
        except Exception as e:
            logging.error(f"Ошибка чтения admin.json: {e}")

    # 3. Переменные окружения (.env) имеют ВЫСШИЙ приоритет
    env_id = _env_admin_id()
    env_user = _env_admin_username()
    if env_id is not None:
        data["id"] = env_id
    if env_user:
        data["username"] = env_user

    return data


def save_admin_data(user: types.User):
    data = {
        "id": user.id,
        "username": user.username.lower() if user.username else None,
        "first_name": user.first_name
    }
    try:
        save_db_admin_data(data)
    except Exception as e:
        logging.error(f"Ошибка сохранения админа в БД: {e}")

    try:
        with open(ADMIN_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logging.info(f"Назначен владелец: {user.first_name} (ID: {user.id}, @{user.username})")
    except Exception as e:
        logging.error(f"Ошибка сохранения admin.json: {e}")


def is_admin(user: types.User | None) -> bool:
    if not user:
        return False
    env_id = _env_admin_id()
    env_user = _env_admin_username()
    if env_id is not None and user.id == env_id:
        return True
    if env_user and user.username and user.username.lower() == env_user:
        return True

    admin = get_admin_data()
    if admin.get("id") and user.id == admin["id"]:
        return True
    if admin.get("username") and user.username and user.username.lower() == admin["username"]:
        if not admin.get("id"):
            save_admin_data(user)
        return True
    return False


def _is_admin_identity(user_id: int | None, username: str | None = "") -> bool:
    env_id = _env_admin_id()
    env_user = _env_admin_username()
    if env_id is not None and user_id and int(user_id) == env_id:
        return True
    uname = (username or "").strip().lstrip("@").lower()
    if env_user and uname and uname == env_user:
        return True
    admin = get_admin_data()
    if admin.get("id") and user_id and int(user_id) == int(admin["id"]):
        return True
    if admin.get("username") and uname and uname == str(admin["username"]).lower():
        return True
    return False


def is_maintenance_tester(user_id: int | None, username: str | None = "") -> bool:
    testers = get_admin_settings().get("maintenance_testers") or []
    uname = (username or "").strip().lstrip("@").lower()
    uid_int = int(user_id) if user_id is not None and str(user_id).lstrip("-").isdigit() else None
    for t in testers:
        if uid_int is not None and t.get("uid") is not None and int(t["uid"]) == uid_int:
            return True
        if uname and t.get("username") and str(t["username"]).lower() == uname:
            return True
    return False


def has_maintenance_access(user_id: int | None, username: str | None = "") -> bool:
    return _is_admin_identity(user_id, username) or is_maintenance_tester(user_id, username)


def has_maintenance_user_access(user: types.User | None) -> bool:
    if not user:
        return False
    return is_admin(user) or is_maintenance_tester(user.id, user.username)


def _save_maintenance_testers(testers: list[dict]) -> list[dict]:
    ov = get_game_overrides()
    clean = normalize_maintenance_testers(testers)
    ov.setdefault("settings", {})["maintenance_testers"] = clean
    save_game_overrides(ov)
    return clean


def _toggle_maintenance_tester(uid: int | None = None, username: str = "", label: str = "") -> tuple[bool, list[dict]]:
    """Добавляет или удаляет тестера. Возвращает (added, updated_list)."""
    testers = list(get_admin_settings().get("maintenance_testers") or [])
    uname = (username or "").strip().lstrip("@").lower()
    uid_int = int(uid) if uid is not None and str(uid).lstrip("-").isdigit() else None
    kept = []
    removed = False
    for t in testers:
        match_uid = uid_int is not None and t.get("uid") is not None and int(t["uid"]) == uid_int
        match_un = bool(uname and t.get("username") and str(t["username"]).lower() == uname)
        if match_uid or match_un:
            removed = True
            continue
        kept.append(t)
    if removed:
        return False, _save_maintenance_testers(kept)
    entry = {"uid": uid_int, "username": uname, "label": (label or "").strip()}
    kept.append(entry)
    return True, _save_maintenance_testers(kept)


_USERNAME_RE = re.compile(r"^[a-z0-9_]{1,32}$")


def _normalize_target_username(raw: str | None) -> str | None:
    clean = (raw or "").strip().lstrip("@").lower()
    if not clean or not _USERNAME_RE.fullmatch(clean):
        return None
    return clean


# --- Безопасное первичное назначение владельца ---

def _read_setup_code() -> dict:
    raw = get_setting(SETUP_CODE_KEY, "")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def ensure_owner_setup_code() -> str:
    """Код одноразового назначения владельца (показывается только в консоли сервера).

    Возвращает пустую строку, если владелец уже назначен. Код хранится в БД
    сутки (SETUP_CODE_TTL), пока владелец не назначен; в чат он никогда
    не отправляется. После 5 неверных попыток код отзывается и выдаётся заново.
    """
    admin = get_admin_data()
    if admin.get("id") or admin.get("username"):
        return ""
    data = _read_setup_code()
    code = str(data.get("code") or "")
    ts = int(data.get("ts") or 0)
    if code and (time.time() - ts) < SETUP_CODE_TTL:
        return code
    code = f"{random.randint(100000, 999999)}"
    try:
        set_setting(SETUP_CODE_KEY, json.dumps({"code": code, "ts": int(time.time()), "fails": 0}))
    except Exception as e:
        logging.error(f"Не удалось сохранить setup-код владельца: {e}")
        return ""
    logging.info(
        f"🔑 Владелец не назначен. Код первичной настройки (только для консоли сервера): {code}. "
        "Отправьте боту /start <код>, чтобы стать владельцем."
    )
    return code


def try_claim_owner(code: str, user: types.User) -> bool:
    """Назначает владельцем пользователя, если введён актуальный setup-код.

    Неверные попытки считаются; после SETUP_CODE_MAX_FAILS код отзывается,
    чтобы исключить брутфорс. Правильный код назначает владельца один раз.
    """
    admin = get_admin_data()
    if admin.get("id") or admin.get("username"):
        return False
    data = _read_setup_code()
    stored = str(data.get("code") or "")
    ts = int(data.get("ts") or 0)
    if not stored or (time.time() - ts) > SETUP_CODE_TTL:
        return False

    if not code or str(code).strip() != stored:
        fails = int(data.get("fails") or 0) + 1
        if fails >= SETUP_CODE_MAX_FAILS:
            set_setting(SETUP_CODE_KEY, "")
            logging.warning(f"Setup-код владельца отозван после {fails} неверных попыток (попытка с id={user.id if user else '?'})")
        else:
            set_setting(SETUP_CODE_KEY, json.dumps({"code": stored, "ts": ts, "fails": fails}))
        return False

    save_admin_data(user)
    set_setting(SETUP_CODE_KEY, "")
    log_admin_action(user.id, user.username, "owner_claim", "владелец назначен по setup-коду")
    return True


# --- Инфраструктура экранов ---

_DEPS: dict = {}


def _bot_username() -> str:
    fn = _DEPS.get("bot_username")
    try:
        return fn() if fn else ""
    except Exception:
        return ""


def _fmt(n) -> str:
    return f"{int(n or 0):,}"


def db_identity() -> str:
    """Короткий идентификатор целевой БД без секретов: диалект + хост/файл.

    Нужен, чтобы отличать инстансы (локальный SQLite от продового Neon):
    если сброс ушёл в одну БД, а экран смотрится из другой — это видно сразу.
    """
    if is_postgres():
        m = re.search(r"@([^/:?]+)", os.getenv("DATABASE_URL", ""))
        return f"PostgreSQL · {m.group(1) if m else 'postgres'}"
    try:
        from database import DB_PATH as _dbp
        name = os.path.basename(str(_dbp)) or "history.db"
    except Exception:
        name = "history.db"
    return f"SQLite · {name}"


def _db_status() -> tuple[str, bool]:
    """Тип, идентификатор и живость подключения к БД. Никаких секретов."""
    dialect = db_identity()
    try:
        _db_run("SELECT 1;", "SELECT 1;", fetch=True)
        return f"{dialect} · 🟢 отвечает", True
    except Exception as e:
        return f"{dialect} · 🔴 ошибка: {html.escape(str(e)[:80])}", False


async def _adm_edit(callback: CallbackQuery, text: str, kb: InlineKeyboardMarkup):
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e.message).lower():
            logging.debug(f"adm edit note: {e.message}")


_HOME_BTN = InlineKeyboardButton(text="🏠 Главная панель", callback_data="adm")


# --- Экраны ---

def render_admin_home() -> tuple[str, InlineKeyboardMarkup]:
    """Главная панель: статусы проекта + быстрый переход во все разделы."""
    st = get_admin_settings()
    agg = get_game_aggregate_stats()
    meta_agg = get_meta_aggregate_stats()
    profiles = get_all_target_profiles()
    auto_on = sum(1 for p in profiles.values() if p.get("auto_poop"))
    ev = get_raid_event()
    diffs = summarize_game_overrides(get_game_overrides())
    db_lbl, _db_ok = _db_status()
    bot_un = _bot_username()
    testers = st.get("maintenance_testers") or []
    recent = get_recent_admin_actions(3)

    pct = round((ev["current_hp"] / max(1, ev["max_hp"])) * 100, 1)
    maint_lbl = "🔴 ВКЛ" if st["maintenance"] else "🟢 ВЫКЛ"
    freeze_lbl = "❄️ ВКЛ" if st["freeze_leaderboard"] else "🟢 ВЫКЛ"
    banner_lbl = f"«{html.escape((st['announcement'] or '')[:40])}»" if st.get("announcement") else "нет"
    popup_lbl = "есть" if st.get("patch_note_text") else "нет"
    bot_lbl = f"@{bot_un}" if bot_un else "токен не настроен"

    alert = "🚧 <b>ВНИМАНИЕ: ИГРА НА ТЕХРАБОТАХ — игроки не могут начать!</b>\n\n" if st["maintenance"] else ""
    text = (
        f"{alert}🎛 <b>ГЛАВНАЯ ПАНЕЛЬ ПРОЕКТА</b>\n\n"
        f"🤖 Бот: <b>{html.escape(bot_lbl)}</b> · 🟢 работает\n"
        f"🗄 БД: <b>{db_lbl}</b>\n"
        f"🚧 Техработы: <b>{maint_lbl}</b> (тестеров: {len(testers)}) · Заморозка топа: <b>{freeze_lbl}</b>\n\n"
        f"💩 Цели: <b>{len(profiles)}</b> (авто-💩 вкл: {auto_on})\n"
        f"👥 Игроки: <b>{agg['total_players']}</b> (с забегами: {agg['active_players']}) · "
        f"забегов <b>{agg['total_runs']}</b> · побед <b>{agg['total_wins']}</b> · рекорд <b>{agg['top_score']}</b>\n"
        f"♾ Бесконечный: <b>{agg['endless_players']}</b> чел. · волна <b>{agg['max_endless_wave']}</b> · рекорд <b>{agg['top_endless_score']:,}</b>\n"
        f"⚔️ Ивент «{html.escape(ev['title'])}»: HP <b>{ev['current_hp']:,}/{ev['max_hp']:,}</b> ({pct}%)\n"
        f"📢 Баннер: {banner_lbl} · Попап «Что нового»: {popup_lbl}\n"
        f"⚙️ Правок баланса: <b>{len(diffs)}</b>\n"
        f"💎 Мета: профилей <b>{meta_agg['meta_players']}</b> · макс. ур. <b>{meta_agg['max_level']}</b> · Тугриков <b>{meta_agg['total_tugriki']:,}</b>"
    )
    if recent:
        text += "\n\n🕒 <b>Последние действия:</b>"
        for r in recent:
            ts_txt = str(r["ts"])[5:16]
            who = f"@{r['admin_username']}" if r.get("admin_username") else (f"id:{r['admin_id']}" if r.get("admin_id") else "?")
            detail = f" — {html.escape(r['detail'][:60])}" if r.get("detail") else ""
            text += f"\n• {ts_txt} {html.escape(who)}: {html.escape(r['action'])}{detail}"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"👥 Игроки ({agg['total_players']})", callback_data="gadmin:players:0"),
         InlineKeyboardButton(text="🏆 Рейтинг", callback_data="game_leaderboard")],
        [InlineKeyboardButton(text="⚔️ Ивенты и рейды", callback_data="adm:events"),
         InlineKeyboardButton(text="♾ Бесконечный", callback_data="gadmin:endless:0")],
        [InlineKeyboardButton(text="⚖️ Баланс игры", callback_data="gadmin:balance"),
         InlineKeyboardButton(text="⚙️ Настройки игры", callback_data="gadmin:settings")],
        [InlineKeyboardButton(text="📈 Статистика", callback_data="gadmin:stats"),
         InlineKeyboardButton(text="📣 Рассылка", callback_data="gadmin:broadcast")],
        [InlineKeyboardButton(text="💩 Цели и реакции", callback_data="menu_mode:reactions"),
         InlineKeyboardButton(text=f"🧪 Тестеры ({len(testers)})", callback_data="gadmin:testers:0")],
        [InlineKeyboardButton(text=f"🚧 Техработы: {'ВКЛ' if st['maintenance'] else 'ВЫКЛ'}", callback_data="adm:toggle_maint"),
         InlineKeyboardButton(text=f"❄️ Топ: {'ЗАМОР.' if st['freeze_leaderboard'] else 'ОТКР.'}", callback_data="adm:toggle_freeze")],
        [InlineKeyboardButton(text="🧰 Диагностика и БД", callback_data="adm:tools"),
         InlineKeyboardButton(text="🎮 Запустить в чат", callback_data="gadmin:launch_here")],
        [InlineKeyboardButton(text="🔄 Обновить панель", callback_data="adm")],
    ])
    return text, kb


def render_events() -> tuple[str, InlineKeyboardMarkup]:
    """Список всех ивентов с статусами и переходом в карточку каждого."""
    active_eid = get_active_event_id()
    lines = ["⚔️ <b>ИВЕНТЫ И РЕЙДЫ</b>\n"]
    builder = InlineKeyboardBuilder()
    for eid, cfg in RAID_EVENTS.items():
        ev = get_raid_event(eid)
        pct = round((ev["current_hp"] / max(1, ev["max_hp"])) * 100, 1)
        mark = "⭐ " if eid == active_eid else ""
        st_lbl = "🟢 активен" if ev["active"] else "🔴 архив"
        lines.append(
            f"{mark}<b>{html.escape(ev['title'])}</b> (<code>{eid}</code>)\n"
            f"Босс: <b>{html.escape(ev['boss_name'])}</b> · {st_lbl} · "
            f"HP <b>{ev['current_hp']:,}/{ev['max_hp']:,}</b> ({pct}%)"
        )
        builder.row(InlineKeyboardButton(
            text=f"{mark}Управление: {ev['boss_name']}",
            callback_data=f"gadmin:raid:{eid}",
        ))
    builder.row(InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:events"))
    builder.row(_HOME_BTN)
    return "\n".join(lines), builder.as_markup()


def render_tools() -> tuple[str, InlineKeyboardMarkup]:
    db_lbl, _db_ok = _db_status()
    admin = get_admin_data()
    diffs = summarize_game_overrides(get_game_overrides())
    st = get_admin_settings()
    testers = st.get("maintenance_testers") or []
    env_cfg = bool(_env_admin_id() or _env_admin_username())
    owner_lbl = (
        f"@{admin['username']} (ID: <code>{admin['id']}</code>)"
        if (admin.get("id") or admin.get("username"))
        else "<b>не назначен</b> (первый запуск: код в консоли сервера)"
    )
    text = (
        "🧰 <b>ИНСТРУМЕНТЫ И ДИАГНОСТИКА</b>\n\n"
        f"🗄 БД: <b>{db_lbl}</b>\n"
        f"🤖 Бот: @{html.escape(_bot_username() or '—')}\n"
        f"👑 Владелец: {owner_lbl}\n"
        f"🔐 ADMIN_ID/ADMIN_USERNAME (.env): <b>{'заданы' if env_cfg else 'не заданы'}</b>\n"
        f"🧾 Правок баланса: <b>{len(diffs)}</b> · 🧪 Тестеров: <b>{len(testers)}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗄 Проверка БД", callback_data="adm:db"),
         InlineKeyboardButton(text="🚨 Ошибки в журнале", callback_data="adm:errors")],
        [InlineKeyboardButton(text="📜 Журнал действий", callback_data="adm:log"),
         InlineKeyboardButton(text="⚙️ Конфигурация", callback_data="adm:config")],
        [_HOME_BTN],
    ])
    return text, kb


_DB_COUNT_TABLES = (
    "game_scores", "player_meta", "raid_events", "raid_participants",
    "raid_solo_runs", "player_achievements", "messages", "target_profiles",
    "settings", "admin_log",
)


def render_db_check() -> tuple[str, InlineKeyboardMarkup]:
    db_lbl, db_ok = _db_status()
    lines = [f"🗄 <b>ПРОВЕРКА БД</b>\nТип: <b>{db_lbl}</b>\n"]
    for tbl in _DB_COUNT_TABLES:
        # имена таблиц — фиксированный whitelist, не пользовательский ввод
        try:
            rows = _db_run(f"SELECT COUNT(*) FROM {tbl};", f"SELECT COUNT(*) FROM {tbl};", fetch=True)
            cnt = int(rows[0][0]) if rows else 0
            lines.append(f"• {tbl}: <b>{cnt}</b>")
        except Exception as e:
            lines.append(f"• {tbl}: 🔴 ошибка ({html.escape(str(e)[:60])})")
    if not db_ok:
        lines.append("\n⚠️ Основной запрос SELECT 1 не прошёл — проверьте подключение.")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:db")],
        [InlineKeyboardButton(text="⬅️ Инструменты", callback_data="adm:tools")],
    ])
    return "\n".join(lines), kb


def render_errors() -> tuple[str, InlineKeyboardMarkup]:
    buf = _DEPS.get("log_buffer")
    lines = []
    if buf is not None:
        try:
            snapshot = list(buf)
        except Exception:
            snapshot = []
        for line in snapshot:
            if "[ERROR]" in line or "[WARNING]" in line:
                lines.append(html.escape(str(line)))
    if not lines:
        text = "🚨 <b>ОШИБКИ В ЖУРНАЛЕ</b>\n\nЗа последние ~200 записей ошибок и предупреждений не найдено. 🟢"
    else:
        text = f"🚨 <b>ОШИБКИ В ЖУРНАЛЕ (последние {len(lines[-15:])} из {len(lines)})</b>\n\n" + "\n".join(lines[-15:])
        if len(text) > 4000:
            text = text[:4000] + "\n…"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:errors")],
        [InlineKeyboardButton(text="⬅️ Инструменты", callback_data="adm:tools")],
    ])
    return text, kb


_ACTION_RU = {
    "owner_claim": "назначен владелец",
    "reset_all_scores": "обнуление рейтинга всех игроков",
    "wipe_all_players": "ПОЛНЫЙ сброс прогресса игроков (очки + мета)",
    "reset_player": "обнуление прогресса игрока",
    "delete_player": "удаление игрока",
    "balance_reset": "сброс баланса к базовым значениям",
    "raid_reset": "сброс ивента",
    "broadcast": "рассылка",
    "broadcast_note": "попап «Что нового»",
    "maintenance": "переключение техработ",
    "freeze": "переключение заморозки топа",
}


def render_admin_log() -> tuple[str, InlineKeyboardMarkup]:
    rows = get_recent_admin_actions(12)
    if not rows:
        text = "📜 <b>ЖУРНАЛ ДЕЙСТВИЙ АДМИНИСТРАТОРА</b>\n\nПока пусто. Сюда попадают опасные операции (сбросы, удаления, рассылки)."
    else:
        lines = ["📜 <b>ЖУРНАЛ ДЕЙСТВИЙ АДМИНИСТРАТОРА</b>\n"]
        for r in rows:
            ts_txt = str(r["ts"])[5:16]
            who = f"@{r['admin_username']}" if r.get("admin_username") else (f"id:{r['admin_id']}" if r.get("admin_id") else "?")
            act = _ACTION_RU.get(r["action"], r["action"])
            detail = f" — {html.escape(r['detail'][:80])}" if r.get("detail") else ""
            lines.append(f"• {ts_txt} · {html.escape(who)} · {act}{detail}")
        text = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:log")],
        [InlineKeyboardButton(text="⬅️ Инструменты", callback_data="adm:tools")],
    ])
    return text, kb


def render_config() -> tuple[str, InlineKeyboardMarkup]:
    st = get_admin_settings()
    diffs = summarize_game_overrides(get_game_overrides())
    ev = get_raid_event()
    public_url = os.getenv("PUBLIC_URL", "").strip()
    short_name = os.getenv("GAME_SHORT_NAME", "tanya_vs_ex").strip()
    port = os.getenv("PORT", "8080")
    testers = st.get("maintenance_testers") or []
    text = (
        "⚙️ <b>КОНФИГУРАЦИЯ (без секретов)</b>\n\n"
        f"🤖 Бот: @{html.escape(_bot_username() or '—')}\n"
        f"🌐 PUBLIC_URL: <code>{html.escape(public_url or '—')}</code>\n"
        f"🎮 GAME_SHORT_NAME: <code>{html.escape(short_name)}</code> · PORT: <code>{html.escape(port)}</code>\n"
        f"🗄 DATABASE_URL: <b>{'задан (PostgreSQL)' if is_postgres() else 'не задан (SQLite-файл)'}</b>\n"
        "🔑 Токены, секреты и содержимое .env: <b>скрыты</b>\n\n"
        f"🚧 Техработы: <b>{'ВКЛ' if st['maintenance'] else 'ВЫКЛ'}</b> · "
        f"❄️ Заморозка топа: <b>{'ВКЛ' if st['freeze_leaderboard'] else 'ВЫКЛ'}</b>\n"
        f"🧪 Тестеров: <b>{len(testers)}</b>\n"
        f"📢 Баннер: {'задан' if st.get('announcement') else 'нет'} · "
        f"Попап «Что нового»: {'есть' if st.get('patch_note_text') else 'нет'}\n"
        f"⚔️ Активный ивент: <b>{html.escape(ev['title'])}</b>\n"
        f"⚖️ Правок баланса: <b>{len(diffs)}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="adm:config")],
        [InlineKeyboardButton(text="⬅️ Инструменты", callback_data="adm:tools")],
    ])
    return text, kb


# --- Роутер callback'ов ---

async def cb_adm_router(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ только для владельца", show_alert=True)
        return
    # Навигация по панели сбрасывает незавершённый ввод (FSM), как и старое меню.
    await state.clear()
    data = callback.data or ""
    action = data[4:] if data.startswith("adm:") else ""

    try:
        if action in ("", "home"):
            text, kb = render_admin_home()
        elif action == "toggle_maint":
            from game_data import set_game_override
            cur = bool(get_admin_settings().get("maintenance"))
            set_game_override("settings", "maintenance", not cur)
            log_admin_action(callback.from_user.id, callback.from_user.username, "toggle_maintenance", str(not cur))
            text, kb = render_admin_home()
        elif action == "toggle_freeze":
            from game_data import set_game_override
            cur = bool(get_admin_settings().get("freeze_leaderboard"))
            set_game_override("settings", "freeze_leaderboard", not cur)
            log_admin_action(callback.from_user.id, callback.from_user.username, "toggle_freeze_leaderboard", str(not cur))
            text, kb = render_admin_home()
        elif action == "events":
            text, kb = render_events()
        elif action == "tools":
            text, kb = render_tools()
        elif action == "db":
            text, kb = render_db_check()
        elif action == "errors":
            text, kb = render_errors()
        elif action == "log":
            text, kb = render_admin_log()
        elif action == "config":
            text, kb = render_config()
        else:
            text, kb = render_admin_home()
        await _adm_edit(callback, text, kb)
        await callback.answer("Панель обновлена" if action in ("", "home") else "")
    except Exception as e:
        # БД/рендер недоступны: показываем понятную ошибку вместо пустого экрана.
        logging.error(f"adm screen '{action}' failed: {e}")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Повторить", callback_data="adm" if action in ("", "home") else data)],
            [_HOME_BTN],
        ])
        await _adm_edit(callback, "⚠️ <b>Экран временно недоступен</b>\n\nНе удалось получить данные (проверьте подключение к БД). Попробуйте ещё раз.", kb)
        await callback.answer("Ошибка экрана", show_alert=True)


def register(dp, deps: dict | None = None):
    """Регистрирует обработчики панели в диспетчере main.py (без Router-порядков)."""
    _DEPS.update(deps or {})
    dp.callback_query.register(cb_adm_router, (F.data == "adm") | F.data.startswith("adm:"))
