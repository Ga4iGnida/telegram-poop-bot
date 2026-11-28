import copy
import hashlib
import hmac
import json
import os
import time
import base64

# Секретный ключ для подписи токенов HTML5-игры
def _get_secret() -> bytes:
    token = os.getenv("BOT_TOKEN", "dev-secret-key")
    return hashlib.sha256(f"tanya-exes-90s:{token}".encode("utf-8")).digest()


def sign_game_token(payload: dict) -> str:
    data = dict(payload)
    data["ts"] = int(time.time())
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_get_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    return f"{b64}.{sig}"


def verify_game_token(token: str, max_age: int = 86400 * 7) -> dict | None:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.rsplit(".", 1)
        expected = hmac.new(_get_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()[:32]
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * ((4 - len(b64) % 4) % 4)
        raw = base64.urlsafe_b64decode((b64 + pad).encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        ts = int(data.get("ts", 0))
        if max_age and (time.time() - ts) > max_age:
            return None
        return data
    except Exception:
        return None


# --- Конфиг персонажей и карт (90-е, чат Дым'Ок + откалиброванный баланс) ---


from .heroes import HERO_TANYA, HEROES, ALLIES, MAX_ALLY_LEVEL, ally_xp_to_next
from .cards import CARDS, SYNERGIES
from .items import ITEMS
from .story import BOSSES, STORY, TUTORIAL_STEPS, STORY_EVENTS, STORY_ELITES, ENDLESS
from .events import RAID_EVENT, RAID_EVENTS
from .difficulty import (
    MAX_TIER as HARDMODE_MAX_TIER,
    AP_CAP as HARDMODE_AP_CAP,
    apply_tier_to_enemies,
    apply_score_multiplier as apply_hardmode_score,
    hardmode_ap_gain,
    hardmode_summary,
    score_mult as hardmode_score_mult,
)
from .skills_tree import (
    MAX_PROFILE_LEVEL,
    HERO_UNLOCK_COST,
    MODE_COEFFICIENTS,
    HERO_ROSTER_META,
    SKILL_TREE_NODES,
    HERO_ASCENDANCIES,
    damage_to_xp,
    xp_to_next_level,
    skill_reset_cost,
)
from .shop_cases import (
    MAX_CARD_LEVEL,
    DAILY_SHOP_PRICES,
    DAILY_SHOP_REROLL_COSTS,
    DUPLICATE_TUGRIKI,
    CASE_BANNERS,
    ACHIEVEMENTS,
    COSMETICS,
)

def _load_db_overrides() -> dict:
    """Лениво загружает переопределения баланса из БД без жёсткой циклической зависимости."""
    try:
        from database import get_game_overrides
        return get_game_overrides()
    except Exception:
        return {}


def _scale_stat_positive(val: int | float, mult: float) -> int:
    if val <= 0:
        return int(val)
    return max(1, int(round(val * mult)))


def _rebuild_card_level_texts(card_id: str, lv: dict, base_desc: str, base_short: str) -> tuple[str, str]:
    """Синхронизирует описания уровня карты с актуальными числовыми статами."""
    if card_id == "chair_pgvgv":
        d, st = int(lv.get("dmg", 15)), int(round(float(lv.get("stun", 0.25)) * 100))
        cr = int(round(float(lv.get("crit", 0.15)) * 100))
        return f"{d} ур. · {st}% стан · крит+", f"{d} урона (+{cr}% к шансу Крита). Шанс {st}% оглушить врага на 1 ход."
    if card_id == "idi_v_pen":
        d, b, a = int(lv.get("dmg", 6)), int(lv.get("block", 7)), int(lv.get("atk_strip", 3))
        return f"{d} ур. · +{b} щит", f"{d} урона, +{b} Брони и снимает до {a} усиления атаки врага."
    if card_id == "fact":
        d, e, pct = int(lv.get("dmg", 5)), int(lv.get("energy", 1)), int(round(float(lv.get("hp_pct", 0.5)) * 100))
        cn = int(round(float(lv.get("crit_next", 0.6)) * 100))
        return f"{d} пробив · +{e} ОД · +{cn}% крит", f"{d} урона сквозь броню. Если у врага <= {pct}% HP: +{e} ОД и +{cn}% к Криту на след. удар!"
    if card_id == "tarelochnitsa":
        d, w = int(lv.get("dmg", 4)), int(lv.get("weak", 2))
        return f"{d} ур. · {w}х -35% АТК", f"{d} урона и ослабляет атаки врага на 35% на {w} хода."
    if card_id == "steal_plates":
        d, b = int(lv.get("dmg", 9)), int(lv.get("block", 5))
        return f"Кража+{b} · {d} ур.", f"Крадёт всю броню врага себе, ещё +{b} Брони и {d} урона."
    if card_id == "balms_6":
        p = int(lv.get("poison", 5))
        return f"{p} стаков Яда", f"Вешает {p} стаков Яда (враг теряет HP каждый ход)."
    if card_id == "true_crime":
        hl, b, rg = int(lv.get("heal", 4)), int(lv.get("block", 5)), int(lv.get("rage", 12))
        cb = int(lv.get("crit_turns", lv.get("crit_buff", 2)))
        return f"+{hl} HP · +{b} щит · +20% крит", f"+{hl} HP, +{b} Брони, +{rg}% Ярости и +20% к шансу Крита на {cb} хода."
    if card_id == "upsell_inflave":
        b, hl, dr = int(lv.get("block", 10)), int(lv.get("heal", 8)), int(lv.get("draw", 2))
        return f"+{b} щит · +{hl} HP · +{dr}к", f"+{b} Брони, +{hl} HP и добор {dr} карт."
    if card_id == "threat_contract":
        bs, mu, rg = int(lv.get("base", 12)), round(float(lv.get("mult", 1.5)), 2), int(lv.get("rage", 15))
        return f"{bs}+{mu}x уёб. ур.", f"{bs} + ({mu} × рейтинг врага) урона. +{rg}% Ярости."
    if card_id == "biysk_bar":
        d, sd, e, rg = int(lv.get("dmg", 13)), int(lv.get("self_dmg", 5)), int(lv.get("energy", 2)), int(lv.get("rage", 25))
        return f"{d} ур. · +{e} ОД · 1/бой", f"{d} урона, себе -{sd} HP, +{e} Энергии и +{rg}% Ярости! (1 раз за бой)"
    if card_id == "poop_stamp":
        d, vl, dr = int(lv.get("dmg", 0)), int(lv.get("vuln", 2)), int(lv.get("draw", 1))
        dmg_part = f"{d} ур. и " if d > 0 else ""
        short_pre = f"{d} ур. · " if d > 0 else ""
        return f"{short_pre}{vl}х +35% · +20% крит", f"{dmg_part}Метка: враг получает +35% урона и +20% к Криту на {vl} х. + {dr} карта."
    if card_id == "pohui":
        b, dr, rg = int(lv.get("block", 15)), int(lv.get("draw", 1)), int(lv.get("rage", 0))
        rg_txt = f" и +{rg}% Ярости" if rg > 0 else ""
        return f"+{b} щит · +{dr}к · чист.", f"+{b} Брони, снимает все дебаффы, +{dr} карты{rg_txt}."
    if card_id == "support_tea":
        hl, b = int(lv.get("heal", 7)), int(lv.get("block", 4))
        return f"+{hl} HP · +{b} щит", f"Поддержка: +{hl} HP, +{b} Брони и снимает Яд."
    if card_id == "support_makeup":
        b, ct, rg = int(lv.get("block", 6)), int(lv.get("crit_turns", 2)), int(lv.get("rage", 10))
        return f"+{b} щит · +20% крит", f"Поддержка: +{b} Брони, +20% к Криту на {ct} хода и +{rg}% Ярости."
    if card_id == "support_pep_talk":
        b, hl, ct, dr = int(lv.get("block", 5)), int(lv.get("heal", 4)), int(lv.get("crit_turns", 2)), int(lv.get("draw", 1))
        return f"+{b} щит · +{hl} HP · 1/бой", f"Поддержка: +{b} Брони, +{hl} HP, +20% к Криту на {ct} хода и +{dr} карта (1 раз за бой)."
    if card_id == "pepper_spray":
        d, p, w = int(lv.get("dmg", 6)), int(lv.get("poison", 3)), int(lv.get("weak", 1))
        return f"{d} ур. · +{p} Яд · Слаб.", f"{d} урона, +{p} Яда и -35% АТК врага на {w} х."
    if card_id == "nokia_3310":
        d, st, rg = int(lv.get("dmg", 10)), int(round(float(lv.get("stun", 0.35)) * 100)), int(lv.get("rage", 8))
        return f"{d} ур. · {st}% стан", f"{d} урона, шанс {st}% оглушить врага и +{rg}% Ярости."
    if card_id == "kitchen_knife":
        d, cr = int(lv.get("dmg", 12)), int(round(float(lv.get("crit", 0.35)) * 100))
        return f"{d} пробив · +{cr}% крит", f"{d} урона сквозь броню (+{cr}% к Криту)."
    if card_id == "pelmeni_night":
        hl, e = int(lv.get("heal", 10)), int(lv.get("energy", 1))
        return f"+{hl} HP · +{e} ОД · 1/бой", f"+{hl} HP и +{e} Энергии (1 раз за бой)."
    if card_id == "iron_nerves":
        b, rf = int(lv.get("block", 9)), int(round(float(lv.get("reflect", 0.5)) * 100))
        return f"+{b} щит · {rf}% отр.", f"+{b} Брони и отражение {rf}% урона на 1 ход."
    if card_id == "blacklist_ban":
        sp, b = int(round(float(lv.get("strip_pct", 0.6)) * 100)), int(lv.get("block", 5))
        return f"-{sp}% щита · +{b} щит", f"Срезает {sp}% брони врага, даёт +{b} Брони и снимает 1 АТК врага."
    if card_id == "energy_coffee":
        e, dr, rg = int(lv.get("energy", 2)), int(lv.get("draw", 2)), int(lv.get("rage", 10))
        return f"+{e} ОД · +{dr}к · 1/бой", f"+{e} Энергии, добор {dr} карт и +{rg}% Ярости (1 раз за бой)."
    if card_id == "cassette_rewind":
        b, dr, ct = int(lv.get("block", 7)), int(lv.get("draw", 1)), int(lv.get("crit_turns", 2))
        return f"+{b} щит · +{dr}к · +20% крит", f"Поддержка: +{b} Брони, +{dr} карта и +20% к Криту на {ct} хода."
    if card_id == "biysk_fist":
        d, cr, a = int(lv.get("dmg", 18)), int(round(float(lv.get("crit", 0.2)) * 100)), int(lv.get("atk_strip", 3))
        return f"{d} ур. · +{cr}% крит", f"{d} урона (+{cr}% к Криту) и сбивает до {a} АТК врага."
    if card_id == "toxic_gossip":
        d, vl, p = int(lv.get("dmg", 4)), int(lv.get("vuln", 2)), int(lv.get("poison", 4))
        return f"{d} ур. · Уязв. · +{p} Яд", f"{d} урона, Уязвимость (+35% урона) на {vl} хода и +{p} Яда."
    if card_id == "leg_biysk_queen":
        d, b, rg = int(lv.get("dmg", 30)), int(lv.get("block", 14)), int(lv.get("rage", 25))
        return f"ЛЕГЕНДА · {d} пробив · КД 5", f"ЛЕГЕНДАРНАЯ (КД 5 х.): {d} урона сквозь броню (100% КРИТ!), +{b} Брони и +{rg}% Ярости."
    if card_id == "leg_venereal_storm":
        d, p = int(lv.get("dmg", 16)), int(lv.get("poison", 10))
        return f"ЛЕГЕНДА · +{p} Яд · КД 5", f"ЛЕГЕНДАРНАЯ (КД 5 х.): {d} чистого ур., +{p} Яда, -35% АТК и Уязвимость на 2 хода."
    if card_id == "leg_grandma_bat":
        d = int(lv.get("dmg", 26))
        return f"ЛЕГЕНДА · {d} ур.+СТАН · КД 5", f"ЛЕГЕНДАРНАЯ (КД 5 х.): {d} урона сквозь броню, 100% СТАН на 1 ход и обнуляет бонус АТК врага."
    if card_id == "leg_iron_sisterhood":
        hl, b, e = int(lv.get("heal", 20)), int(lv.get("block", 18)), int(lv.get("energy", 1))
        return f"ЛЕГЕНДА · +{hl} HP · +{b} щит", f"ЛЕГЕНДАРНАЯ (КД 5 х.): +{hl} HP, +{b} Брони, снимает ВСЕ дебаффы и +{e} ОД."
    if card_id == "leg_vhs_glitch":
        e, dr, ct, rg = int(lv.get("energy", 2)), int(lv.get("draw", 3)), int(lv.get("crit_turns", 2)), int(lv.get("rage", 20))
        return f"ЛЕГЕНДА · +{e} ОД · +{dr}к · КД 5", f"ЛЕГЕНДАРНАЯ (КД 5 х.): +{e} ОД, добор {dr} карт, +40% к Криту на {ct} хода и +{rg}% Ярости."
    return base_short, base_desc


def _apply_enemy_override(enemy: dict, ov: dict | None, hp_mult: float, dmg_mult: float, score_mult: float):
    """Применяет правки ХП, очков и атак + глобальные множители к боссу или крипу."""
    ov = ov or {}
    if "max_hp" in ov:
        enemy["max_hp"] = max(1, int(ov["max_hp"]))
    if hp_mult != 1.0:
        enemy["max_hp"] = _scale_stat_positive(enemy["max_hp"], hp_mult)

    if "score_reward" in ov:
        enemy["score_reward"] = max(0, int(ov["score_reward"]))
    if score_mult != 1.0:
        enemy["score_reward"] = max(0, int(round(enemy.get("score_reward", 0) * score_mult)))

    move_ovs = ov.get("moves") if isinstance(ov.get("moves"), dict) else {}
    for idx, mv in enumerate(enemy.get("moves", [])):
        m_ov = move_ovs.get(str(idx)) or move_ovs.get(mv.get("id", "")) or {}
        if "dmg" in m_ov:
            mv["dmg"] = max(0, int(m_ov["dmg"]))
        if "block" in m_ov:
            mv["block"] = max(0, int(m_ov["block"]))
        if "heal" in m_ov:
            mv["heal"] = max(0, int(m_ov["heal"]))
        if dmg_mult != 1.0 and mv.get("dmg", 0) > 0:
            mv["dmg"] = _scale_stat_positive(mv["dmg"], dmg_mult)

    p2 = enemy.get("phase2")
    if isinstance(p2, dict):
        if hp_mult != 1.0 and p2.get("shield", 0) > 0:
            p2["shield"] = _scale_stat_positive(p2["shield"], hp_mult)
        em = p2.get("extra_move")
        if isinstance(em, dict):
            if hp_mult != 1.0 and em.get("block", 0) > 0:
                em["block"] = _scale_stat_positive(em["block"], hp_mult)
            if dmg_mult != 1.0 and em.get("dmg", 0) > 0:
                em["dmg"] = _scale_stat_positive(em["dmg"], dmg_mult)


def summarize_game_overrides(overrides: dict | None) -> list[str]:
    """Возвращает человекочитаемый список всех активных правок баланса из БД."""
    if not overrides:
        return []
    lines: list[str] = []
    mult = overrides.get("multipliers") or {}
    mult_labels = {
        "enemy_hp": "ХП врагов",
        "enemy_dmg": "Урон врагов",
        "player_dmg": "Урон Тани",
        "score": "Множитель очков",
    }
    for k, label in mult_labels.items():
        if k in mult and float(mult[k]) != 1.0:
            lines.append(f"• Множитель {label}: <b>x{float(mult[k]):.2f}</b>")

    hero_ov = overrides.get("hero") or {}
    hero_labels = {
        "max_hp": "Таня Макс. HP",
        "energy_per_turn": "Таня ОД за ход",
        "ult_dmg": "Ульта Тани (база)",
        "ult_dmg_high": "Ульта Тани (8-10/10)",
        "ult_block": "Ульта Тани (щит)",
    }
    for k, label in hero_labels.items():
        if k in hero_ov:
            lines.append(f"• {label}: <b>{hero_ov[k]}</b>")

    for cid, c_ov in (overrides.get("cards") or {}).items():
        if not c_ov:
            continue
        cname = CARDS.get(cid, {}).get("name", cid)
        parts = [f"{k}={v}" for k, v in c_ov.items()]
        lines.append(f"• Карта «{cname}»: <b>{', '.join(parts)}</b>")

    enemy_names = {}
    for b in BOSSES:
        enemy_names[b["id"]] = f"Босс {b['name']}"
        for cr in b.get("creeps", []):
            enemy_names[cr["id"]] = f"Крип {cr['name']}"
    for eid, e_ov in (overrides.get("enemies") or {}).items():
        if not e_ov:
            continue
        ename = enemy_names.get(eid, eid)
        parts = []
        if "max_hp" in e_ov:
            parts.append(f"HP={e_ov['max_hp']}")
        if "score_reward" in e_ov:
            parts.append(f"очки={e_ov['score_reward']}")
        if isinstance(e_ov.get("moves"), dict) and e_ov["moves"]:
            parts.append(f"атак изм.: {len(e_ov['moves'])}")
        if parts:
            lines.append(f"• {ename}: <b>{', '.join(parts)}</b>")

    for aid, a_ov in (overrides.get("allies") or {}).items():
        if not a_ov:
            continue
        aname = ALLIES.get(aid, {}).get("name", aid)
        parts = [f"{k}={v}" for k, v in a_ov.items()]
        lines.append(f"• Подруга {aname}: <b>{', '.join(parts)}</b>")

    return lines



_CFG_CACHE: tuple[str, dict] | None = None


def normalize_maintenance_testers(raw) -> list[dict]:
    """Нормализует список тестеров с доступом в режиме техработ."""
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    seen_uids: set[int] = set()
    seen_uns: set[str] = set()
    for item in raw:
        uid: int | None = None
        username = ""
        label = ""
        if isinstance(item, dict):
            raw_uid = item.get("uid")
            if raw_uid is not None and str(raw_uid).strip().lstrip("-").isdigit():
                uid = int(raw_uid)
            username = str(item.get("username") or "").strip().lstrip("@").lower()
            label = str(item.get("label") or "").strip()
        elif isinstance(item, int) and not isinstance(item, bool):
            uid = int(item)
        elif isinstance(item, str):
            s = item.strip()
            if s.lstrip("-").isdigit():
                uid = int(s)
            else:
                username = s.lstrip("@").lower()
        if uid is None and not username:
            continue
        if uid is not None and uid in seen_uids:
            continue
        if username and username in seen_uns:
            continue
        if uid is not None:
            seen_uids.add(uid)
        if username:
            seen_uns.add(username)
        if not label:
            label = f"@{username}" if username else f"id:{uid}"
        out.append({"uid": uid, "username": username, "label": label})
    return out


def get_admin_settings() -> dict:
    """Быстрый доступ к admin_settings без глубокого копирования всего конфига."""
    ov = _load_db_overrides()
    settings_ov = ov.get("settings") or {}
    return {
        "maintenance": bool(settings_ov.get("maintenance", False)),
        "maintenance_msg": str(settings_ov.get("maintenance_msg") or "Игра на техобслуживании — скоро вернёмся!"),
        "maintenance_testers": normalize_maintenance_testers(settings_ov.get("maintenance_testers")),
        "freeze_leaderboard": bool(settings_ov.get("freeze_leaderboard", False)),
        "announcement": str(settings_ov.get("announcement") or "").strip(),
        "patch_note_id": str(settings_ov.get("patch_note_id") or "").strip(),
        "patch_note_text": str(settings_ov.get("patch_note_text") or "").strip(),
    }


def _active_raid_event_id() -> str:
    """Активный ивент из БД; при недоступной БД — соевый фолбэк на Соню."""
    try:
        from database import get_active_event_id
        return get_active_event_id()
    except Exception:
        return "sonya_syphilis"


def get_client_game_config(overrides: dict | None = None) -> dict:
    """Возвращает конфиг игры с учётом динамических правок баланса и настроек из БД."""
    global _CFG_CACHE
    if overrides is None:
        try:
            import database as _db
            raw_key = f"{_db.get_setting('game_overrides', '')}|{_active_raid_event_id()}"
        except Exception:
            raw_key = ""
        cached = _CFG_CACHE
        if cached is not None and cached[0] == raw_key:
            return cached[1]
        ov = _load_db_overrides()
    else:
        raw_key = None
        ov = overrides or {}
    hero = copy.deepcopy(HERO_TANYA)
    allies = copy.deepcopy(ALLIES)
    cards = copy.deepcopy(CARDS)
    bosses = copy.deepcopy(BOSSES)

    mult_ov = ov.get("multipliers") or {}
    enemy_hp_mult = max(0.1, min(10.0, float(mult_ov.get("enemy_hp", 1.0))))
    enemy_dmg_mult = max(0.1, min(10.0, float(mult_ov.get("enemy_dmg", 1.0))))
    player_dmg_mult = max(0.1, min(10.0, float(mult_ov.get("player_dmg", 1.0))))
    score_mult = max(0.0, min(20.0, float(mult_ov.get("score", 1.0))))

    hero_ov = ov.get("hero") or {}
    if "max_hp" in hero_ov:
        hero["max_hp"] = max(10, int(hero_ov["max_hp"]))
    if "energy_per_turn" in hero_ov:
        hero["energy_per_turn"] = max(1, min(10, int(hero_ov["energy_per_turn"])))
    if "ult_dmg" in hero_ov:
        hero["ult"]["dmg"] = max(1, int(hero_ov["ult_dmg"]))
    if "ult_dmg_high" in hero_ov:
        hero["ult"]["dmg_high"] = max(1, int(hero_ov["ult_dmg_high"]))
    if "ult_block" in hero_ov:
        hero["ult"]["block"] = max(0, int(hero_ov["ult_block"]))
    if player_dmg_mult != 1.0:
        hero["ult"]["dmg"] = _scale_stat_positive(hero["ult"]["dmg"], player_dmg_mult)
        hero["ult"]["dmg_high"] = _scale_stat_positive(hero["ult"]["dmg_high"], player_dmg_mult)
    if hero_ov or player_dmg_mult != 1.0:
        u = hero["ult"]
        u["desc"] = f"{u['dmg']} чистого урона сквозь броню ({u['dmg_high']} по бывшим 8-10/10!), +{u['block']} Щита и 100% СТАН на 1 ход."

    cards_ov = ov.get("cards") or {}
    scalable_keys = ("dmg", "base", "block", "poison", "heal", "self_dmg")
    for cid, card in cards.items():
        c_ov = cards_ov.get(cid) or {}
        if "cost" in c_ov:
            card["cost"] = max(0, min(6, int(c_ov["cost"])))
        levels = card.get("levels", [])
        base_lv = levels[0] if levels else {}
        changed_stats = False
        for sk in scalable_keys:
            if sk in c_ov and levels:
                changed_stats = True
                orig_v = float(base_lv.get(sk, 0))
                new_v = max(0, int(c_ov[sk]))
                for idx, lv in enumerate(levels):
                    if idx == 0 or orig_v <= 0:
                        lv[sk] = new_v + (int(lv.get(sk, 0)) - int(orig_v) if idx > 0 and orig_v == 0 and sk in lv else 0)
                    else:
                        lv[sk] = max(0, int(round(float(lv.get(sk, 0)) * (new_v / orig_v))))
        if player_dmg_mult != 1.0:
            for lv in levels:
                if "dmg" in lv and lv["dmg"] > 0:
                    lv["dmg"] = _scale_stat_positive(lv["dmg"], player_dmg_mult)
                    changed_stats = True
                if "base" in lv and lv["base"] > 0:
                    lv["base"] = _scale_stat_positive(lv["base"], player_dmg_mult)
                    changed_stats = True
        if changed_stats and levels:
            for lv in levels:
                sd, ld = _rebuild_card_level_texts(cid, lv, lv.get("desc", ""), lv.get("short_desc", ""))
                lv["short_desc"] = sd
                lv["desc"] = ld
            card["short_desc"] = levels[0]["short_desc"]
            card["desc"] = levels[0]["desc"]

    enemies_ov = ov.get("enemies") or {}
    for b in bosses:
        _apply_enemy_override(b, enemies_ov.get(b["id"]), enemy_hp_mult, enemy_dmg_mult, score_mult)
        for cr in b.get("creeps", []):
            _apply_enemy_override(cr, enemies_ov.get(cr["id"]), enemy_hp_mult, enemy_dmg_mult, score_mult)

    allies_ov = ov.get("allies") or {}
    if "liza" in allies_ov:
        lov = allies_ov["liza"]
        liza = allies["liza"]
        if "cooldown" in lov:
            liza["cooldown"] = max(1, min(10, int(lov["cooldown"])))
        if "required_uses" in lov:
            liza["ult"]["required_uses"] = max(1, min(10, int(lov["required_uses"])))
        if "ult_dmg" in lov:
            liza["ult"]["poison_instant"] = max(1, int(lov["ult_dmg"]))
        if "ult_poison" in lov:
            liza["ult"]["poison_stacks"] = max(0, int(lov["ult_poison"]))
        if "skill1_block" in lov:
            liza["skills"][0]["block"] = max(0, int(lov["skill1_block"]))
        if "skill1_dmg" in lov:
            liza["skills"][0]["dmg"] = max(0, int(lov["skill1_dmg"]))
        if "skill2_dmg" in lov:
            liza["skills"][1]["dmg"] = max(0, int(lov["skill2_dmg"]))
        s0, s1, lu = liza["skills"][0], liza["skills"][1], liza["ult"]
        s0["desc"] = f"+{s0.get('block', 11)} Брони, Отражение 50% урона на 1 ход и {s0.get('dmg', 5)} урона язвой"
        s1["desc"] = f"Снимает броню и ярость босса, {s1.get('dmg', 7)} урона и -35% атаки врага (2 х.)"
        lu["desc"] = f"Депрессия Тане (-25% урона от карт на {lu.get('depression_turns', 3)} х.), а врагу — Венерический букет: {lu['poison_instant']} урона ядом сквозь броню и +{lu['poison_stacks']} стаков Яда!"

    if "rita" in allies_ov:
        rov = allies_ov["rita"]
        rita = allies["rita"]
        if "cooldown" in rov:
            rita["cooldown"] = max(1, min(10, int(rov["cooldown"])))
        if "required_uses" in rov:
            rita["ult"]["required_uses"] = max(1, min(10, int(rov["required_uses"])))
        if "ult_heal" in rov:
            rita["ult"]["heal"] = max(0, int(rov["ult_heal"]))
        if "ult_block" in rov:
            rita["ult"]["block"] = max(0, int(rov["ult_block"]))
        if "ult_dmg" in rov:
            rita["ult"]["dmg"] = max(1, int(rov["ult_dmg"]))
        if "ult_dmg_high" in rov:
            rita["ult"]["dmg_high"] = max(1, int(rov["ult_dmg_high"]))
        if "skill1_dmg" in rov:
            rita["skills"][0]["dmg"] = max(1, int(rov["skill1_dmg"]))
        if "skill1_dmg_high" in rov:
            rita["skills"][0]["dmg_high"] = max(1, int(rov["skill1_dmg_high"]))
        if "skill2_heal" in rov:
            rita["skills"][1]["heal"] = max(0, int(rov["skill2_heal"]))
        s0, s1, ru = rita["skills"][0], rita["skills"][1], rita["ult"]
        s0["desc"] = f"{s0.get('dmg', 15)} урона ({s0.get('dmg_high', 21)} по 8-10/10!) сквозь броню и -35% атаки врага (2 х.)"
        s1["desc"] = f"Лечит +{s1.get('heal', 14)} HP (спасает от гастрита) и снимает все дебаффы"
        ru["desc"] = f"+{ru['heal']} HP, +{ru['block']} Щита, +{ru['energy']} ОД, снимает ВСЕ дебаффы (вкл. Депрессию!), {ru['dmg']} ({ru['dmg_high']} по 8-10/10!) ур. сквозь броню и СТАН!"

    settings_ov = ov.get("settings") or {}
    admin_settings = {
        "maintenance": bool(settings_ov.get("maintenance", False)),
        "maintenance_msg": str(settings_ov.get("maintenance_msg") or "Игра на техобслуживании — скоро вернёмся!"),
        "maintenance_testers": normalize_maintenance_testers(settings_ov.get("maintenance_testers")),
        "freeze_leaderboard": bool(settings_ov.get("freeze_leaderboard", False)),
        "announcement": str(settings_ov.get("announcement") or "").strip(),
        "patch_note_id": str(settings_ov.get("patch_note_id") or "").strip(),
        "patch_note_text": str(settings_ov.get("patch_note_text") or "").strip(),
    }

    result = {
        "hero": hero,
        "heroes": copy.deepcopy(HEROES),
        "allies": allies,
        "cards": cards,
        "bosses": bosses,
        "synergies": copy.deepcopy(SYNERGIES),
        "items": copy.deepcopy(ITEMS),
        "story": STORY,
        "story_fork": {"events": copy.deepcopy(STORY_EVENTS), "elites": copy.deepcopy(STORY_ELITES)},
        "endless": copy.deepcopy(ENDLESS),
        "tutorial": TUTORIAL_STEPS,
        "multipliers": {
            "enemy_hp": enemy_hp_mult,
            "enemy_dmg": enemy_dmg_mult,
            "player_dmg": player_dmg_mult,
            "score": score_mult,
        },
        "admin_settings": admin_settings,
        "hardmode": hardmode_summary(),
        "raid_event": copy.deepcopy(RAID_EVENTS.get(_active_raid_event_id()) or RAID_EVENT),
        "raid_events": [copy.deepcopy(cfg) for cfg in RAID_EVENTS.values()],
        "meta_config": {
            "max_level": MAX_PROFILE_LEVEL,
            "max_card_level": MAX_CARD_LEVEL,
            "hero_unlock_cost": HERO_UNLOCK_COST,
            "hero_roster": HERO_ROSTER_META,
            "skill_tree": SKILL_TREE_NODES,
            "ascendancies": HERO_ASCENDANCIES,
            "case_banners": CASE_BANNERS,
            "daily_shop_prices": DAILY_SHOP_PRICES,
            "daily_shop_reroll_costs": DAILY_SHOP_REROLL_COSTS,
            "duplicate_tugriki": DUPLICATE_TUGRIKI,
            "achievements": ACHIEVEMENTS,
            "cosmetics": COSMETICS,
        },
    }
    if overrides is None and raw_key is not None:
        _CFG_CACHE = (raw_key, result)
    return result
