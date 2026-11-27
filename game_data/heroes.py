# Heroes and Allies data

HERO_TANYA = {
    "id": "tanya",
    "name": "Таня",
    "title": "Бийская Закалка · Немировича 147",
    "max_hp": 84,
    "energy_per_turn": 3,
    "avatar": "/game/assets/chars/tanya.jpg",
    "quote": "Иди в пень. Факт.",
    "ult": {
        "name": "БИЙСКИЙ РАЗНОС",
        "dmg": 28,
        "dmg_high": 38,
        "block": 12,
        "desc": "28 чистого урона сквозь броню (38 по бывшим 8-10/10!), +12 Щита и 100% СТАН на 1 ход.",
        "flavor": "При 100% Ярости Бийска бывшим не поможет даже броня."
    }
}

ALLIES = {
    "liza": {
        "id": "liza",
        "name": "Лиза",
        "title": "Бессердечная черствая тварь",
        "avatar": "/game/assets/chars/liza.jpg",
        "cooldown": 6,
        "initial_cd": 1,
        "quote": "Ц. А минусы будут?",
        "skills": [
            {
                "id": "liza_shield",
                "name": "Черствая тварь",
                "block": 11,
                "dmg": 5,
                "desc": "+11 Брони, Отражение 50% урона на 1 ход и 5 урона язвой",
                "art": "/game/assets/cards/card_liza_shield.jpg"
            },
            {
                "id": "liza_table",
                "name": "Где табличка?!",
                "dmg": 7,
                "desc": "Снимает броню и ярость босса, 7 урона и -35% атаки врага (2 х.)",
                "art": "/game/assets/cards/card_liza_table.jpg"
            }
        ],
        "ult": {
            "id": "liza_ult",
            "name": "Снова дать Кириллу",
            "desc": "Депрессия Тане (-25% урона от карт на 3 х.), а врагу — Венерический букет: 20 урона ядом сквозь броню и +6 стаков Яда!",
            "art": "/game/assets/cards/card_ult_liza.jpg",
            "required_uses": 3,
            "poison_instant": 20,
            "poison_stacks": 6,
            "depression_turns": 3
        }
    },
    "rita": {
        "id": "rita",
        "name": "Рита",
        "title": "Аристократка с битой от бабушки",
        "avatar": "/game/assets/chars/rita.jpg",
        "cooldown": 6,
        "initial_cd": 1,
        "quote": "Бабушка сказала: бита лишней не будет!",
        "skills": [
            {
                "id": "rita_bat",
                "name": "Бита от бабушки",
                "dmg": 15,
                "dmg_high": 21,
                "desc": "15 урона (21 по 8-10/10!) сквозь броню и -35% атаки врага (2 х.)",
                "art": "/game/assets/cards/card_bat.jpg"
            },
            {
                "id": "rita_carbonara",
                "name": "Домашняя карбонара",
                "heal": 14,
                "desc": "Лечит +14 HP (спасает от гастрита) и снимает все дебаффы",
                "art": "/game/assets/cards/card_carbonara.jpg"
            }
        ],
        "ult": {
            "id": "rita_ult",
            "name": "Банкет с битой бабушки",
            "desc": "+16 HP, +12 Щита, +1 ОД, снимает ВСЕ дебаффы (вкл. Депрессию!), 20 (26 по 8-10/10!) ур. сквозь броню и СТАН!",
            "art": "/game/assets/cards/card_ult_rita.jpg",
            "required_uses": 3,
            "heal": 16,
            "block": 12,
            "energy": 1,
            "dmg": 20,
            "dmg_high": 26
        }
    }
}

