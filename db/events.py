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

from .bot_admin import get_setting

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
                lvls[k] = max(1, min(10, int(v)))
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
        excess = len(progress["roulette_history"]) - kents_killed
        hist = progress["roulette_history"][:kents_killed]
        progress["roulette_history"] = hist
        progress["bonuses"] = _recompute_raid_bonuses(hist)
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
    with _get_raid_user_lock(user_id):
        p = get_raid_participant(event_id, user_id, create_if_missing=True, username=username, display_name=display_name)
        prog = _normalize_raid_progress(p["raid_progress"] if p else {})
        kents_killed = p["kents_killed"] if p else 0
        hist = prog["roulette_history"]

        if append_roulette_id and append_roulette_id in _ROULETTE_BONUS_STATS:
            if len(hist) < kents_killed:
                hist.append(append_roulette_id)
        if len(hist) > kents_killed:
            hist = hist[:kents_killed]
            prog["roulette_history"] = hist

        if isinstance(card_levels, dict):
            merged_lvls = dict(prog["card_levels"])
            for k, v in card_levels.items():
                if isinstance(k, str) and k:
                    try:
                        nv = max(1, min(10, int(v)))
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


def _get_raid_user_lock(user_id: int) -> threading.RLock:
    uid = int(user_id)
    with _RAID_LOCK_GUARD:
        lk = _RAID_USER_LOCKS.get(uid)
        if lk is None:
            if len(_RAID_USER_LOCKS) > 2000:
                for k in list(_RAID_USER_LOCKS.keys()):
                    if k == uid:
                        continue
                    candidate = _RAID_USER_LOCKS[k]
                    if candidate.acquire(blocking=False):
                        candidate.release()
                        _RAID_USER_LOCKS.pop(k, None)
                        if len(_RAID_USER_LOCKS) <= 1500:
                            break
            lk = threading.RLock()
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
        if not ev["active"]:
            return {
                "event": ev,
                "best_run_damage": prev["best_run_damage"] if prev else 0,
                "today_best_damage": prev["today_best_damage"] if prev else 0,
                "total_damage": prev["total_damage"] if prev else 0,
                "delta": 0,
                "kents_killed": prev["kents_killed"] if prev else 0,
                "unlocked_pct": prev["unlocked_pct"] if prev else 100,
                "participant": prev,
            }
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
    dmg = max(0, int(best_run_damage))
    with _get_raid_user_lock(user_id):
        _db_run(
            "UPDATE raid_participants SET best_run_damage = %s, total_damage = %s, updated_at = CURRENT_TIMESTAMP WHERE event_id = %s AND user_id = %s;",
            "UPDATE raid_participants SET best_run_damage = ?, total_damage = ?, updated_at = CURRENT_TIMESTAMP WHERE event_id = ? AND user_id = ?;",
            (dmg, dmg, event_id, int(user_id)),
        )
