import json
import logging
import os
import sqlite3
import threading
from pathlib import Path
from .core import (
    DB_PATH,
    _CACHE_LOCK,
    _SETTINGS_CACHE,
    _PROFILES_CACHE,
    _CHAT_MEMBERS_CACHE,
    _LOADED_MEMBER_CHATS,
    _RAID_LOCK_GUARD,
    _RAID_USER_LOCKS,
    _sqlite_connect,
    is_postgres,
    get_pg_connection,
    _db_run,
)

def get_all_target_profiles() -> dict[str, dict]:
    profiles = {}
    ok = False
    try:
        rows = _db_run(
            "SELECT username, auto_poop, stickers, triggers FROM target_profiles;",
            "SELECT username, auto_poop, stickers, triggers FROM target_profiles;",
            fetch=True,
        )
        for row in rows:
            u = row[0].lower()
            profiles[u] = {
                "username": u,
                "auto_poop": bool(row[1]),
                "stickers": json.loads(row[2]) if row[2] else [],
                "triggers": json.loads(row[3]) if row[3] else [],
            }
        ok = True
    except Exception as e:
        logging.error(f"Ошибка загрузки профилей из БД: {e}")
    if ok:
        with _CACHE_LOCK:
            _PROFILES_CACHE.clear()
            _PROFILES_CACHE.update(profiles)
    return profiles


def get_target_profile(username: str) -> dict | None:
    u = username.strip().lstrip("@").lower()
    if not u:
        return None
    with _CACHE_LOCK:
        if u in _PROFILES_CACHE:
            return _PROFILES_CACHE[u]

    try:
        rows = _db_run(
            "SELECT username, auto_poop, stickers, triggers FROM target_profiles WHERE username = %s;",
            "SELECT username, auto_poop, stickers, triggers FROM target_profiles WHERE username = ?;",
            (u,),
            fetch=True,
        )
        if rows:
            row = rows[0]
            p = {
                "username": u,
                "auto_poop": bool(row[1]),
                "stickers": json.loads(row[2]) if row[2] else [],
                "triggers": json.loads(row[3]) if row[3] else [],
            }
            with _CACHE_LOCK:
                _PROFILES_CACHE[u] = p
            return p
    except Exception as e:
        logging.error(f"Ошибка чтения профиля {u} из БД: {e}")
    return None


def create_target_profile(username: str, auto_poop: bool = False, stickers: list = None, triggers: list = None) -> dict:
    u = username.strip().lstrip("@").lower()
    if not u:
        return {}

    existing = get_target_profile(u)
    if existing and (existing.get("stickers") or existing.get("triggers")):
        return existing

    stk_json = json.dumps(stickers or [])
    trg_json = json.dumps(triggers or [])

    try:
        auto_val = bool(auto_poop) if is_postgres() else int(auto_poop)
        _db_run(
            """
                INSERT INTO target_profiles (username, auto_poop, stickers, triggers)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (username) DO NOTHING;
            """,
            """
                INSERT OR IGNORE INTO target_profiles (username, auto_poop, stickers, triggers)
                VALUES (?, ?, ?, ?);
            """,
            (u, auto_val, stk_json, trg_json),
        )
    except Exception as e:
        logging.error(f"Ошибка создания профиля {u} в БД: {e}")

    loaded = get_target_profile(u)
    if loaded:
        return loaded

    p = {
        "username": u,
        "auto_poop": auto_poop,
        "stickers": stickers or [],
        "triggers": triggers or []
    }
    return p


def delete_target_profile(username: str):
    u = username.strip().lstrip("@").lower()
    try:
        _db_run(
            "DELETE FROM target_profiles WHERE username = %s;",
            "DELETE FROM target_profiles WHERE username = ?;",
            (u,),
        )
        with _CACHE_LOCK:
            _PROFILES_CACHE.pop(u, None)
    except Exception as e:
        logging.error(f"Ошибка удаления {u} из БД: {e}")


def toggle_profile_auto_poop(username: str) -> bool:
    prof = get_target_profile(username)
    if not prof:
        prof = create_target_profile(username)

    new_val = not prof["auto_poop"]
    u = username.strip().lstrip("@").lower()

    try:
        db_val = bool(new_val) if is_postgres() else int(new_val)
        _db_run(
            "UPDATE target_profiles SET auto_poop = %s WHERE username = %s;",
            "UPDATE target_profiles SET auto_poop = ? WHERE username = ?;",
            (db_val, u),
        )
        with _CACHE_LOCK:
            prof["auto_poop"] = new_val
            _PROFILES_CACHE[u] = prof
    except Exception as e:
        logging.error(f"Ошибка обновления auto_poop {u} в БД: {e}")
    return prof["auto_poop"]


def add_profile_sticker(username: str, file_id: str):
    prof = get_target_profile(username)
    if not prof:
        prof = create_target_profile(username)

    stickers = list(prof.get("stickers", []))
    if file_id not in stickers:
        stickers.append(file_id)

    u = username.strip().lstrip("@").lower()
    stk_json = json.dumps(stickers)

    try:
        _db_run(
            "UPDATE target_profiles SET stickers = %s WHERE username = %s;",
            "UPDATE target_profiles SET stickers = ? WHERE username = ?;",
            (stk_json, u),
        )
        with _CACHE_LOCK:
            prof["stickers"] = stickers
            _PROFILES_CACHE[u] = prof
    except Exception as e:
        logging.error(f"Ошибка добавления стикера {u} в БД: {e}")


def clear_profile_stickers(username: str):
    prof = get_target_profile(username)
    if prof:
        u = username.strip().lstrip("@").lower()
        try:
            _db_run(
                "UPDATE target_profiles SET stickers = '[]' WHERE username = %s;",
                "UPDATE target_profiles SET stickers = '[]' WHERE username = ?;",
                (u,),
            )
            with _CACHE_LOCK:
                prof["stickers"] = []
                _PROFILES_CACHE[u] = prof
        except Exception as e:
            logging.error(f"Ошибка очистки стикеров {u} в БД: {e}")


def set_profile_triggers(username: str, triggers: list[str]):
    prof = get_target_profile(username)
    if not prof:
        prof = create_target_profile(username)

    u = username.strip().lstrip("@").lower()
    trg_json = json.dumps(triggers)

    try:
        _db_run(
            "UPDATE target_profiles SET triggers = %s WHERE username = %s;",
            "UPDATE target_profiles SET triggers = ? WHERE username = ?;",
            (trg_json, u),
        )
        with _CACHE_LOCK:
            prof["triggers"] = triggers
            _PROFILES_CACHE[u] = prof
    except Exception as e:
        logging.error(f"Ошибка обновления триггеров {u} в БД: {e}")


# --- Общие настройки (settings) ---

def get_setting(key: str, default: str = "") -> str:
    with _CACHE_LOCK:
        if key in _SETTINGS_CACHE:
            return _SETTINGS_CACHE[key]
    val = default
    ok = False
    try:
        rows = _db_run(
            "SELECT value FROM settings WHERE key = %s;",
            "SELECT value FROM settings WHERE key = ?;",
            (key,),
            fetch=True,
        )
        if rows:
            val = rows[0][0]
        ok = True
    except Exception as e:
        logging.error(f"Ошибка чтения settings ({key}) из БД: {e}")
    if ok:
        with _CACHE_LOCK:
            _SETTINGS_CACHE[key] = val
    return val


def set_setting(key: str, value: str):
    try:
        _db_run(
            """
                INSERT INTO settings (key, value)
                VALUES (%s, %s)
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value;
            """,
            """
                INSERT INTO settings (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value;
            """,
            (key, value),
        )
        with _CACHE_LOCK:
            _SETTINGS_CACHE[key] = value
    except Exception as e:
        logging.error(f"Ошибка сохранения settings ({key}) в БД: {e}")


def get_db_admin_data() -> dict:
    raw = get_setting("admin_data", "")
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            pass
    return {}


def save_db_admin_data(data: dict):
    try:
        set_setting("admin_data", json.dumps(data, ensure_ascii=False))
    except Exception as e:
        logging.error(f"Ошибка сохранения admin_data в settings: {e}")


# --- Журнал административных действий ---

def log_admin_action(admin_id: int | None, admin_username: str | None, action: str, detail: str = ""):
    """Пишет запись в admin_log. Никогда не ломает основной поток из-за ошибки журнала."""
    try:
        _db_run(
            """
                INSERT INTO admin_log (admin_id, admin_username, action, detail)
                VALUES (%s, %s, %s, %s);
            """,
            """
                INSERT INTO admin_log (admin_id, admin_username, action, detail)
                VALUES (?, ?, ?, ?);
            """,
            (
                int(admin_id) if admin_id is not None else None,
                (admin_username or "").lower(),
                (action or "")[:64],
                (detail or "")[:500],
            ),
        )
    except Exception as e:
        logging.error(f"Ошибка записи в admin_log: {e}")


def get_recent_admin_actions(limit: int = 10) -> list[dict]:
    """Последние административные действия (новые сверху)."""
    lim = max(1, min(50, int(limit)))
    try:
        rows = _db_run(
            """
                SELECT ts, admin_id, admin_username, action, detail
                FROM admin_log
                ORDER BY ts DESC, id DESC
                LIMIT %s;
            """,
            """
                SELECT ts, admin_id, admin_username, action, detail
                FROM admin_log
                ORDER BY ts DESC, id DESC
                LIMIT ?;
            """,
            (lim,),
            fetch=True,
        )
        return [
            {
                "ts": str(r[0]),
                "admin_id": r[1],
                "admin_username": r[2] or "",
                "action": r[3] or "",
                "detail": r[4] or "",
            }
            for r in (rows or [])
        ]
    except Exception as e:
        logging.error(f"Ошибка чтения admin_log: {e}")
        return []


# --- Сообщения и история ---

def save_message(chat_id: int, message_id: int, user_id: int, username: str | None):
    clean_user = (username or "").lower()
    try:
        _db_run(
            """
                INSERT INTO messages (chat_id, message_id, user_id, username)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (chat_id, message_id) DO NOTHING;
            """,
            """
                INSERT OR IGNORE INTO messages (chat_id, message_id, user_id, username)
                VALUES (?, ?, ?, ?);
            """,
            (chat_id, message_id, user_id, clean_user),
        )
    except Exception as e:
        logging.error(f"Ошибка сохранения сообщения в БД: {e}")


def get_user_messages(chat_id: int, username: str | None = None, user_id: int | None = None, limit: int = 100) -> list[int]:
    clean_user = (username or "").strip().lstrip("@").lower()
    try:
        if clean_user and user_id:
            rows = _db_run(
                """
                    SELECT message_id FROM messages
                    WHERE chat_id = %s AND (username = %s OR user_id = %s)
                    ORDER BY message_id DESC
                    LIMIT %s;
                """,
                """
                    SELECT message_id FROM messages
                    WHERE chat_id = ? AND (username = ? OR user_id = ?)
                    ORDER BY message_id DESC
                    LIMIT ?;
                """,
                (chat_id, clean_user, user_id, limit),
                fetch=True,
            )
        elif clean_user:
            rows = _db_run(
                """
                    SELECT message_id FROM messages
                    WHERE chat_id = %s AND username = %s
                    ORDER BY message_id DESC
                    LIMIT %s;
                """,
                """
                    SELECT message_id FROM messages
                    WHERE chat_id = ? AND username = ?
                    ORDER BY message_id DESC
                    LIMIT ?;
                """,
                (chat_id, clean_user, limit),
                fetch=True,
            )
        elif user_id:
            rows = _db_run(
                """
                    SELECT message_id FROM messages
                    WHERE chat_id = %s AND user_id = %s
                    ORDER BY message_id DESC
                    LIMIT %s;
                """,
                """
                    SELECT message_id FROM messages
                    WHERE chat_id = ? AND user_id = ?
                    ORDER BY message_id DESC
                    LIMIT ?;
                """,
                (chat_id, user_id, limit),
                fetch=True,
            )
        else:
            return []
        return [row[0] for row in rows]
    except Exception as e:
        logging.error(f"Ошибка запроса сообщений из БД: {e}")
        return []


def get_last_chat_for_user(username: str | None = None, user_id: int | None = None) -> int | None:
    clean_user = (username or "").strip().lstrip("@").lower()
    try:
        if clean_user:
            rows = _db_run(
                """
                    SELECT chat_id FROM messages
                    WHERE username = %s AND chat_id < 0
                    ORDER BY created_at DESC, message_id DESC
                    LIMIT 1;
                """,
                """
                    SELECT chat_id FROM messages
                    WHERE username = ? AND chat_id < 0
                    ORDER BY created_at DESC, message_id DESC
                    LIMIT 1;
                """,
                (clean_user,),
                fetch=True,
            )
        elif user_id:
            rows = _db_run(
                """
                    SELECT chat_id FROM messages
                    WHERE user_id = %s AND chat_id < 0
                    ORDER BY created_at DESC, message_id DESC
                    LIMIT 1;
                """,
                """
                    SELECT chat_id FROM messages
                    WHERE user_id = ? AND chat_id < 0
                    ORDER BY created_at DESC, message_id DESC
                    LIMIT 1;
                """,
                (user_id,),
                fetch=True,
            )
        else:
            return None
        return rows[0][0] if rows else None
    except Exception as e:
        logging.error(f"Ошибка поиска последнего чата в БД: {e}")
        return None


def get_recent_chat_users(chat_id: int, limit: int = 8) -> list[str]:
    try:
        rows = _db_run(
            """
                SELECT username FROM messages
                WHERE chat_id = %s AND username IS NOT NULL AND username != ''
                GROUP BY username
                ORDER BY MAX(message_id) DESC
                LIMIT %s;
            """,
            """
                SELECT username FROM messages
                WHERE chat_id = ? AND username IS NOT NULL AND username != ''
                GROUP BY username
                ORDER BY MAX(message_id) DESC
                LIMIT ?;
            """,
            (chat_id, limit),
            fetch=True,
        )
        return [row[0] for row in rows]
    except Exception as e:
        logging.error(f"Ошибка получения недавних юзеров из БД: {e}")
        return []


def _ensure_chat_members_loaded(chat_id: int) -> dict[int, dict]:
    """Лениво загружает известных участников чата из chat_members в кэш."""
    with _CACHE_LOCK:
        if chat_id in _LOADED_MEMBER_CHATS:
            return _CHAT_MEMBERS_CACHE.setdefault(chat_id, {})

    members: dict[int, dict] = {}
    try:
        rows = _db_run(
            "SELECT user_id, username, full_name, is_bot FROM chat_members WHERE chat_id = %s;",
            "SELECT user_id, username, full_name, is_bot FROM chat_members WHERE chat_id = ?;",
            (chat_id,),
            fetch=True,
        )
        for uid, uname, fname, bot_flag in rows:
            members[int(uid)] = {
                "user_id": int(uid),
                "username": (uname or "").strip(),
                "full_name": (fname or "").strip(),
                "is_bot": bool(bot_flag),
            }
        with _CACHE_LOCK:
            _CHAT_MEMBERS_CACHE[chat_id] = members
            _LOADED_MEMBER_CHATS.add(chat_id)
    except Exception as e:
        logging.error(f"Ошибка загрузки chat_members для {chat_id}: {e}")

    return members


def upsert_chat_member(
    chat_id: int,
    user_id: int,
    username: str | None = "",
    full_name: str | None = "",
    is_bot: bool = False,
):
    """Сохраняет или обновляет участника группового чата при любом изменении данных."""
    clean_user = (username or "").strip().lstrip("@")[:255]
    clean_name = (full_name or "").strip()[:255]
    bot_flag = bool(is_bot)

    cached_chat = _ensure_chat_members_loaded(chat_id)
    with _CACHE_LOCK:
        existing = cached_chat.get(user_id)
        if existing and (
            existing["username"] == clean_user
            and (not clean_name or existing["full_name"] == clean_name)
            and existing["is_bot"] == bot_flag
        ):
            return
        merged_name = clean_name or (existing["full_name"] if existing else "")

    try:
        bot_db_val = bot_flag if is_postgres() else int(bot_flag)
        _db_run(
            """
                INSERT INTO chat_members (chat_id, user_id, username, full_name, is_bot, updated_at)
                VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (chat_id, user_id) DO UPDATE SET
                    username = EXCLUDED.username,
                    full_name = COALESCE(NULLIF(EXCLUDED.full_name, ''), chat_members.full_name),
                    is_bot = EXCLUDED.is_bot,
                    updated_at = CURRENT_TIMESTAMP;
            """,
            """
                INSERT INTO chat_members (chat_id, user_id, username, full_name, is_bot, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = COALESCE(NULLIF(excluded.full_name, ''), chat_members.full_name),
                    is_bot = excluded.is_bot,
                    updated_at = CURRENT_TIMESTAMP;
            """,
            (chat_id, user_id, clean_user, clean_name, bot_db_val),
        )
        with _CACHE_LOCK:
            cached_chat[user_id] = {
                "user_id": user_id,
                "username": clean_user,
                "full_name": merged_name,
                "is_bot": bot_flag,
            }
    except Exception as e:
        logging.debug(f"Ошибка сохранения chat_member ({chat_id}, {user_id}): {e}")


def remove_chat_member(chat_id: int, user_id: int):
    """Удаляет ушедшего или кикнутого участника из базы чата."""
    try:
        _db_run(
            "DELETE FROM chat_members WHERE chat_id = %s AND user_id = %s;",
            "DELETE FROM chat_members WHERE chat_id = ? AND user_id = ?;",
            (chat_id, user_id),
        )
        with _CACHE_LOCK:
            if chat_id in _CHAT_MEMBERS_CACHE:
                _CHAT_MEMBERS_CACHE[chat_id].pop(user_id, None)
    except Exception as e:
        logging.debug(f"Ошибка удаления chat_member ({chat_id}, {user_id}): {e}")


def get_chat_member_candidates(chat_id: int) -> dict[int, dict]:
    """Собирает кандидатов в участники чата из chat_members и истории сообщений."""
    members = {uid: dict(info) for uid, info in _ensure_chat_members_loaded(chat_id).items()}

    try:
        msg_rows = _db_run(
            """
                SELECT DISTINCT ON (user_id) user_id, username
                FROM messages
                WHERE chat_id = %s AND user_id IS NOT NULL
                ORDER BY user_id, message_id DESC;
            """,
            """
                SELECT user_id, username, MAX(message_id)
                FROM messages
                WHERE chat_id = ? AND user_id IS NOT NULL
                GROUP BY user_id;
            """,
            (chat_id,),
            fetch=True,
        )
        for row in msg_rows:
            uid = int(row[0])
            uname = (row[1] or "").strip().lstrip("@")
            if uid not in members:
                members[uid] = {
                    "user_id": uid,
                    "username": uname,
                    "full_name": "",
                    "is_bot": False,
                }
            elif uname and not members[uid]["username"]:
                members[uid]["username"] = uname
    except Exception as e:
        logging.error(f"Ошибка чтения участников из messages для {chat_id}: {e}")

    return members


def get_known_game_player_ids(limit: int = 100) -> list[dict]:
    """Возвращает игроков из game_scores для дополнительной проверки членства в чате."""
    try:
        rows = _db_run(
            "SELECT user_id, username, display_name FROM game_scores ORDER BY updated_at DESC LIMIT %s;",
            "SELECT user_id, username, display_name FROM game_scores ORDER BY updated_at DESC LIMIT ?;",
            (limit,),
            fetch=True,
        )
        return [
            {
                "user_id": int(r[0]),
                "username": (r[1] or "").strip().lstrip("@"),
                "full_name": (r[2] or "").strip(),
            }
            for r in rows
            if r[0]
        ]
    except Exception as e:
        logging.debug(f"Ошибка чтения игроков game_scores: {e}")
        return []


def get_all_game_player_ids() -> list[int]:
    """Возвращает уникальные Telegram user_id всех игроков из всех игровых таблиц."""
    q = """
        SELECT user_id FROM game_scores
        UNION
        SELECT user_id FROM raid_participants
        UNION
        SELECT user_id FROM player_decks
        UNION
        SELECT ABS(user_id) FROM game_saves;
    """
    try:
        rows = _db_run(q, q, fetch=True) or []
        return sorted({int(r[0]) for r in rows if r and r[0] and int(r[0]) > 0})
    except Exception as e:
        logging.error(f"Ошибка чтения списка всех игроков для рассылки: {e}")
        return []


def get_all_group_chat_ids() -> list[int]:
    """Возвращает уникальные chat_id всех групповых чатов, где бот видел сообщения или участников."""
    q = """
        SELECT chat_id FROM messages WHERE chat_id < 0
        UNION
        SELECT chat_id FROM chat_members WHERE chat_id < 0;
    """
    try:
        rows = _db_run(q, q, fetch=True) or []
        return sorted({int(r[0]) for r in rows if r and r[0] and int(r[0]) < 0})
    except Exception as e:
        logging.error(f"Ошибка чтения списка групповых чатов: {e}")
        return []


def get_dm_blocked_uids() -> set[int]:
    raw = get_setting("game_dm_blocked_uids", "[]")
    try:
        arr = json.loads(raw) if raw else []
        return {int(x) for x in arr if x}
    except Exception:
        return set()


def set_dm_blocked_uids(uids: set[int]):
    set_setting("game_dm_blocked_uids", json.dumps(sorted({int(x) for x in uids if x})))


def mark_dm_reachable(user_id: int):
    if not user_id:
        return
    blocked = get_dm_blocked_uids()
    uid_i = int(user_id)
    if uid_i in blocked:
        blocked.discard(uid_i)
        set_dm_blocked_uids(blocked)


# --- Рейтинг и статистика HTML5-игры ---

