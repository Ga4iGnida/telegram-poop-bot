import os
import sqlite3
import json
import logging
from pathlib import Path

DB_PATH = Path(__file__).parent / "history.db"
_SETTINGS_CACHE = {}


def is_postgres() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def get_pg_connection():
    import psycopg2
    url = os.getenv("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return psycopg2.connect(url)


def init_db():
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS messages (
                            chat_id BIGINT,
                            message_id BIGINT,
                            user_id BIGINT,
                            username VARCHAR(255),
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            PRIMARY KEY (chat_id, message_id)
                        );
                    """)
                    cur.execute("""
                        CREATE INDEX IF NOT EXISTS idx_messages_lookup
                        ON messages (chat_id, username, user_id, message_id DESC);
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS settings (
                            key VARCHAR(64) PRIMARY KEY,
                            value TEXT
                        );
                    """)
                conn.commit()
            logging.info("🐘 Облачная база данных PostgreSQL успешно инициализирована!")
        except Exception as e:
            logging.error(f"Ошибка инициализации PostgreSQL: {e}")
    else:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    chat_id INTEGER,
                    message_id INTEGER,
                    user_id INTEGER,
                    username TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (chat_id, message_id)
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_messages_lookup
                ON messages (chat_id, username, user_id, message_id DESC)
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            conn.commit()
        logging.info("📁 Локальная база данных SQLite инициализирована.")


def get_setting(key: str, default: str = "") -> str:
    if key in _SETTINGS_CACHE:
        return _SETTINGS_CACHE[key]
    val = default
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT value FROM settings WHERE key = %s;", (key,))
                    row = cur.fetchone()
                    if row:
                        val = row[0]
        except Exception as e:
            logging.debug(f"Ошибка чтения settings из PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.cursor()
                cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
                row = cur.fetchone()
                if row:
                    val = row[0]
        except Exception:
            pass
    _SETTINGS_CACHE[key] = val
    return val


def set_setting(key: str, value: str):
    _SETTINGS_CACHE[key] = value
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO settings (key, value)
                        VALUES (%s, %s)
                        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value;
                    """, (key, value))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка сохранения settings в PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("""
                    INSERT INTO settings (key, value)
                    VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value;
                """, (key, value))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка сохранения settings в SQLite: {e}")


# --- Персональные стикеры для пользователей ---

def get_user_stickers(persona_or_username: str) -> list[str]:
    clean = persona_or_username.strip().lstrip("@").lower()
    raw = get_setting(f"stickers:{clean}", "[]")
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def add_user_sticker(persona_or_username: str, file_id: str):
    clean = persona_or_username.strip().lstrip("@").lower()
    stickers = get_user_stickers(clean)
    if file_id not in stickers:
        stickers.append(file_id)
        set_setting(f"stickers:{clean}", json.dumps(stickers))


def clear_user_stickers(persona_or_username: str):
    clean = persona_or_username.strip().lstrip("@").lower()
    set_setting(f"stickers:{clean}", "[]")


# --- Сообщения и история ---

def save_message(chat_id: int, message_id: int, user_id: int, username: str | None):
    clean_user = (username or "").lower()
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO messages (chat_id, message_id, user_id, username)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (chat_id, message_id) DO NOTHING;
                    """, (chat_id, message_id, user_id, clean_user))
                conn.commit()
        except Exception as e:
            logging.debug(f"Ошибка сохранения сообщения в PostgreSQL: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("""
                    INSERT OR IGNORE INTO messages (chat_id, message_id, user_id, username)
                    VALUES (?, ?, ?, ?)
                """, (chat_id, message_id, user_id, clean_user))
                conn.commit()
        except Exception:
            pass


def get_user_messages(chat_id: int, username: str | None = None, user_id: int | None = None, limit: int = 100) -> list[int]:
    clean_user = (username or "").strip().lstrip("@").lower()

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    if clean_user and user_id:
                        cur.execute("""
                            SELECT message_id FROM messages
                            WHERE chat_id = %s AND (username = %s OR user_id = %s)
                            ORDER BY message_id DESC
                            LIMIT %s;
                        """, (chat_id, clean_user, user_id, limit))
                    elif clean_user:
                        cur.execute("""
                            SELECT message_id FROM messages
                            WHERE chat_id = %s AND username = %s
                            ORDER BY message_id DESC
                            LIMIT %s;
                        """, (chat_id, clean_user, limit))
                    elif user_id:
                        cur.execute("""
                            SELECT message_id FROM messages
                            WHERE chat_id = %s AND user_id = %s
                            ORDER BY message_id DESC
                            LIMIT %s;
                        """, (chat_id, user_id, limit))
                    else:
                        return []
                    return [row[0] for row in cur.fetchall()]
        except Exception as e:
            logging.error(f"Ошибка запроса сообщений из PostgreSQL: {e}")
            return []
    else:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            if clean_user and user_id:
                cur.execute("""
                    SELECT message_id FROM messages
                    WHERE chat_id = ? AND (username = ? OR user_id = ?)
                    ORDER BY message_id DESC
                    LIMIT ?
                """, (chat_id, clean_user, user_id, limit))
            elif clean_user:
                cur.execute("""
                    SELECT message_id FROM messages
                    WHERE chat_id = ? AND username = ?
                    ORDER BY message_id DESC
                    LIMIT ?
                """, (chat_id, clean_user, limit))
            elif user_id:
                cur.execute("""
                    SELECT message_id FROM messages
                    WHERE chat_id = ? AND user_id = ?
                    ORDER BY message_id DESC
                    LIMIT ?
                """, (chat_id, user_id, limit))
            else:
                return []
            return [row[0] for row in cur.fetchall()]


def get_last_chat_for_user(username: str | None = None, user_id: int | None = None) -> int | None:
    clean_user = (username or "").strip().lstrip("@").lower()

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    if clean_user:
                        cur.execute("""
                            SELECT chat_id FROM messages
                            WHERE username = %s
                            ORDER BY message_id DESC
                            LIMIT 1;
                        """, (clean_user,))
                    elif user_id:
                        cur.execute("""
                            SELECT chat_id FROM messages
                            WHERE user_id = %s
                            ORDER BY message_id DESC
                            LIMIT 1;
                        """, (user_id,))
                    else:
                        return None
                    row = cur.fetchone()
                    return row[0] if row else None
        except Exception as e:
            logging.error(f"Ошибка поиска последнего чата в PostgreSQL: {e}")
            return None
    else:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            if clean_user:
                cur.execute("""
                    SELECT chat_id FROM messages
                    WHERE username = ?
                    ORDER BY message_id DESC
                    LIMIT 1
                """, (clean_user,))
            elif user_id:
                cur.execute("""
                    SELECT chat_id FROM messages
                    WHERE user_id = ?
                    ORDER BY message_id DESC
                    LIMIT 1
                """, (user_id,))
            else:
                return None
            row = cur.fetchone()
            return row[0] if row else None


def get_recent_chat_users(chat_id: int, limit: int = 8) -> list[str]:
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT username FROM messages
                        WHERE chat_id = %s AND username IS NOT NULL AND username != ''
                        GROUP BY username
                        ORDER BY MAX(message_id) DESC
                        LIMIT %s;
                    """, (chat_id, limit))
                    return [row[0] for row in cur.fetchall()]
        except Exception as e:
            logging.error(f"Ошибка получения недавних юзеров из PostgreSQL: {e}")
            return []
    else:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT username FROM messages
                WHERE chat_id = ? AND username IS NOT NULL AND username != ''
                GROUP BY username
                ORDER BY MAX(message_id) DESC
                LIMIT ?
            """, (chat_id, limit))
            return [row[0] for row in cur.fetchall()]
