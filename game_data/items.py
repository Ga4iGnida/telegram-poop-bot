# Предметы на заход (реликвии, спека 6.1). Действуют только до конца забега.

ITEMS = [
    {
        "id": "prokisshiy_balzam",
        "name": "Прокисший бальзам",
        "desc": "+2 Яда ко всем картам.",
        "rarity": "common",
        "effects": {"poison_bonus": 2},
    },
    {
        "id": "probityy_ballonchik",
        "rarity": "common",
        "name": "Пробитый баллончик",
        "desc": "Ожог не спадает в этом бою.",
        "effects": {"burn_persist": True},
    },
    {
        "id": "nozhka_stula_pgvgv",
        "rarity": "epic",
        "name": "Ножка от стула ПГВГВ",
        "desc": "+15% Крита и +25% урона крита.",
        "effects": {"crit_bonus": 0.15, "crit_dmg_bonus": 0.25},
    },
    {
        "id": "adrenalin_biyska",
        "rarity": "common",
        "name": "Адреналин Бийска",
        "desc": "Крит восстанавливает 2 HP.",
        "effects": {"crit_heal": 2},
    },
    {
        "id": "licenziya_stazhera",
        "rarity": "epic",
        "name": "Лицензия стажёра",
        "desc": "Суммоны выходят с +3/+6.",
        "effects": {"summon_stats": {"atk": 3, "hp": 6}},
    },
    {
        "id": "megafon_nachalnika",
        "rarity": "epic",
        "name": "Мегафон начальника",
        "desc": "При смерти суммона — +1 ОД.",
        "effects": {"summon_death_energy": 1},
    },
    {
        "id": "tolstyy_pled",
        "rarity": "rare",
        "name": "Толстый плед",
        "desc": "+6 Брони каждый ход.",
        "effects": {"block_per_turn": 6},
    },
    {
        "id": "kassovyy_shchit",
        "rarity": "rare",
        "name": "Кассовый щит",
        "desc": "Шипы 4, пока есть броня.",
        "effects": {"thorns_while_block": 4},
    },
    {
        "id": "zapasnoy_kabel_terminala",
        "rarity": "rare",
        "name": "Запасной кабель терминала",
        "desc": "-1 макс. КД всем картам с КД >= 3.",
        "effects": {"cd_reduce_high": 1},
    },
    {
        "id": "termos_s_kofe",
        "rarity": "rare",
        "name": "Термос с кофе",
        "desc": "+1 ОД каждый 3-й ход.",
        "effects": {"energy_every_3": 1},
    },
]

for _it in ITEMS:
    _it["art"] = f"/game/assets/items/item_{_it['id']}.png"
