import json
from game_data.shop_cases import ACHIEVEMENTS, COSMETICS
from .core import _db_run
from .profiles import get_or_create_meta_profile, _save_meta_fields


def _find_cosmetic_slot(cosmetic_id: str) -> str | None:
    for slot, pool in COSMETICS.items():
        if any(item["id"] == cosmetic_id for item in pool):
            return slot
    return None


def get_player_achievements(user_id: int) -> list[dict]:
    uid = int(user_id)
    rows = _db_run(
        "SELECT achievement_id, progress, claimed FROM player_achievements WHERE user_id=%s;",
        "SELECT achievement_id, progress, claimed FROM player_achievements WHERE user_id=?;",
        (uid,),
        fetch=True,
    )
    row_map = {str(r[0]): (int(r[1] or 0), bool(r[2])) for r in rows}
    out = []
    for ach in ACHIEVEMENTS:
        prog, claimed = row_map.get(ach["id"], (0, False))
        target = int(ach["target"])
        out.append({
            **ach,
            "progress": min(target, prog),
            "claimed": claimed,
            "ready": (prog >= target) and not claimed,
        })
    return out


def sync_achievement_metrics(user_id: int, increments: dict[str, int] | None = None, set_max: dict[str, int] | None = None):
    uid = int(user_id)
    inc = increments or {}
    mx = set_max or {}
    if not inc and not mx:
        return
    rows = _db_run(
        "SELECT achievement_id, progress, claimed FROM player_achievements WHERE user_id=%s;",
        "SELECT achievement_id, progress, claimed FROM player_achievements WHERE user_id=?;",
        (uid,),
        fetch=True,
    )
    row_map = {str(r[0]): int(r[1] or 0) for r in rows}
    for ach in ACHIEVEMENTS:
        m = ach["metric"]
        if m not in inc and m not in mx:
            continue
        cur = row_map.get(ach["id"], 0)
        nxt = cur + int(inc.get(m, 0))
        if m in mx:
            nxt = max(nxt, int(mx[m]))
        if nxt == cur and ach["id"] in row_map:
            continue
        _db_run(
            """INSERT INTO player_achievements (user_id, achievement_id, progress, claimed)
               VALUES (%s, %s, %s, 0)
               ON CONFLICT (user_id, achievement_id) DO UPDATE SET progress = GREATEST(player_achievements.progress, EXCLUDED.progress);""",
            """INSERT INTO player_achievements (user_id, achievement_id, progress, claimed)
               VALUES (?, ?, ?, 0)
               ON CONFLICT (user_id, achievement_id) DO UPDATE SET progress = MAX(player_achievements.progress, excluded.progress);""",
            (uid, ach["id"], nxt),
        )


def claim_achievement(user_id: int, achievement_id: str) -> dict:
    uid = int(user_id)
    ach = next((a for a in ACHIEVEMENTS if a["id"] == achievement_id), None)
    if not ach:
        return {"ok": False, "error": "Достижение не найдено"}
    rows = _db_run(
        "SELECT progress, claimed FROM player_achievements WHERE user_id=%s AND achievement_id=%s;",
        "SELECT progress, claimed FROM player_achievements WHERE user_id=? AND achievement_id=?;",
        (uid, achievement_id),
        fetch=True,
    )
    if not rows:
        return {"ok": False, "error": "Условие ещё не выполнено"}
    prog, claimed = int(rows[0][0] or 0), bool(rows[0][1])
    if claimed:
        return {"ok": False, "error": "Награда уже забрана"}
    if prog < int(ach["target"]):
        return {"ok": False, "error": "Условие ещё не выполнено"}

    _db_run(
        "UPDATE player_achievements SET claimed=1 WHERE user_id=%s AND achievement_id=%s;",
        "UPDATE player_achievements SET claimed=1 WHERE user_id=? AND achievement_id=?;",
        (uid, achievement_id),
    )

    prof = get_or_create_meta_profile(uid)
    new_bal = prof["tugriki"] + int(ach.get("reward_tugriki", 0))
    stats = dict(prof["stats"])
    rc = int(ach.get("reward_cases", 0))
    if rc > 0:
        stats["free_standard_cases"] = int(stats.get("free_standard_cases", 0)) + rc
    owned_cos = list(prof["owned_cosmetics"])
    cos_id = ach.get("reward_cosmetic")
    if cos_id and cos_id not in owned_cos and _find_cosmetic_slot(cos_id):
        owned_cos.append(cos_id)

    _save_meta_fields(
        uid, prof["xp"], prof["level"], new_bal, prof["unlocked_heroes"], prof["story_cleared_tanya"],
        prof["selected_cosmetics"], owned_cos, stats, prof["ascendancy_points_bonus"],
    )
    return {
        "ok": True,
        "profile": get_or_create_meta_profile(uid),
        "achievements": get_player_achievements(uid),
    }
