import asyncio
from aiohttp import web

from game_data import verify_game_token
from db.profiles import (
    get_or_create_meta_profile,
    get_talents_state,
    unlock_talent_node,
    unlock_ascendancy_node,
    reset_talents,
    reset_hero_ascendancy,
    unlock_hero,
    handle_cosmetic_action,
)
from db.shop import get_player_cards, get_daily_shop, get_pity_states
from db.achievements import get_player_achievements, claim_achievement
from db.allies import get_player_allies, set_active_loadout


def _auth_query(request):
    token = request.query.get("token", "")
    payload = verify_game_token(token)
    if not payload or not payload.get("uid"):
        return None, web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    return int(payload["uid"]), None


async def _auth_json(request):
    if request.content_length and request.content_length > 16384:
        return None, None, web.json_response({"ok": False, "error": "payload_too_large"}, status=413)
    try:
        body = await request.json()
    except Exception:
        return None, None, web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(body, dict):
        return None, None, web.json_response({"ok": False, "error": "bad_json"}, status=400)
    payload = verify_game_token(str(body.get("token", "")))
    if not payload or not payload.get("uid"):
        return None, None, web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    return int(payload["uid"]), body, None


def build_meta_bundle(uid: int) -> dict:
    return {
        "profile": get_or_create_meta_profile(uid),
        "talents": get_talents_state(uid),
        "allies": get_player_allies(uid),
        "cards": get_player_cards(uid),
        "daily_shop": get_daily_shop(uid),
        "pity": get_pity_states(uid),
        "achievements": get_player_achievements(uid),
    }


async def meta_state_api(request):
    uid, err = _auth_query(request)
    if err:
        return err
    data = await asyncio.to_thread(build_meta_bundle, uid)
    return web.json_response({"ok": True, **data})


async def meta_hero_unlock_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(unlock_hero, uid, str(body.get("hero_id", "")))
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def meta_cosmetic_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(
        handle_cosmetic_action,
        uid,
        str(body.get("slot", "")),
        str(body.get("cosmetic_id", "")),
    )
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def meta_talent_unlock_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(unlock_talent_node, uid, str(body.get("node_id", "")))
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def meta_ascendancy_unlock_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(
        unlock_ascendancy_node,
        uid,
        str(body.get("ascendancy_id", "")),
        str(body.get("node_id", "")),
    )
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def meta_talent_reset_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(reset_talents, uid)
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def meta_ascendancy_reset_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    hero_id = body.get("hero_id")
    res = await asyncio.to_thread(reset_hero_ascendancy, uid, str(hero_id) if hero_id else None)
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def meta_achievement_claim_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(claim_achievement, uid, str(body.get("achievement_id", "")))
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def meta_loadout_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    hero_id = str(body.get("hero_id", "tanya"))
    ally_ids = body.get("allies") if isinstance(body.get("allies"), list) else []
    res = await asyncio.to_thread(set_active_loadout, uid, hero_id, [str(x) for x in ally_ids])
    return web.json_response(res, status=200 if res.get("ok") else 400)


def register_meta_routes(app: web.Application):
    app.router.add_get("/api/game/meta/state", meta_state_api)
    app.router.add_post("/api/game/meta/hero/unlock", meta_hero_unlock_api)
    app.router.add_post("/api/game/meta/cosmetic", meta_cosmetic_api)
    app.router.add_post("/api/game/meta/talents/unlock", meta_talent_unlock_api)
    app.router.add_post("/api/game/meta/talents/ascendancy", meta_ascendancy_unlock_api)
    app.router.add_post("/api/game/meta/talents/ascendancy/reset", meta_ascendancy_reset_api)
    app.router.add_post("/api/game/meta/talents/reset", meta_talent_reset_api)
    app.router.add_post("/api/game/meta/achievements/claim", meta_achievement_claim_api)
    app.router.add_post("/api/game/meta/loadout", meta_loadout_api)
