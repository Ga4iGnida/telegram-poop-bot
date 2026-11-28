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

def _json_obj(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        obj = json.loads(raw) if raw else {}
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _json_list(raw) -> list:
    if isinstance(raw, list):
        return raw
    try:
        obj = json.loads(raw) if raw else []
        return obj if isinstance(obj, list) else []
    except Exception:
        return []


def get_active_event_id() -> str:
    rows = _db_run(
        "SELECT event_id FROM raid_events WHERE status = 'active' ORDER BY event_id LIMIT 1;",
        "SELECT event_id FROM raid_events WHERE status = 'active' ORDER BY event_id LIMIT 1;",
        (),
        fetch=True,
    )
    return str(rows[0][0]) if rows and rows[0] and rows[0][0] else "sonya_syphilis"


def get_raid_event(event_id: str | None = None) -> dict:
    event_id = event_id or get_active_event_id()
    rows = _db_run(
        "SELECT event_id, active, title, boss_name, max_hp, current_hp, status, hall_of_fame, solo_config FROM raid_events WHERE event_id = %s;",
        "SELECT event_id, active, title, boss_name, max_hp, current_hp, status, hall_of_fame, solo_config FROM raid_events WHERE event_id = ?;",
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
            "status": r[6] or ("active" if r[1] else "archived"),
            "hall_of_fame": _json_list(r[7]),
            "solo_config": _json_obj(r[8]),
        }
    from game_data.events import RAID_EVENTS
    cfg = RAID_EVENTS.get(event_id) or {}
    boss = cfg.get("boss") or {}
    return {
        "event_id": event_id,
        "active": True,
        "title": cfg.get("title") or "Бывший Муж Риты",
        "boss_name": boss.get("name") or "Владосос",
        "max_hp": 500000,
        "current_hp": 500000,
        "status": "active",
        "hall_of_fame": [],
        "solo_config": dict(cfg.get("solo_config") or {}),
    }


def set_event_status(event_id: str, status: str):
    """status и active пишутся вместе, чтобы хаб и легаси-код не расходились."""
    st = "active" if status == "active" else "archived"
    _db_run(
        "UPDATE raid_events SET status = %s, active = %s, updated_at = CURRENT_TIMESTAMP WHERE event_id = %s;",
        "UPDATE raid_events SET status = ?, active = ?, updated_at = CURRENT_TIMESTAMP WHERE event_id = ?;",
        (st, 1 if st == "active" else 0, event_id),
    )


def set_active_event(event_id: str) -> bool:
    """Делает указанный ивент единственным актуальным (active), остальные переводит в archived."""
    from game_data.events import RAID_EVENTS
    if event_id not in RAID_EVENTS:
        return False
    cfg = RAID_EVENTS[event_id]
    boss = cfg.get("boss") or {}
    title = cfg.get("title") or event_id
    boss_name = boss.get("name") or title
    default_hp = 5000000 if event_id == "sonya_syphilis" else 500000
    _db_run(
        "UPDATE raid_events SET status = 'archived', active = 0, updated_at = CURRENT_TIMESTAMP WHERE event_id != %s;",
        "UPDATE raid_events SET status = 'archived', active = 0, updated_at = CURRENT_TIMESTAMP WHERE event_id != ?;",
        (event_id,),
    )
    _db_run(
        """
            INSERT INTO raid_events (event_id, active, status, title, boss_name, max_hp, current_hp, updated_at)
            VALUES (%s, 1, 'active', %s, %s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (event_id) DO UPDATE SET
                active = 1,
                status = 'active',
                updated_at = CURRENT_TIMESTAMP;
        """,
        """
            INSERT INTO raid_events (event_id, active, status, title, boss_name, max_hp, current_hp, updated_at)
            VALUES (?, 1, 'active', ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (event_id) DO UPDATE SET
                active = 1,
                status = 'active',
                updated_at = CURRENT_TIMESTAMP;
        """,
        (event_id, title, boss_name, default_hp, default_hp),
    )
    return True


def get_event_solo_stats(event_id: str | None = None) -> dict:
    """Сводка по соло-прохождениям ивента (raid_solo_runs)."""
    event_id = event_id or get_active_event_id()
    rows = _db_run(
        "SELECT COUNT(*), COALESCE(SUM(completions_count), 0) FROM raid_solo_runs WHERE event_id = %s;",
        "SELECT COUNT(*), COALESCE(SUM(completions_count), 0) FROM raid_solo_runs WHERE event_id = ?;",
        (event_id,),
        fetch=True,
    ) or []
    r = rows[0] if rows else (0, 0)
    return {
        "players": int(r[0] or 0),
        "completions": int(r[1] or 0),
    }


def update_raid_event(event_id: str | None = None, active: bool | None = None, max_hp: int | None = None, current_hp: int | None = None):
    event_id = event_id or get_active_event_id()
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


def _raid_kent_count(event_id: str) -> int:
    """Число приспешников ивента из статик-конфига (Владосос 5, Соня 4)."""
    from game_data.events import RAID_EVENTS
    cfg = RAID_EVENTS.get(event_id) or {}
    return max(1, len(cfg.get("kents") or [])) if cfg else 5


def _generate_raid_kent_order(event_id: str | None = None) -> list[int]:
    """4 перемешанных цикла 0..kent_count-1 (Влад: 20 записей, Соня: 16)."""
    import random
    n = _raid_kent_count(event_id or get_active_event_id())
    out: list[int] = []
    for _ in range(4):
        chunk = list(range(n))
        random.shuffle(chunk)
        out.extend(chunk)
    return out


def _parse_raid_kent_order(raw: str | None, event_id: str | None = None) -> list[int]:
    if not raw:
        return []
    n = _raid_kent_count(event_id or get_active_event_id())
    # Владовы легаси-строки могли быть на 1 запись короче полного круга (19 из 20).
    min_len = 4 * n - 1 if n >= 5 else 4 * n
    try:
        arr = json.loads(raw)
        if isinstance(arr, list) and len(arr) >= min_len and all(isinstance(x, int) and 0 <= x < n for x in arr):
            return arr
    except Exception:
        pass
    return []


def _raid_kent_limit(event_id: str | None = None) -> int:
    """Максимум засчитанных кентов: легаси-потолок 19 для Влада, 2*kent_count+9 для остальных."""
    n = _raid_kent_count(event_id or get_active_event_id())
    return 19 if n == 5 else 2 * n + 9


def _raid_unlock_step(event_id: str | None = None) -> int:
    """Шаг прогресс-бара в %%: Соня 100/4 = 25, Владосос сохраняет легаси 5% за кента."""
    n = _raid_kent_count(event_id or get_active_event_id())
    return 5 if n == 5 else 100 // n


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

# Капы рулетки (Патч 2.1, реш. 14): античит считает бонусы только из истории, JSON игнорируется.
_ROULETTE_INT_STATS = {"max_hp", "energy", "turn_block", "lifesteal", "on_hit_poison", "ally_cd_reduce"}
_ROULETTE_CAPS = {"crit": 0.60, "turn_block": 200}


def _recompute_raid_bonuses(history: list[str]) -> dict:
    """Повтор одного бонуса даёт ×0.5 от предыдущего прироста; крит и щит сверху капятся."""
    bonuses = {
        "max_hp": 0.0, "dmg_pct": 0.0, "crit": 0.0, "energy": 0.0, "turn_block": 0.0,
        "lifesteal": 0.0, "on_hit_poison": 0.0, "ally_cd_reduce": 0.0, "rage_mult": 0.0, "ult_mult": 0.0,
    }
    repeats: dict[str, int] = {}
    for bid in history:
        spec = _ROULETTE_BONUS_STATS.get(bid)
        if not spec:
            continue
        stat, val = spec
        n = repeats.get(bid, 0)
        repeats[bid] = n + 1
        bonuses[stat] = float(bonuses[stat]) + float(val) * (0.5 ** n)
    for stat in _ROULETTE_INT_STATS:
        bonuses[stat] = int(bonuses[stat] + 0.5)
    for stat, cap in _ROULETTE_CAPS.items():
        bonuses[stat] = min(bonuses[stat], cap)
    for stat in ("dmg_pct", "crit", "rage_mult", "ult_mult"):
        bonuses[stat] = round(float(bonuses[stat]), 4)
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
    event_id: str | None = None,
    user_id: int = 0,
    create_if_missing: bool = False,
    username: str = "",
    display_name: str = "",
) -> dict | None:
    event_id = event_id or get_active_event_id()
    if not user_id:
        return None
    r = _query_raid_participant_row(event_id, user_id)
    if not r:
        if not create_if_missing:
            return None
        order_json = json.dumps(_generate_raid_kent_order(event_id))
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
    order = _parse_raid_kent_order(r[8], event_id)
    if not order:
        order = _generate_raid_kent_order(event_id)
        order_json = json.dumps(order)
        _db_run(
            "UPDATE raid_participants SET kent_order = %s WHERE event_id = %s AND user_id = %s AND (kent_order IS NULL OR kent_order = '');",
            "UPDATE raid_participants SET kent_order = ? WHERE event_id = ? AND user_id = ? AND (kent_order IS NULL OR kent_order = '');",
            (order_json, event_id, int(user_id)),
        )

    progress = _normalize_raid_progress(r[9])
    daily = get_raid_daily_stats(event_id, user_id)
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
        "today_best_damage": daily["best_damage"],
        "today_damage": daily["damage_sum"],
        "today_contribution": raid_pool_contribution(daily["damage_sum"]),
        "raid_progress": progress,
        "trimmed_roulettes": trimmed,
    }


def save_raid_progress_state(
    event_id: str | None = None,
    user_id: int = 0,
    username: str = "",
    display_name: str = "",
    append_roulette_id: str | None = None,
    card_levels: dict | None = None,
    extra_cards: list | None = None,
    seen_story: list | None = None,
) -> dict:
    """Сохраняет баффы рулетки (строго <= kents_killed), уровни карт и добавленные карты в ивенте."""
    event_id = event_id or get_active_event_id()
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


# Дневной вклад в пул: min(D, 150к) + 0.05×(D−150к), D — суммарный урон за день (UTC+7).
RAID_DAILY_CAP = 150_000
RAID_DAILY_OVERFLOW_RATE = 0.05


def raid_pool_contribution(total_damage: int) -> int:
    d = max(0, int(total_damage or 0))
    capped = min(d, RAID_DAILY_CAP) + RAID_DAILY_OVERFLOW_RATE * max(0, d - RAID_DAILY_CAP)
    return int(capped + 0.5)


def get_raid_daily_stats(event_id: str | None = None, user_id: int = 0, day_key: str | None = None) -> dict:
    event_id = event_id or get_active_event_id()
    dk = day_key or _raid_today_key()
    if not user_id:
        return {"best_damage": 0, "damage_sum": 0, "last_run_damage": 0}
    rows = _db_run(
        "SELECT best_damage, damage_sum, last_run_damage FROM raid_daily WHERE event_id = %s AND user_id = %s AND day_key = %s;",
        "SELECT best_damage, damage_sum, last_run_damage FROM raid_daily WHERE event_id = ? AND user_id = ? AND day_key = ?;",
        (event_id, int(user_id), dk),
        fetch=True,
    )
    if not rows or not rows[0]:
        return {"best_damage": 0, "damage_sum": 0, "last_run_damage": 0}
    return {
        "best_damage": int(rows[0][0] or 0),
        "damage_sum": int(rows[0][1] or 0),
        "last_run_damage": int(rows[0][2] or 0),
    }


def get_raid_daily_best(event_id: str | None = None, user_id: int = 0, day_key: str | None = None) -> int:
    return get_raid_daily_stats(event_id, user_id, day_key)["best_damage"]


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


def _freeze_hall_of_fame(event_id: str):
    """Морозит Top-3 и уводит ивент в архив; WHERE не даёт перезаписать уже замороженный Зал Славы."""
    from .core import _raid_hall_of_fame_json
    frozen = _raid_hall_of_fame_json(event_id)
    _db_run(
        """
            UPDATE raid_events SET status = 'archived', active = 0, hall_of_fame = %s, updated_at = CURRENT_TIMESTAMP
            WHERE event_id = %s AND active = 1 AND (hall_of_fame IS NULL OR hall_of_fame IN ('', '[]'));
        """,
        """
            UPDATE raid_events SET status = 'archived', active = 0, hall_of_fame = ?, updated_at = CURRENT_TIMESTAMP
            WHERE event_id = ? AND active = 1 AND (hall_of_fame IS NULL OR hall_of_fame IN ('', '[]'));
        """,
        (frozen, event_id),
    )
    try:
        from .profiles import grant_event_rewards
        for idx, ent in enumerate(json.loads(frozen or "[]")[:3], 1):
            if ent and ent.get("user_id"):
                grant_event_rewards(int(ent["user_id"]), event_id, idx)
    except Exception:
        pass


def sync_raid_damage(
    event_id: str | None = None,
    user_id: int = 0,
    username: str = "",
    display_name: str = "",
    run_damage: int = 0,
    kents_killed: int = 0,
    unlocked_pct: int = 100,
    run_finished: bool = False,
    day_key: str | None = None,
    card_levels: dict | None = None,
    extra_cards: list | None = None,
) -> dict:
    event_id = event_id or get_active_event_id()
    run_damage = max(0, int(run_damage or 0))
    kents_killed = max(0, min(_raid_kent_limit(event_id), int(kents_killed or 0)))
    dk = day_key or _raid_today_key()
    with _get_raid_user_lock(user_id):
        ev = get_raid_event(event_id)
        prev = get_raid_participant(event_id, user_id, create_if_missing=False)
        if not ev["active"]:
            return {
                "event": ev,
                "best_run_damage": prev["best_run_damage"] if prev else 0,
                "today_best_damage": prev["today_best_damage"] if prev else 0,
                "today_damage": prev["today_damage"] if prev else 0,
                "today_contribution": prev["today_contribution"] if prev else 0,
                "total_damage": prev["total_damage"] if prev else 0,
                "delta": 0,
                "kents_killed": prev["kents_killed"] if prev else 0,
                "unlocked_pct": prev["unlocked_pct"] if prev else 100,
                "participant": prev,
            }
        prev_daily_stats = get_raid_daily_stats(event_id, user_id, dk)
        prev_daily = prev_daily_stats["best_damage"]
        prev_sum = prev_daily_stats["damage_sum"]
        prev_report = prev_daily_stats["last_run_damage"]
        # Клиент шлёт кумулятив текущего захода: рост — продолжение захода,
        # уменьшение — новый заход (иначе перепроходы в тот же день не давали бы вклада).
        run_inc = run_damage - prev_report if run_damage >= prev_report else run_damage
        run_inc = max(0, run_inc)
        new_sum = prev_sum + run_inc
        delta = raid_pool_contribution(new_sum) - raid_pool_contribution(prev_sum)
        new_daily = max(prev_daily, run_damage)
        prev_best = prev["best_run_damage"] if prev else 0
        new_best = max(prev_best, run_damage)
        new_total = (prev["total_damage"] if prev else 0) + delta
        new_runs = (prev["runs_count"] if prev else 0) + (1 if run_finished else 0)
        new_kents = max((prev["kents_killed"] if prev else 0), kents_killed)
        new_unlocked = max(0, 100 - new_kents * _raid_unlock_step(event_id))
        order_list = (prev.get("kent_order") if prev else None) or _generate_raid_kent_order(event_id)
        order_json = json.dumps(order_list)
        prev_prog = json.dumps((prev.get("raid_progress") if prev else _normalize_raid_progress({})), ensure_ascii=False)

        _db_run(
            """
                INSERT INTO raid_daily (event_id, user_id, day_key, best_damage, damage_sum, last_run_damage, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (event_id, user_id, day_key) DO UPDATE SET
                    best_damage = GREATEST(raid_daily.best_damage, EXCLUDED.best_damage),
                    damage_sum = EXCLUDED.damage_sum,
                    last_run_damage = EXCLUDED.last_run_damage,
                    updated_at = CURRENT_TIMESTAMP;
            """,
            """
                INSERT INTO raid_daily (event_id, user_id, day_key, best_damage, damage_sum, last_run_damage, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT (event_id, user_id, day_key) DO UPDATE SET
                    best_damage = MAX(raid_daily.best_damage, excluded.best_damage),
                    damage_sum = excluded.damage_sum,
                    last_run_damage = excluded.last_run_damage,
                    updated_at = CURRENT_TIMESTAMP;
            """,
            (event_id, int(user_id), dk, new_daily, new_sum, run_damage),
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
            if ev["current_hp"] <= 0 and ev["status"] == "active" and not ev["hall_of_fame"]:
                _freeze_hall_of_fame(event_id)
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
            "today_damage": new_sum,
            "today_contribution": raid_pool_contribution(new_sum),
            "total_damage": new_total,
            "delta": delta,
            "kents_killed": new_kents,
            "unlocked_pct": new_unlocked,
            "participant": participant,
        }


def get_raid_leaderboard(event_id: str | None = None, limit: int = 50) -> list[dict]:
    event_id = event_id or get_active_event_id()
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


def get_raid_top3_ids(event_id: str | None = None) -> dict[int, int]:
    event_id = event_id or get_active_event_id()
    ev = get_raid_event(event_id)
    if ev["status"] == "archived" and ev["hall_of_fame"]:
        return {
            int(h["user_id"]): int(h.get("rank") or idx)
            for idx, h in enumerate(ev["hall_of_fame"], 1)
            if h.get("user_id")
        }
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


def reset_raid_event(event_id: str | None = None):
    event_id = event_id or get_active_event_id()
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


def admin_set_raid_participant_damage(event_id: str | None, user_id: int, best_run_damage: int):
    event_id = event_id or get_active_event_id()
    dmg = max(0, int(best_run_damage))
    with _get_raid_user_lock(user_id):
        _db_run(
            "UPDATE raid_participants SET best_run_damage = %s, total_damage = %s, updated_at = CURRENT_TIMESTAMP WHERE event_id = %s AND user_id = %s;",
            "UPDATE raid_participants SET best_run_damage = ?, total_damage = ?, updated_at = CURRENT_TIMESTAMP WHERE event_id = ? AND user_id = ?;",
            (dmg, dmg, event_id, int(user_id)),
        )


# --- Соло-архив (raid_solo_runs): чекпойнты по кентам и фазам босса ---

def _fresh_solo_state() -> dict:
    return {"kents_killed": 0, "phase_index": 0, "boss_hp": None, "hero_hp": None, "items": [], "closed": False}


def _clamp_solo_int(val) -> int | None:
    try:
        return max(0, int(val))
    except (TypeError, ValueError):
        return None


def _clamp_solo_state(state: dict) -> dict:
    raw_items = state.get("items") if isinstance(state, dict) else None
    items = [str(x)[:48] for x in raw_items if isinstance(x, str) and x][:30] if isinstance(raw_items, list) else []
    return {
        "kents_killed": _clamp_solo_int(state.get("kents_killed")) or 0,
        "phase_index": _clamp_solo_int(state.get("phase_index")) or 0,
        "boss_hp": _clamp_solo_int(state.get("boss_hp")),
        "hero_hp": _clamp_solo_int(state.get("hero_hp")),
        "items": items,
        "closed": bool(state.get("closed")),
        # День последней оплаченной победы (UTC+7). Ставит только сервер в finish.
        "last_reward_day": str(state.get("last_reward_day") or "")[:10],
    }


def _upsert_solo_run(user_id: int, event_id: str, state: dict, completions: int):
    _db_run(
        """
            INSERT INTO raid_solo_runs (user_id, event_id, run_state, completions_count, updated_at)
            VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id, event_id) DO UPDATE SET
                run_state = EXCLUDED.run_state,
                completions_count = EXCLUDED.completions_count,
                updated_at = CURRENT_TIMESTAMP;
        """,
        """
            INSERT INTO raid_solo_runs (user_id, event_id, run_state, completions_count, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id, event_id) DO UPDATE SET
                run_state = excluded.run_state,
                completions_count = excluded.completions_count,
                updated_at = CURRENT_TIMESTAMP;
        """,
        (int(user_id), event_id, json.dumps(state, ensure_ascii=False), int(completions)),
    )


def get_raid_solo_run(user_id: int, event_id: str | None = None) -> dict | None:
    event_id = event_id or get_active_event_id()
    rows = _db_run(
        "SELECT run_state, completions_count FROM raid_solo_runs WHERE user_id = %s AND event_id = %s;",
        "SELECT run_state, completions_count FROM raid_solo_runs WHERE user_id = ? AND event_id = ?;",
        (int(user_id), event_id),
        fetch=True,
    )
    if not rows or not rows[0]:
        return None
    return {
        "run_state": _clamp_solo_state(_json_obj(rows[0][0])),
        "completions_count": int(rows[0][1] or 0),
    }


def start_raid_solo_run(user_id: int, event_id: str | None = None) -> dict:
    event_id = event_id or get_active_event_id()
    with _get_raid_user_lock(user_id):
        cur = get_raid_solo_run(user_id, event_id)
        if cur and not cur["run_state"].get("closed") and (
            cur["run_state"]["kents_killed"] > 0 or cur["run_state"]["phase_index"] > 0
        ):
            return cur
        completions = cur["completions_count"] if cur else 0
        state = _fresh_solo_state()
        # День последней оплаченной победы переживает новый забег (дневной кап).
        if cur:
            state["last_reward_day"] = cur["run_state"].get("last_reward_day", "")
        _upsert_solo_run(user_id, event_id, state, completions)
        return {"run_state": state, "completions_count": completions}


def save_raid_solo_progress(user_id: int, event_id: str | None, state: dict) -> dict:
    event_id = event_id or get_active_event_id()
    with _get_raid_user_lock(user_id):
        cur = get_raid_solo_run(user_id, event_id)
        if cur and cur["run_state"].get("closed"):
            return cur  # закрытый забег переоткрывается только через /solo/start
        clean = _clamp_solo_state(state if isinstance(state, dict) else {})
        # last_reward_day клиенту не доверяем — переносим серверное значение.
        if cur:
            clean["last_reward_day"] = cur["run_state"].get("last_reward_day", "")
        completions = cur["completions_count"] if cur else 0
        _upsert_solo_run(user_id, event_id, clean, completions)
        return {"run_state": clean, "completions_count": completions}


def finish_raid_solo_run(user_id: int, event_id: str | None = None, won: bool = False) -> dict:
    """Закрывает забег. Один забег = одна награда: повторный finish идемпотентен.

    Дневной кап: полную награду (XP/Тугрики/бонус/метрика) получает только ПЕРВОЕ
    закрытие забега этого ивента за сутки UTC+7. Последующие победы в тот же день
    засчитываются в completions_count, но reward_eligible=False (награда нулевая).
    """
    event_id = event_id or get_active_event_id()
    with _get_raid_user_lock(user_id):
        cur = get_raid_solo_run(user_id, event_id)
        if cur and cur["run_state"].get("closed"):
            return {"completions_count": cur["completions_count"], "awarded": False, "reward_eligible": False}
        completions = (cur["completions_count"] if cur else 0) + (1 if won else 0)
        day_key = _raid_today_key()
        prev_day = (cur["run_state"].get("last_reward_day") if cur else "") or ""
        reward_eligible = bool(won) and prev_day != day_key
        state = _fresh_solo_state()
        state["closed"] = True
        state["last_reward_day"] = day_key if reward_eligible else prev_day
        _upsert_solo_run(user_id, event_id, state, completions)
        return {"completions_count": completions, "awarded": bool(won), "reward_eligible": reward_eligible}
