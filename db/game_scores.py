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

from .bot_admin import get_setting, set_setting
from .events import get_raid_top3_ids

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
    stage = max(0, min(12, int(stage)))
    turns = max(1, int(turns))
    damage = max(0, int(damage))
    is_endless = (mode == "endless")
    e_score = score if is_endless else 0
    e_wave = max(0, int(endless_wave)) if is_endless else 0
    s_score = 0 if is_endless else score
    s_stage = 0 if is_endless else stage
    win_inc = 0 if is_endless else (1 if won else 0)
    win_turns = turns if (won and not is_endless) else 9999

    try:
        _db_run(
            """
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
            """,
            """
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
            """,
            (user_id, clean_user, clean_name, s_score, s_stage, win_inc, win_turns, damage, e_score, e_wave),
        )
    except Exception as e:
        logging.error(f"Ошибка сохранения результата игры в БД: {e}")

    return get_player_game_stats(user_id) or {
        "user_id": user_id,
        "username": clean_user,
        "display_name": clean_name,
        "best_score": s_score,
        "max_stage": s_stage,
        "wins_count": win_inc,
        "best_turns": win_turns if win_turns < 9999 else None,
        "total_runs": 1,
        "total_damage": damage,
        "endless_best_score": e_score,
        "endless_best_wave": e_wave,
    }


def get_player_game_stats(user_id: int) -> dict | None:
    try:
        rows = _db_run(
            """
                SELECT user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage,
                       COALESCE(endless_best_score, 0), COALESCE(endless_best_wave, 0)
                FROM game_scores WHERE user_id = %s;
            """,
            """
                SELECT user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage,
                       COALESCE(endless_best_score, 0), COALESCE(endless_best_wave, 0)
                FROM game_scores WHERE user_id = ?;
            """,
            (user_id,),
            fetch=True,
        )
        if rows:
            row = rows[0]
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
                "endless_best_score": row[9] or 0,
                "endless_best_wave": row[10] or 0,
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
            with _sqlite_connect() as conn:
                cur = conn.cursor()
                cur.execute(query, (limit,))
                rows = cur.fetchall()
    except Exception as e:
        logging.error(f"Ошибка чтения рейтинга игры: {e}")

    from db.raid import get_active_event_id
    top3_crowns = get_raid_top3_ids(get_active_event_id())
    hidden_uids, hidden_unames = get_hidden_leaderboard_sets()
    res = []
    for row in rows:
        uid = row[0]
        uname = str(row[1] or "").strip().lstrip("@").lower()
        if uid in hidden_uids or (uname and uname in hidden_unames):
            continue
        res.append({
            "rank": len(res) + 1,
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


def get_hidden_leaderboard_sets() -> tuple[set[int], set[str]]:
    import json as _json
    from db.settings import get_setting
    raw = get_setting("hidden_leaderboard_users", "") or ""
    uids: set[int] = set()
    unames: set[str] = {"sofia_z378"}
    try:
        data = _json.loads(raw) if raw else {}
        if isinstance(data, dict):
            for x in data.get("uids") or []:
                if str(x).isdigit():
                    uids.add(int(x))
            for x in data.get("unames") or []:
                u = str(x or "").strip().lstrip("@").lower()
                if u:
                    unames.add(u)
            for x in data.get("unhidden_unames") or []:
                unames.discard(str(x or "").strip().lstrip("@").lower())
    except Exception:
        pass
    return uids, unames


def is_hidden_from_leaderboard(uid: int | None = None, username: str = "") -> bool:
    uids, unames = get_hidden_leaderboard_sets()
    if uid is not None and int(uid) in uids:
        return True
    u = str(username or "").strip().lstrip("@").lower()
    return bool(u and u in unames)


def toggle_hidden_from_leaderboard(uid: int, username: str = "") -> bool:
    import json as _json
    from db.settings import get_setting, set_setting
    raw = get_setting("hidden_leaderboard_users", "") or ""
    try:
        data = _json.loads(raw) if raw else {}
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    uids = {int(x) for x in (data.get("uids") or []) if str(x).isdigit()}
    unames = {str(x).strip().lstrip("@").lower() for x in (data.get("unames") or ["sofia_z378"]) if x}
    unhidden = {str(x).strip().lstrip("@").lower() for x in (data.get("unhidden_unames") or []) if x}
    uname = str(username or "").strip().lstrip("@").lower()
    currently_hidden = (int(uid) in uids) or (uname and uname in unames and uname not in unhidden)
    if currently_hidden:
        uids.discard(int(uid))
        if uname:
            unames.discard(uname)
            unhidden.add(uname)
        new_state = False
    else:
        uids.add(int(uid))
        if uname:
            unames.add(uname)
            unhidden.discard(uname)
        new_state = True
    set_setting("hidden_leaderboard_users", _json.dumps({
        "uids": sorted(uids),
        "unames": sorted(unames),
        "unhidden_unames": sorted(unhidden),
    }))
    return new_state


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
            with _sqlite_connect() as conn:
                cur = conn.cursor()
                cur.execute(query, (limit,))
                rows = cur.fetchall()
    except Exception as e:
        logging.error(f"Ошибка чтения рейтинга бесконечного режима: {e}")

    from db.raid import get_active_event_id
    top3_crowns = get_raid_top3_ids(get_active_event_id())
    hidden_uids, hidden_unames = get_hidden_leaderboard_sets()
    res = []
    for row in rows:
        uid = row[0]
        uname = str(row[1] or "").strip().lstrip("@").lower()
        if uid in hidden_uids or (uname and uname in hidden_unames):
            continue
        res.append({
            "rank": len(res) + 1,
            "user_id": row[0],
            "username": row[1] or "",
            "display_name": row[2] or "Игрок",
            "endless_best_score": row[3] or 0,
            "endless_best_wave": row[4] or 0,
            "raid_crown": top3_crowns.get(row[0], 0),
        })
    return res


def get_game_leaderboard_meta(user_id: int | None = None) -> dict:
    """Возвращает общее количество игроков и глобальное место конкретного игрока (через SQL COUNT)."""
    total_players = 0
    player_rank = None
    try:
        cnt_rows = _db_run("SELECT COUNT(*) FROM game_scores;", "SELECT COUNT(*) FROM game_scores;", fetch=True)
        total_players = int(cnt_rows[0][0]) if cnt_rows else 0
        if user_id:
            me_rows = _db_run(
                "SELECT best_score, wins_count, best_turns, max_stage FROM game_scores WHERE user_id = %s;",
                "SELECT best_score, wins_count, best_turns, max_stage FROM game_scores WHERE user_id = ?;",
                (int(user_id),),
                fetch=True,
            )
            if me_rows:
                bs, wc, bt, ms = me_rows[0]
                ahead_sql = """
                    SELECT COUNT(*) FROM game_scores
                    WHERE (
                        best_score > {p}
                        OR (best_score = {p} AND wins_count > {p})
                        OR (best_score = {p} AND wins_count = {p} AND best_turns < {p})
                        OR (best_score = {p} AND wins_count = {p} AND best_turns = {p} AND max_stage > {p})
                        OR (best_score = {p} AND wins_count = {p} AND best_turns = {p} AND max_stage = {p} AND user_id < {p})
                    );
                """
                params = (bs, bs, wc, bs, wc, bt, bs, wc, bt, ms, bs, wc, bt, ms, int(user_id))
                ahead_rows = _db_run(
                    ahead_sql.format(p="%s"),
                    ahead_sql.format(p="?"),
                    params,
                    fetch=True,
                )
                player_rank = (int(ahead_rows[0][0]) if ahead_rows else 0) + 1
    except Exception as e:
        logging.error(f"Ошибка чтения метаданных глобального рейтинга: {e}")

    return {"total_players": total_players, "player_rank": player_rank}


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
            endless_best_score = 0,
            endless_best_wave = 0,
            updated_at = CURRENT_TIMESTAMP;
    """
    _db_run(sql, sql)
    return total


# Мета-таблицы полного сброса (фиксированный whitelist, без пользовательского ввода).
# Рейд-таблицы сюда НЕ входят: их чистит reset_raid_event, чтобы соло-награды
# не выдавались повторно (completions_count — барьер повторной выплаты).
_PLAYER_META_WIPE_TABLES = (
    "player_meta", "player_talents", "player_cards", "player_allies",
    "player_achievements", "player_gacha_pity", "player_daily_shop",
    "player_decks", "game_saves",
)


def reset_all_player_progress_keep_names() -> int:
    """Полный сброс прогресса ВСЕХ игроков с сохранением имён в таблице лидеров.

    Обнуляет: очки, этапы, победы, забеги, урон, рекорды бесконечного режима
    (game_scores) и удаляет мета-прогресс: уровень, XP, Тугрики, SP/AP,
    открытых героев, карты, подруг, косметику, достижения, пити, ежедневный
    магазин, колоды и внутриигровые сейвы. Мета-профили пересоздаются с нуля
    при следующем входе игрока. Возвращает число затронутых игроков.
    """
    total = reset_all_game_scores_keep_names()
    for tbl in _PLAYER_META_WIPE_TABLES:
        _db_run(f"DELETE FROM {tbl};", f"DELETE FROM {tbl};")
    return total


def admin_reset_single_player_keep_name(user_id: int) -> dict | None:
    """Обнуляет показатели одного игрока, сохраняя его имя в таблице лидеров."""
    _db_run(
        """
            UPDATE game_scores
            SET best_score = 0, max_stage = 0, wins_count = 0,
                best_turns = 9999, total_runs = 0, total_damage = 0,
                endless_best_score = 0, endless_best_wave = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = %s;
        """,
        """
            UPDATE game_scores
            SET best_score = 0, max_stage = 0, wins_count = 0,
                best_turns = 9999, total_runs = 0, total_damage = 0,
                endless_best_score = 0, endless_best_wave = 0,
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
    "max_stage": ("int", 0, 12),
    "wins_count": ("int", 0, 99999),
    "best_turns": ("int", 1, 9999),
    "total_runs": ("int", 0, 99999),
    "total_damage": ("int", 0, 9999999),
    "endless_best_score": ("int", 0, 9999999),
    "endless_best_wave": ("int", 0, 999),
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
                   COALESCE(SUM(CASE WHEN wins_count > 0 THEN 1 ELSE 0 END), 0),
                   COALESCE(SUM(CASE WHEN total_runs > 0 THEN 1 ELSE 0 END), 0)
            FROM game_scores;
        """,
        """
            SELECT COUNT(*), COALESCE(SUM(total_runs), 0), COALESCE(SUM(wins_count), 0),
                   COALESCE(SUM(total_damage), 0), COALESCE(MAX(best_score), 0),
                   COALESCE(SUM(CASE WHEN wins_count > 0 THEN 1 ELSE 0 END), 0),
                   COALESCE(SUM(CASE WHEN total_runs > 0 THEN 1 ELSE 0 END), 0)
            FROM game_scores;
        """,
        fetch=True,
    )
    r = rows[0] if rows else (0, 0, 0, 0, 0, 0, 0)
    stage_rows = _db_run(
        "SELECT max_stage, COUNT(*) FROM game_scores GROUP BY max_stage ORDER BY max_stage;",
        "SELECT max_stage, COUNT(*) FROM game_scores GROUP BY max_stage ORDER BY max_stage;",
        fetch=True,
    )
    endless_rows = _db_run(
        """
            SELECT COUNT(*), COALESCE(MAX(endless_best_wave), 0), COALESCE(MAX(endless_best_score), 0)
            FROM game_scores
            WHERE COALESCE(endless_best_score, 0) > 0 OR COALESCE(endless_best_wave, 0) > 0;
        """,
        """
            SELECT COUNT(*), COALESCE(MAX(endless_best_wave), 0), COALESCE(MAX(endless_best_score), 0)
            FROM game_scores
            WHERE COALESCE(endless_best_score, 0) > 0 OR COALESCE(endless_best_wave, 0) > 0;
        """,
        fetch=True,
    ) or []
    er = endless_rows[0] if endless_rows else (0, 0, 0)
    return {
        "total_players": int(r[0] or 0),
        "total_runs": int(r[1] or 0),
        "total_wins": int(r[2] or 0),
        "total_damage": int(r[3] or 0),
        "top_score": int(r[4] or 0),
        "winners_count": int(r[5] or 0),
        "active_players": int(r[6] or 0),
        "endless_players": int(er[0] or 0),
        "max_endless_wave": int(er[1] or 0),
        "top_endless_score": int(er[2] or 0),
        "stage_counts": {int(sr[0] or 0): int(sr[1] or 0) for sr in stage_rows},
    }


def save_game_deck(user_id: int, deck_json: str):
    if not user_id:
        return
    uid = abs(int(user_id))
    _db_run(
        """
            INSERT INTO player_decks (user_id, slot, deck_json, updated_at)
            VALUES (%s, 1, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id, slot) DO UPDATE SET
                deck_json = EXCLUDED.deck_json,
                updated_at = CURRENT_TIMESTAMP;
        """,
        """
            INSERT INTO player_decks (user_id, slot, deck_json, updated_at)
            VALUES (?, 1, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id, slot) DO UPDATE SET
                deck_json = excluded.deck_json,
                updated_at = CURRENT_TIMESTAMP;
        """,
        (uid, deck_json),
    )


def get_game_deck(user_id: int) -> str | None:
    if not user_id:
        return None
    uid = abs(int(user_id))
    try:
        rows = _db_run(
            "SELECT deck_json FROM player_decks WHERE user_id = %s AND slot = 1;",
            "SELECT deck_json FROM player_decks WHERE user_id = ? AND slot = 1;",
            (uid,),
            fetch=True,
        )
        if rows and rows[0] and rows[0][0] and rows[0][0] != "{}":
            return rows[0][0]
    except Exception as e:
        logging.error(f"Ошибка чтения колоды игрока {uid}: {e}")

    # Legacy decks lived in game_saves at -abs(uid); copy (don't delete) for rollback safety.
    legacy = get_game_run(-uid)
    if not legacy:
        return None
    try:
        save_game_deck(uid, legacy)
    except Exception as e:
        logging.error(f"Ошибка переноса старой колоды игрока {uid}: {e}")
    return legacy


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


