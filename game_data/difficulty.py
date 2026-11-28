"""Хардмод сюжетки (волна D): ступени +0..+10, линейные статы, накопительные
модификаторы и AP-линейка.

Здесь только данные и чистая логика (без БД и без клиента): модуль используют
`game_data/__init__.py` (конфиг клиента), `db/profiles.py` (AP) и роуты хуками.
"""

MAX_TIER = 10
STAT_STEP = 0.30      # +30 п.п. к базовым статам за ступень: 100% → … → 400%
SCORE_STEP = 0.30     # рейтинг сюжета: очки × (1 + 0.3 × tier) (реш. 13)
AP_PER_TIER = 2
AP_CAP = 12
AP_PAID_TIERS = 6     # AP платят ступени 0..5, ступени 6..10 — нет (реш. 9)

# Модификаторы ступеней: у каждой ступени свой, накапливаются (tier 3 = моды 1+2+3).
# `hook` — что делает боевой движок (battle.js по id мода). Включены все 10.
TIER_MODIFIERS = [
    {
        "id": "atk_growth",
        "tier": 1,
        "val": 1,
        "label": "Наглость +1 АТК/ход",
        "desc": "В конце каждого хода враг получает +1 АТК (не больше +10 за бой).",
        "hook": {"kind": "enemy_turn_atk", "cap": 10},
        "status": "active",
    },
    {
        "id": "hm_start_shield",
        "tier": 2,
        "val": 0.12,
        "label": "Броня с порога",
        "desc": "Враг начинает бой со щитом в 12% своего макс. HP.",
        "hook": {"kind": "start_shield_pct", "val": 0.12},
        "status": "active",
    },
    {
        "id": "hm_thorns",
        "tier": 3,
        "val": 3,
        "label": "Отдача 3",
        "desc": "Каждая прямая атака Тани по врагу ранит её на 3 урона.",
        "hook": {"kind": "thorns", "val": 3},
        "status": "active",
    },
    {
        "id": "hm_regen",
        "tier": 4,
        "val": 4,
        "label": "Толстая шкура +4 щита",
        "desc": "В конце своего хода враг восстанавливает +4 щита.",
        "hook": {"kind": "turn_block", "val": 4},
        "status": "active",
    },
    {
        "id": "hm_crit_resist",
        "tier": 5,
        "val": 0.10,
        "label": "Цинизм −10% крита",
        "desc": "Шанс Крита Тани снижен на 10%.",
        "hook": {"kind": "player_crit_down", "val": 0.10},
        "status": "active",
    },
    {
        "id": "hm_summon",
        "tier": 6,
        "val": {"atk": 3, "hp": 10},
        "label": "Своя банда",
        "desc": "В начале боя враг призывает Шестёрку с района (3 АТК / 10 HP, таунт).",
        "hook": {"kind": "start_summon", "atk": 3, "hp": 10},
        "status": "active",
    },
    {
        "id": "hm_punish_hand",
        "tier": 7,
        "val": 4,
        "label": "Прессинг 4",
        "desc": "Если в конце хода в руке Тани 6+ карт — она получает 4 урона.",
        "hook": {"kind": "full_hand_punish", "val": 4, "min_cards": 6},
        "status": "active",
    },
    {
        "id": "hm_dot_shrug",
        "tier": 8,
        "val": 0.25,
        "label": "Аура: ДоТы −25%",
        "desc": "Тики ДоТов по врагу слабее на 25% (с округлением вверх), Мороз держится на 1 ход меньше.",
        "hook": {"kind": "dot_shrug", "val": 0.25},
        "status": "active",
    },
    {
        "id": "hm_energy_drain",
        "tier": 9,
        "val": 1,
        "label": "Духота −1 ОД",
        "desc": "В конце хода врага: если у Тани 3+ ОД — она теряет 1 ОД.",
        "hook": {"kind": "energy_drain", "val": 1, "min_energy": 3},
        "status": "active",
    },
    {
        "id": "hm_enrage",
        "tier": 10,
        "val": 0.30,
        "label": "Загнанный зверь",
        "desc": "Пока у врага меньше 20% HP: его урон +30% и +1 АТК каждый ход.",
        "hook": {"kind": "enrage", "val": 0.30, "atk": 1, "hp_pct": 0.20},
        "status": "active",
    },
]


def clamp_tier(tier) -> int:
    """Приводит ступень к диапазону 0..MAX_TIER."""
    try:
        t = int(tier)
    except (TypeError, ValueError):
        return 0
    return max(0, min(MAX_TIER, t))


def enemy_stat_mult(tier) -> float:
    """Линейный множитель статов врагов: 1.0 → 4.0 (100% → 400%)."""
    return round(1.0 + STAT_STEP * clamp_tier(tier), 4)


def score_mult(tier) -> float:
    """Множитель очков сюжета: ×(1 + 0.3 × tier)."""
    return round(1.0 + SCORE_STEP * clamp_tier(tier), 4)


def apply_score_multiplier(score, tier) -> int:
    """Хук для submit-эндпоинта: очки сюжета с учётом сложности."""
    return max(0, int(round(max(0, int(score)) * score_mult(tier))))


def modifier_label(tier) -> str:
    t = clamp_tier(tier)
    return "Обычный" if t == 0 else f"+{t}"


def modifiers_for_tier(tier) -> list[dict]:
    """Активные моды ступени: накопительно, tiers 1..tier."""
    t = clamp_tier(tier)
    return [m for m in TIER_MODIFIERS if m["tier"] <= t]


def hardmode_ap_gain(stats: dict, tier) -> int:
    """Идемпотентно начисляет AP за ПОЛНОЕ прохождение ступени (мутирует stats).

    Платит только за ступень выше лучшей и только 0..5; потолок — AP_CAP.
    Возвращает прибавку (0, если платить нечего).
    """
    t = clamp_tier(tier)
    best = int(stats.get("hardmode_best_tier", -1))
    raw_cleared = stats.get("hardmode_cleared") or []
    cleared = {int(x) for x in raw_cleared if str(x).lstrip("-").isdigit()}
    is_new_tier = t not in cleared
    cleared.add(t)
    stats["hardmode_cleared"] = sorted(cleared)

    gained = 0
    if is_new_tier and t > best and t < AP_PAID_TIERS:
        earned = max(0, int(stats.get("hardmode_ap", 0)))
        gained = max(0, min(AP_PER_TIER, AP_CAP - earned))
        if gained:
            stats["hardmode_ap"] = earned + gained
    if t > best:
        stats["hardmode_best_tier"] = t
    return gained


def apply_tier_to_enemies(bosses: list[dict], tier) -> None:
    """Масштабирует копию BOSSES под ступень и вешает моды как механики.

    Переиспользует `_apply_enemy_override` (hp/dmg мульты). Очки врагов НЕ трогаем:
    множитель рейтинга начисляется на сабмите (apply_score_multiplier), иначе двойной счёт.
    """
    t = clamp_tier(tier)
    mods = [
        {"id": m["id"], "val": m["val"], "label": m["label"], "desc": m["desc"]}
        for m in modifiers_for_tier(t)
    ]
    if t > 0:
        mods.insert(0, {
            "id": "hardmode_tier",
            "val": t,
            "label": f"Сложность {modifier_label(t)} · {int(round(100 * enemy_stat_mult(t)))}%",
            "desc": f"Хардмод сюжетки: статы врагов {int(round(100 * enemy_stat_mult(t)))}% от базовых, очки ×{score_mult(t)}.",
        })
    if t > 0:
        from game_data import _apply_enemy_override  # ленивый импорт: __init__ импортирует этот модуль

        mult = enemy_stat_mult(t)
        for boss in bosses:
            _apply_enemy_override(boss, None, mult, mult, 1.0)
            for creep in boss.get("creeps", []):
                _apply_enemy_override(creep, None, mult, mult, 1.0)
    if mods:
        for boss in bosses:
            boss["mechanics"] = list(boss.get("mechanics") or []) + [dict(m) for m in mods]
            for creep in boss.get("creeps", []):
                creep["mechanics"] = list(creep.get("mechanics") or []) + [dict(m) for m in mods]


def hardmode_summary() -> dict:
    """Блок конфига для клиента: таблица ступеней, моды и правила AP."""
    return {
        "max_tier": MAX_TIER,
        "stat_step": STAT_STEP,
        "score_step": SCORE_STEP,
        "ap": {
            "per_tier": AP_PER_TIER,
            "cap": AP_CAP,
            "paid_tiers": AP_PAID_TIERS,
            "last_paid_tier": AP_PAID_TIERS - 1,
        },
        "tiers": [
            {
                "tier": t,
                "label": modifier_label(t),
                "stat_pct": int(round(100 * enemy_stat_mult(t))),
                "hp_mult": enemy_stat_mult(t),
                "dmg_mult": enemy_stat_mult(t),
                "score_mult": score_mult(t),
                "mods": [m["id"] for m in modifiers_for_tier(t)],
            }
            for t in range(MAX_TIER + 1)
        ],
        "modifiers": [dict(m) for m in TIER_MODIFIERS],
    }
