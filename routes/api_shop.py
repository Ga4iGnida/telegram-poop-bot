import asyncio
from aiohttp import web

from db.shop import buy_daily_shop_slot, reroll_daily_shop, open_case_banner
from .api_meta import _auth_json


async def shop_daily_buy_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    try:
        slot_idx = int(body.get("slot", -1))
    except (TypeError, ValueError):
        slot_idx = -1
    res = await asyncio.to_thread(buy_daily_shop_slot, uid, slot_idx)
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def shop_daily_reroll_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(reroll_daily_shop, uid)
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def shop_case_open_api(request):
    uid, body, err = await _auth_json(request)
    if err:
        return err
    res = await asyncio.to_thread(open_case_banner, uid, str(body.get("banner_id", "standard")))
    return web.json_response(res, status=200 if res.get("ok") else 400)


def register_shop_routes(app: web.Application):
    app.router.add_post("/api/game/shop/daily/buy", shop_daily_buy_api)
    app.router.add_post("/api/game/shop/daily/reroll", shop_daily_reroll_api)
    app.router.add_post("/api/game/shop/case/open", shop_case_open_api)
