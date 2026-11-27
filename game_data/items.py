# Предметы на заход (реликвии, спека 6.1). Действуют только до конца забега.

ITEMS = [
    {
        "id": "prokisshiy_balzam",
        "name": "Прокисший бальзам",
        "desc": "+2 Яда ко всем картам.",
        "effects": {"poison_bonus": 2},
    },
    {
        "id": "probityy_ballonchik",
        "name": "Пробитый баллончик",
        "desc": "Ожог не спадает в этом бою.",
        "effects": {"burn_persist": True},
    },
    {
        "id": "nozhka_stula_pgvgv",
        "name": "Ножка от стула ПГВГВ",
        "desc": "+15% Крита и +25% урона крита.",
        "effects": {"crit_bonus": 0.15, "crit_dmg_bonus": 0.25},
    },
    {
        "id": "adrenalin_biyska",
        "name": "Адреналин Бийска",
        "desc": "Крит восстанавливает 2 HP.",
        "effects": {"crit_heal": 2},
    },
    {
        "id": "licenziya_stazhera",
        "name": "Лицензия стажёра",
        "desc": "Суммоны выходят с +3/+6.",
        "effects": {"summon_stats": {"atk": 3, "hp": 6}},
    },
    {
        "id": "megafon_nachalnika",
        "name": "Мегафон начальника",
        "desc": "При смерти суммона — +1 ОД.",
        "effects": {"summon_death_energy": 1},
    },
    {
        "id": "tolstyy_pled",
        "name": "Толстый плед",
        "desc": "+6 Брони каждый ход.",
        "effects": {"block_per_turn": 6},
    },
    {
        "id": "kassovyy_shchit",
        "name": "Кассовый щит",
        "desc": "Шипы 4, пока есть броня.",
        "effects": {"thorns_while_block": 4},
    },
    {
        "id": "zapasnoy_kabel_terminala",
        "name": "Запасной кабель терминала",
        "desc": "-1 макс. КД всем картам с КД >= 3.",
        "effects": {"cd_reduce_high": 1},
    },
    {
        "id": "termos_s_kofe",
        "name": "Термос с кофе",
        "desc": "+1 ОД каждый 3-й ход.",
        "effects": {"energy_every_3": 1},
    },
]
