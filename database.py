import os
import sqlite3
import json
import logging
import threading
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "history.db"
_SETTINGS_CACHE = {}
_PROFILES_CACHE = {}
_CHAT_MEMBERS_CACHE: dict[int, dict[int, dict]] = {}
_LOADED_MEMBER_CHATS: set[int] = set()
_PG_POOL = None
_PG_POOL_LOCK = threading.Lock()
_RAID_LOCK_GUARD = threading.Lock()
_RAID_USER_LOCKS: dict[int, threading.Lock] = {}


def is_postgres() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def _get_pg_pool():
    global _PG_POOL
    if _PG_POOL is None:
        with _PG_POOL_LOCK:
            if _PG_POOL is None:
                from psycopg2.pool import ThreadedConnectionPool
                url = os.getenv("DATABASE_URL", "").strip()
                if url.startswith("postgres://"):
                    url = url.replace("postgres://", "postgresql://", 1)
                _PG_POOL = ThreadedConnectionPool(minconn=1, maxconn=12, dsn=url)
    return _PG_POOL


@contextmanager
def get_pg_connection():
    pool = _get_pg_pool()
    conn = pool.getconn()
    try:
        yield conn
        if not conn.closed:
            conn.commit()
    except Exception:
        if not conn.closed:
            try:
                conn.rollback()
            except Exception:
                pass
        raise
    finally:
        pool.putconn(conn, close=bool(conn.closed))


# Пресеты триггеров Лизы и Тани
PRESET_LIZA = [
    "я бессердечная черствая тварь",
    "бессердечная черствая тварь",
    "черствая тварь",
    "добро пожаловать в нашу фэмили",
    "в нашу фэмили",
    "в фэмили",
    "а минусы будут",
    "начальник",
    "хорошо начальник",
    "любимый начальник",
    "вообще",
    "пасиба",
    "сиб",
    "нада",
    "на красном",
    "на работе",
    "окак",
    "пиздец",
    "заебись",
    "не хочу",
    "слава богу",
    "ц",
    "хаха",
    "😹", "🥲", "🥺", "🥹", "🙏", "😐"
]

PRESET_TANYA = [
    "иди в пень",
    "идите в пень",
    "да знаю я",
    "факт",
    "ваще",
    "ток",
    "кст",
    "кнш",
    "збс",
    "хз",
    "руся",
    "илья",
    "ребят",
    "в бийске",
    "в бийск",
    "в нск",
    "на точке",
    "колбы",
    "окак",
    "пиздец",
    "заебись",
    "не хочу",
    "слава богу",
    "ХАХА",
    "😭"
]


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
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS target_profiles (
                            username VARCHAR(255) PRIMARY KEY,
                            auto_poop BOOLEAN DEFAULT FALSE,
                            stickers TEXT DEFAULT '[]',
                            triggers TEXT DEFAULT '[]',
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS game_scores (
                            user_id BIGINT PRIMARY KEY,
                            username VARCHAR(255),
                            display_name VARCHAR(255),
                            best_score INTEGER DEFAULT 0,
                            max_stage INTEGER DEFAULT 0,
                            wins_count INTEGER DEFAULT 0,
                            best_turns INTEGER DEFAULT 9999,
                            total_runs INTEGER DEFAULT 0,
                            total_damage INTEGER DEFAULT 0,
                            endless_best_score INTEGER DEFAULT 0,
                            endless_best_wave INTEGER DEFAULT 0,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                    """)
                    cur.execute("ALTER TABLE game_scores ADD COLUMN IF NOT EXISTS endless_best_score INTEGER DEFAULT 0;")
                    cur.execute("ALTER TABLE game_scores ADD COLUMN IF NOT EXISTS endless_best_wave INTEGER DEFAULT 0;")
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS chat_members (
                            chat_id BIGINT,
                            user_id BIGINT,
                            username VARCHAR(255) DEFAULT '',
                            full_name VARCHAR(255) DEFAULT '',
                            is_bot BOOLEAN DEFAULT FALSE,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            PRIMARY KEY (chat_id, user_id)
                        );
                    """)
                    cur.execute("""
                        CREATE INDEX IF NOT EXISTS idx_chat_members_chat
                        ON chat_members (chat_id);
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS game_saves (
                            user_id BIGINT PRIMARY KEY,
                            save_json TEXT,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS raid_events (
                            event_id TEXT PRIMARY KEY,
                            active INTEGER DEFAULT 1,
                            title TEXT,
                            boss_name TEXT,
                            max_hp INTEGER DEFAULT 500000,
                            current_hp INTEGER DEFAULT 500000,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS raid_participants (
                            event_id TEXT,
                            user_id BIGINT,
                            username TEXT DEFAULT '',
                            display_name TEXT DEFAULT 'Игрок',
                            best_run_damage INTEGER DEFAULT 0,
                            total_damage INTEGER DEFAULT 0,
                            runs_count INTEGER DEFAULT 0,
                            kents_killed INTEGER DEFAULT 0,
                            unlocked_pct INTEGER DEFAULT 100,
                            kent_order TEXT DEFAULT '',
                            raid_state_json TEXT DEFAULT '',
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            PRIMARY KEY (event_id, user_id)
                        );
                    """)
                    cur.execute("ALTER TABLE raid_participants ADD COLUMN IF NOT EXISTS unlocked_pct INTEGER DEFAULT 100;")
                    cur.execute("ALTER TABLE raid_participants ADD COLUMN IF NOT EXISTS kent_order TEXT DEFAULT '';")
                    cur.execute("ALTER TABLE raid_participants ADD COLUMN IF NOT EXISTS raid_state_json TEXT DEFAULT '';")
                    cur.execute("""
                        INSERT INTO raid_events (event_id, active, title, boss_name, max_hp, current_hp)
                        VALUES ('vlad_husband', 1, 'Бывший Муж Риты', 'Владосос', 500000, 500000)
                        ON CONFLICT (event_id) DO NOTHING;
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS raid_daily (
                            event_id TEXT,
                            user_id BIGINT,
                            day_key TEXT,
                            best_damage INTEGER DEFAULT 0,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            PRIMARY KEY (event_id, user_id, day_key)
                        );
                    """)
                conn.commit()
            logging.info("🐘 PostgreSQL: таблицы готовы!")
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
            conn.execute("""
                CREATE TABLE IF NOT EXISTS target_profiles (
                    username TEXT PRIMARY KEY,
                    auto_poop BOOLEAN DEFAULT 0,
                    stickers TEXT DEFAULT '[]',
                    triggers TEXT DEFAULT '[]',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS game_scores (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    display_name TEXT,
                    best_score INTEGER DEFAULT 0,
                    max_stage INTEGER DEFAULT 0,
                    wins_count INTEGER DEFAULT 0,
                    best_turns INTEGER DEFAULT 9999,
                    total_runs INTEGER DEFAULT 0,
                    total_damage INTEGER DEFAULT 0,
                    endless_best_score INTEGER DEFAULT 0,
                    endless_best_wave INTEGER DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            gs_cols = {r[1] for r in conn.execute("PRAGMA table_info(game_scores)").fetchall()}
            if "endless_best_score" not in gs_cols:
                conn.execute("ALTER TABLE game_scores ADD COLUMN endless_best_score INTEGER DEFAULT 0")
            if "endless_best_wave" not in gs_cols:
                conn.execute("ALTER TABLE game_scores ADD COLUMN endless_best_wave INTEGER DEFAULT 0")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS game_saves (
                    user_id INTEGER PRIMARY KEY,
                    save_json TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS raid_events (
                    event_id TEXT PRIMARY KEY,
                    active INTEGER DEFAULT 1,
                    title TEXT,
                    boss_name TEXT,
                    max_hp INTEGER DEFAULT 500000,
                    current_hp INTEGER DEFAULT 500000,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS raid_participants (
                    event_id TEXT,
                    user_id INTEGER,
                    username TEXT DEFAULT '',
                    display_name TEXT DEFAULT 'Игрок',
                    best_run_damage INTEGER DEFAULT 0,
                    total_damage INTEGER DEFAULT 0,
                    runs_count INTEGER DEFAULT 0,
                    kents_killed INTEGER DEFAULT 0,
                    unlocked_pct INTEGER DEFAULT 100,
                    kent_order TEXT DEFAULT '',
                    raid_state_json TEXT DEFAULT '',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (event_id, user_id)
                )
            """)
            rp_cols = {r[1] for r in conn.execute("PRAGMA table_info(raid_participants)").fetchall()}
            if "unlocked_pct" not in rp_cols:
                conn.execute("ALTER TABLE raid_participants ADD COLUMN unlocked_pct INTEGER DEFAULT 100")
            if "kent_order" not in rp_cols:
                conn.execute("ALTER TABLE raid_participants ADD COLUMN kent_order TEXT DEFAULT ''")
            if "raid_state_json" not in rp_cols:
                conn.execute("ALTER TABLE raid_participants ADD COLUMN raid_state_json TEXT DEFAULT ''")
            conn.execute("""
                INSERT OR IGNORE INTO raid_events (event_id, active, title, boss_name, max_hp, current_hp)
                VALUES ('vlad_husband', 1, 'Бывший Муж Риты', 'Владосос', 500000, 500000)
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS raid_daily (
                    event_id TEXT,
                    user_id INTEGER,
                    day_key TEXT,
                    best_damage INTEGER DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (event_id, user_id, day_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chat_members (
                    chat_id INTEGER,
                    user_id INTEGER,
                    username TEXT DEFAULT '',
                    full_name TEXT DEFAULT '',
                    is_bot INTEGER DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (chat_id, user_id)
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_chat_members_chat
                ON chat_members (chat_id)
            """)
            conn.commit()
        logging.info("📁 SQLite: таблицы готовы.")

    # Создаём базовые профили для Лизы (@gromovae1v) и Тани (@durman_zxz)
    if not get_target_profile("gromovae1v"):
        create_target_profile("gromovae1v", triggers=PRESET_LIZA)
    if not get_target_profile("durman_zxz"):
        create_target_profile("durman_zxz", triggers=PRESET_TANYA)


# --- Управление профилями целей ---

def get_all_target_profiles() -> dict[str, dict]:
    global _PROFILES_CACHE
    profiles = {}
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT username, auto_poop, stickers, triggers FROM target_profiles;")
                    for row in cur.fetchall():
                        u = row[0].lower()
                        profiles[u] = {
                            "username": u,
                            "auto_poop": bool(row[1]),
                            "stickers": json.loads(row[2]) if row[2] else [],
                            "triggers": json.loads(row[3]) if row[3] else []
                        }
        except Exception as e:
            logging.error(f"Ошибка загрузки профилей из PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.cursor()
                cur.execute("SELECT username, auto_poop, stickers, triggers FROM target_profiles;")
                for row in cur.fetchall():
                    u = row[0].lower()
                    profiles[u] = {
                        "username": u,
                        "auto_poop": bool(row[1]),
                        "stickers": json.loads(row[2]) if row[2] else [],
                        "triggers": json.loads(row[3]) if row[3] else []
                    }
        except Exception:
            pass
    _PROFILES_CACHE = profiles
    return profiles


def get_target_profile(username: str) -> dict | None:
    u = username.strip().lstrip("@").lower()
    if not u:
        return None
    if u in _PROFILES_CACHE:
        return _PROFILES_CACHE[u]

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT username, auto_poop, stickers, triggers FROM target_profiles WHERE username = %s;", (u,))
                    row = cur.fetchone()
                    if row:
                        p = {
                            "username": u,
                            "auto_poop": bool(row[1]),
                            "stickers": json.loads(row[2]) if row[2] else [],
                            "triggers": json.loads(row[3]) if row[3] else []
                        }
                        _PROFILES_CACHE[u] = p
                        return p
        except Exception as e:
            logging.error(f"Ошибка чтения профиля {u} из PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.cursor()
                cur.execute("SELECT username, auto_poop, stickers, triggers FROM target_profiles WHERE username = ?;", (u,))
                row = cur.fetchone()
                if row:
                    p = {
                        "username": u,
                        "auto_poop": bool(row[1]),
                        "stickers": json.loads(row[2]) if row[2] else [],
                        "triggers": json.loads(row[3]) if row[3] else []
                    }
                    _PROFILES_CACHE[u] = p
                    return p
        except Exception:
            pass
    return None


def create_target_profile(username: str, auto_poop: bool = False, stickers: list = None, triggers: list = None) -> dict:
    u = username.strip().lstrip("@").lower()
    if not u:
        return {}

    # Если профиль уже есть — возвращаем существующий со всеми его стикерами!
    existing = get_target_profile(u)
    if existing and (existing.get("stickers") or existing.get("triggers")):
        return existing

    stk_json = json.dumps(stickers or [])
    trg_json = json.dumps(triggers or [])

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO target_profiles (username, auto_poop, stickers, triggers)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (username) DO NOTHING;
                    """, (u, auto_poop, stk_json, trg_json))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка создания профиля {u} в PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("""
                    INSERT OR IGNORE INTO target_profiles (username, auto_poop, stickers, triggers)
                    VALUES (?, ?, ?, ?);
                """, (u, int(auto_poop), stk_json, trg_json))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка создания профиля {u} в SQLite: {e}")

    # Загружаем актуальный профиль из базы данных
    loaded = get_target_profile(u)
    if loaded:
        return loaded

    p = {
        "username": u,
        "auto_poop": auto_poop,
        "stickers": stickers or [],
        "triggers": triggers or []
    }
    _PROFILES_CACHE[u] = p
    return p


def delete_target_profile(username: str):
    u = username.strip().lstrip("@").lower()
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM target_profiles WHERE username = %s;", (u,))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка удаления {u} из PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("DELETE FROM target_profiles WHERE username = ?;", (u,))
                conn.commit()
        except Exception:
            pass
    _PROFILES_CACHE.pop(u, None)


def toggle_profile_auto_poop(username: str) -> bool:
    prof = get_target_profile(username)
    if not prof:
        prof = create_target_profile(username)

    new_val = not prof["auto_poop"]
    u = username.strip().lstrip("@").lower()

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE target_profiles SET auto_poop = %s WHERE username = %s;", (new_val, u))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка обновления auto_poop {u} в PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("UPDATE target_profiles SET auto_poop = ? WHERE username = ?;", (int(new_val), u))
                conn.commit()
        except Exception:
            pass

    prof["auto_poop"] = new_val
    _PROFILES_CACHE[u] = prof
    return new_val


def add_profile_sticker(username: str, file_id: str):
    prof = get_target_profile(username)
    if not prof:
        prof = create_target_profile(username)

    stickers = prof.get("stickers", [])
    if file_id not in stickers:
        stickers.append(file_id)

    u = username.strip().lstrip("@").lower()
    stk_json = json.dumps(stickers)

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE target_profiles SET stickers = %s WHERE username = %s;", (stk_json, u))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка добавления стикера {u} в PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("UPDATE target_profiles SET stickers = ? WHERE username = ?;", (stk_json, u))
                conn.commit()
        except Exception:
            pass

    prof["stickers"] = stickers
    _PROFILES_CACHE[u] = prof


def clear_profile_stickers(username: str):
    prof = get_target_profile(username)
    if prof:
        prof["stickers"] = []
        u = username.strip().lstrip("@").lower()
        if is_postgres():
            try:
                with get_pg_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute("UPDATE target_profiles SET stickers = '[]' WHERE username = %s;", (u,))
                    conn.commit()
            except Exception:
                pass
        else:
            try:
                with sqlite3.connect(DB_PATH) as conn:
                    conn.execute("UPDATE target_profiles SET stickers = '[]' WHERE username = ?;", (u,))
                    conn.commit()
            except Exception:
                pass
        _PROFILES_CACHE[u] = prof


def set_profile_triggers(username: str, triggers: list[str]):
    prof = get_target_profile(username)
    if not prof:
        prof = create_target_profile(username)

    prof["triggers"] = triggers
    u = username.strip().lstrip("@").lower()
    trg_json = json.dumps(triggers)

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE target_profiles SET triggers = %s WHERE username = %s;", (trg_json, u))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка обновления триггеров {u} в PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("UPDATE target_profiles SET triggers = ? WHERE username = ?;", (trg_json, u))
                conn.commit()
        except Exception:
            pass

    _PROFILES_CACHE[u] = prof


# --- Общие настройки (settings) ---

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


def _db_run(query_pg: str, query_sqlite: str, params: tuple = (), fetch: bool = False) -> list:
    """Выполняет параметризованный запрос в PostgreSQL или SQLite."""
    pg = is_postgres()
    sql = query_pg if pg else query_sqlite
    if pg:
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall() if fetch else []
            conn.commit()
            return rows
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(sql, params)
            return cur.fetchall() if fetch else []
    finally:
        conn.close()


def _ensure_chat_members_loaded(chat_id: int) -> dict[int, dict]:
    """Лениво загружает известных участников чата из chat_members в кэш."""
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
    except Exception as e:
        logging.error(f"Ошибка загрузки chat_members для {chat_id}: {e}")

    _CHAT_MEMBERS_CACHE[chat_id] = members
    _LOADED_MEMBER_CHATS.add(chat_id)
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
    existing = cached_chat.get(user_id)
    if existing and (
        existing["username"] == clean_user
        and (not clean_name or existing["full_name"] == clean_name)
        and existing["is_bot"] == bot_flag
    ):
        return

    merged_name = clean_name or (existing["full_name"] if existing else "")
    cached_chat[user_id] = {
        "user_id": user_id,
        "username": clean_user,
        "full_name": merged_name,
        "is_bot": bot_flag,
    }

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
    except Exception as e:
        logging.debug(f"Ошибка сохранения chat_member ({chat_id}, {user_id}): {e}")


def remove_chat_member(chat_id: int, user_id: int):
    """Удаляет ушедшего или кикнутого участника из базы чата."""
    if chat_id in _CHAT_MEMBERS_CACHE:
        _CHAT_MEMBERS_CACHE[chat_id].pop(user_id, None)
    try:
        _db_run(
            "DELETE FROM chat_members WHERE chat_id = %s AND user_id = %s;",
            "DELETE FROM chat_members WHERE chat_id = ? AND user_id = ?;",
            (chat_id, user_id),
        )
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

def submit_game_run(
    user_id: int,
    username: str,
    display_name: str,
    score: int,
    stage: int,
    won: bool,
    turns: int,
    damage: int,
    mode: str = "story",
    endless_wave: int = 0,
) -> dict:
    clean_user = (username or "").strip().lstrip("@")
    clean_name = (display_name or clean_user or f"Игрок {user_id}")[:120]
    score = max(0, int(score))
    stage = max(0, min(8, int(stage)))
    turns = max(1, int(turns))
    damage = max(0, int(damage))
    is_endless = (mode == "endless")
    e_score = score if is_endless else 0
    e_wave = max(0, int(endless_wave)) if is_endless else 0
    s_score = 0 if is_endless else score
    s_stage = 0 if is_endless else stage
    win_inc = 0 if is_endless else (1 if won else 0)
    win_turns = turns if (won and not is_endless) else 9999

    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO game_scores
                            (user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage, endless_best_score, endless_best_wave, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 1, %s, %s, %s, CURRENT_TIMESTAMP)
                        ON CONFLICT (user_id) DO UPDATE SET
                            username = EXCLUDED.username,
                            display_name = EXCLUDED.display_name,
                            best_score = GREATEST(game_scores.best_score, EXCLUDED.best_score),
                            max_stage = GREATEST(game_scores.max_stage, EXCLUDED.max_stage),
                            wins_count = game_scores.wins_count + EXCLUDED.wins_count,
                            best_turns = LEAST(game_scores.best_turns, EXCLUDED.best_turns),
                            total_runs = game_scores.total_runs + 1,
                            total_damage = game_scores.total_damage + EXCLUDED.total_damage,
                            endless_best_score = GREATEST(COALESCE(game_scores.endless_best_score, 0), EXCLUDED.endless_best_score),
                            endless_best_wave = GREATEST(COALESCE(game_scores.endless_best_wave, 0), EXCLUDED.endless_best_wave),
                            updated_at = CURRENT_TIMESTAMP;
                    """, (user_id, clean_user, clean_name, s_score, s_stage, win_inc, win_turns, damage, e_score, e_wave))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка сохранения результата игры в PG: {e}")
    else:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("""
                    INSERT INTO game_scores
                        (user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage, endless_best_score, endless_best_wave, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) DO UPDATE SET
                        username = excluded.username,
                        display_name = excluded.display_name,
                        best_score = MAX(game_scores.best_score, excluded.best_score),
                        max_stage = MAX(game_scores.max_stage, excluded.max_stage),
                        wins_count = game_scores.wins_count + excluded.wins_count,
                        best_turns = MIN(game_scores.best_turns, excluded.best_turns),
                        total_runs = game_scores.total_runs + 1,
                        total_damage = game_scores.total_damage + excluded.total_damage,
                        endless_best_score = MAX(COALESCE(game_scores.endless_best_score, 0), excluded.endless_best_score),
                        endless_best_wave = MAX(COALESCE(game_scores.endless_best_wave, 0), excluded.endless_best_wave),
                        updated_at = CURRENT_TIMESTAMP;
                """, (user_id, clean_user, clean_name, s_score, s_stage, win_inc, win_turns, damage, e_score, e_wave))
                conn.commit()
        except Exception as e:
            logging.error(f"Ошибка сохранения результата игры в SQLite: {e}")

    return get_player_game_stats(user_id) or {
        "user_id": user_id,
        "username": clean_user,
        "display_name": clean_name,
        "best_score": score,
        "max_stage": stage,
        "wins_count": win_inc,
        "best_turns": win_turns,
        "total_runs": 1,
        "total_damage": damage,
    }


def get_player_game_stats(user_id: int) -> dict | None:
    query = """
        SELECT user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage
        FROM game_scores WHERE user_id = %s;
    """ if is_postgres() else """
        SELECT user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage
        FROM game_scores WHERE user_id = ?;
    """
    try:
        if is_postgres():
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (user_id,))
                    row = cur.fetchone()
        else:
            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.cursor()
                cur.execute(query, (user_id,))
                row = cur.fetchone()
        if row:
            return {
                "user_id": row[0],
                "username": row[1] or "",
                "display_name": row[2] or "Игрок",
                "best_score": row[3] or 0,
                "max_stage": row[4] or 0,
                "wins_count": row[5] or 0,
                "best_turns": row[6] if row[6] and row[6] < 9999 else None,
                "total_runs": row[7] or 0,
                "total_damage": row[8] or 0,
            }
    except Exception as e:
        logging.error(f"Ошибка чтения статистики игрока {user_id}: {e}")
    return None


def get_game_leaderboard(limit: int = 50) -> list[dict]:
    query = """
        SELECT user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage
        FROM game_scores
        ORDER BY best_score DESC, wins_count DESC, best_turns ASC, max_stage DESC, user_id ASC
        LIMIT %s;
    """ if is_postgres() else """
        SELECT user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage
        FROM game_scores
        ORDER BY best_score DESC, wins_count DESC, best_turns ASC, max_stage DESC, user_id ASC
        LIMIT ?;
    """
    rows = []
    try:
        if is_postgres():
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (limit,))
                    rows = cur.fetchall()
        else:
            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.cursor()
                cur.execute(query, (limit,))
                rows = cur.fetchall()
    except Exception as e:
        logging.error(f"Ошибка чтения рейтинга игры: {e}")

    top3_crowns = get_raid_top3_ids("vlad_husband")
    res = []
    for idx, row in enumerate(rows, 1):
        res.append({
            "rank": idx,
            "user_id": row[0],
            "username": row[1] or "",
            "display_name": row[2] or "Игрок",
            "best_score": row[3] or 0,
            "max_stage": row[4] or 0,
            "wins_count": row[5] or 0,
            "best_turns": row[6] if row[6] and row[6] < 9999 else None,
            "total_runs": row[7] or 0,
            "total_damage": row[8] or 0,
            "raid_crown": top3_crowns.get(row[0], 0),
        })
    return res


def get_endless_leaderboard(limit: int = 50) -> list[dict]:
    query = """
        SELECT user_id, username, display_name, COALESCE(endless_best_score, 0), COALESCE(endless_best_wave, 0)
        FROM game_scores
        WHERE COALESCE(endless_best_score, 0) > 0 OR COALESCE(endless_best_wave, 0) > 0
        ORDER BY endless_best_wave DESC, endless_best_score DESC, user_id ASC
        LIMIT %s;
    """ if is_postgres() else """
        SELECT user_id, username, display_name, COALESCE(endless_best_score, 0), COALESCE(endless_best_wave, 0)
        FROM game_scores
        WHERE COALESCE(endless_best_score, 0) > 0 OR COALESCE(endless_best_wave, 0) > 0
        ORDER BY endless_best_wave DESC, endless_best_score DESC, user_id ASC
        LIMIT ?;
    """
    rows = []
    try:
        if is_postgres():
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (limit,))
                    rows = cur.fetchall()
        else:
            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.cursor()
                cur.execute(query, (limit,))
                rows = cur.fetchall()
    except Exception as e:
        logging.error(f"Ошибка чтения рейтинга бесконечного режима: {e}")

    top3_crowns = get_raid_top3_ids("vlad_husband")
    res = []
    for idx, row in enumerate(rows, 1):
        res.append({
            "rank": idx,
            "user_id": row[0],
            "username": row[1] or "",
            "display_name": row[2] or "Игрок",
            "endless_best_score": row[3] or 0,
            "endless_best_wave": row[4] or 0,
            "raid_crown": top3_crowns.get(row[0], 0),
        })
    return res


def get_game_leaderboard_meta(user_id: int | None = None) -> dict:
    """Возвращает общее количество игроков и глобальное место конкретного игрока."""
    query = """
        SELECT user_id
        FROM game_scores
        ORDER BY best_score DESC, wins_count DESC, best_turns ASC, max_stage DESC, user_id ASC;
    """
    ids: list[int] = []
    try:
        if is_postgres():
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query)
                    ids = [row[0] for row in cur.fetchall()]
        else:
            with sqlite3.connect(DB_PATH) as conn:
                cur = conn.cursor()
                cur.execute(query)
                ids = [row[0] for row in cur.fetchall()]
    except Exception as e:
        logging.error(f"Ошибка чтения метаданных глобального рейтинга: {e}")

    player_rank = None
    if user_id and user_id in ids:
        player_rank = ids.index(user_id) + 1
    return {"total_players": len(ids), "player_rank": player_rank}


# --- Админ-управление базой данных игры ---

def get_game_overrides() -> dict:
    """Читает JSON-настройки баланса и режимов игры из settings."""
    raw = get_setting("game_overrides", "")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except Exception as e:
            logging.error(f"Ошибка парсинга game_overrides: {e}")
    return {}


def save_game_overrides(overrides: dict):
    """Сохраняет JSON-настройки баланса и режимов игры в settings."""
    set_setting("game_overrides", json.dumps(overrides or {}, ensure_ascii=False))


def reset_all_game_scores_keep_names() -> int:
    """Обнуляет очки и прогресс всех игроков в game_scores, сохраняя имена и ID в таблице."""
    cnt_rows = _db_run("SELECT COUNT(*) FROM game_scores;", "SELECT COUNT(*) FROM game_scores;", fetch=True)
    total = int(cnt_rows[0][0]) if cnt_rows else 0
    sql = """
        UPDATE game_scores
        SET best_score = 0,
            max_stage = 0,
            wins_count = 0,
            best_turns = 9999,
            total_runs = 0,
            total_damage = 0,
            updated_at = CURRENT_TIMESTAMP;
    """
    _db_run(sql, sql)
    return total


def admin_reset_single_player_keep_name(user_id: int) -> dict | None:
    """Обнуляет показатели одного игрока, сохраняя его имя в таблице лидеров."""
    _db_run(
        """
            UPDATE game_scores
            SET best_score = 0, max_stage = 0, wins_count = 0,
                best_turns = 9999, total_runs = 0, total_damage = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = %s;
        """,
        """
            UPDATE game_scores
            SET best_score = 0, max_stage = 0, wins_count = 0,
                best_turns = 9999, total_runs = 0, total_damage = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?;
        """,
        (user_id,),
    )
    return get_player_game_stats(user_id)


def admin_delete_game_player(user_id: int) -> bool:
    """Полностью удаляет запись игрока из таблицы game_scores."""
    before = get_player_game_stats(user_id)
    if not before:
        return False
    _db_run(
        "DELETE FROM game_scores WHERE user_id = %s;",
        "DELETE FROM game_scores WHERE user_id = ?;",
        (user_id,),
    )
    return True


_PLAYER_EDITABLE_FIELDS = {
    "display_name": ("str", 1, 120),
    "best_score": ("int", 0, 999999),
    "max_stage": ("int", 0, 8),
    "wins_count": ("int", 0, 99999),
    "best_turns": ("int", 1, 9999),
    "total_runs": ("int", 0, 99999),
    "total_damage": ("int", 0, 9999999),
}


def admin_update_player_score(user_id: int, field: str, value) -> dict | None:
    """Безопасно обновляет одно поле статистики игрока в game_scores."""
    if field not in _PLAYER_EDITABLE_FIELDS:
        raise ValueError(f"Недопустимое поле игрока: {field}")
    kind, lo, hi = _PLAYER_EDITABLE_FIELDS[field]
    if kind == "int":
        clean_val = max(lo, min(hi, int(value)))
    else:
        clean_val = str(value or "").strip()[:hi]
        if not clean_val:
            raise ValueError("Пустое имя недопустимо")

    _db_run(
        f"UPDATE game_scores SET {field} = %s, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s;",
        f"UPDATE game_scores SET {field} = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?;",
        (clean_val, user_id),
    )
    return get_player_game_stats(user_id)


def get_game_aggregate_stats() -> dict:
    """Возвращает сводную статистику по таблице game_scores."""
    rows = _db_run(
        """
            SELECT COUNT(*), COALESCE(SUM(total_runs), 0), COALESCE(SUM(wins_count), 0),
                   COALESCE(SUM(total_damage), 0), COALESCE(MAX(best_score), 0),
                   COALESCE(SUM(CASE WHEN wins_count > 0 THEN 1 ELSE 0 END), 0)
            FROM game_scores;
        """,
        """
            SELECT COUNT(*), COALESCE(SUM(total_runs), 0), COALESCE(SUM(wins_count), 0),
                   COALESCE(SUM(total_damage), 0), COALESCE(MAX(best_score), 0),
                   COALESCE(SUM(CASE WHEN wins_count > 0 THEN 1 ELSE 0 END), 0)
            FROM game_scores;
        """,
        fetch=True,
    )
    r = rows[0] if rows else (0, 0, 0, 0, 0, 0)
    stage_rows = _db_run(
        "SELECT max_stage, COUNT(*) FROM game_scores GROUP BY max_stage ORDER BY max_stage;",
        "SELECT max_stage, COUNT(*) FROM game_scores GROUP BY max_stage ORDER BY max_stage;",
        fetch=True,
    )
    return {
        "total_players": int(r[0] or 0),
        "total_runs": int(r[1] or 0),
        "total_wins": int(r[2] or 0),
        "total_damage": int(r[3] or 0),
        "top_score": int(r[4] or 0),
        "winners_count": int(r[5] or 0),
        "stage_counts": {int(sr[0] or 0): int(sr[1] or 0) for sr in stage_rows},
    }


def save_game_deck(user_id: int, deck_json: str):
    if not user_id:
        return
    save_game_run(-abs(int(user_id)), deck_json)


def get_game_deck(user_id: int) -> str | None:
    if not user_id:
        return None
    return get_game_run(-abs(int(user_id)))


def save_game_run(user_id: int, save_json: str):
    if not user_id:
        return
    _db_run(
        """
            INSERT INTO game_saves (user_id, save_json, updated_at)
            VALUES (%s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id) DO UPDATE SET
                save_json = EXCLUDED.save_json,
                updated_at = CURRENT_TIMESTAMP;
        """,
        """
            INSERT INTO game_saves (user_id, save_json, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id) DO UPDATE SET
                save_json = excluded.save_json,
                updated_at = CURRENT_TIMESTAMP;
        """,
        (int(user_id), save_json),
    )


def get_game_run(user_id: int) -> str | None:
    if not user_id:
        return None
    rows = _db_run(
        "SELECT save_json FROM game_saves WHERE user_id = %s;",
        "SELECT save_json FROM game_saves WHERE user_id = ?;",
        (int(user_id),),
        fetch=True,
    )
    return rows[0][0] if rows and rows[0] else None


def clear_game_run(user_id: int):
    if not user_id:
        return
    _db_run(
        "DELETE FROM game_saves WHERE user_id = %s;",
        "DELETE FROM game_saves WHERE user_id = ?;",
        (int(user_id),),
    )


def get_raid_event(event_id: str = "vlad_husband") -> dict:
    rows = _db_run(
        "SELECT event_id, active, title, boss_name, max_hp, current_hp FROM raid_events WHERE event_id = %s;",
        "SELECT event_id, active, title, boss_name, max_hp, current_hp FROM raid_events WHERE event_id = ?;",
        (event_id,),
        fetch=True,
    )
    if rows and rows[0]:
        r = rows[0]
        return {
            "event_id": r[0],
            "active": bool(r[1]),
            "title": r[2] or "Бывший Муж Риты",
            "boss_name": r[3] or "Владосос",
            "max_hp": int(r[4] or 500000),
            "current_hp": max(0, int(r[5] if r[5] is not None else 500000)),
        }
    return {
        "event_id": event_id,
        "active": True,
        "title": "Бывший Муж Риты",
        "boss_name": "Владосос",
        "max_hp": 500000,
        "current_hp": 500000,
    }


def update_raid_event(event_id: str = "vlad_husband", active: bool | None = None, max_hp: int | None = None, current_hp: int | None = None):
    cur = get_raid_event(event_id)
    new_active = int(cur["active"] if active is None else bool(active))
    new_max = max(1000, int(cur["max_hp"] if max_hp is None else max_hp))
    new_cur = max(0, min(new_max, int(cur["current_hp"] if current_hp is None else current_hp)))
    _db_run(
        """
            INSERT INTO raid_events (event_id, active, title, boss_name, max_hp, current_hp, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (event_id) DO UPDATE SET
                active = EXCLUDED.active,
                max_hp = EXCLUDED.max_hp,
                current_hp = EXCLUDED.current_hp,
                updated_at = CURRENT_TIMESTAMP;
        """,
        """
            INSERT INTO raid_events (event_id, active, title, boss_name, max_hp, current_hp, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (event_id) DO UPDATE SET
                active = excluded.active,
                max_hp = excluded.max_hp,
                current_hp = excluded.current_hp,
                updated_at = CURRENT_TIMESTAMP;
        """,
        (event_id, new_active, cur["title"], cur["boss_name"], new_max, new_cur),
    )


def _generate_raid_kent_order() -> list[int]:
    """Генерирует случайную последовательность из 20 кентов (4 перемешанных цикла 0..4)."""
    import random
    out: list[int] = []
    for _ in range(4):
        chunk = [0, 1, 2, 3, 4]
        random.shuffle(chunk)
        out.extend(chunk)
    return out


def _parse_raid_kent_order(raw: str | None) -> list[int]:
    if not raw:
        return []
    try:
        arr = json.loads(raw)
        if isinstance(arr, list) and len(arr) >= 19 and all(isinstance(x, int) and 0 <= x < 5 for x in arr):
            return arr
    except Exception:
        pass
    return []


_ROULETTE_BONUS_STATS = {
    "max_hp_15": ("max_hp", 15),
    "dmg_pct_20": ("dmg_pct", 0.20),
    "crit_15": ("crit", 0.15),
    "energy_1": ("energy", 1),
    "start_block_5": ("turn_block", 5),
    "vamp_2": ("lifesteal", 2),
    "poison_hit_2": ("on_hit_poison", 2),
    "ally_haste_1": ("ally_cd_reduce", 1),
    "rage_50": ("rage_mult", 0.50),
    "ult_boost_35": ("ult_mult", 0.35),
}


def _recompute_raid_bonuses(history: list[str]) -> dict:
    bonuses = {
        "max_hp": 0, "dmg_pct": 0.0, "crit": 0.0, "energy": 0, "turn_block": 0,
        "lifesteal": 0, "on_hit_poison": 0, "ally_cd_reduce": 0, "rage_mult": 0.0, "ult_mult": 0.0,
    }
    for bid in history:
        spec = _ROULETTE_BONUS_STATS.get(bid)
        if not spec:
            continue
        stat, val = spec
        if isinstance(bonuses[stat], int) and isinstance(val, int):
            bonuses[stat] += val
        else:
            bonuses[stat] = round(float(bonuses[stat]) + float(val), 4)
    return bonuses


def _normalize_raid_progress(raw_obj) -> dict:
    if isinstance(raw_obj, str):
        try:
            raw_obj = json.loads(raw_obj) if raw_obj.strip() else {}
        except Exception:
            raw_obj = {}
    if not isinstance(raw_obj, dict):
        raw_obj = {}
    hist = [str(x) for x in (raw_obj.get("roulette_history") or []) if str(x) in _ROULETTE_BONUS_STATS]
    lvls: dict[str, int] = {}
    for k, v in (raw_obj.get("card_levels") or {}).items():
        if isinstance(k, str) and k:
            try:
                lvls[k] = max(1, min(3, int(v)))
            except Exception:
                pass
    extra = [str(c) for c in (raw_obj.get("extra_cards") or []) if isinstance(c, str) and c][:40]
    seen_story: list[str] = []
    for sk in (raw_obj.get("seen_story") or []):
        if isinstance(sk, str) and sk and sk not in seen_story:
            seen_story.append(sk)
    return {
        "roulette_history": hist,
        "bonuses": _recompute_raid_bonuses(hist),
        "card_levels": lvls,
        "extra_cards": extra,
        "seen_story": seen_story[:20],
    }


def _query_raid_participant_row(event_id: str, user_id: int):
    rows = _db_run(
        """
            SELECT user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed, unlocked_pct, kent_order, raid_state_json
            FROM raid_participants WHERE event_id = %s AND user_id = %s;
        """,
        """
            SELECT user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed, unlocked_pct, kent_order, raid_state_json
            FROM raid_participants WHERE event_id = ? AND user_id = ?;
        """,
        (event_id, int(user_id)),
        fetch=True,
    )
    return rows[0] if rows and rows[0] else None


def _save_raid_state_json(event_id: str, user_id: int, progress: dict):
    _db_run(
        "UPDATE raid_participants SET raid_state_json = %s, updated_at = CURRENT_TIMESTAMP WHERE event_id = %s AND user_id = %s;",
        "UPDATE raid_participants SET raid_state_json = ?, updated_at = CURRENT_TIMESTAMP WHERE event_id = ? AND user_id = ?;",
        (json.dumps(progress, ensure_ascii=False), event_id, int(user_id)),
    )


def get_raid_participant(
    event_id: str,
    user_id: int,
    create_if_missing: bool = False,
    username: str = "",
    display_name: str = "",
) -> dict | None:
    if not user_id:
        return None
    r = _query_raid_participant_row(event_id, user_id)
    if not r:
        if not create_if_missing:
            return None
        order_json = json.dumps(_generate_raid_kent_order())
        empty_prog = json.dumps(_normalize_raid_progress({}), ensure_ascii=False)
        _db_run(
            """
                INSERT INTO raid_participants
                    (event_id, user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed, unlocked_pct, kent_order, raid_state_json, updated_at)
                VALUES (%s, %s, %s, %s, 0, 0, 0, 0, 100, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (event_id, user_id) DO NOTHING;
            """,
            """
                INSERT INTO raid_participants
                    (event_id, user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed, unlocked_pct, kent_order, raid_state_json, updated_at)
                VALUES (?, ?, ?, ?, 0, 0, 0, 0, 100, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT (event_id, user_id) DO NOTHING;
            """,
            (event_id, int(user_id), username or "", display_name or "Игрок", order_json, empty_prog),
        )
        r = _query_raid_participant_row(event_id, user_id)
        if not r:
            return None

    kents_killed = int(r[6] or 0)
    order = _parse_raid_kent_order(r[8])
    if not order:
        order = _generate_raid_kent_order()
        order_json = json.dumps(order)
        _db_run(
            "UPDATE raid_participants SET kent_order = %s WHERE event_id = %s AND user_id = %s AND (kent_order IS NULL OR kent_order = '');",
            "UPDATE raid_participants SET kent_order = ? WHERE event_id = ? AND user_id = ? AND (kent_order IS NULL OR kent_order = '');",
            (order_json, event_id, int(user_id)),
        )

    progress = _normalize_raid_progress(r[9])
    trimmed = 0
    if len(progress["roulette_history"]) > kents_killed:
        import random
        excess = len(progress["roulette_history"]) - kents_killed
        hist = progress["roulette_history"]
        for _ in range(excess):
            hist.pop(random.randrange(len(hist)))
        progress["bonuses"] = _recompute_raid_bonuses(hist)
        _save_raid_state_json(event_id, user_id, progress)
        trimmed = excess

    return {
        "user_id": int(r[0]),
        "username": r[1] or "",
        "display_name": r[2] or "Игрок",
        "best_run_damage": int(r[3] or 0),
        "total_damage": int(r[4] or 0),
        "runs_count": int(r[5] or 0),
        "kents_killed": kents_killed,
        "unlocked_pct": int(r[7] if r[7] is not None else 100),
        "kent_order": order,
        "today_best_damage": get_raid_daily_best(event_id, user_id),
        "raid_progress": progress,
        "trimmed_roulettes": trimmed,
    }


def save_raid_progress_state(
    event_id: str,
    user_id: int,
    username: str = "",
    display_name: str = "",
    append_roulette_id: str | None = None,
    card_levels: dict | None = None,
    extra_cards: list | None = None,
    seen_story: list | None = None,
) -> dict:
    """Сохраняет баффы рулетки (строго <= kents_killed), уровни карт и добавленные карты в ивенте."""
    p = get_raid_participant(event_id, user_id, create_if_missing=True, username=username, display_name=display_name)
    prog = _normalize_raid_progress(p["raid_progress"] if p else {})
    kents_killed = p["kents_killed"] if p else 0
    hist = prog["roulette_history"]

    if append_roulette_id and append_roulette_id in _ROULETTE_BONUS_STATS:
        if len(hist) < kents_killed:
            hist.append(append_roulette_id)
    if len(hist) > kents_killed:
        import random
        while len(hist) > kents_killed:
            hist.pop(random.randrange(len(hist)))

    if isinstance(card_levels, dict):
        merged_lvls = dict(prog["card_levels"])
        for k, v in card_levels.items():
            if isinstance(k, str) and k:
                try:
                    nv = max(1, min(3, int(v)))
                    merged_lvls[k] = max(merged_lvls.get(k, 1), nv)
                except Exception:
                    pass
        prog["card_levels"] = merged_lvls

    if isinstance(extra_cards, list):
        merged_extra = list(prog["extra_cards"])
        seen_counts: dict[str, int] = {}
        for cid in merged_extra:
            seen_counts[cid] = seen_counts.get(cid, 0) + 1
        new_counts: dict[str, int] = {}
        for cid in extra_cards:
            if isinstance(cid, str) and cid:
                new_counts[cid] = new_counts.get(cid, 0) + 1
        for cid, cnt in new_counts.items():
            need = cnt - seen_counts.get(cid, 0)
            for _ in range(max(0, need)):
                if len(merged_extra) < 40:
                    merged_extra.append(cid)
        prog["extra_cards"] = merged_extra

    if isinstance(seen_story, list):
        merged_story = list(prog.get("seen_story") or [])
        for sk in seen_story:
            if isinstance(sk, str) and sk and sk not in merged_story and len(merged_story) < 20:
                merged_story.append(sk)
        prog["seen_story"] = merged_story

    prog["bonuses"] = _recompute_raid_bonuses(hist)
    _save_raid_state_json(event_id, user_id, prog)
    return get_raid_participant(event_id, user_id, create_if_missing=False)


def _raid_today_key() -> str:
    from datetime import datetime, timezone, timedelta
    return datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d")


def get_raid_daily_best(event_id: str, user_id: int, day_key: str | None = None) -> int:
    if not user_id:
        return 0
    dk = day_key or _raid_today_key()
    rows = _db_run(
        "SELECT best_damage FROM raid_daily WHERE event_id = %s AND user_id = %s AND day_key = %s;",
        "SELECT best_damage FROM raid_daily WHERE event_id = ? AND user_id = ? AND day_key = ?;",
        (event_id, int(user_id), dk),
        fetch=True,
    )
    return int(rows[0][0] or 0) if rows and rows[0] else 0


def _get_raid_user_lock(user_id: int) -> threading.Lock:
    uid = int(user_id)
    with _RAID_LOCK_GUARD:
        lk = _RAID_USER_LOCKS.get(uid)
        if lk is None:
            if len(_RAID_USER_LOCKS) > 2000:
                _RAID_USER_LOCKS.clear()
            lk = threading.Lock()
            _RAID_USER_LOCKS[uid] = lk
        return lk


def sync_raid_damage(
    event_id: str,
    user_id: int,
    username: str,
    display_name: str,
    run_damage: int,
    kents_killed: int = 0,
    unlocked_pct: int = 100,
    run_finished: bool = False,
    day_key: str | None = None,
    card_levels: dict | None = None,
    extra_cards: list | None = None,
) -> dict:
    run_damage = max(0, int(run_damage or 0))
    kents_killed = max(0, min(19, int(kents_killed or 0)))
    dk = day_key or _raid_today_key()
    with _get_raid_user_lock(user_id):
        ev = get_raid_event(event_id)
        prev = get_raid_participant(event_id, user_id, create_if_missing=False)
        prev_daily = get_raid_daily_best(event_id, user_id, dk)
        delta = max(0, run_damage - prev_daily)
        new_daily = max(prev_daily, run_damage)
        prev_best = prev["best_run_damage"] if prev else 0
        new_best = max(prev_best, run_damage)
        new_total = (prev["total_damage"] if prev else 0) + delta
        new_runs = (prev["runs_count"] if prev else 0) + (1 if run_finished else 0)
        new_kents = max((prev["kents_killed"] if prev else 0), kents_killed)
        new_unlocked = max(0, 100 - new_kents * 5)
        order_list = (prev.get("kent_order") if prev else None) or _generate_raid_kent_order()
        order_json = json.dumps(order_list)
        prev_prog = json.dumps((prev.get("raid_progress") if prev else _normalize_raid_progress({})), ensure_ascii=False)

        if new_daily > prev_daily:
            _db_run(
                """
                    INSERT INTO raid_daily (event_id, user_id, day_key, best_damage, updated_at)
                    VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT (event_id, user_id, day_key) DO UPDATE SET
                        best_damage = GREATEST(raid_daily.best_damage, EXCLUDED.best_damage),
                        updated_at = CURRENT_TIMESTAMP;
                """,
                """
                    INSERT INTO raid_daily (event_id, user_id, day_key, best_damage, updated_at)
                    VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT (event_id, user_id, day_key) DO UPDATE SET
                        best_damage = MAX(raid_daily.best_damage, excluded.best_damage),
                        updated_at = CURRENT_TIMESTAMP;
                """,
                (event_id, int(user_id), dk, new_daily),
            )

        _db_run(
            """
                INSERT INTO raid_participants
                    (event_id, user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed, unlocked_pct, kent_order, raid_state_json, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (event_id, user_id) DO UPDATE SET
                    username = COALESCE(NULLIF(EXCLUDED.username, ''), raid_participants.username),
                    display_name = COALESCE(NULLIF(EXCLUDED.display_name, ''), raid_participants.display_name),
                    best_run_damage = GREATEST(raid_participants.best_run_damage, EXCLUDED.best_run_damage),
                    total_damage = raid_participants.total_damage + %s,
                    runs_count = raid_participants.runs_count + %s,
                    kents_killed = GREATEST(raid_participants.kents_killed, EXCLUDED.kents_killed),
                    unlocked_pct = LEAST(raid_participants.unlocked_pct, EXCLUDED.unlocked_pct),
                    kent_order = COALESCE(NULLIF(raid_participants.kent_order, ''), EXCLUDED.kent_order),
                    raid_state_json = COALESCE(NULLIF(raid_participants.raid_state_json, ''), EXCLUDED.raid_state_json),
                    updated_at = CURRENT_TIMESTAMP;
            """,
            """
                INSERT INTO raid_participants
                    (event_id, user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed, unlocked_pct, kent_order, raid_state_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT (event_id, user_id) DO UPDATE SET
                    username = COALESCE(NULLIF(excluded.username, ''), raid_participants.username),
                    display_name = COALESCE(NULLIF(excluded.display_name, ''), raid_participants.display_name),
                    best_run_damage = MAX(raid_participants.best_run_damage, excluded.best_run_damage),
                    total_damage = raid_participants.total_damage + ?,
                    runs_count = raid_participants.runs_count + ?,
                    kents_killed = MAX(raid_participants.kents_killed, excluded.kents_killed),
                    unlocked_pct = MIN(raid_participants.unlocked_pct, excluded.unlocked_pct),
                    kent_order = COALESCE(NULLIF(raid_participants.kent_order, ''), excluded.kent_order),
                    raid_state_json = COALESCE(NULLIF(raid_participants.raid_state_json, ''), excluded.raid_state_json),
                    updated_at = CURRENT_TIMESTAMP;
            """,
            (
                event_id, int(user_id), username or "", display_name or "Игрок",
                new_best, new_total, new_runs, new_kents, new_unlocked, order_json, prev_prog,
                delta, 1 if run_finished else 0,
            ),
        )

        if delta > 0 and ev["active"]:
            _db_run(
                "UPDATE raid_events SET current_hp = GREATEST(0, current_hp - %s), updated_at = CURRENT_TIMESTAMP WHERE event_id = %s AND active = 1;",
                "UPDATE raid_events SET current_hp = MAX(0, current_hp - ?), updated_at = CURRENT_TIMESTAMP WHERE event_id = ? AND active = 1;",
                (delta, event_id),
            )
            ev = get_raid_event(event_id)

        if card_levels is not None or extra_cards is not None:
            participant = save_raid_progress_state(
                event_id, user_id, username=username, display_name=display_name,
                card_levels=card_levels, extra_cards=extra_cards,
            )
        else:
            participant = get_raid_participant(event_id, user_id, create_if_missing=False)
        return {
            "event": ev,
            "best_run_damage": new_best,
            "today_best_damage": new_daily,
            "total_damage": new_total,
            "delta": delta,
            "kents_killed": new_kents,
            "unlocked_pct": new_unlocked,
            "participant": participant,
        }


def get_raid_leaderboard(event_id: str = "vlad_husband", limit: int = 50) -> list[dict]:
    rows = _db_run(
        """
            SELECT user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed
            FROM raid_participants
            WHERE event_id = %s AND total_damage > 0
            ORDER BY total_damage DESC, best_run_damage DESC, kents_killed DESC, user_id ASC
            LIMIT %s;
        """,
        """
            SELECT user_id, username, display_name, best_run_damage, total_damage, runs_count, kents_killed
            FROM raid_participants
            WHERE event_id = ? AND total_damage > 0
            ORDER BY total_damage DESC, best_run_damage DESC, kents_killed DESC, user_id ASC
            LIMIT ?;
        """,
        (event_id, int(limit)),
        fetch=True,
    ) or []
    return [
        {
            "rank": idx,
            "user_id": int(r[0]),
            "username": r[1] or "",
            "display_name": r[2] or "Игрок",
            "best_run_damage": int(r[3] or 0),
            "total_damage": int(r[4] or 0),
            "runs_count": int(r[5] or 0),
            "kents_killed": int(r[6] or 0),
        }
        for idx, r in enumerate(rows, 1)
    ]


def get_raid_top3_ids(event_id: str = "vlad_husband") -> dict[int, int]:
    rows = _db_run(
        """
            SELECT user_id FROM raid_participants
            WHERE event_id = %s AND total_damage > 0
            ORDER BY total_damage DESC, best_run_damage DESC, kents_killed DESC, user_id ASC
            LIMIT 3;
        """,
        """
            SELECT user_id FROM raid_participants
            WHERE event_id = ? AND total_damage > 0
            ORDER BY total_damage DESC, best_run_damage DESC, kents_killed DESC, user_id ASC
            LIMIT 3;
        """,
        (event_id,),
        fetch=True,
    ) or []
    return {int(r[0]): idx for idx, r in enumerate(rows, 1)}


def reset_raid_event(event_id: str = "vlad_husband"):
    ev = get_raid_event(event_id)
    update_raid_event(event_id, current_hp=ev["max_hp"])
    _db_run(
        "DELETE FROM raid_participants WHERE event_id = %s;",
        "DELETE FROM raid_participants WHERE event_id = ?;",
        (event_id,),
    )
    _db_run(
        "DELETE FROM raid_daily WHERE event_id = %s;",
        "DELETE FROM raid_daily WHERE event_id = ?;",
        (event_id,),
    )


def admin_set_raid_participant_damage(event_id: str, user_id: int, best_run_damage: int):
    best_run_damage = max(0, int(best_run_damage))
    _db_run(
        "UPDATE raid_participants SET best_run_damage = %s, updated_at = CURRENT_TIMESTAMP WHERE event_id = %s AND user_id = %s;",
        "UPDATE raid_participants SET best_run_damage = ?, updated_at = CURRENT_TIMESTAMP WHERE event_id = ? AND user_id = ?;",
        (best_run_damage, event_id, int(user_id)),
    )
