import json
from .core import _db_run
from .profiles import get_or_create_meta_profile, _jloads
from game_data.heroes import ALLIES, ally_xp_to_next, MAX_ALLY_LEVEL

_VALID_ALLY_IDS = set(ALLIES.keys())


def get_player_allies(user_id: int) -> dict[str, dict]:
    """All 6 allies are unlocked from start at Lv 1 and level up only via combat."""
    uid = int(user_id)
    rows = _db_run(
        "SELECT ally_id, level, xp FROM player_allies WHERE user_id=%s;",
        "SELECT ally_id, level, xp FROM player_allies WHERE user_id=?;",
        (uid,),
        fetch=True,
    )
    row_map = {str(r[0]): (max(1, min(MAX_ALLY_LEVEL, int(r[1] or 1))), max(0, int(r[2] or 0))) for r in rows}
    out: dict[str, dict] = {}
    for aid in ALLIES:
        if aid not in row_map:
            _db_run(
                "INSERT INTO player_allies (user_id, ally_id, level, xp) VALUES (%s, %s, 1, 0) ON CONFLICT (user_id, ally_id) DO NOTHING;",
                "INSERT OR IGNORE INTO player_allies (user_id, ally_id, level, xp) VALUES (?, ?, 1, 0);",
                (uid, aid),
            )
            lv, xp = 1, 0
        else:
            lv, xp = row_map[aid]
        out[aid] = {
            "ally_id": aid,
            "level": lv,
            "xp": xp,
            "xp_next": ally_xp_to_next(lv),
        }
    return out


def award_ally_xp(user_id: int, ally_ids: list[str] | None, xp_gain: int) -> dict[str, dict]:
    """Grants combat XP strictly to the active allies participating in the battle."""
    uid = int(user_id)
    gain = max(0, int(xp_gain or 0))
    allies = get_player_allies(uid)
    if gain <= 0:
        return allies
    targets = [aid for aid in (ally_ids or []) if aid in _VALID_ALLY_IDS][:2]
    for aid in targets:
        cur = allies[aid]
        lv, xp = cur["level"], cur["xp"] + gain
        while lv < MAX_ALLY_LEVEL:
            req = ally_xp_to_next(lv)
            if xp < req:
                break
            xp -= req
            lv += 1
        if lv >= MAX_ALLY_LEVEL:
            xp = 0
        _db_run(
            "UPDATE player_allies SET level=%s, xp=%s WHERE user_id=%s AND ally_id=%s;",
            "UPDATE player_allies SET level=?, xp=? WHERE user_id=? AND ally_id=?;",
            (lv, xp, uid, aid),
        )
    return get_player_allies(uid)


def set_active_loadout(user_id: int, hero_id: str, ally_ids: list[str]) -> dict:
    """Validates hero unlock & Hero vs Ally mutual exclusion, then saves loadout."""
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    if hero_id not in prof["unlocked_heroes"]:
        return {"ok": False, "error": "Сначала откройте этого героя в Магазине"}
    clean_allies: list[str] = []
    for aid in (ally_ids or []):
        if aid in _VALID_ALLY_IDS and aid != hero_id and aid not in clean_allies:
            clean_allies.append(aid)
        if len(clean_allies) >= 2:
            break
    if not clean_allies:
        clean_allies = [aid for aid in ALLIES if aid != hero_id][:2]

    _db_run(
        "UPDATE player_meta SET active_hero=%s, active_allies=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_meta SET active_hero=?, active_allies=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        (hero_id, json.dumps(clean_allies), uid),
    )
    return {"ok": True, "profile": get_or_create_meta_profile(uid), "allies": get_player_allies(uid)}
