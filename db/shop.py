import json
import random
from datetime import datetime, timezone, timedelta

from game_data.cards import CARDS
from game_data.shop_cases import (
    MAX_CARD_LEVEL,
    DAILY_SHOP_PRICES,
    DAILY_SHOP_REROLL_COSTS,
    DUPLICATE_TUGRIKI,
    CASE_BANNERS,
)
from .core import _db_run
from .profiles import get_or_create_meta_profile, add_tugriki, _jloads


def _today_key() -> str:
    return datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d")


def get_player_cards(user_id: int) -> dict[str, int]:
    uid = int(user_id)
    rows = _db_run(
        "SELECT card_id, level FROM player_cards WHERE user_id=%s;",
        "SELECT card_id, level FROM player_cards WHERE user_id=?;",
        (uid,),
        fetch=True,
    )
    owned = {str(r[0]): max(1, min(MAX_CARD_LEVEL, int(r[1] or 1))) for r in rows}
    if not owned:
        starter_ids = [cid for cid, c in CARDS.items() if c.get("starter")]
        for cid in starter_ids:
            _db_run(
                "INSERT INTO player_cards (user_id, card_id, level) VALUES (%s, %s, 1) ON CONFLICT (user_id, card_id) DO NOTHING;",
                "INSERT OR IGNORE INTO player_cards (user_id, card_id, level) VALUES (?, ?, 1);",
                (uid, cid),
            )
            owned[cid] = 1
    return owned


def _grant_card_copy(uid: int, card_id: str) -> dict:
    """Grants 1 card copy HS-style: new -> Lv 1, owned (<10) -> +1 Lv, Lv 10 -> Tugriki."""
    owned = get_player_cards(uid)
    card = CARDS.get(card_id, {})
    rarity = card.get("rarity", "common")
    if card_id not in owned:
        _db_run(
            "INSERT INTO player_cards (user_id, card_id, level) VALUES (%s, %s, 1) ON CONFLICT (user_id, card_id) DO NOTHING;",
            "INSERT OR IGNORE INTO player_cards (user_id, card_id, level) VALUES (?, ?, 1);",
            (uid, card_id),
        )
        return {"card_id": card_id, "name": card.get("name", card_id), "rarity": rarity, "status": "new", "level": 1, "tugriki": 0}
    cur_lv = owned[card_id]
    if cur_lv < MAX_CARD_LEVEL:
        new_lv = cur_lv + 1
        _db_run(
            "UPDATE player_cards SET level=%s WHERE user_id=%s AND card_id=%s;",
            "UPDATE player_cards SET level=? WHERE user_id=? AND card_id=?;",
            (new_lv, uid, card_id),
        )
        return {"card_id": card_id, "name": card.get("name", card_id), "rarity": rarity, "status": "upgrade", "level": new_lv, "tugriki": 0}
    refund = int(DUPLICATE_TUGRIKI.get(rarity, 15))
    add_tugriki(uid, refund)
    return {"card_id": card_id, "name": card.get("name", card_id), "rarity": rarity, "status": "duplicate_max", "level": MAX_CARD_LEVEL, "tugriki": refund}


def _build_daily_slots(owned: dict[str, int]) -> list[dict]:
    not_max = [c for cid, c in CARDS.items() if owned.get(cid, 0) < MAX_CARD_LEVEL]
    if not not_max:
        not_max = list(CARDS.values())

    def pick_by_rarity(rarities: list[str], used: set[str]) -> dict:
        pool = [c for c in not_max if c.get("rarity", "common") in rarities and c["id"] not in used]
        if not pool:
            pool = [c for c in not_max if c["id"] not in used] or not_max
        return random.choice(pool)

    wanted = [
        ["common"],
        ["common"],
        ["rare"],
        ["rare"],
        ["epic"],
        ["legendary"] if random.random() < 0.25 else ["epic", "rare"],
    ]
    used: set[str] = set()
    slots = []
    disc_idx = random.randint(0, len(wanted) - 1)
    for idx, rar in enumerate(wanted):
        c = pick_by_rarity(rar, used)
        used.add(c["id"])
        r = c.get("rarity", "common")
        base_price = int(DAILY_SHOP_PRICES.get(r, 60))
        discount = 20 if idx == disc_idx else 0
        price = int(round(base_price * (100 - discount) / 100.0))
        slots.append({
            "slot": idx,
            "card_id": c["id"],
            "rarity": r,
            "base_price": base_price,
            "discount_pct": discount,
            "price": price,
            "bought": False,
        })
    return slots


def get_daily_shop(user_id: int) -> dict:
    uid = int(user_id)
    day = _today_key()
    owned = get_player_cards(uid)
    rows = _db_run(
        "SELECT slots, reroll_count FROM player_daily_shop WHERE user_id=%s AND shop_date=%s;",
        "SELECT slots, reroll_count FROM player_daily_shop WHERE user_id=? AND shop_date=?;",
        (uid, day),
        fetch=True,
    )
    if not rows:
        slots = _build_daily_slots(owned)
        rerolls = 0
        _db_run(
            "INSERT INTO player_daily_shop (user_id, shop_date, slots, reroll_count) VALUES (%s, %s, %s, 0) ON CONFLICT (user_id, shop_date) DO NOTHING;",
            "INSERT OR IGNORE INTO player_daily_shop (user_id, shop_date, slots, reroll_count) VALUES (?, ?, ?, 0);",
            (uid, day, json.dumps(slots)),
        )
    else:
        slots = _jloads(rows[0][0], [])
        rerolls = max(0, int(rows[0][1] or 0))
    reroll_cost = DAILY_SHOP_REROLL_COSTS[min(rerolls, len(DAILY_SHOP_REROLL_COSTS) - 1)]
    return {"shop_date": day, "slots": slots, "reroll_count": rerolls, "reroll_cost": reroll_cost}


def reroll_daily_shop(user_id: int) -> dict:
    uid = int(user_id)
    prof = get_or_create_meta_profile(uid)
    shop = get_daily_shop(uid)
    cost = int(shop["reroll_cost"])
    if prof["tugriki"] < cost:
        return {"ok": False, "error": f"Нужно {cost} Тугриков"}
    add_tugriki(uid, -cost)
    owned = get_player_cards(uid)
    new_slots = _build_daily_slots(owned)
    new_rc = shop["reroll_count"] + 1
    _db_run(
        "UPDATE player_daily_shop SET slots=%s, reroll_count=%s WHERE user_id=%s AND shop_date=%s;",
        "UPDATE player_daily_shop SET slots=?, reroll_count=? WHERE user_id=? AND shop_date=?;",
        (json.dumps(new_slots), new_rc, uid, shop["shop_date"]),
    )
    return {"ok": True, "shop": get_daily_shop(uid), "tugriki": prof["tugriki"] - cost}


def buy_daily_shop_slot(user_id: int, slot_idx: int) -> dict:
    uid = int(user_id)
    shop = get_daily_shop(uid)
    slots = shop["slots"]
    if not (0 <= slot_idx < len(slots)):
        return {"ok": False, "error": "Слот не найден"}
    slot = slots[slot_idx]
    if slot.get("bought"):
        return {"ok": False, "error": "Карта уже куплена сегодня"}
    prof = get_or_create_meta_profile(uid)
    price = int(slot["price"])
    if prof["tugriki"] < price:
        return {"ok": False, "error": f"Нужно {price} Тугриков"}
    add_tugriki(uid, -price)
    grant = _grant_card_copy(uid, slot["card_id"])
    slot["bought"] = True
    _db_run(
        "UPDATE player_daily_shop SET slots=%s WHERE user_id=%s AND shop_date=%s;",
        "UPDATE player_daily_shop SET slots=? WHERE user_id=? AND shop_date=?;",
        (json.dumps(slots), uid, shop["shop_date"]),
    )
    _sync_collection_achievements(uid)
    return {"ok": True, "grant": grant, "shop": get_daily_shop(uid), "cards": get_player_cards(uid), "tugriki": get_or_create_meta_profile(uid)["tugriki"]}


def get_pity_states(user_id: int) -> dict[str, dict]:
    uid = int(user_id)
    out = {}
    for bid, banner in CASE_BANNERS.items():
        rows = _db_run(
            "SELECT pulls_since_rare, pulls_since_epic, pulls_since_leg, guaranteed_featured FROM player_gacha_pity WHERE user_id=%s AND banner_id=%s;",
            "SELECT pulls_since_rare, pulls_since_epic, pulls_since_leg, guaranteed_featured FROM player_gacha_pity WHERE user_id=? AND banner_id=?;",
            (uid, bid),
            fetch=True,
        )
        if not rows:
            _db_run(
                "INSERT INTO player_gacha_pity (user_id, banner_id) VALUES (%s, %s) ON CONFLICT (user_id, banner_id) DO NOTHING;",
                "INSERT OR IGNORE INTO player_gacha_pity (user_id, banner_id) VALUES (?, ?);",
                (uid, bid),
            )
            r = (0, 0, 0, 0)
        else:
            r = rows[0]
        out[bid] = {
            "banner_id": bid,
            "pulls_since_rare": int(r[0] or 0),
            "pulls_since_epic": int(r[1] or 0),
            "pulls_since_leg": int(r[2] or 0),
            "leg_hard_pity": int(banner["leg_hard_pity"]),
            "guaranteed_featured": bool(r[3]),
        }
    return out


def _roll_rarity_with_pity(pity: dict, banner: dict) -> str:
    pity["pulls_since_rare"] += 1
    pity["pulls_since_epic"] += 1
    pity["pulls_since_leg"] += 1

    # Hard & soft legendary pity (Genshin style)
    if pity["pulls_since_leg"] >= banner["leg_hard_pity"]:
        rarity = "legendary"
    else:
        leg_prob = float(banner["odds"]["legendary"])
        if pity["pulls_since_leg"] >= banner["leg_soft_pity"]:
            span = max(1, banner["leg_hard_pity"] - banner["leg_soft_pity"])
            step = pity["pulls_since_leg"] - banner["leg_soft_pity"] + 1
            leg_prob = min(0.85, leg_prob + (0.65 * step / span))

        roll = random.random()
        if roll < leg_prob:
            rarity = "legendary"
        elif pity["pulls_since_epic"] >= banner["epic_pity"] or roll < leg_prob + float(banner["odds"]["epic"]):
            rarity = "epic"
        elif pity["pulls_since_rare"] >= banner["rare_pity"] or roll < leg_prob + float(banner["odds"]["epic"]) + float(banner["odds"]["rare"]):
            rarity = "rare"
        else:
            rarity = "common"

    if rarity == "legendary":
        pity["pulls_since_leg"] = 0
        pity["pulls_since_epic"] = 0
        pity["pulls_since_rare"] = 0
    elif rarity == "epic":
        pity["pulls_since_epic"] = 0
        pity["pulls_since_rare"] = 0
    elif rarity == "rare":
        pity["pulls_since_rare"] = 0
    return rarity


def _roll_rarity_no_pity(banner: dict, leg_prob: float) -> str:
    roll = random.random()
    if roll < leg_prob:
        return "legendary"
    if roll < leg_prob + float(banner["odds"]["epic"]):
        return "epic"
    if roll < leg_prob + float(banner["odds"]["epic"]) + float(banner["odds"]["rare"]):
        return "rare"
    return "common"


def open_case_banner(user_id: int, banner_id: str) -> dict:
    uid = int(user_id)
    banner = CASE_BANNERS.get(banner_id)
    if not banner:
        return {"ok": False, "error": "Кейс не найден"}
    prof = get_or_create_meta_profile(uid)
    stats = dict(prof["stats"])
    free_cases = int(stats.get("free_standard_cases", 0)) if banner_id == "standard" else 0
    used_free = False
    if free_cases > 0:
        stats["free_standard_cases"] = free_cases - 1
        used_free = True
    else:
        price = int(banner["price"])
        if prof["tugriki"] < price:
            return {"ok": False, "error": f"Нужно {price} Тугриков"}
        add_tugriki(uid, -price)

    pity = get_pity_states(uid)[banner_id]
    # Гарант считается по количеству открытых кейсов, а не по количеству карт.
    pity["pulls_since_rare"] += 1
    pity["pulls_since_epic"] += 1
    pity["pulls_since_leg"] += 1

    leg_prob = float(banner["odds"]["legendary"])
    if pity["pulls_since_leg"] >= banner["leg_soft_pity"]:
        span = max(1, banner["leg_hard_pity"] - banner["leg_soft_pity"])
        step = pity["pulls_since_leg"] - banner["leg_soft_pity"] + 1
        leg_prob = min(0.85, leg_prob + (0.65 * step / span))

    count = int(banner["cards_count"])
    rolled_rarities = [_roll_rarity_no_pity(banner, leg_prob) for _ in range(count)]
    if pity["pulls_since_leg"] >= banner["leg_hard_pity"] and "legendary" not in rolled_rarities:
        rolled_rarities[0] = "legendary"
    elif pity["pulls_since_epic"] >= banner["epic_pity"] and not any(r in ("epic", "legendary") for r in rolled_rarities):
        rolled_rarities[0] = "epic"
    elif pity["pulls_since_rare"] >= banner["rare_pity"] and not any(r in ("rare", "epic", "legendary") for r in rolled_rarities):
        rolled_rarities[0] = "rare"

    if "legendary" in rolled_rarities:
        pity["pulls_since_leg"] = 0
        pity["pulls_since_epic"] = 0
        pity["pulls_since_rare"] = 0
    elif "epic" in rolled_rarities:
        pity["pulls_since_epic"] = 0
        pity["pulls_since_rare"] = 0
    elif "rare" in rolled_rarities:
        pity["pulls_since_rare"] = 0

    rate_up = set(banner.get("rate_up_cards") or [])
    rewards = []
    highest_rarity = "common"
    rank_order = {"common": 0, "rare": 1, "epic": 2, "legendary": 3}

    for rarity in rolled_rarities:
        if rank_order[rarity] > rank_order[highest_rarity]:
            highest_rarity = rarity
        pool = [c["id"] for c in CARDS.values() if c.get("rarity", "common") == rarity]
        if not pool:
            pool = list(CARDS.keys())
        if rarity == "legendary" and rate_up:
            ru_pool = [cid for cid in pool if cid in rate_up]
            if ru_pool:
                if pity["guaranteed_featured"]:
                    pool = ru_pool
                    pity["guaranteed_featured"] = False
                elif random.random() < 0.50:
                    pool = ru_pool
                else:
                    pity["guaranteed_featured"] = True
        cid = random.choice(pool)
        rewards.append(_grant_card_copy(uid, cid))

    _db_run(
        """UPDATE player_gacha_pity SET pulls_since_rare=%s, pulls_since_epic=%s, pulls_since_leg=%s, guaranteed_featured=%s
           WHERE user_id=%s AND banner_id=%s;""",
        """UPDATE player_gacha_pity SET pulls_since_rare=?, pulls_since_epic=?, pulls_since_leg=?, guaranteed_featured=?
           WHERE user_id=? AND banner_id=?;""",
        (
            pity["pulls_since_rare"],
            pity["pulls_since_epic"],
            pity["pulls_since_leg"],
            1 if pity["guaranteed_featured"] else 0,
            uid,
            banner_id,
        ),
    )

    stats["cases_opened"] = int(stats.get("cases_opened", 0)) + 1
    _db_run(
        "UPDATE player_meta SET stats=%s, updated_at=CURRENT_TIMESTAMP WHERE user_id=%s;",
        "UPDATE player_meta SET stats=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?;",
        (json.dumps(stats, ensure_ascii=False), uid),
    )
    from .achievements import sync_achievement_metrics
    sync_achievement_metrics(uid, {"cases_opened": 1})
    _sync_collection_achievements(uid)

    return {
        "ok": True,
        "banner_id": banner_id,
        "used_free": used_free,
        "highest_rarity": highest_rarity,
        "rewards": rewards,
        "pity": get_pity_states(uid),
        "cards": get_player_cards(uid),
        "tugriki": get_or_create_meta_profile(uid)["tugriki"],
        "free_standard_cases": int(stats.get("free_standard_cases", 0)),
    }


def _sync_collection_achievements(uid: int):
    owned = get_player_cards(uid)
    legs = sum(1 for cid in owned if CARDS.get(cid, {}).get("rarity") == "legendary")
    maxed = sum(1 for lv in owned.values() if lv >= MAX_CARD_LEVEL)
    from .achievements import sync_achievement_metrics
    sync_achievement_metrics(uid, {}, set_max={"legendaries_owned": legs, "cards_at_max": maxed})
