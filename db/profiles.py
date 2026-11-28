import json
from game_data.skills_tree import (
    MAX_PROFILE_LEVEL,
    HERO_UNLOCK_COST,
    HERO_ROSTER_META,
    SKILL_TREE_NODES,
    HERO_ASCENDANCIES,
    damage_to_xp,
    xp_to_next_level,
    skill_reset_cost,
)
from game_data.shop_cases import COSMETICS
from game_data.difficulty import AP_CAP as HARDMODE_AP_CAP, clamp_tier as _clamp_tier, hardmode_ap_gain
from .core import _db_run

_DEFAULT_COSMETICS = {
    "frames": "frame_default",
    "titles": "title_default",
    "card_backs": "back_default",
    "vfx": "vfx_default",
}
_DEFAULT_OWNED_COSMETICS = list(_DEFAULT_COSMETICS.values())
_VALID_HERO_IDS = {h["id"] for h in HERO_ROSTER_META}


def _jloads(raw, default):
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default


def get_or_create_meta_profile(user_id: int) -> dict:
    uid = int(user_id)
    rows = _db_run(
        "SELECT xp, level, tugriki, unlocked_heroes, story_cleared_tanya, active_hero, active_allies, selected_cosmetics, owned_cosmetics, stats, ascendancy_points_bonus FROM player_meta WHERE user_id = %s;",
        "SELECT xp, level, tugriki, unlocked_heroes, story_cleared_tanya, active_hero, active_allies, selected_cosmetics, owned_cosmetics, stats, ascendancy_points_bonus FROM player_meta WHERE user_id = ?;",
        (uid,),
        fetch=True,
    )
    if not rows:
        _db_run(
            "INSERT INTO player_meta (user_id) VALUES (%s) ON CONFLICT (user_id) DO NOTHING;",
            "INSERT OR IGNORE INTO player_meta (user_id) VALUES (?);",
            (uid,),
        )
        rows = _db_run(
            "SELECT xp, level, tugriki, unlocked_heroes, story_cleared_tanya, active_hero, active_allies, selected_cosmetics, owned_cosmetics, stats, ascendancy_points_bonus FROM player_meta WHERE user_id = %s;",
            "SELECT xp, level, tugriki, unlocked_heroes, story_cleared_tanya, active_hero, active_allies, selected_cosmetics, owned_cosmetics, stats, ascendancy_points_bonus FROM player_meta WHERE user_id = ?;",
            (uid,),
            fetch=True,
        )
    r = rows[0] if rows else (0, 1, 0, '["tanya"]', 0, "tanya", '["liza","rita"]', json.dumps(_DEFAULT_COSMETICS), json.dumps(_DEFAULT_OWNED_COSMETICS), "{}", 0)
    lv = max(1, int(r[1] or 1))
    xp = max(0, int(r[0] or 0))
    return {
        "user_id": uid,
        "xp": xp,
        "xp_next": xp_to_next_level(lv),
        "level": lv,
        "tugriki": max(0, int(r[2] or 0)),
        "unlocked_heroes": _jloads(r[3], ["tanya"]),
        "story_cleared_tanya": bool(r[4]),
        "active_hero": r[5] or "tanya",
        "active_allies": _jloads(r[6], ["liza", "rita"]),
        "selected_cosmetics": {**_DEFAULT_COSMETICS, **_jloads(r[7], {})},
        "owned_cosmetics": _jloads(r[8], list(_DEFAULT_OWNED_COSMETICS)),
        "stats": _jloads(r[9], {}),
        "ascendancy_points_bonus": max(0, int(r[10] or 0)),
    }


def _save_meta_fields(uid: int, xp: int, level: int, tugriki: int, unlocked_heroes: list, story_cleared_tanya: bool, selected_cosmetics: dict, owned_cosmetics: list, stats: dict, ap_bonus: int):
    _db_run(
        """UPDATE player_meta SET xp=%s, level=%s, tugriki=%s, unlocked_heroes=%s, story_cleared_tanya=%s,
           selected_cosmetics=%s, owned_cosmetics=%s, stats=%s, ascendancy_points_bonus=%s, updated_at=CURRENT_TIMESTAMP
           WHERE user_id=%s;""",
        """UPDATE player_meta SET xp=?, level=?, tugriki=?, unlocked_heroes=?, story_cleared_tanya=?,
           selected_cosmetics=?, owned_cosmetics=?, stats=?, ascendancy_points_bonus=?, updated_at=CURRENT_TIMESTAMP
           WHERE user_id=?;""",
        (
            xp,
            level,
            tugriki,
            json.dumps(unlocked_heroes, ensure_ascii=False),
            1 if story_cleared_tanya else 0,
            json.dumps(selected_cosmetics, ensure_ascii=False),
            json.dumps(owned_cosmetics, ensure_ascii=False),
            json.dumps(stats, ensure_ascii=False),
            ap_bonus,
            uid,
        ),
    )


def add_tugriki(user_id: int, delta: int) -> int:
    prof = get_or_create_meta_profile(user_id)
    new_bal = max(0, prof["tugriki"] + int(delta))
    _db_run(
        "UPDATE player_meta SET tugriki=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_meta SET tugriki=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        (new_bal, int(user_id)),
    )
    return new_bal


def _compute_talent_stats(unlocked_nodes: list[str], asc_id: str, asc_nodes: list[str]) -> dict:
    totals: dict[str, float] = {}
    for nid in unlocked_nodes:
        node = SKILL_TREE_NODES.get(nid)
        if not node:
            continue
        for k, v in node.get("stats", {}).items():
            totals[k] = round(totals.get(k, 0.0) + float(v), 4)
    asc = HERO_ASCENDANCIES.get(asc_id)
    if asc:
        by_id = {n["id"]: n for n in asc["nodes"]}
        for nid in asc_nodes:
            node = by_id.get(nid)
            if not node:
                continue
            for k, v in node.get("stats", {}).items():
                totals[k] = round(totals.get(k, 0.0) + float(v), 4)
    return totals


def _norm_asc_map(raw) -> dict:
    data = _jloads(raw, {})
    if not isinstance(data, dict):
        return {}
    out = {}
    for hid, ent in data.items():
        if not isinstance(ent, dict):
            continue
        aid = str(ent.get("id") or "")
        nodes = ent.get("nodes") if isinstance(ent.get("nodes"), list) else []
        if aid or nodes:
            out[str(hid)] = {"id": aid, "nodes": [str(n) for n in nodes]}
    return out


def _asc_entry_cost(entry: dict) -> int:
    asc = HERO_ASCENDANCIES.get(entry.get("id", ""))
    if not asc:
        return 0
    cost_map = {n["id"]: int(n["cost"]) for n in asc["nodes"]}
    return sum(cost_map.get(nid, 0) for nid in entry.get("nodes", []))


def get_talents_state(user_id: int) -> dict:
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    rows = _db_run(
        "SELECT unlocked_nodes, ascendancy_id, ascendancy_nodes, reset_count, ascendancy_map FROM player_talents WHERE user_id=%s;",
        "SELECT unlocked_nodes, ascendancy_id, ascendancy_nodes, reset_count, ascendancy_map FROM player_talents WHERE user_id=?;",
        (uid,),
        fetch=True,
    )
    if not rows:
        _db_run(
            "INSERT INTO player_talents (user_id) VALUES (%s) ON CONFLICT (user_id) DO NOTHING;",
            "INSERT OR IGNORE INTO player_talents (user_id) VALUES (?);",
            (uid,),
        )
        unlocked, asc_id, asc_nodes, resets, raw_map = ["origin"], "", [], 0, "{}"
    else:
        unlocked = _jloads(rows[0][0], ["origin"])
        if "origin" not in unlocked:
            unlocked.insert(0, "origin")
        asc_id = rows[0][1] or ""
        asc_nodes = _jloads(rows[0][2], [])
        resets = max(0, int(rows[0][3] or 0))
        raw_map = rows[0][4]

    asc_map = _norm_asc_map(raw_map)
    # Legacy rows: one global ascension -> migrate under the active hero.
    if not asc_map and asc_id in HERO_ASCENDANCIES:
        hero_id = prof["active_hero"] or "tanya"
        asc_map = {hero_id: {"id": asc_id, "nodes": [str(n) for n in asc_nodes]}}
        try:
            _db_run(
                "UPDATE player_talents SET ascendancy_map=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
                "UPDATE player_talents SET ascendancy_map=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
                (json.dumps(asc_map, ensure_ascii=False), uid),
            )
        except Exception:
            pass
    active_hero = prof["active_hero"] or "tanya"
    active_entry = asc_map.get(active_hero) or {"id": "", "nodes": []}
    asc_id = active_entry["id"]
    asc_nodes = list(active_entry["nodes"])

    sp_bonus = max(0, int(prof["stats"].get("skill_points_bonus", 0)))
    sp_total = max(0, prof["level"] - 1) + sp_bonus
    sp_spent = max(0, len([n for n in unlocked if n != "origin"]))
    # Легаси-вехи (Акт I/II, уровень 35) платят как раньше, хардмод — отдельная
    # линейка в stats["hardmode_ap"]; суммарный потолок 12 (реш. 9). Ничьи AP не сгорают.
    legacy_ap = min(8, prof["ascendancy_points_bonus"] + (2 if prof["level"] >= 35 else 0))
    hardmode_ap = max(0, int(prof["stats"].get("hardmode_ap", 0)))
    ap_total = min(HARDMODE_AP_CAP, legacy_ap + hardmode_ap)
    # Бюджет AP у каждого героя свой (Валентин, 29.11): траты одного героя
    # не съедают бюджет остальных — spent считаем по активному герою.
    ap_spent = _asc_entry_cost(asc_map.get(active_hero) or {"id": "", "nodes": []})

    return {
        "unlocked_nodes": unlocked,
        "ascendancy_id": asc_id,
        "ascendancy_nodes": asc_nodes,
        "ascendancy_map": asc_map,
        "reset_count": resets,
        "reset_cost": skill_reset_cost(resets),
        "skill_points_total": sp_total,
        "skill_points_spent": sp_spent,
        "skill_points_avail": max(0, sp_total - sp_spent),
        "ascendancy_points_total": ap_total,
        "ascendancy_points_spent": ap_spent,
        "ascendancy_points_avail": max(0, ap_total - ap_spent),
        "computed_stats": _compute_talent_stats(unlocked, asc_id, asc_nodes),
    }


def unlock_talent_node(user_id: int, node_id: str) -> dict:
    uid = int(user_id)
    if node_id not in SKILL_TREE_NODES:
        return {"ok": False, "error": "Узел не найден"}
    st = get_talents_state(uid)
    if node_id in st["unlocked_nodes"]:
        return {"ok": False, "error": "Узел уже открыт"}
    if st["skill_points_avail"] <= 0:
        return {"ok": False, "error": "Нет свободных очков навыков"}
    edges = SKILL_TREE_NODES[node_id]["edges"]
    if not any(adj in st["unlocked_nodes"] for adj in edges):
        return {"ok": False, "error": "Сначала откройте соседний узел"}
    new_nodes = st["unlocked_nodes"] + [node_id]
    _db_run(
        "UPDATE player_talents SET unlocked_nodes=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_talents SET unlocked_nodes=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        (json.dumps(new_nodes), uid),
    )
    return {"ok": True, "talents": get_talents_state(uid)}


def unlock_ascendancy_node(user_id: int, asc_id: str, node_id: str) -> dict:
    uid = int(user_id)
    asc = HERO_ASCENDANCIES.get(asc_id)
    if not asc:
        return {"ok": False, "error": "Восхождение не найдено"}
    hero_id = asc.get("hero_id") or asc.get("hero") or ""
    st = get_talents_state(uid)
    asc_map = st["ascendancy_map"]
    entry = asc_map.get(hero_id) or {"id": "", "nodes": []}
    cur_nodes = list(entry.get("nodes") or [])
    if entry.get("id") and entry["id"] != asc_id and cur_nodes:
        return {"ok": False, "error": "Сначала сбросьте Восхождение этого героя"}
    target = next((n for n in asc["nodes"] if n["id"] == node_id), None)
    if not target:
        return {"ok": False, "error": "Узел Восхождения не найден"}
    if node_id in cur_nodes:
        return {"ok": False, "error": "Уже открыто"}
    if target["requires"] and not any(req in cur_nodes for req in target["requires"]):
        return {"ok": False, "error": "Откройте предыдущий узел Восхождения"}
    spent_hero = _asc_entry_cost(asc_map.get(hero_id) or {"id": "", "nodes": []})
    if st["ascendancy_points_total"] - spent_hero < int(target["cost"]):
        return {"ok": False, "error": "Недостаточно очков Восхождения"}
    asc_map[hero_id] = {"id": asc_id, "nodes": cur_nodes + [node_id]}
    prof = get_or_create_meta_profile(uid)
    active = asc_map.get(prof["active_hero"] or "tanya") or {"id": "", "nodes": []}
    _db_run(
        "UPDATE player_talents SET ascendancy_map=%s, ascendancy_id=%s, ascendancy_nodes=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_talents SET ascendancy_map=?, ascendancy_id=?, ascendancy_nodes=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        (json.dumps(asc_map, ensure_ascii=False), active["id"], json.dumps(active["nodes"], ensure_ascii=False), uid),
    )
    return {"ok": True, "talents": get_talents_state(uid)}


def reset_talents(user_id: int) -> dict:
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    st = get_talents_state(uid)
    cost = st["reset_cost"]
    if prof["tugriki"] < cost:
        return {"ok": False, "error": f"Нужно {cost} Тугриков для сброса"}
    new_bal = prof["tugriki"] - cost
    _db_run(
        "UPDATE player_meta SET tugriki=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_meta SET tugriki=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        (new_bal, uid),
    )
    _db_run(
        "UPDATE player_talents SET unlocked_nodes=%s, ascendancy_id='', ascendancy_nodes='[]', ascendancy_map='{}', reset_count=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_talents SET unlocked_nodes=?, ascendancy_id='', ascendancy_nodes='[]', ascendancy_map='{}', reset_count=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        ('["origin"]', st["reset_count"] + 1, uid),
    )
    return {"ok": True, "tugriki": new_bal, "talents": get_talents_state(uid)}


def reset_hero_ascendancy(user_id: int, hero_id: str | None = None) -> dict:
    """Free reset of the active (or specified) hero's Ascendancy tree so player can switch."""
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    target_hero = str(hero_id or prof["active_hero"] or "tanya")
    st = get_talents_state(uid)
    asc_map = dict(st["ascendancy_map"])
    asc_map.pop(target_hero, None)
    active = asc_map.get(prof["active_hero"] or "tanya") or {"id": "", "nodes": []}
    _db_run(
        "UPDATE player_talents SET ascendancy_map=%s, ascendancy_id=%s, ascendancy_nodes=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_talents SET ascendancy_map=?, ascendancy_id=?, ascendancy_nodes=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        (json.dumps(asc_map, ensure_ascii=False), active["id"], json.dumps(active["nodes"], ensure_ascii=False), uid),
    )
    return {"ok": True, "talents": get_talents_state(uid)}


def unlock_hero(user_id: int, hero_id: str, *, free: bool = False) -> dict:
    uid = int(user_id)
    if hero_id not in _VALID_HERO_IDS:
        return {"ok": False, "error": "Неизвестный герой"}
    prof = get_or_create_meta_profile(uid)
    if hero_id in prof["unlocked_heroes"]:
        return {"ok": False, "error": "Герой уже открыт"}
    if not free and prof["tugriki"] < HERO_UNLOCK_COST:
        return {"ok": False, "error": f"Нужно {HERO_UNLOCK_COST} Тугриков"}
    new_bal = prof["tugriki"] if free else prof["tugriki"] - HERO_UNLOCK_COST
    new_heroes = prof["unlocked_heroes"] + [hero_id]
    _save_meta_fields(
        uid, prof["xp"], prof["level"], new_bal, new_heroes, prof["story_cleared_tanya"],
        prof["selected_cosmetics"], prof["owned_cosmetics"], prof["stats"], prof["ascendancy_points_bonus"],
    )
    from .achievements import sync_achievement_metrics
    sync_achievement_metrics(uid, {}, set_max={"heroes_unlocked": len(new_heroes)})
    return {"ok": True, "profile": get_or_create_meta_profile(uid)}


def handle_cosmetic_action(user_id: int, slot: str, cosmetic_id: str) -> dict:
    uid = int(user_id)
    pool = COSMETICS.get(slot)
    if not pool:
        return {"ok": False, "error": "Неизвестный слот косметики"}
    item = next((x for x in pool if x["id"] == cosmetic_id), None)
    if not item:
        return {"ok": False, "error": "Предмет не найден"}
    prof = get_or_create_meta_profile(uid)
    owned = list(prof["owned_cosmetics"])
    bal = prof["tugriki"]
    if cosmetic_id not in owned:
        if item.get("event_top"):
            return {"ok": False, "error": f"Эксклюзив Топ-{item['event_top']} по итогам ивента"}
        price = int(item.get("price", 0))
        if bal < price:
            return {"ok": False, "error": f"Нужно {price} Тугриков"}
        bal -= price
        owned.append(cosmetic_id)
    selected = dict(prof["selected_cosmetics"])
    selected[slot] = cosmetic_id
    _save_meta_fields(
        uid, prof["xp"], prof["level"], bal, prof["unlocked_heroes"], prof["story_cleared_tanya"],
        selected, owned, prof["stats"], prof["ascendancy_points_bonus"],
    )
    return {"ok": True, "profile": get_or_create_meta_profile(uid)}


def award_run_rewards(
    user_id: int,
    damage: int,
    mode: str = "story",
    won: bool = False,
    stage: int = 0,
    endless_wave: int = 0,
    is_starter_lv1: bool = False,
    battle_won: bool = False,
    enemy_kind: str = "",
    synergies_triggered: int = 0,
    summons_spawned: int = 0,
    starter_lv1: bool = False,
    bonus_tugriki: int = 0,
    win_metric: str = "",
    fork_tug_pct: float = 0.0,
    run_id: str = "",
    run_total: int = 0,
    difficulty: int = 0,
) -> dict:
    damage = min(max(0, int(damage)), 100000)
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    talents = get_talents_state(uid)
    t_stats = talents["computed_stats"]

    base_xp = damage_to_xp(damage, mode)
    gained_xp = int(round(base_xp * (1.0 + float(t_stats.get("xp_pct", 0.0)))))

    from game_data.story import STORY_TUGRIKI_BY_STAGE
    from game_data.skills_tree import MODE_COEFFICIENTS
    coef = float(MODE_COEFFICIENTS.get(mode, 1.0))
    if mode == "story":
        # Спека §2.2: платим за каждый выигранный бой (босс этапа), а не только за
        # финальный full clear — иначе умереть на этапе 11 = 0 Тугриков за весь забег.
        raw_tug = int(STORY_TUGRIKI_BY_STAGE.get(max(1, int(stage)), 80)) if (won or battle_won) else 0
    elif mode == "endless":
        raw_tug = max(12, int(endless_wave or stage) * 15)
    elif mode in ("event_active", "event_archive"):
        raw_tug = max(20, int(round((max(0, damage) ** 0.55) * 2.4)))
    else:
        raw_tug = 15
    gained_tugriki = max(0, int(round(raw_tug * coef * (1.0 + float(t_stats.get("tugriki_pct", 0.0))) * (1.0 + max(0.0, min(0.2, float(fork_tug_pct or 0.0)))))))
    # Бесконечный рогалик: сундук Тугриков за босса круга (узел 5, каждые 5 волн).
    if mode == "endless" and battle_won and enemy_kind == "boss":
        gained_tugriki += min(320, 12 * max(1, int(endless_wave or 1)))

    xp = prof["xp"] + gained_xp
    lv = prof["level"]
    leveled_up = 0
    while lv < MAX_PROFILE_LEVEL:
        req = xp_to_next_level(lv)
        if xp < req:
            break
        xp -= req
        lv += 1
        leveled_up += 1

    stats = dict(prof["stats"])
    stats["total_damage"] = int(stats.get("total_damage", 0)) + max(0, int(damage))
    # Клиент шлёт накопленный урон забега: храним метку забега и уже оплаченный
    # total, чтобы не платить XP повторно за тот же урон (см. game_score_api).
    if run_id:
        stats["score_run_id"] = str(run_id)[:64]
        stats["score_run_damage"] = max(0, int(run_total))
        if won:
            stats["score_won_run_id"] = str(run_id)[:64]
    if mode == "story" and won:
        stats["story_wins"] = int(stats.get("story_wins", 0)) + 1
    if mode == "endless":
        stats["max_endless_wave"] = max(int(stats.get("max_endless_wave", 0)), int(endless_wave or stage))
    if mode == "event_active":
        stats["sonya_runs"] = int(stats.get("sonya_runs", 0)) + 1
    if mode == "event_archive" and won and win_metric:
        stats[win_metric] = int(stats.get(win_metric, 0)) + 1

    # Акт I (этапы 1-8) открывает Акт II. Засчитываем и убийство босса 8-го этапа
    # (battle_won), и финальную победу забега — тогда любой купленный ГГ доступен сразу.
    act1_clear = mode == "story" and int(stage) >= 8 and (
        won or (battle_won and enemy_kind == "boss")
    )
    cleared_tanya = prof["story_cleared_tanya"] or act1_clear
    ap_bonus = prof["ascendancy_points_bonus"]
    if cleared_tanya and ap_bonus < 2:
        ap_bonus = 2

    # Акт II (этап 12): веха Восхождения +2 AP, ровно один раз за профиль.
    if mode == "story" and won and int(stage) >= 12 and not stats.get("act2_cleared"):
        stats["act2_cleared"] = 1
        ap_bonus = min(8, ap_bonus + 2)

    # Бесконечный: веха волны 20 больше НЕ платит AP (реш. 10) — AP платит только
    # сюжетка. Флаг оставляем: у существующих игроков выданные AP не отзываем.
    if mode == "endless" and int(endless_wave or 0) >= 20 and not stats.get("endless_wave20"):
        stats["endless_wave20"] = 1

    # Хардмод (реш. 9): +2 AP за первое полное прохождение ступени выше лучшей.
    # Идемпотентно: повторный клир/перепроход нижней ступени не платит.
    hardmode_ap_gained = 0
    if mode == "story" and won and int(stage) >= 12:
        hardmode_ap_gained = hardmode_ap_gain(stats, difficulty)

    first_clear_bonus = 0
    if act1_clear and not prof["story_cleared_tanya"]:
        first_clear_bonus = 600

    new_bal = prof["tugriki"] + gained_tugriki + first_clear_bonus + max(0, int(bonus_tugriki or 0))
    _save_meta_fields(
        uid, xp, lv, new_bal, prof["unlocked_heroes"], cleared_tanya,
        prof["selected_cosmetics"], prof["owned_cosmetics"], stats, ap_bonus,
    )

    from .achievements import sync_achievement_metrics
    from .allies import award_ally_xp
    ally_xp = 0
    if battle_won and enemy_kind == "creep":
        ally_xp = 5
    elif battle_won and enemy_kind == "boss":
        ally_xp = 20
    elif battle_won and mode in ("event_active", "event_archive"):
        ally_xp = 30
    updated_allies = award_ally_xp(uid, prof.get("active_allies", []), ally_xp) if ally_xp else None
    inc = {"total_damage": max(0, int(damage))}
    inc["tugriki_earned"] = gained_tugriki + first_clear_bonus + max(0, int(bonus_tugriki or 0))
    mx = {
        "max_endless_wave": int(stats.get("max_endless_wave", 0)),
        "hardmode_best_tier": max(0, int(stats.get("hardmode_best_tier", 0))),
        "hardmode_ap": max(0, int(stats.get("hardmode_ap", 0))),
    }
    if synergies_triggered:
        inc["synergies_triggered"] = synergies_triggered
    if summons_spawned:
        inc["summons_spawned"] = summons_spawned
    if mode == "story" and won:
        inc["story_wins"] = 1
        if starter_lv1 or is_starter_lv1:
            inc["starter_lv1_story_win"] = 1
    if mode == "event_active":
        inc["sonya_runs"] = 1
    if mode == "event_archive" and won and win_metric:
        inc[win_metric] = 1
    sync_achievement_metrics(uid, inc, set_max=mx)

    return {
        "gained_xp": gained_xp,
        "gained_tugriki": gained_tugriki,
        "gained_clear_bonus": max(0, int(bonus_tugriki or 0)),
        "leveled_up": leveled_up,
        "level": lv,
        "xp": xp,
        "xp_next": xp_to_next_level(lv),
        "tugriki": new_bal,
        "ally_xp": ally_xp,
        "allies": updated_allies,
        "hardmode_ap_gained": hardmode_ap_gained,
    }


def admin_update_meta(user_id: int, field: str, value: int) -> dict:
    """Админ-правка параметров меты игрока (Тугрики, Уровень, XP, SP бонус, AP, кейсы)."""
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    xp = prof["xp"]
    lv = prof["level"]
    tug = prof["tugriki"]
    ap_bonus = prof["ascendancy_points_bonus"]
    stats = dict(prof["stats"])
    val = int(value)

    if field == "tugriki":
        tug = max(0, min(9999999, val))
    elif field == "level":
        lv = max(1, min(MAX_PROFILE_LEVEL, val))
    elif field == "xp":
        xp = max(0, min(9999999, val))
    elif field == "skill_points_bonus":
        stats["skill_points_bonus"] = max(0, min(999, val))
    elif field == "ascendancy_points_bonus":
        # выше 12 — только админом (реш. 9 патча 2.1)
        ap_bonus = max(0, min(99, val))
    elif field == "free_standard_cases":
        stats["free_standard_cases"] = max(0, min(999, val))
    else:
        return prof

    _save_meta_fields(
        uid, xp, lv, tug, prof["unlocked_heroes"], prof["story_cleared_tanya"],
        prof["selected_cosmetics"], prof["owned_cosmetics"], stats, ap_bonus,
    )
    return get_or_create_meta_profile(uid)


def admin_meta_action(user_id: int, action: str) -> str:
    """Быстрые админ-действия над метой игрока."""
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    if action == "all_heroes":
        all_h = [h["id"] for h in HERO_ROSTER_META]
        _save_meta_fields(
            uid, prof["xp"], prof["level"], prof["tugriki"], all_h, True,
            prof["selected_cosmetics"], prof["owned_cosmetics"], prof["stats"], prof["ascendancy_points_bonus"],
        )
        return "Открыты все 6 ГГ (+доступ в Сюжет)"
    if action == "reset_tree":
        get_talents_state(uid)
        _db_run(
            "UPDATE player_talents SET unlocked_nodes=%s, ascendancy_id='', ascendancy_nodes='[]', ascendancy_map='{}', reset_count=0, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
            "UPDATE player_talents SET unlocked_nodes=?, ascendancy_id='', ascendancy_nodes='[]', ascendancy_map='{}', reset_count=0, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
            ('["origin"]', uid),
        )
        return "Дерево и Восхождение сброшены (счётчик сбросов = 0)"
    if action in ("cards_1", "cards_10"):
        from game_data.cards import CARDS
        target_lv = 10 if action == "cards_10" else 1
        for cid in CARDS:
            _db_run(
                "INSERT INTO player_cards (user_id, card_id, level) VALUES (%s, %s, %s) ON CONFLICT (user_id, card_id) DO UPDATE SET level=EXCLUDED.level;",
                "INSERT OR REPLACE INTO player_cards (user_id, card_id, level) VALUES (?, ?, ?);",
                (uid, cid, target_lv),
            )
        return f"Все карты выданы на Ур. {target_lv}"
    if action == "all_cosmetics":
        from game_data.shop_cases import COSMETICS
        owned = list(prof["owned_cosmetics"])
        for slot_items in COSMETICS.values():
            for item in slot_items:
                cid = str(item.get("id") or "")
                if cid and cid not in owned:
                    owned.append(cid)
        _save_meta_fields(
            uid, prof["xp"], prof["level"], prof["tugriki"], prof["unlocked_heroes"], prof["story_cleared_tanya"],
            prof["selected_cosmetics"], owned, prof["stats"], prof["ascendancy_points_bonus"],
        )
        return f"Выдана вся косметика ({len(owned)} шт.)"
    if action in ("ev_vlad_top3", "ev_vlad_top1", "ev_sonya_top3", "ev_sonya_top1"):
        ev_id = "vlad_husband" if "vlad" in action else "sonya_syphilis"
        rank = 1 if action.endswith("top1") else 3
        added = grant_event_rewards(uid, ev_id, rank)
        return f"Выданы награды {ev_id} (Топ-{rank}): +{len(added)} предметов"
    return "Неизвестное действие"


def grant_event_rewards(user_id: int, event_id: str, rank: int = 3) -> list[str]:
    """Идемпотентно выдаёт косметику за призовые места ивента (Топ-3 / Топ-1)."""
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    owned = list(prof["owned_cosmetics"])
    if event_id == "vlad_husband":
        pool = ["title_vlad_top3", "frame_top3_vhs", "back_top_gold"]
        if rank == 1:
            pool += ["frame_vlad_top1", "title_vlad_top1"]
    else:
        pool = ["frame_top3_vhs", "title_top3_raid", "back_top_gold"]
        if rank == 1:
            pool += ["frame_top1_crown", "title_top1_raid", "vfx_top_prism"]
    added = [cid for cid in pool if cid not in owned]
    if added:
        owned.extend(added)
        _save_meta_fields(
            uid, prof["xp"], prof["level"], prof["tugriki"], prof["unlocked_heroes"], prof["story_cleared_tanya"],
            prof["selected_cosmetics"], owned, prof["stats"], prof["ascendancy_points_bonus"],
        )
    return added


def get_public_player_profile(user_id: int) -> dict | None:
    """Публичный профиль игрока для просмотра из таблицы рейтинга."""
    uid = int(user_id)
    from .core import _db_run
    rows = _db_run(
        "SELECT display_name, username, best_score, wins_count, endless_best_wave, endless_best_score FROM game_scores WHERE user_id=%s;",
        "SELECT display_name, username, best_score, wins_count, endless_best_wave, endless_best_score FROM game_scores WHERE user_id=?;",
        (uid,),
        fetch=True,
    ) or []
    prof = get_or_create_meta_profile(uid)
    tl = get_talents_state(uid)
    from .shop import get_player_cards
    from .achievements import get_player_achievements
    achs = get_player_achievements(uid)
    r = rows[0] if rows else None
    return {
        "user_id": uid,
        "display_name": str(r[0] or f"Игрок #{uid}") if r else f"Игрок #{uid}",
        "username": str(r[1] or "") if r else "",
        "best_score": int(r[2] or 0) if r else 0,
        "wins_count": int(r[3] or 0) if r else 0,
        "endless_best_wave": int(r[4] or 0) if r else 0,
        "endless_best_score": int(r[5] or 0) if r else 0,
        "level": prof["level"],
        "active_hero": prof["active_hero"],
        "selected_cosmetics": prof["selected_cosmetics"],
        "unlocked_heroes_count": len(prof["unlocked_heroes"]),
        "cards_owned": len(get_player_cards(uid)),
        "achievements_done": sum(1 for a in achs if a["claimed"] or a["ready"]),
        "achievements_total": len(achs),
        "difficulty": max(0, int(prof["stats"].get("hardmode_best_tier", -1))),
        "hardmode_ap": max(0, int(prof["stats"].get("hardmode_ap", 0))),
        "computed_stats": tl["computed_stats"],
    }


def get_hardmode_progress(user_id: int) -> dict:
    """Прогресс хардмода игрока (ступени + AP-линейка)."""
    stats = get_or_create_meta_profile(user_id)["stats"]
    best = int(stats.get("hardmode_best_tier", -1))
    return {
        "best_tier": best,
        "cleared_tiers": sorted(int(x) for x in (stats.get("hardmode_cleared") or []) if str(x).lstrip("-").isdigit()),
        "ap": max(0, int(stats.get("hardmode_ap", 0))),
        "ap_cap": HARDMODE_AP_CAP,
        "next_tier": _clamp_tier(best + 1),
    }


def enrich_leaderboard_difficulty(rows: list[dict]) -> list[dict]:
    """Хук для рейтинга сюжета: добавляет каждому игроку его сложность.

    Однострочник в routes/web_api.py:
    `"leaderboard": enrich_leaderboard_difficulty(get_game_leaderboard(limit=50)),`
    (и так же в ответе game_score_api).
    """
    rows = rows or []
    ids = [int(r["user_id"]) for r in rows if r.get("user_id")]
    if not ids:
        return rows
    placeholders = ", ".join(["%s"] * len(ids))
    q = f"SELECT user_id, stats FROM player_meta WHERE user_id IN ({placeholders});"
    try:
        meta_rows = _db_run(q, q.replace("%s", "?"), tuple(ids), fetch=True) or []
    except Exception:
        return rows
    info = {}
    for uid, raw in meta_rows:
        st = _jloads(raw, {})
        best = int(st.get("hardmode_best_tier", -1))
        info[int(uid)] = (max(0, best), max(0, int(st.get("hardmode_ap", 0))))
    for row in rows:
        best, ap = info.get(int(row.get("user_id") or 0), (0, 0))
        row["difficulty"] = best
        row["difficulty_label"] = f"+{best}" if best > 0 else "Обычный"
        row["hardmode_ap"] = ap
    return rows


def get_meta_aggregate_stats() -> dict:
    """Сводная статистика по мета-профилям V2.0."""
    rows = _db_run(
        "SELECT COUNT(*), COALESCE(SUM(tugriki), 0), COALESCE(MAX(level), 1) FROM player_meta;",
        "SELECT COUNT(*), COALESCE(SUM(tugriki), 0), COALESCE(MAX(level), 1) FROM player_meta;",
        fetch=True,
    ) or []
    r = rows[0] if rows else (0, 0, 1)
    return {
        "meta_players": int(r[0] or 0),
        "total_tugriki": int(r[1] or 0),
        "max_level": int(r[2] or 1),
    }
