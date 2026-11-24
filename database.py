import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "history.db"


def init_db():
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
        conn.commit()


def save_message(chat_id: int, message_id: int, user_id: int, username: str | None):
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                INSERT OR IGNORE INTO messages (chat_id, message_id, user_id, username)
                VALUES (?, ?, ?, ?)
            """, (chat_id, message_id, user_id, (username or "").lower()))
            conn.commit()
    except Exception:
        pass


def get_user_messages(chat_id: int, username: str | None = None, user_id: int | None = None, limit: int = 100) -> list[int]:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        clean_user = (username or "").strip().lstrip("@").lower()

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
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        clean_user = (username or "").strip().lstrip("@").lower()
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
