import asyncio
import collections
import hmac
import json
import logging
import math
import os
import sys
import time
from pathlib import Path

from aiohttp import web

from game_data import (
    verify_game_token,
    get_client_game_config,
    get_admin_settings,
    RAID_EVENTS,
    ITEMS,
    apply_hardmode_score,
)
from database import (
    is_postgres,
    get_pg_connection,
    get_all_target_profiles,
    get_all_game_player_ids,
    get_dm_blocked_uids,
    submit_game_run,
    get_game_leaderboard,
    get_endless_leaderboard,
    get_game_leaderboard_meta,
    get_player_game_stats,
    get_or_create_meta_profile,
    save_game_run,
    save_game_deck,
    get_game_deck,
    get_game_run,
    clear_game_run,
    get_raid_event,
    get_raid_participant,
    save_raid_progress_state,
    sync_raid_damage,
    get_raid_leaderboard,
    get_active_event_id,
    get_raid_solo_run,
    start_raid_solo_run,
    save_raid_solo_progress,
    finish_raid_solo_run,
)

from routes.api_meta import build_meta_bundle, register_meta_routes
from routes.api_shop import register_shop_routes
from db.profiles import award_run_rewards, unlock_hero, enrich_leaderboard_difficulty
from db.allies import award_ally_xp

STATIC_GAME_DIR = Path(__file__).parent.parent / "static" / "game"
_API_RATE_LIMITS: dict[tuple[int, str], collections.deque] = {}
_API_RATE_LIMIT_MAX_KEYS = 2000
_RAID_HIT_FEED: collections.deque = collections.deque(maxlen=80)
_RAID_HIT_SEQ: int = 0
_AVATAR_CACHE: collections.OrderedDict[int, tuple[float, bytes | None]] = collections.OrderedDict()
_AVATAR_CACHE_MAX = 250
_AVATAR_MAX_BYTES = 2 * 1024 * 1024
_AVATAR_TTL = 3600.0
_AVATAR_NEG_TTL = 600.0  # неудача/таймаут Telegram — короткий TTL, чтобы аватарка догрузилась позже
_AVATAR_TIMEOUT = 5
_AUTH_NOTIFY_AT: dict[int, float] = {}
_AUTH_NOTIFY_WINDOW = 3600.0


def _m():
    return sys.modules.get("main") or sys.modules.get("__main__")


async def health_check(request):
    return web.Response(text="Bot is running!")


def _is_admin_http_request(request) -> bool:
    token = request.query.get("token", "") or request.headers.get("X-Admin-Token", "")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    if not token:
        return False
    for env_key in ("ADMIN_HTTP_SECRET", "LOG_SECRET"):
        secret = os.getenv(env_key, "").strip()
        if secret and hmac.compare_digest(token, secret):
            return True
    payload = verify_game_token(token)
    return bool(payload and _m()._is_admin_identity(payload.get("uid"), str(payload.get("un", ""))))


def _resolve_event_id(raw) -> str | None:
    """Пустой event_id → активный ивент; неизвестный — None (роут отдаёт 400)."""
    eid = str(raw or "").strip()
    if not eid:
        return get_active_event_id()
    return eid if eid in RAID_EVENTS else None


def _clamp_solo_payload(event_id: str, data: dict) -> dict:
    """Валидация чекпойнта соло-забега по статик-конфигу ивента (суммоны/предметы не читерские)."""
    cfg = RAID_EVENTS[event_id]
    solo = cfg.get("solo_config") or {}
    kent_count = int(solo.get("kent_count") or len(cfg.get("kents") or []))
    boss_hp_cap = int(solo.get("hp") or 0) or 999999
    valid_items = {str(it.get("id")) for it in ITEMS}
    raw_items = data.get("items")
    items = [str(x) for x in raw_items if str(x) in valid_items][:25] if isinstance(raw_items, list) else []
    return {
        "kents_killed": _safe_int(data.get("kents_killed"), 0, kent_count, 0),
        "phase_index": _safe_int(data.get("phase_index"), 0, 5, 0),
        "boss_hp": _safe_int(data.get("boss_hp"), 0, boss_hp_cap, 0),
        "hero_hp": _safe_int(data.get("hero_hp"), 0, 99999, 0),
        "items": items,
    }


def _safe_int(val, lo: int, hi: int, default: int = 0) -> int:
    if isinstance(val, bool) or val is None:
        return default
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(lo, min(hi, int(num)))


def _award_ally_battle_xp(uid: int, battle_won: bool, enemy_kind: str) -> dict | None:
    if not battle_won:
        return None
    xp = {"creep": 5, "boss": 20, "event": 30}.get(str(enemy_kind or ""), 0)
    if xp <= 0:
        return None
    prof = get_or_create_meta_profile(uid)
    allies = award_ally_xp(uid, prof.get("active_allies", []), xp)
    return {"xp": xp, "allies": allies}


def _check_rate_limit(uid: int, endpoint: str, max_calls: int = 40, window: float = 10.0) -> bool:
    now = time.monotonic()
    key = (uid, endpoint)
    if key not in _API_RATE_LIMITS and len(_API_RATE_LIMITS) >= _API_RATE_LIMIT_MAX_KEYS:
        _API_RATE_LIMITS.pop(next(iter(_API_RATE_LIMITS)), None)
    dq = _API_RATE_LIMITS.setdefault(key, collections.deque())
    while dq and (now - dq[0]) > window:
        dq.popleft()
    if len(dq) >= max_calls:
        return False
    dq.append(now)
    return True


def _is_maintenance_active() -> bool:
    return bool(get_admin_settings().get("maintenance", False))


def _is_leaderboard_frozen() -> bool:
    return bool(get_admin_settings().get("freeze_leaderboard", False))


async def logs_endpoint(request):
    if not _is_admin_http_request(request):
        return web.Response(text="Forbidden", status=403)
    try:
        lines = list(_m().LOG_BUFFER)
        text = "\n".join(lines) if lines else "No logs yet."
        return web.Response(text=text, content_type="text/plain", charset="utf-8")
    except Exception as e:
        return web.Response(text=f"Error reading logs: {e}", status=500)


async def debug_endpoint(request):
    if not _is_admin_http_request(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    admin = _m().get_admin_data()
    profiles = get_all_target_profiles()
    recent = []
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT chat_id, message_id, user_id, username, created_at
                        FROM messages
                        ORDER BY created_at DESC
                        LIMIT 20;
                    """)
                    for row in cur.fetchall():
                        recent.append({
                            "chat_id": row[0],
                            "message_id": row[1],
                            "user_id": row[2],
                            "username": row[3],
                            "created_at": str(row[4])
                        })
        except Exception as e:
            recent = [f"DB error: {e}"]
    else:
        recent = ["SQLite mode"]

    return web.json_response({
        "admin": admin,
        "profiles": profiles,
        "recent_messages": recent
    })


async def game_redirect_slash(request):
    qs = f"?{request.query_string}" if request.query_string else ""
    raise web.HTTPFound(f"/game/{qs}")


async def game_index_handler(request):
    index_path = STATIC_GAME_DIR / "index.html"
    if not index_path.exists():
        return web.Response(text="Game UI not built yet", status=404)
    return web.FileResponse(index_path, headers={"Cache-Control": "no-cache, must-revalidate"})


async def game_config_api(request):
    token = request.query.get("token", "")
    event_id = _resolve_event_id(request.query.get("event_id"))
    if not event_id:
        return web.json_response({"ok": False, "error": "bad_event"}, status=400)
    user_payload = verify_game_token(token)

    def _build_payload():
        player_stats = None
        uid = None
        un = ""
        if user_payload and user_payload.get("uid"):
            uid = int(user_payload["uid"])
            un = str(user_payload.get("un", ""))
            player_stats = get_player_game_stats(uid)

        lb_meta = get_game_leaderboard_meta(uid)
        saved_run = None
        custom_deck = None
        if uid:
            raw_save = get_game_run(uid)
            if raw_save:
                try:
                    saved_run = json.loads(raw_save)
                except Exception:
                    saved_run = None
            raw_deck = get_game_deck(uid)
            if raw_deck:
                try:
                    custom_deck = json.loads(raw_deck)
                except Exception:
                    custom_deck = None

        return {
            "ok": True,
            "player": {
                "user_id": user_payload.get("uid") if user_payload else 0,
                "username": un,
                "display_name": user_payload.get("fn", "Гость") if user_payload else "Гость",
                "authorized": bool(user_payload),
                "is_admin": _m()._is_admin_identity(uid, un),
                "is_tester": _m().is_maintenance_tester(uid, un),
                "dm_blocked": (uid in get_dm_blocked_uids()) if uid else False,
                "bot_username": _m()._BOT_USERNAME or "Ga4iGnida_bot",
                "stats": player_stats,
            },
            "saved_run": saved_run,
            "custom_deck": custom_deck,
            "raid": get_raid_event(event_id),
            "raid_participant": get_raid_participant(
                event_id,
                uid,
                create_if_missing=True,
                username=un,
                display_name=user_payload.get("fn", "Игрок") if user_payload else "Игрок",
            ) if uid else None,
            "raid_leaderboard": get_raid_leaderboard(event_id, limit=50),
            "game": get_client_game_config(),
            "meta": build_meta_bundle(uid) if uid else None,
            "leaderboard": enrich_leaderboard_difficulty(get_game_leaderboard(limit=50)),
            "endless_leaderboard": get_endless_leaderboard(limit=50),
            "total_players": lb_meta["total_players"],
            "player_rank": lb_meta["player_rank"]
        }

    return web.json_response(await asyncio.to_thread(_build_payload))


async def game_save_api(request):
    if request.content_length and request.content_length > 65536:
        return web.json_response({"ok": False, "error": "save_too_large"}, status=413)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    user_payload = verify_game_token(str(data.get("token", "")))
    if not user_payload or not user_payload.get("uid"):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    uid = int(user_payload["uid"])
    if _is_maintenance_active() and not _m().has_maintenance_access(uid, str(user_payload.get("un", ""))):
        return web.json_response({"ok": False, "error": "maintenance"}, status=503)
    if not _check_rate_limit(uid, "save", max_calls=30, window=10.0):
        return web.json_response({"ok": False, "error": "rate_limited"}, status=429)
    if data.get("clear"):
        clear_game_run(uid)
        return web.json_response({"ok": True, "cleared": True})
    save_obj = data.get("save")
    if not isinstance(save_obj, dict):
        return web.json_response({"ok": False, "error": "bad_save"}, status=400)
    raw_save = json.dumps(save_obj, ensure_ascii=False)
    if len(raw_save.encode("utf-8")) > 32768:
        return web.json_response({"ok": False, "error": "save_too_large"}, status=413)
    save_game_run(uid, raw_save)
    return web.json_response({"ok": True})


async def game_leaderboard_api(request):
    event_id = _resolve_event_id(request.query.get("event_id"))
    if not event_id:
        return web.json_response({"ok": False, "error": "bad_event"}, status=400)

    def _load():
        lb_meta = get_game_leaderboard_meta(None)
        return {
            "ok": True,
            "leaderboard": enrich_leaderboard_difficulty(get_game_leaderboard(limit=50)),
            "endless_leaderboard": get_endless_leaderboard(limit=50),
            "raid": get_raid_event(event_id),
            "raid_leaderboard": get_raid_leaderboard(event_id, limit=50),
            "total_players": lb_meta["total_players"],
            "player_rank": None
        }
    return web.json_response(await asyncio.to_thread(_load))


async def game_score_api(request):
    if request.content_length and request.content_length > 65536:
        return web.json_response({"ok": False, "error": "payload_too_large"}, status=413)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    token = str(body.get("token", ""))
    user_payload = verify_game_token(token)
    if not user_payload or not user_payload.get("uid"):
        return web.json_response({"ok": False, "error": "Invalid or expired game token"}, status=403)

    uid = int(user_payload["uid"])
    username = str(user_payload.get("un", ""))
    display_name = str(user_payload.get("fn", "Игрок"))
    if _is_maintenance_active() and not _m().has_maintenance_access(uid, username):
        return web.json_response({"ok": False, "error": "maintenance"}, status=503)
    if not _check_rate_limit(uid, "score", max_calls=15, window=10.0):
        return web.json_response({"ok": False, "error": "rate_limited"}, status=429)

    mode_raw = str(body.get("mode", "story"))
    mode = mode_raw if mode_raw in ("story", "endless") else "story"
    difficulty = _safe_int(body.get("difficulty"), 0, 10, 0)  # хардмод сюжетки
    score = _safe_int(body.get("score"), 0, 999999, 0)
    if mode == "story" and difficulty > 0:
        score = apply_hardmode_score(score, difficulty)  # рейтинг ×(1 + 0.3×ступень)
    stage = _safe_int(body.get("stage"), 0, 12, 0)
    won = bool(body.get("won", False))
    turns = _safe_int(body.get("turns"), 1, 9999, 1)
    damage = _safe_int(body.get("damage"), 0, 999999, 0)
    endless_wave = _safe_int(body.get("endless_wave"), 0, 9999, 0)
    # run_id опционален: клиент шлёт накопленный totalDamage забега. Награду платим
    # только за дельту с прошлого поста этого забега, иначе повторные посты с тем же
    # total дают XP каждый раз (~168k XP за клир вместо ~10k). Без run_id — легаси-путь.
    # shortcut: чтение baseline и начисление не атомарны при параллельных постах;
    # клиент постит последовательно, плюс rate-limit — гонка редка и мала.
    run_id = str(body.get("run_id") or "").strip()[:64]
    damage_delta = damage
    prev_stats = None
    if run_id:
        prev_stats = get_or_create_meta_profile(uid)["stats"]
        baseline = (
            int(prev_stats.get("score_run_damage", 0))
            if prev_stats.get("score_run_id") == run_id
            else 0
        )
        damage_delta = max(0, damage - baseline)
    won_duplicate = bool(
        run_id and won and prev_stats
        and prev_stats.get("score_won_run_id") == run_id
    )

    if _is_leaderboard_frozen():
        lb_meta = get_game_leaderboard_meta(uid)
        return web.json_response({
            "ok": True,
            "frozen": True,
            "stats": get_player_game_stats(uid),
            "tg_synced": False,
            "leaderboard": enrich_leaderboard_difficulty(get_game_leaderboard(limit=50)),
            "endless_leaderboard": get_endless_leaderboard(limit=50),
            "total_players": lb_meta["total_players"],
            "player_rank": lb_meta["player_rank"],
        })

    stats = submit_game_run(
        user_id=uid,
        username=username,
        display_name=display_name,
        score=score,
        stage=stage,
        won=won,
        turns=turns,
        damage=damage,
        mode=mode,
        endless_wave=endless_wave,
    )

    # Синхронизация со встроенным рейтингом Telegram HTML5 Game (если игра запущена через sendGame)
    cid = user_payload.get("cid")
    mid = user_payload.get("mid")
    imid = user_payload.get("imid")
    tg_synced = False
    if score > 0 and ((cid and mid) or imid):
        try:
            await bot.set_game_score(
                user_id=uid,
                score=max(score, int(stats.get("best_score", score))),
                force=True,
                disable_edit_message=False,
                chat_id=int(cid) if cid else None,
                message_id=int(mid) if mid else None,
                inline_message_id=str(imid) if imid else None,
            )
            tg_synced = True
        except TelegramBadRequest as e:
            if "SCORE_NOT_MODIFIED" not in str(e.message):
                logging.debug(f"set_game_score note: {e.message}")
        except Exception as e:
            logging.debug(f"set_game_score error: {e}")

    if mode == "endless":
        reward_damage = min(damage_delta, max(3000, int(endless_wave or stage) * 4000))
    else:
        reward_damage = min(damage_delta, max(2000, int(stage) * 3000))
    if turns > 300:
        reward_damage = 0

    try:
        fork_tug_pct = max(0.0, min(0.2, float(body.get("fork_tug_pct") or 0.0)))
    except (TypeError, ValueError):
        fork_tug_pct = 0.0

    meta_rewards = None
    # Дельта 0 = повторный пост того же total, но финальный клир оплачиваем один раз
    # даже если урон уже был отправлен предыдущим postом (иначе теряются story_wins/AP).
    if not run_id or damage_delta > 0 or (won and not won_duplicate):
        meta_rewards = award_run_rewards(
            uid,
            damage=reward_damage,
            mode=mode,
            won=won,
            stage=stage,
            endless_wave=endless_wave,
            battle_won=bool(body.get("battle_won", False)),
            enemy_kind=str(body.get("enemy_kind", "")),
            synergies_triggered=_safe_int(body.get("synergies_triggered"), 0, 10000, 0),
            summons_spawned=_safe_int(body.get("summons_spawned"), 0, 10000, 0),
            starter_lv1=bool(body.get("starter_lv1", False)),
            fork_tug_pct=fork_tug_pct,
            run_id=run_id,
            run_total=damage,
            difficulty=difficulty if mode == "story" else 0,
        )
    lb_meta = get_game_leaderboard_meta(uid)
    return web.json_response({
        "ok": True,
        "stats": stats,
        "meta_rewards": meta_rewards,
        "tg_synced": tg_synced,
        "leaderboard": enrich_leaderboard_difficulty(get_game_leaderboard(limit=50)),
        "endless_leaderboard": get_endless_leaderboard(limit=50),
        "total_players": lb_meta["total_players"],
        "player_rank": lb_meta["player_rank"]
    })


async def game_deck_api(request):
    if request.content_length and request.content_length > 65536:
        return web.json_response({"ok": False, "error": "deck_too_large"}, status=413)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    token = str(data.get("token", ""))
    user_payload = verify_game_token(token)
    if not user_payload or not user_payload.get("uid"):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    uid = int(user_payload["uid"])
    if _is_maintenance_active() and not _m().has_maintenance_access(uid, str(user_payload.get("un", ""))):
        return web.json_response({"ok": False, "error": "maintenance"}, status=503)
    if not _check_rate_limit(uid, "deck", max_calls=20, window=10.0):
        return web.json_response({"ok": False, "error": "rate_limited"}, status=429)
    deck_obj = data.get("deck")
    if not isinstance(deck_obj, dict) or not isinstance(deck_obj.get("cards"), list):
        return web.json_response({"ok": False, "error": "bad_deck"}, status=400)
    # Баланс: мини-колоды (меньше 8 карт) дают «идеальную руку» каждый ход — запрещены.
    if len(deck_obj["cards"]) < 8:
        return web.json_response({"ok": False, "error": "deck_too_small"}, status=400)
    raw_deck = json.dumps(deck_obj, ensure_ascii=False)
    if len(raw_deck.encode("utf-8")) > 32768:
        return web.json_response({"ok": False, "error": "deck_too_large"}, status=413)
    save_game_deck(uid, raw_deck)
    return web.json_response({"ok": True})


async def game_raid_state_api(request):
    token = request.query.get("token", "")
    event_id = _resolve_event_id(request.query.get("event_id"))
    if not event_id:
        return web.json_response({"ok": False, "error": "bad_event"}, status=400)
    user_payload = verify_game_token(token)
    uid = int(user_payload["uid"]) if user_payload and user_payload.get("uid") else 0
    un = str(user_payload.get("un", "")) if user_payload else ""
    fn = str(user_payload.get("fn", "Игрок")) if user_payload else "Игрок"
    return web.json_response({
        "ok": True,
        "raid": get_raid_event(event_id),
        "participant": get_raid_participant(event_id, uid, create_if_missing=True, username=un, display_name=fn) if uid else None,
        "leaderboard": get_raid_leaderboard(event_id, limit=50),
    })


async def game_raid_sync_api(request):
    if request.content_length and request.content_length > 65536:
        return web.json_response({"ok": False, "error": "payload_too_large"}, status=413)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    event_id = _resolve_event_id(data.get("event_id"))
    if not event_id:
        return web.json_response({"ok": False, "error": "bad_event"}, status=400)
    token = str(data.get("token", ""))
    user_payload = verify_game_token(token)
    if not user_payload or not user_payload.get("uid"):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    uid = int(user_payload["uid"])
    un = str(user_payload.get("un", ""))
    fn = str(user_payload.get("fn", "Игрок"))
    if _is_maintenance_active() and not _m().has_maintenance_access(uid, un):
        return web.json_response({"ok": False, "error": "maintenance"}, status=503)
    if not _check_rate_limit(uid, "raid_sync", max_calls=30, window=10.0):
        return web.json_response({"ok": False, "error": "rate_limited"}, status=429)
    try:
        unlock_hero(uid, "artem", free=True)
    except Exception:
        pass
    if _is_leaderboard_frozen():
        ev = get_raid_event(event_id)
        part = get_raid_participant(event_id, uid, create_if_missing=False)
        return web.json_response({
            "ok": True,
            "frozen": True,
            "raid": ev,
            "best_run_damage": part["best_run_damage"] if part else 0,
            "today_best_damage": part["today_best_damage"] if part else 0,
            "delta": 0,
            "participant": part,
            "leaderboard": get_raid_leaderboard(event_id, limit=50),
        })
    raw_cl = data.get("card_levels")
    safe_cl = None
    if isinstance(raw_cl, dict):
        safe_cl = {str(k)[:48]: _safe_int(v, 1, 10, 1) for k, v in list(raw_cl.items())[:40]}
    raw_ec = data.get("extra_cards")
    safe_ec = [str(x)[:48] for x in raw_ec[:40]] if isinstance(raw_ec, list) else None
    res = sync_raid_damage(
        event_id,
        uid,
        un,
        fn,
        # анти-чит заграждение, не геймплейный кап: сильные билды реально делают 900к+ за заход
        run_damage=_safe_int(data.get("run_damage"), 0, 5000000, 0),
        kents_killed=_safe_int(data.get("kents_killed"), 0, 100, 0),
        unlocked_pct=_safe_int(data.get("unlocked_pct"), 0, 100, 100),
        run_finished=bool(data.get("run_finished", False)),
        card_levels=safe_cl,
        extra_cards=safe_ec,
    )
    ally_rewards = None
    if res.get("event", {}).get("active", True):
        ally_rewards = await asyncio.to_thread(
            _award_ally_battle_xp,
            uid,
            bool(data.get("battle_won", False)),
            str(data.get("enemy_kind", "")),
        )
    meta_rewards = None
    # Награда только за новый дневной максимум: повторный run_finished без урона не платит.
    if res.get("delta", 0) > 0:
        meta_rewards = award_run_rewards(
            uid,
            damage=max(0, int(res.get("delta", 0))),
            mode="event_active",
            won=bool(data.get("run_finished", False)),
            battle_won=bool(data.get("run_finished", False) and data.get("run_won", False)),
            enemy_kind="event",
        )
    return web.json_response({
        "ok": True,
        "raid": res["event"],
        "best_run_damage": res["best_run_damage"],
        "today_best_damage": res["today_best_damage"],
        "today_damage": res["today_damage"],
        "today_contribution": res["today_contribution"],
        "delta": res["delta"],
        "participant": res["participant"],
        "meta_rewards": meta_rewards,
        "ally_rewards": ally_rewards,
        "leaderboard": get_raid_leaderboard(event_id, limit=50),
    })


async def game_raid_roulette_api(request):
    if request.content_length and request.content_length > 65536:
        return web.json_response({"ok": False, "error": "payload_too_large"}, status=413)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    event_id = _resolve_event_id(data.get("event_id"))
    if not event_id:
        return web.json_response({"ok": False, "error": "bad_event"}, status=400)
    token = str(data.get("token", ""))
    user_payload = verify_game_token(token)
    if not user_payload or not user_payload.get("uid"):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    uid = int(user_payload["uid"])
    un = str(user_payload.get("un", ""))
    fn = str(user_payload.get("fn", "Игрок"))
    if _is_maintenance_active() and not _m().has_maintenance_access(uid, un):
        return web.json_response({"ok": False, "error": "maintenance"}, status=503)
    if not _check_rate_limit(uid, "raid_roulette", max_calls=20, window=10.0):
        return web.json_response({"ok": False, "error": "rate_limited"}, status=429)
    raw_cl = data.get("card_levels")
    safe_cl = {str(k)[:48]: _safe_int(v, 1, 10, 1) for k, v in list(raw_cl.items())[:40]} if isinstance(raw_cl, dict) else None
    raw_ec = data.get("extra_cards")
    safe_ec = [str(x)[:48] for x in raw_ec[:40]] if isinstance(raw_ec, list) else None
    raw_ss = data.get("seen_story")
    safe_ss = [str(x)[:48] for x in raw_ss[:30]] if isinstance(raw_ss, list) else None
    p = save_raid_progress_state(
        event_id,
        uid,
        username=un,
        display_name=fn,
        append_roulette_id=str(data.get("bonus_id", "") or "")[:48],
        card_levels=safe_cl,
        extra_cards=safe_ec,
        seen_story=safe_ss,
    )
    return web.json_response({"ok": True, "participant": p})


async def game_raid_hit_api(request):
    global _RAID_HIT_SEQ
    if request.content_length and request.content_length > 16384:
        return web.json_response({"ok": False, "error": "payload_too_large"}, status=413)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if _resolve_event_id(data.get("event_id")) is None:
        return web.json_response({"ok": False, "error": "bad_event"}, status=400)
    token = str(data.get("token", ""))
    user_payload = verify_game_token(token)
    if not user_payload or not user_payload.get("uid"):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    uid = int(user_payload["uid"])
    if _is_maintenance_active() and not _m().has_maintenance_access(uid, str(user_payload.get("un", ""))):
        return web.json_response({"ok": False, "error": "maintenance"}, status=503)
    if not _check_rate_limit(uid, "raid_hit", max_calls=60, window=10.0):
        return web.json_response({"ok": False, "error": "rate_limited"}, status=429)
    dmg = _safe_int(data.get("dmg"), 0, 99999, 0)
    if dmg <= 0:
        return web.json_response({"ok": True, "seq": _RAID_HIT_SEQ})
    _RAID_HIT_SEQ += 1
    hit = {
        "seq": _RAID_HIT_SEQ,
        "user_id": uid,
        "display_name": str(user_payload.get("fn", "Игрок"))[:32],
        "username": str(user_payload.get("un", ""))[:32],
        "dmg": dmg,
        "is_crit": bool(data.get("is_crit", False)),
        "is_ult": bool(data.get("is_ult", False)),
        "card_name": str(data.get("card_name", ""))[:32],
        "ts": time.time(),
    }
    _RAID_HIT_FEED.append(hit)
    return web.json_response({"ok": True, "seq": _RAID_HIT_SEQ})


async def game_raid_feed_api(request):
    token = request.query.get("token", "")
    event_id = _resolve_event_id(request.query.get("event_id"))
    if not event_id:
        return web.json_response({"ok": False, "error": "bad_event"}, status=400)
    user_payload = verify_game_token(token)
    uid = int(user_payload["uid"]) if user_payload and user_payload.get("uid") else 0
    try:
        since = int(request.query.get("since", "0") or 0)
    except ValueError:
        since = 0
    now = time.time()
    hits = [
        {k: v for k, v in h.items() if k != "ts"}
        for h in list(_RAID_HIT_FEED)
        if h["seq"] > since and h["user_id"] != uid and (now - h["ts"]) <= 35.0
    ][-10:]
    return web.json_response({
        "ok": True,
        "raid": get_raid_event(event_id),
        "hits": hits,
        "latest_seq": _RAID_HIT_SEQ,
    })


async def game_events_hub_api(request):
    """Хаб ивентов: активные (живой рейд) + архив (Зал Славы и соло-перепрохождение)."""
    token = request.query.get("token", "")
    user_payload = verify_game_token(token)
    uid = int(user_payload["uid"]) if user_payload and user_payload.get("uid") else 0

    def _load():
        active, archive = [], []
        for eid, cfg in RAID_EVENTS.items():
            ev = get_raid_event(eid)
            solo = cfg.get("solo_config") or {}
            item = {
                "event_id": eid,
                "title": ev["title"],
                "boss_name": ev["boss_name"],
                "max_hp": ev["max_hp"],
                "current_hp": ev["current_hp"],
                "status": ev["status"],
                "kent_count": len(cfg.get("kents") or []),
                "solo_config": {
                    "hp": solo.get("hp"),
                    "kent_count": solo.get("kent_count"),
                    "clear_tugriki": solo.get("clear_tugriki"),
                },
            }
            if ev["status"] == "archived":
                item["hall_of_fame"] = ev["hall_of_fame"]
            else:
                item["leaderboard"] = get_raid_leaderboard(eid, limit=10)
            if uid:
                run = get_raid_solo_run(uid, eid)
                item["my"] = {
                    "completions_count": run["completions_count"] if run else 0,
                    "run_state": run["run_state"] if run else None,
                }
            (archive if ev["status"] == "archived" else active).append(item)
        return {"ok": True, "active": active, "archive": archive}

    return web.json_response(await asyncio.to_thread(_load))


async def _read_solo_body(request, rate_key: str):
    """Общий пролог соло-роутов: json, event_id, токен, техработы, rate limit.

    Возвращает (payload, uid, event_id, None) или (None, 0, "", error_response).
    """
    if request.content_length and request.content_length > 65536:
        return None, 0, "", web.json_response({"ok": False, "error": "payload_too_large"}, status=413)
    try:
        data = await request.json()
    except Exception:
        return None, 0, "", web.json_response({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return None, 0, "", web.json_response({"ok": False, "error": "bad_json"}, status=400)
    event_id = _resolve_event_id(data.get("event_id"))
    if not event_id:
        return None, 0, "", web.json_response({"ok": False, "error": "bad_event"}, status=400)
    user_payload = verify_game_token(str(data.get("token", "")))
    if not user_payload or not user_payload.get("uid"):
        return None, 0, "", web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    uid = int(user_payload["uid"])
    if _is_maintenance_active() and not _m().has_maintenance_access(uid, str(user_payload.get("un", ""))):
        return None, 0, "", web.json_response({"ok": False, "error": "maintenance"}, status=503)
    if not _check_rate_limit(uid, rate_key, max_calls=30, window=10.0):
        return None, 0, "", web.json_response({"ok": False, "error": "rate_limited"}, status=429)
    return data, uid, event_id, None


async def game_raid_solo_start_api(request):
    data, uid, event_id, err = await _read_solo_body(request, "raid_solo_start")
    if err:
        return err
    run = await asyncio.to_thread(start_raid_solo_run, uid, event_id)
    return web.json_response({"ok": True, "run": run})


async def game_raid_solo_progress_api(request):
    data, uid, event_id, err = await _read_solo_body(request, "raid_solo_progress")
    if err:
        return err
    run = await asyncio.to_thread(save_raid_solo_progress, uid, event_id, _clamp_solo_payload(event_id, data))
    ally_rewards = await asyncio.to_thread(
        _award_ally_battle_xp,
        uid,
        bool(data.get("battle_won", False)),
        str(data.get("enemy_kind", "")),
    )
    return web.json_response({"ok": True, "run": run, "ally_rewards": ally_rewards})


async def game_raid_solo_finish_api(request):
    data, uid, event_id, err = await _read_solo_body(request, "raid_solo_finish")
    if err:
        return err
    cfg = RAID_EVENTS[event_id]
    solo = cfg.get("solo_config") or {}
    # Клиентскому won не верим: победу доказывает только серверный чекпойнт —
    # фаза 5 и добитый босс. Иначе забег закрывается как проигранный, без наград
    # (иначе start→finish фармит награду каждые 10 секунд).
    run = await asyncio.to_thread(get_raid_solo_run, uid, event_id)
    run_state = (run or {}).get("run_state") or {}
    proven = run_state.get("phase_index") == 5 and run_state.get("boss_hp") == 0
    won = bool(data.get("won", False)) and proven
    max_damage = int(solo.get("hp") or 0) + sum(int(k.get("max_hp") or 0) for k in (cfg.get("kents") or []))
    damage = _safe_int(data.get("damage"), 0, max(0, max_damage), 0)
    clear_bonus = max(0, int(solo.get("clear_tugriki") or 0))
    # Сначала атомарно закрываем забег: повторный finish не должен начислять награду ещё раз.
    res = await asyncio.to_thread(finish_raid_solo_run, uid, event_id, won)
    rewards = None
    if res["awarded"] and res["reward_eligible"]:
        base = await asyncio.to_thread(
            award_run_rewards,
            uid,
            damage=damage,
            mode="event_archive",
            won=True,
            battle_won=True,
            enemy_kind="boss",
            bonus_tugriki=clear_bonus,
            win_metric=str(solo.get("solo_win_metric") or ""),
        )
        rewards = {
            "xp": base["gained_xp"],
            "tugriki": base["gained_tugriki"] + base.get("gained_clear_bonus", 0),
            "clear_bonus": base.get("gained_clear_bonus", 0),
            "level": base["level"],
            "leveled_up": base["leveled_up"],
        }
    elif res["awarded"]:
        # Дневной кап: закрытие засчитано, но полная награда уже взята сегодня (UTC+7).
        rewards = {"xp": 0, "tugriki": 0, "clear_bonus": 0, "leveled_up": 0, "daily_capped": True}
    return web.json_response({"ok": True, "rewards": rewards, "completions_count": res["completions_count"]})


def _verify_tg_webapp_init_data(init_data: str, bot_token: str) -> dict | None:
    if not init_data or not bot_token:
        return None
    from urllib.parse import parse_qsl
    import hmac, hashlib
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    recv_hash = pairs.pop("hash", "")
    if not recv_hash:
        return None
    check_str = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calc = hmac.new(secret, check_str.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, recv_hash):
        return None
    try:
        auth_date = int(pairs.get("auth_date") or 0)
        if abs(time.time() - auth_date) > 86400:
            return None
        user_obj = json.loads(pairs.get("user") or "{}")
        if not user_obj.get("id"):
            return None
        return user_obj
    except Exception:
        return None


def _verify_tg_login_widget(user_obj: dict, bot_token: str) -> dict | None:
    if not isinstance(user_obj, dict) or not bot_token:
        return None
    import hmac, hashlib
    data = {k: str(v) for k, v in user_obj.items() if v is not None and k != "hash"}
    recv_hash = str(user_obj.get("hash") or "")
    if not recv_hash or not data.get("id"):
        return None
    check_str = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hashlib.sha256(bot_token.encode("utf-8")).digest()
    calc = hmac.new(secret, check_str.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, recv_hash):
        return None
    try:
        auth_date = int(data.get("auth_date") or 0)
        if abs(time.time() - auth_date) > 86400:
            return None
    except Exception:
        return None
    return user_obj


async def _notify_auth_success(uid: int) -> None:
    now = time.time()
    if now - _AUTH_NOTIFY_AT.get(uid, 0.0) < _AUTH_NOTIFY_WINDOW:
        return
    _AUTH_NOTIFY_AT[uid] = now
    main_mod = _m()
    bot = getattr(main_mod, "bot", None) if main_mod else None
    if not bot:
        return
    try:
        await bot.send_message(
            uid,
            "✅ Вы успешно авторизованы в игре «Таня vs Бывшие».\n"
            "Прогресс сохранён за твоим Telegram-аккаунтом.",
        )
    except Exception:
        pass


async def game_auth_telegram_api(request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "bad_json"}, status=400)
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    user_obj = None
    if isinstance(body, dict):
        if body.get("initData"):
            user_obj = _verify_tg_webapp_init_data(str(body["initData"]), bot_token)
        elif body.get("user"):
            user_obj = _verify_tg_login_widget(body["user"], bot_token)
    if not user_obj or not user_obj.get("id"):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    from game_data import sign_game_token
    uid = int(user_obj["id"])
    un = str(user_obj.get("username") or "")
    fn = str(user_obj.get("first_name") or un or f"Игрок #{uid}")
    tok = sign_game_token({"uid": uid, "un": un, "fn": fn})
    asyncio.create_task(_notify_auth_success(uid))
    return web.json_response({"ok": True, "token": tok})


async def game_public_profile_api(request):
    token = request.query.get("token", "")
    if not verify_game_token(token):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=403)
    raw_uid = request.match_info.get("uid", "")
    if not raw_uid.isdigit():
        return web.json_response({"ok": False, "error": "not_found"}, status=404)
    from db.profiles import get_public_player_profile
    prof = await asyncio.to_thread(get_public_player_profile, int(raw_uid))
    if not prof:
        return web.json_response({"ok": False, "error": "not_found"}, status=404)
    return web.json_response({"ok": True, "profile": prof})


async def game_avatar_api(request):
    token = request.query.get("token", "")
    caller_payload = verify_game_token(token)
    if not caller_payload:
        return web.Response(status=403)
    raw_uid = request.match_info.get("uid", "")
    if not raw_uid.isdigit():
        return web.Response(status=404)
    uid = int(raw_uid)
    caller_uid = int(caller_payload.get("uid") or 0)
    if uid != caller_uid and uid not in set(get_all_game_player_ids()):
        return web.Response(status=404)
    now = time.time()
    cached = _AVATAR_CACHE.get(uid)
    if cached:
        ttl = _AVATAR_TTL if cached[1] else _AVATAR_NEG_TTL
        if (now - cached[0]) < ttl:
            _AVATAR_CACHE.move_to_end(uid)
            if cached[1]:
                return web.Response(body=cached[1], content_type="image/jpeg", headers={"Cache-Control": "private, max-age=1800"})
            return web.Response(status=404, headers={"Cache-Control": "no-store"})

    img_bytes: bytes | None = None
    try:
        bot = _m().bot
        photos = await bot.get_user_profile_photos(uid, limit=1, request_timeout=_AVATAR_TIMEOUT)
        if photos and photos.photos and photos.photos[0]:
            file_id = photos.photos[0][-1].file_id  # Telegram отдаёт размеры по возрастанию — берём самый крупный
            tg_file = await bot.get_file(file_id, request_timeout=_AVATAR_TIMEOUT)
            if tg_file and tg_file.file_path and (tg_file.file_size or 0) <= _AVATAR_MAX_BYTES:
                downloaded = await bot.download_file(tg_file.file_path, timeout=_AVATAR_TIMEOUT)
                if hasattr(downloaded, "read"):
                    data = downloaded.read(_AVATAR_MAX_BYTES + 1)
                    if len(data) <= _AVATAR_MAX_BYTES:
                        img_bytes = data
                elif isinstance(downloaded, (bytes, bytearray)) and len(downloaded) <= _AVATAR_MAX_BYTES:
                    img_bytes = bytes(downloaded)
    except Exception as e:
        logging.debug("avatar fetch failed for %s: %s", uid, e)
        img_bytes = None

    _AVATAR_CACHE[uid] = (now, img_bytes)
    _AVATAR_CACHE.move_to_end(uid)
    while len(_AVATAR_CACHE) > _AVATAR_CACHE_MAX:
        _AVATAR_CACHE.popitem(last=False)
    if img_bytes:
        return web.Response(body=img_bytes, content_type="image/jpeg", headers={"Cache-Control": "private, max-age=1800"})
    return web.Response(status=404, headers={"Cache-Control": "no-store"})




def register_web_routes(app: web.Application):
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)
    app.router.add_get("/logs", logs_endpoint)
    app.router.add_get("/debug", debug_endpoint)

    STATIC_GAME_DIR.mkdir(parents=True, exist_ok=True)
    app.router.add_get("/game", game_redirect_slash)
    app.router.add_get("/game/", game_index_handler)
    app.router.add_get("/api/game/config", game_config_api)
    app.router.add_get("/api/game/leaderboard", game_leaderboard_api)
    app.router.add_post("/api/game/score", game_score_api)
    app.router.add_post("/api/game/save", game_save_api)
    app.router.add_post("/api/game/deck", game_deck_api)
    app.router.add_get("/api/game/raid/state", game_raid_state_api)
    app.router.add_post("/api/game/raid/sync", game_raid_sync_api)
    app.router.add_post("/api/game/raid/roulette", game_raid_roulette_api)
    app.router.add_post("/api/game/raid/hit", game_raid_hit_api)
    app.router.add_get("/api/game/raid/feed", game_raid_feed_api)
    app.router.add_get("/api/game/events/hub", game_events_hub_api)
    app.router.add_post("/api/game/raid/solo/start", game_raid_solo_start_api)
    app.router.add_post("/api/game/raid/solo/progress", game_raid_solo_progress_api)
    app.router.add_post("/api/game/raid/solo/finish", game_raid_solo_finish_api)
    app.router.add_get("/api/game/avatar/{uid}", game_avatar_api)
    app.router.add_get("/api/game/profile/{uid}", game_public_profile_api)
    app.router.add_post("/api/game/auth/telegram", game_auth_telegram_api)
    register_meta_routes(app)
    register_shop_routes(app)
    app.router.add_static("/game/", path=str(STATIC_GAME_DIR), show_index=False)
