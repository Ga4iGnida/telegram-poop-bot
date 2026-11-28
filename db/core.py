import os
import sqlite3
import json
import logging
import threading
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "history.db"
_CACHE_LOCK = threading.RLock()
_SETTINGS_CACHE = {}
_PROFILES_CACHE = {}
_CHAT_MEMBERS_CACHE: dict[int, dict[int, dict]] = {}
_LOADED_MEMBER_CHATS: set[int] = set()
_PG_POOL = None
_PG_POOL_LOCK = threading.Lock()
_RAID_LOCK_GUARD = threading.Lock()
_RAID_USER_LOCKS: dict[int, threading.RLock] = {}


def _sqlite_connect() -> sqlite3.Connection:
    import sys
    facade = sys.modules.get("database")
    db_path = getattr(facade, "DB_PATH", DB_PATH) if facade is not None else DB_PATH
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.execute("PRAGMA busy_timeout=10000;")
    return conn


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
                _PG_POOL = ThreadedConnectionPool(
                    minconn=1,
                    maxconn=12,
                    dsn=url,
                    keepalives=1,
                    keepalives_idle=30,
                    keepalives_interval=10,
                    keepalives_count=5,
                )
    return _PG_POOL


@contextmanager
def get_pg_connection():
    import psycopg2
    pool = _get_pg_pool()
    conn = pool.getconn()
    try:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            try:
                pool.putconn(conn, close=True)
            except Exception:
                pass
            conn = pool.getconn()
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


_META_TABLES_DDL = [
    """
    CREATE TABLE IF NOT EXISTS player_meta (
        user_id BIGINT PRIMARY KEY,
        xp BIGINT DEFAULT 0,
        level INTEGER DEFAULT 1,
        tugriki BIGINT DEFAULT 0,
        unlocked_heroes TEXT DEFAULT '["tanya"]',
        story_cleared_tanya INTEGER DEFAULT 0,
        active_hero TEXT DEFAULT 'tanya',
        active_allies TEXT DEFAULT '["liza","rita"]',
        selected_cosmetics TEXT DEFAULT '{"frames":"frame_default","titles":"title_default","card_backs":"back_default","vfx":"vfx_default"}',
        owned_cosmetics TEXT DEFAULT '["frame_default","title_default","back_default","vfx_default"]',
        stats TEXT DEFAULT '{}',
        ascendancy_points_bonus INTEGER DEFAULT 0,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS player_cards (
        user_id BIGINT,
        card_id TEXT,
        level INTEGER DEFAULT 1,
        PRIMARY KEY (user_id, card_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS player_talents (
        user_id BIGINT PRIMARY KEY,
        unlocked_nodes TEXT DEFAULT '["origin"]',
        ascendancy_id TEXT DEFAULT '',
        ascendancy_nodes TEXT DEFAULT '[]',
        ascendancy_map TEXT DEFAULT '{}',
        reset_count INTEGER DEFAULT 0,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS player_allies (
        user_id BIGINT,
        ally_id TEXT,
        level INTEGER DEFAULT 1,
        xp INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, ally_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS player_gacha_pity (
        user_id BIGINT,
        banner_id TEXT,
        pulls_since_rare INTEGER DEFAULT 0,
        pulls_since_epic INTEGER DEFAULT 0,
        pulls_since_leg INTEGER DEFAULT 0,
        guaranteed_featured INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, banner_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS player_daily_shop (
        user_id BIGINT,
        shop_date TEXT,
        slots TEXT DEFAULT '[]',
        reroll_count INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, shop_date)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS player_achievements (
        user_id BIGINT,
        achievement_id TEXT,
        progress INTEGER DEFAULT 0,
        claimed INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, achievement_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS player_decks (
        user_id BIGINT,
        slot INTEGER DEFAULT 1,
        deck_json TEXT DEFAULT '{}',
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (user_id, slot)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS raid_solo_runs (
        user_id BIGINT,
        event_id TEXT,
        run_state TEXT DEFAULT '{}',
        completions_count INTEGER DEFAULT 0,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (user_id, event_id)
    )
    """,
]


def _raid_hall_of_fame_json(event_id: str) -> str:
    """Топ-3 участников ивента для вечной заморозки (total_damage DESC, best_run DESC, user_id ASC)."""
    rows = _db_run(
        """
            SELECT user_id, username, display_name, total_damage FROM raid_participants
            WHERE event_id = %s AND total_damage > 0
            ORDER BY total_damage DESC, best_run_damage DESC, user_id ASC LIMIT 3;
        """,
        """
            SELECT user_id, username, display_name, total_damage FROM raid_participants
            WHERE event_id = ? AND total_damage > 0
            ORDER BY total_damage DESC, best_run_damage DESC, user_id ASC LIMIT 3;
        """,
        (event_id,),
        fetch=True,
    ) or []
    return json.dumps(
        [
            {
                "rank": idx,
                "user_id": int(r[0]),
                "username": r[1] or "",
                "display_name": r[2] or "Игрок",
                "total_damage": int(r[3] or 0),
            }
            for idx, r in enumerate(rows, 1)
        ],
        ensure_ascii=False,
    )


def _migrate_raid_archive():
    """Однократная архивация Владососа с заморозкой Зала Славы.

    WHERE отсекает уже архивные строки, поэтому повторные рестарты (и админ-сбросы
    рейда) не перемораживают Top-3 заново.
    """
    sonya = _db_run(
        "SELECT 1 FROM raid_events WHERE event_id = %s;",
        "SELECT 1 FROM raid_events WHERE event_id = ?;",
        ("sonya_syphilis",),
        fetch=True,
    )
    if not sonya:
        return
    frozen = _raid_hall_of_fame_json("vlad_husband")
    _db_run(
        """
            UPDATE raid_events SET status = 'archived', active = 0,
                hall_of_fame = CASE WHEN hall_of_fame IS NULL OR hall_of_fame IN ('', '[]')
                    THEN %s ELSE hall_of_fame END,
                updated_at = CURRENT_TIMESTAMP
            WHERE event_id = %s AND (status IS NULL OR status != 'archived' OR active = 1);
        """,
        """
            UPDATE raid_events SET status = 'archived', active = 0,
                hall_of_fame = CASE WHEN hall_of_fame IS NULL OR hall_of_fame IN ('', '[]')
                    THEN ? ELSE hall_of_fame END,
                updated_at = CURRENT_TIMESTAMP
            WHERE event_id = ? AND (status IS NULL OR status != 'archived' OR active = 1);
        """,
        (frozen, "vlad_husband"),
    )
    try:
        rows = _db_run(
            "SELECT hall_of_fame FROM raid_events WHERE event_id = %s;",
            "SELECT hall_of_fame FROM raid_events WHERE event_id = ?;",
            ("vlad_husband",),
            fetch=True,
        ) or []
        hof_raw = rows[0][0] if rows and rows[0] else "[]"
        hof = json.loads(hof_raw) if isinstance(hof_raw, str) and hof_raw.strip() else []
        if hof:
            from .profiles import grant_event_rewards
            for idx, ent in enumerate(hof[:3], 1):
                if ent and ent.get("user_id"):
                    grant_event_rewards(int(ent["user_id"]), "vlad_husband", idx)
    except Exception:
        pass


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
                        CREATE INDEX IF NOT EXISTS idx_messages_user_recent
                        ON messages (username, created_at DESC, message_id DESC);
                    """)
                    cur.execute("""
                        CREATE INDEX IF NOT EXISTS idx_messages_uid_recent
                        ON messages (user_id, created_at DESC, message_id DESC);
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
                    cur.execute("ALTER TABLE raid_events ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'active';")
                    cur.execute("ALTER TABLE raid_events ADD COLUMN IF NOT EXISTS hall_of_fame TEXT DEFAULT '[]';")
                    cur.execute("ALTER TABLE raid_events ADD COLUMN IF NOT EXISTS solo_config TEXT DEFAULT '{}';")
                    cur.execute("""
                        INSERT INTO raid_events (event_id, active, title, boss_name, max_hp, current_hp)
                        VALUES ('vlad_husband', 1, 'Бывший Муж Риты', 'Владосос', 500000, 500000)
                        ON CONFLICT (event_id) DO NOTHING;
                    """)
                    cur.execute("""
                        INSERT INTO raid_events (event_id, active, title, boss_name, max_hp, current_hp)
                        VALUES ('sonya_syphilis', 1, 'Бывшая Артёма', 'Соня Сифилисная', 5000000, 5000000)
                        ON CONFLICT (event_id) DO NOTHING;
                    """)
                    cur.execute("""
                        UPDATE raid_events
                        SET max_hp = 1500000, current_hp = LEAST(1500000, current_hp + 900000)
                        WHERE event_id = 'sonya_syphilis' AND max_hp = 600000 AND current_hp > 0;
                    """)
                    cur.execute("""
                        UPDATE raid_events
                        SET max_hp = 5000000, current_hp = LEAST(5000000, current_hp + 3500000)
                        WHERE event_id = 'sonya_syphilis' AND max_hp = 1500000 AND current_hp > 0;
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS raid_daily (
                            event_id TEXT,
                            user_id BIGINT,
                            day_key TEXT,
                            best_damage INTEGER DEFAULT 0,
                            damage_sum INTEGER DEFAULT 0,
                            last_run_damage INTEGER DEFAULT 0,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            PRIMARY KEY (event_id, user_id, day_key)
                        );
                    """)
                    cur.execute("ALTER TABLE raid_daily ADD COLUMN IF NOT EXISTS damage_sum BIGINT DEFAULT 0;")
                    cur.execute("ALTER TABLE raid_daily ADD COLUMN IF NOT EXISTS last_run_damage BIGINT DEFAULT 0;")
                    cur.execute("""
                        UPDATE raid_daily SET damage_sum = best_damage, last_run_damage = best_damage
                        WHERE damage_sum = 0 AND best_damage > 0;
                    """)
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS admin_log (
                            id BIGSERIAL PRIMARY KEY,
                            ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            admin_id BIGINT,
                            admin_username VARCHAR(255),
                            action VARCHAR(64),
                            detail TEXT
                        );
                    """)
                    cur.execute("""
                        CREATE INDEX IF NOT EXISTS idx_admin_log_recent
                        ON admin_log (ts DESC);
                    """)
                    for ddl in _META_TABLES_DDL:
                        cur.execute(ddl)
                    cur.execute("ALTER TABLE player_talents ADD COLUMN IF NOT EXISTS ascendancy_map TEXT DEFAULT '{}';")
                conn.commit()
            logging.info("🐘 PostgreSQL: таблицы готовы!")
        except Exception as e:
            logging.error(f"Ошибка инициализации PostgreSQL: {e}")
    else:
        with _sqlite_connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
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
                CREATE INDEX IF NOT EXISTS idx_messages_user_recent
                ON messages (username, created_at DESC, message_id DESC)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_messages_uid_recent
                ON messages (user_id, created_at DESC, message_id DESC)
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
            re_cols = {r[1] for r in conn.execute("PRAGMA table_info(raid_events)").fetchall()}
            if "status" not in re_cols:
                conn.execute("ALTER TABLE raid_events ADD COLUMN status TEXT DEFAULT 'active'")
            if "hall_of_fame" not in re_cols:
                conn.execute("ALTER TABLE raid_events ADD COLUMN hall_of_fame TEXT DEFAULT '[]'")
            if "solo_config" not in re_cols:
                conn.execute("ALTER TABLE raid_events ADD COLUMN solo_config TEXT DEFAULT '{}'")
            conn.execute("""
                INSERT OR IGNORE INTO raid_events (event_id, active, title, boss_name, max_hp, current_hp)
                VALUES ('sonya_syphilis', 1, 'Бывшая Артёма', 'Соня Сифилисная', 5000000, 5000000)
            """)
            conn.execute("""
                UPDATE raid_events
                SET max_hp = 1500000, current_hp = MIN(1500000, current_hp + 900000)
                WHERE event_id = 'sonya_syphilis' AND max_hp = 600000 AND current_hp > 0
            """)
            conn.execute("""
                UPDATE raid_events
                SET max_hp = 5000000, current_hp = MIN(5000000, current_hp + 3500000)
                WHERE event_id = 'sonya_syphilis' AND max_hp = 1500000 AND current_hp > 0
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS raid_daily (
                    event_id TEXT,
                    user_id INTEGER,
                    day_key TEXT,
                    best_damage INTEGER DEFAULT 0,
                    damage_sum INTEGER DEFAULT 0,
                    last_run_damage INTEGER DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (event_id, user_id, day_key)
                )
            """)
            rd_cols = {r[1] for r in conn.execute("PRAGMA table_info(raid_daily)").fetchall()}
            if "damage_sum" not in rd_cols:
                conn.execute("ALTER TABLE raid_daily ADD COLUMN damage_sum INTEGER DEFAULT 0")
            if "last_run_damage" not in rd_cols:
                conn.execute("ALTER TABLE raid_daily ADD COLUMN last_run_damage INTEGER DEFAULT 0")
            conn.execute("""
                UPDATE raid_daily SET damage_sum = best_damage, last_run_damage = best_damage
                WHERE damage_sum = 0 AND best_damage > 0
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
            conn.execute("""
                CREATE TABLE IF NOT EXISTS admin_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    admin_id INTEGER,
                    admin_username TEXT,
                    action TEXT,
                    detail TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_admin_log_recent
                ON admin_log (ts DESC)
            """)
            for ddl in _META_TABLES_DDL:
                conn.execute(ddl)
            pt_cols = {r[1] for r in conn.execute("PRAGMA table_info(player_talents)").fetchall()}
            if "ascendancy_map" not in pt_cols:
                conn.execute("ALTER TABLE player_talents ADD COLUMN ascendancy_map TEXT DEFAULT '{}'")
            conn.commit()
        logging.info("📁 SQLite: таблицы готовы.")

    try:
        _migrate_raid_archive()
    except Exception as e:
        logging.error(f"Ошибка миграции архива ивентов: {e}")

    # Создаём базовые профили для Лизы (@gromovae1v) и Тани (@durman_zxz)
    from .bot_admin import get_target_profile, create_target_profile
    if not get_target_profile("gromovae1v"):
        create_target_profile("gromovae1v", triggers=PRESET_LIZA)
    if not get_target_profile("durman_zxz"):
        create_target_profile("durman_zxz", triggers=PRESET_TANYA)


def _db_run(query_pg: str, query_sqlite: str, params: tuple = (), fetch: bool = False) -> list:
    """Выполняет параметризованный запрос в PostgreSQL или SQLite."""
    pg = is_postgres()
    sql = query_pg if pg else query_sqlite
    if pg:
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchall() if fetch else []
    conn = _sqlite_connect()
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(sql, params)
            return cur.fetchall() if fetch else []
    finally:
        conn.close()


# --- Управление профилями целей ---

