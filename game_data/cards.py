# Cards data

import copy

CARDS = {
    "chair_pgvgv": {
        "id": "chair_pgvgv",
        "name": "Стул из ПГВГВ",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_chair.jpg",
        "short_desc": "14 урона · 20% стан",
        "desc": "14 урона (+12% к шансу Крита). Шанс 20% оглушить бывшего на 1 ход.",
        "flavor": "«Работала в Бийске в пгвгв — отхуярила мужика стулом»",
        "starter": True,
        "copies": 2,
        "levels": [
            {"dmg": 14, "stun": 0.20, "crit": 0.12, "rage": 12, "short_desc": "14 урона · 20% стан · крит+", "desc": "14 урона (+12% к шансу Крита). Шанс 20% оглушить врага на 1 ход."},
            {"dmg": 17, "stun": 0.28, "crit": 0.16, "rage": 15, "short_desc": "17 урона · 28% стан · крит+", "desc": "17 урона (+16% к шансу Крита). Шанс 28% оглушить врага на 1 ход."},
            {"dmg": 21, "stun": 0.35, "crit": 0.22, "rage": 18, "short_desc": "21 урона · 35% стан · крит+", "desc": "21 урона (+22% к шансу Крита). Шанс 35% оглушить врага на 1 ход!"}
        ]
    },
    "idi_v_pen": {
        "id": "idi_v_pen",
        "name": "Иди в пень",
        "cost": 1,
        "type": "defense",
        "art": "/game/assets/cards/card_pen.jpg",
        "short_desc": "6 урона · +7 щит",
        "desc": "6 урона, +7 Брони и снимает до 3 усиления атаки врага.",
        "flavor": "Коронный бийский приговор любому нытью.",
        "starter": True,
        "copies": 2,
        "levels": [
            {"dmg": 6, "block": 7, "atk_strip": 3, "rage": 7, "short_desc": "6 урона · +7 щит", "desc": "6 урона, +7 Брони и снимает до 3 усиления атаки врага."},
            {"dmg": 8, "block": 9, "atk_strip": 4, "rage": 9, "short_desc": "8 урона · +9 щит", "desc": "8 урона, +9 Брони и снимает до 4 усиления атаки врага."},
            {"dmg": 10, "block": 12, "atk_strip": 5, "rage": 11, "short_desc": "10 урона · +12 щит", "desc": "10 урона, +12 Брони и снимает до 5 усиления атаки врага!"}
        ]
    },
    "fact": {
        "id": "fact",
        "name": "Факт",
        "cost": 0,
        "type": "attack",
        "art": "/game/assets/cards/card_fact.jpg",
        "short_desc": "5 пробив · +1 ОД",
        "desc": "5 урона сквозь броню. Если у врага <=50% HP: +1 ОД и +60% к Криту на след. удар.",
        "flavor": "Коротко, сухо и не поспоришь.",
        "starter": True,
        "copies": 2,
        "levels": [
            {"dmg": 5, "energy": 1, "hp_pct": 0.50, "crit_next": 0.60, "short_desc": "5 пробив · +1 ОД · +60% крит", "desc": "5 урона сквозь броню. Если у врага <=50% HP: +1 ОД и +60% к Криту на след. удар!"},
            {"dmg": 7, "energy": 1, "hp_pct": 0.55, "crit_next": 0.75, "short_desc": "7 пробив · +1 ОД · +75% крит", "desc": "7 урона сквозь броню. Если у врага <=55% HP: +1 ОД и +75% к Криту на след. удар!"},
            {"dmg": 9, "energy": 1, "hp_pct": 0.60, "crit_next": 1.00, "short_desc": "9 пробив · +1 ОД · 100% крит", "desc": "9 урона сквозь броню. Если у врага <=60% HP: +1 ОД и след. удар 100% КРИТ!"}
        ]
    },
    "tarelochnitsa": {
        "id": "tarelochnitsa",
        "name": "Тарелочница",
        "cost": 1,
        "type": "control",
        "art": "/game/assets/cards/card_plates.jpg",
        "short_desc": "4 урона · -35% АТК",
        "desc": "4 урона и ослабляет атаки врага на 35% на 2 хода.",
        "flavor": "«Нужны только деньги и подарки — сбежит в моменте»",
        "starter": True,
        "copies": 1,
        "levels": [
            {"dmg": 4, "weak": 2, "short_desc": "4 урона · -35% АТК", "desc": "4 урона и ослабляет атаки врага на 35% на 2 хода."},
            {"dmg": 6, "weak": 3, "short_desc": "6 урона · 3х -35% АТК", "desc": "6 урона и ослабляет атаки врага на 35% на 3 хода."},
            {"dmg": 9, "weak": 3, "short_desc": "9 урона · 3х -35% АТК", "desc": "9 урона и ослабляет атаки врага на 35% на 3 хода!"}
        ]
    },
    "steal_plates": {
        "id": "steal_plates",
        "name": "Спиздить номера",
        "cost": 2,
        "type": "tactic",
        "art": "/game/assets/cards/card_numbers.jpg",
        "short_desc": "Кража щита · 9 урона",
        "desc": "Крадёт всю броню врага себе, ещё +5 Брони и 9 урона.",
        "flavor": "«Вчера у Дениса номера с машины спиздила и спрятала)))»",
        "starter": True,
        "copies": 1,
        "levels": [
            {"dmg": 9, "block": 5, "short_desc": "Кража щита · 9 урона", "desc": "Крадёт всю броню врага себе, ещё +5 Брони и 9 урона."},
            {"dmg": 11, "block": 7, "short_desc": "Кража+7 · 11 урона", "desc": "Крадёт всю броню врага себе, ещё +7 Брони и 11 урона."},
            {"dmg": 14, "block": 10, "short_desc": "Кража+10 · 14 урона", "desc": "Крадёт всю броню врага себе, ещё +10 Брони и 14 урона!"}
        ]
    },
    "balms_6": {
        "id": "balms_6",
        "name": "6 бальзамов",
        "cost": 1,
        "type": "toxic",
        "art": "/game/assets/cards/card_balms.jpg",
        "short_desc": "5 стаков Яда",
        "desc": "Вешает 5 стаков Яда (урон каждый ход сквозь щит; стаки тают вдвое).",
        "flavor": "«Забыла у бывшего со словами: жопу будешь мазать...»",
        "starter": True,
        "copies": 1,
        "levels": [
            {"poison": 5, "short_desc": "5 стаков Яда", "desc": "Вешает 5 стаков Яда (урон каждый ход сквозь щит; стаки тают вдвое)."},
            {"poison": 6, "short_desc": "6 стаков Яда", "desc": "Вешает 6 стаков Яда (урон каждый ход сквозь щит; стаки тают вдвое)."},
            {"poison": 8, "short_desc": "8 стаков Яда", "desc": "Вешает 8 стаков Яда (мощнейшее отравление, сквозь щит)."}
        ]
    },
    "true_crime": {
        "id": "true_crime",
        "name": "Тру-крайм",
        "cost": 1,
        "type": "support",
        "art": "/game/assets/cards/card_truecrime.jpg",
        "short_desc": "+4 HP · +5 щит · +20% крит",
        "desc": "+4 HP, +5 Брони, +12% Ярости и +20% к шансу Крита на 2 хода.",
        "flavor": "Книга про мумии успокаивает нервы лучше валерьянки.",
        "starter": True,
        "copies": 1,
        "levels": [
            {"heal": 4, "block": 5, "rage": 12, "crit_turns": 2, "short_desc": "+4 HP · +5 щит · +20% крит", "desc": "+4 HP, +5 Брони, +12% Ярости и +20% к шансу Крита на 2 хода."},
            {"heal": 6, "block": 7, "rage": 15, "crit_turns": 2, "short_desc": "+6 HP · +7 щит · +20% крит", "desc": "+6 HP, +7 Брони, +15% Ярости и +20% к шансу Крита на 2 хода."},
            {"heal": 8, "block": 9, "rage": 18, "crit_turns": 3, "short_desc": "+8 HP · +9 щит · +20% крит", "desc": "+8 HP, +9 Брони, +18% Ярости и +20% к шансу Крита на 3 хода!"}
        ]
    },
    # Карты наград после побед
    "upsell_inflave": {
        "id": "upsell_inflave",
        "name": "Апселл Инфлейва",
        "cost": 1,
        "type": "support",
        "art": "/game/assets/cards/card_vape.jpg",
        "short_desc": "+8 щит · +4 HP · +1к",
        "desc": "+8 Брони, +4 HP и добор 1 карты. План 22к выполнен!",
        "flavor": "«Вместо Игнайта попробуй Инфлейв»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 8, "heal": 4, "draw": 1, "short_desc": "+8 щит · +4 HP · +1к", "desc": "+8 Брони, +4 HP и добор 1 карты. План 22к выполнен!"},
            {"block": 10, "heal": 6, "draw": 1, "short_desc": "+10 щит · +6 HP · +1к", "desc": "+10 Брони, +6 HP и добор 1 карты!"},
            {"block": 13, "heal": 8, "draw": 2, "short_desc": "+13 щит · +8 HP · +2к", "desc": "+13 Брони, +8 HP и добор 2 карт!"}
        ]
    },
    "threat_contract": {
        "id": "threat_contract",
        "name": "Угроза по найму",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_knife.jpg",
        "short_desc": "11+1.4x уёб. урона",
        "desc": "11 + (1.4 × рейтинг уёбищности) урона! По Никите — 25!",
        "flavor": "«Меня девочки используют как угрозу их парням»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"base": 11, "mult": 1.4, "rage": 12, "short_desc": "11+1.4x уёб. урона", "desc": "11 + (1.4 × рейтинг врага) урона. +12% Ярости."},
            {"base": 14, "mult": 1.7, "rage": 15, "short_desc": "14+1.7x уёб. урона", "desc": "14 + (1.7 × рейтинг врага) урона. +15% Ярости."},
            {"base": 18, "mult": 2.0, "rage": 18, "short_desc": "18+2.0x уёб. урона", "desc": "18 + (2.0 × рейтинг врага) урона. +18% Ярости!"}
        ]
    },
    "biysk_bar": {
        "id": "biysk_bar",
        "name": "Бар в Бийске",
        "cost": 1,
        "type": "attack",
        "exhaust": True,
        "art": "/game/assets/cards/card_bar.jpg",
        "short_desc": "11 урона · +2 ОД · 1/бой",
        "desc": "11 урона, себе -7 HP, +2 Энергии и +20% Ярости! (Сгорает до конца боя)",
        "flavor": "«Губу разъебала, зато весело было ХАХАХА»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 11, "self_dmg": 7, "energy": 2, "rage": 20, "short_desc": "11 урона · +2 ОД · 1/бой", "desc": "11 урона, себе -7 HP, +2 Энергии и +20% Ярости! (1 раз за бой)"},
            {"dmg": 14, "self_dmg": 6, "energy": 2, "rage": 24, "short_desc": "14 урона · +2 ОД · 1/бой", "desc": "14 урона, себе -6 HP, +2 Энергии и +24% Ярости! (1 раз за бой)"},
            {"dmg": 18, "self_dmg": 5, "energy": 2, "rage": 28, "short_desc": "18 урона · +2 ОД · 1/бой", "desc": "18 урона, себе -5 HP, +2 Энергии и +28% Ярости! (1 раз за бой)"}
        ]
    },
    "poop_stamp": {
        "id": "poop_stamp",
        "name": "Метка Ботяры",
        "cost": 0,
        "type": "toxic",
        "art": "/game/assets/cards/card_poop.jpg",
        "short_desc": "Врагу +35% урона · +1к",
        "desc": "Ставит Метку: враг получает +35% урона на 2 хода + добор 1 карты.",
        "flavor": "Фирменная авто-какашка от @Ga4iGnida_bot.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"vuln": 2, "draw": 1, "dmg": 0, "short_desc": "Врагу +35% урона · +20% крит", "desc": "Ставит Метку: враг получает +35% урона и +20% к Криту по нему на 2 хода + 1 карта."},
            {"vuln": 2, "draw": 1, "dmg": 3, "short_desc": "3 урона · 2х +35% · +20% крит", "desc": "3 урона и Метка (+35% урона, +20% крит на 2 хода) + 1 карта."},
            {"vuln": 3, "draw": 1, "dmg": 5, "short_desc": "5 урона · 3х +35% · +20% крит", "desc": "5 урона и Метка (+35% урона, +20% крит на 3 хода) + 1 карта!"}
        ]
    },
    "pohui": {
        "id": "pohui",
        "name": "Похуизм",
        "cost": 1,
        "type": "defense",
        "art": "/game/assets/cards/card_pen.jpg",
        "short_desc": "+12 щит · чистка",
        "desc": "+12 Брони, снимает все дебаффы и добирает 1 карту.",
        "flavor": "«Мне похуй. Так оно и есть.»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 12, "draw": 1, "rage": 0, "short_desc": "+12 щит · чистка", "desc": "+12 Брони, снимает все дебаффы и добирает 1 карту."},
            {"block": 16, "draw": 1, "rage": 5, "short_desc": "+16 щит · +1к · чист.", "desc": "+16 Брони, снимает все дебаффы, +1 карта и +5% Ярости."},
            {"block": 20, "draw": 2, "rage": 10, "short_desc": "+20 щит · +2к · чист.", "desc": "+20 Брони, снимает все дебаффы, +2 карты и +10% Ярости!"}
        ]
    },
    # Карты поддержки (ХП, Щит, Крит)
    "support_tea": {
        "id": "support_tea",
        "name": "Чай с ромашкой",
        "cost": 1,
        "type": "support",
        "art": "/game/assets/cards/card_tea.jpg",
        "short_desc": "+7 HP · +4 щит",
        "desc": "Поддержка: +7 HP Выдержки и +4 Брони.",
        "flavor": "Тёплый чай на кухне на Немировича 147.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"heal": 7, "block": 4, "short_desc": "+7 HP · +4 щит", "desc": "Поддержка: +7 HP Выдержки и +4 Брони."},
            {"heal": 10, "block": 6, "short_desc": "+10 HP · +6 щит", "desc": "Поддержка: +10 HP Выдержки и +6 Брони."},
            {"heal": 13, "block": 8, "short_desc": "+13 HP · +8 щит", "desc": "Поддержка: +13 HP Выдержки и +8 Брони!"}
        ]
    },
    "support_makeup": {
        "id": "support_makeup",
        "name": "Боевой мейкап",
        "cost": 1,
        "type": "support",
        "art": "/game/assets/cards/card_makeup.jpg",
        "short_desc": "+6 щит · +20% крит",
        "desc": "Поддержка: +6 Брони, +20% к Криту на 2 хода и +10% Ярости.",
        "flavor": "Стрелки ровные — нервы стальные.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 6, "crit_turns": 2, "rage": 10, "short_desc": "+6 щит · +20% крит", "desc": "Поддержка: +6 Брони, +20% к Криту на 2 хода и +10% Ярости."},
            {"block": 8, "crit_turns": 2, "rage": 12, "short_desc": "+8 щит · +20% крит", "desc": "Поддержка: +8 Брони, +20% к Криту на 2 хода и +12% Ярости."},
            {"block": 11, "crit_turns": 3, "rage": 15, "short_desc": "+11 щит · +20% крит", "desc": "Поддержка: +11 Брони, +20% к Криту на 3 хода и +15% Ярости!"}
        ]
    },
    "support_pep_talk": {
        "id": "support_pep_talk",
        "name": "Поддержка подруг",
        "cost": 0,
        "type": "support",
        "exhaust": True,
        "art": "/game/assets/cards/card_pep_talk.jpg",
        "short_desc": "+5 щит · +4 HP · 1/бой",
        "desc": "Поддержка: +5 Брони, +4 HP, +20% к Криту на 2 хода и +1 карта (1 раз за бой).",
        "flavor": "Лиза и Рита всегда на подхвате.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 5, "heal": 4, "crit_turns": 2, "draw": 1, "short_desc": "+5 щит · +4 HP · 1/бой", "desc": "Поддержка: +5 Брони, +4 HP, +20% к Криту на 2 хода и +1 карта (1 раз за бой)."},
            {"block": 7, "heal": 6, "crit_turns": 2, "draw": 1, "short_desc": "+7 щит · +6 HP · 1/бой", "desc": "Поддержка: +7 Брони, +6 HP, +20% к Криту на 2 хода и +1 карта (1 раз за бой)."},
            {"block": 10, "heal": 8, "crit_turns": 3, "draw": 1, "short_desc": "+10 щит · +8 HP · 1/бой", "desc": "Поддержка: +10 Брони, +8 HP, +20% к Криту на 3 хода и +1 карта (1 раз за бой)!"}
        ]
    },
    # 10 новых обычных карт (итого 25 обычных + 5 легендарных = 30 карт)
    "pepper_spray": {
        "id": "pepper_spray",
        "name": "Перцовый баллон",
        "cost": 1,
        "type": "toxic",
        "art": "/game/assets/cards/card_pepper.jpg",
        "short_desc": "5 урона · 4 Яд · -35% АТК",
        "desc": "5 урона, +4 Яда и -35% АТК врага на 1 ход.",
        "flavor": "Бийская классика для незваных гостей.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 5, "poison": 4, "weak": 1, "short_desc": "5 урона · 4 Яд · -35% АТК", "desc": "5 урона, +4 Яда и -35% АТК врага на 1 ход."},
            {"dmg": 7, "poison": 6, "weak": 2, "short_desc": "7 урона · 6 Яд · -35% АТК", "desc": "7 урона, +6 Яда и -35% АТК врага на 2 хода."},
            {"dmg": 10, "poison": 8, "weak": 2, "short_desc": "10 урона · 8 Яд · -35% АТК", "desc": "10 урона, +8 Яда и -35% АТК врага на 2 хода!"}
        ]
    },
    "nokia_3310": {
        "id": "nokia_3310",
        "name": "Кирпич 90-х",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_nokia.jpg",
        "short_desc": "16 урона · 30% стан",
        "desc": "16 урона. Шанс 30% оглушить врага на 1 ход.",
        "flavor": "Неубиваемый аргумент весом в полкило.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 16, "stun": 0.30, "rage": 14, "short_desc": "16 урона · 30% стан", "desc": "16 урона. Шанс 30% оглушить врага на 1 ход."},
            {"dmg": 20, "stun": 0.40, "rage": 16, "short_desc": "20 урона · 40% стан", "desc": "20 урона. Шанс 40% оглушить врага на 1 ход."},
            {"dmg": 25, "stun": 0.50, "rage": 20, "short_desc": "25 урона · 50% стан", "desc": "25 урона. Шанс 50% оглушить врага на 1 ход!"}
        ]
    },
    "kitchen_knife": {
        "id": "kitchen_knife",
        "name": "Кухонный аргумент",
        "cost": 1,
        "type": "attack",
        "art": "/game/assets/cards/card_kitchen_knife.jpg",
        "short_desc": "9 пробив · +15% крит",
        "desc": "9 урона сквозь броню (+15% к шансу Крита).",
        "flavor": "Просто резала колбасу, но взгляд выразительный.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 9, "crit": 0.15, "short_desc": "9 пробив · +15% крит", "desc": "9 урона сквозь броню (+15% к шансу Крита)."},
            {"dmg": 12, "crit": 0.20, "short_desc": "12 пробив · +20% крит", "desc": "12 урона сквозь броню (+20% к шансу Крита)."},
            {"dmg": 16, "crit": 0.25, "short_desc": "16 пробив · +25% крит", "desc": "16 урона сквозь броню (+25% к шансу Крита)!"}
        ]
    },
    "pelmeni_night": {
        "id": "pelmeni_night",
        "name": "Ночные пельмени",
        "cost": 1,
        "type": "support",
        "exhaust": True,
        "art": "/game/assets/cards/card_pelmeni.jpg",
        "short_desc": "+8 HP · +1 ОД · 1/бой",
        "desc": "Поддержка: +8 HP и +1 Энергии (1 раз за бой).",
        "flavor": "Со сметаной в два часа ночи — чистое топливо.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"heal": 8, "energy": 1, "short_desc": "+8 HP · +1 ОД · 1/бой", "desc": "Поддержка: +8 HP и +1 Энергии (1 раз за бой)."},
            {"heal": 11, "energy": 1, "short_desc": "+11 HP · +1 ОД · 1/бой", "desc": "Поддержка: +11 HP и +1 Энергии (1 раз за бой)."},
            {"heal": 14, "energy": 2, "short_desc": "+14 HP · +2 ОД · 1/бой", "desc": "Поддержка: +14 HP и +2 Энергии (1 раз за бой)!"}
        ]
    },
    "iron_nerves": {
        "id": "iron_nerves",
        "name": "Стальные нервы",
        "cost": 1,
        "type": "defense",
        "art": "/game/assets/cards/card_iron_nerves.jpg",
        "short_desc": "+11 щит · отраж.",
        "desc": "+11 Брони и Отражение 50% урона на 1 ход.",
        "flavor": "«Говори-говори, я тебя вообще не слышу».",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 11, "reflect": 1, "short_desc": "+11 щит · отраж.", "desc": "+11 Брони и Отражение 50% урона на 1 ход."},
            {"block": 15, "reflect": 1, "short_desc": "+15 щит · отраж.", "desc": "+15 Брони и Отражение 50% урона на 1 ход."},
            {"block": 19, "reflect": 2, "short_desc": "+19 щит · 2х отраж.", "desc": "+19 Брони и Отражение 50% урона на 2 хода!"}
        ]
    },
    "blacklist_ban": {
        "id": "blacklist_ban",
        "name": "Чёрный список",
        "cost": 0,
        "type": "control",
        "art": "/game/assets/cards/card_blacklist.jpg",
        "short_desc": "Снос щита · +3 щит",
        "desc": "Снимает 60% щита врага и даёт +3 Брони Тане.",
        "flavor": "Кнопка «Заблокировать» решает половину проблем.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"strip_pct": 0.60, "block": 3, "short_desc": "Снос 60% щита · +3 щит", "desc": "Снимает 60% щита врага и даёт +3 Брони Тане."},
            {"strip_pct": 0.80, "block": 5, "short_desc": "Снос 80% щита · +5 щит", "desc": "Снимает 80% щита врага и даёт +5 Брони Тане."},
            {"strip_pct": 1.00, "block": 8, "short_desc": "Снос 100% щита · +8 щит", "desc": "Сносит весь щит врага и даёт +8 Брони Тане!"}
        ]
    },
    "energy_coffee": {
        "id": "energy_coffee",
        "name": "Кофе 3-в-1",
        "cost": 0,
        "type": "tactic",
        "exhaust": True,
        "art": "/game/assets/cards/card_coffee.jpg",
        "short_desc": "+1 ОД · +2к · 1/бой",
        "desc": "Поддержка: +1 ОД, добор 2 карт и +10% Ярости (1 раз за бой).",
        "flavor": "Порошковый бодряк из ларька на остановке.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"energy": 1, "draw": 2, "rage": 10, "short_desc": "+1 ОД · +2к · 1/бой", "desc": "Поддержка: +1 ОД, добор 2 карт и +10% Ярости (1 раз за бой)."},
            {"energy": 1, "draw": 2, "rage": 16, "short_desc": "+1 ОД · +2к · +16% ЯР", "desc": "Поддержка: +1 ОД, добор 2 карт и +16% Ярости (1 раз за бой)."},
            {"energy": 2, "draw": 2, "rage": 20, "short_desc": "+2 ОД · +2к · 1/бой", "desc": "Поддержка: +2 ОД, добор 2 карт и +20% Ярости (1 раз за бой)!"}
        ]
    },
    "cassette_rewind": {
        "id": "cassette_rewind",
        "name": "Перемотка VHS",
        "cost": 1,
        "type": "tactic",
        "art": "/game/assets/cards/card_rewind.jpg",
        "short_desc": "+7 щит · +1к · +20% крит",
        "desc": "Поддержка: +7 Брони, +1 карта и +20% к Криту на 2 хода.",
        "flavor": "Карандашом перемотала кассету — можно драться дальше.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 7, "draw": 1, "crit_turns": 2, "short_desc": "+7 щит · +1к · +20% крит", "desc": "Поддержка: +7 Брони, +1 карта и +20% к Криту на 2 хода."},
            {"block": 10, "draw": 2, "crit_turns": 2, "short_desc": "+10 щит · +2к · крит", "desc": "Поддержка: +10 Брони, +2 карты и +20% к Криту на 2 хода."},
            {"block": 13, "draw": 2, "crit_turns": 3, "short_desc": "+13 щит · +2к · крит", "desc": "Поддержка: +13 Брони, +2 карты и +20% к Криту на 3 хода!"}
        ]
    },
    "biysk_fist": {
        "id": "biysk_fist",
        "name": "Бийский хук",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_fist.jpg",
        "short_desc": "18 урона · +20% крит",
        "desc": "18 урона (+20% к Криту) и сбивает до 3 АТК врага.",
        "flavor": "Поставленный удар с района.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 18, "crit": 0.20, "atk_strip": 3, "short_desc": "18 урона · +20% крит", "desc": "18 урона (+20% к Криту) и сбивает до 3 АТК врага."},
            {"dmg": 23, "crit": 0.25, "atk_strip": 4, "short_desc": "23 урона · +25% крит", "desc": "23 урона (+25% к Криту) и сбивает до 4 АТК врага."},
            {"dmg": 29, "crit": 0.30, "atk_strip": 5, "short_desc": "29 урона · +30% крит", "desc": "29 урона (+30% к Криту) и сбивает до 5 АТК врага!"}
        ]
    },
    "toxic_gossip": {
        "id": "toxic_gossip",
        "name": "Слив в чатик",
        "cost": 1,
        "type": "toxic",
        "art": "/game/assets/cards/card_gossip.jpg",
        "short_desc": "4 урона · Уязв. · +4 Яд",
        "desc": "4 урона, Уязвимость (+35% урона) на 2 хода и +4 Яда.",
        "flavor": "Один скриншот в общий чат — и репутации конец.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 4, "vuln": 2, "poison": 4, "short_desc": "4 урона · Уязв. · +4 Яд", "desc": "4 урона, Уязвимость (+35% урона) на 2 хода и +4 Яда."},
            {"dmg": 6, "vuln": 2, "poison": 6, "short_desc": "6 урона · Уязв. · +6 Яд", "desc": "6 урона, Уязвимость (+35% урона) на 2 хода и +6 Яда."},
            {"dmg": 8, "vuln": 3, "poison": 8, "short_desc": "8 урона · 3х Уязв. · +8 Яд", "desc": "8 урона, Уязвимость (+35% урона) на 3 хода и +8 Яда!"}
        ]
    },
    # 5 Легендарных карт (макс 1 в колоде, КД 5 ходов)
    "leg_biysk_queen": {
        "id": "leg_biysk_queen",
        "name": "Королева Немировича",
        "cost": 2,
        "type": "attack",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_queen.jpg",
        "short_desc": "ЛЕГЕНДА · 30 пробив · КД 5",
        "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 30 урона сквозь броню (100% КРИТ!), +14 Брони и +25% Ярости.",
        "flavor": "Весь двор знает, кто тут главная.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 30, "block": 14, "rage": 25, "short_desc": "ЛЕГЕНДА · 30 пробив · КД 5", "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 30 урона сквозь броню (100% КРИТ!), +14 Брони и +25% Ярости."}
        ]
    },
    "leg_venereal_storm": {
        "id": "leg_venereal_storm",
        "name": "Тотальный Букет",
        "cost": 2,
        "type": "toxic",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_bouquet.jpg",
        "short_desc": "ЛЕГЕНДА · +10 Яд · КД 5",
        "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 16 чистого ур., +10 Яда, -35% АТК и Уязвимость на 2 хода.",
        "flavor": "Эпидемия кринжа накрывает подъезд.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 16, "poison": 10, "weak": 2, "vuln": 2, "short_desc": "ЛЕГЕНДА · +10 Яд · КД 5", "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 16 чистого ур., +10 Яда, -35% АТК и Уязвимость на 2 хода."}
        ]
    },
    "leg_grandma_bat": {
        "id": "leg_grandma_bat",
        "name": "Фамильная Бита 90-х",
        "cost": 2,
        "type": "attack",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_bat.jpg",
        "short_desc": "ЛЕГЕНДА · 26 урона+СТАН · КД 5",
        "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 26 урона сквозь броню, 100% СТАН на 1 ход и обнуляет бонус АТК врага.",
        "flavor": "Реликвия, пережившая все девяностые.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 26, "short_desc": "ЛЕГЕНДА · 26 урона+СТАН · КД 5", "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 26 урона сквозь броню, 100% СТАН на 1 ход и обнуляет бонус АТК врага."}
        ]
    },
    "leg_iron_sisterhood": {
        "id": "leg_iron_sisterhood",
        "name": "Сестринский Пакт",
        "cost": 1,
        "type": "support",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_sisters.jpg",
        "short_desc": "ЛЕГЕНДА · +20 HP · +18 щит",
        "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): +20 HP, +18 Брони, снимает ВСЕ дебаффы и +1 ОД.",
        "flavor": "Таня, Лиза и Рита — непробиваемое трио.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"heal": 20, "block": 18, "energy": 1, "short_desc": "ЛЕГЕНДА · +20 HP · +18 щит", "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): +20 HP, +18 Брони, снимает ВСЕ дебаффы и +1 ОД."}
        ]
    },
    "leg_vhs_glitch": {
        "id": "leg_vhs_glitch",
        "name": "Перезапись VHS",
        "cost": 1,
        "type": "tactic",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_vhs.jpg",
        "short_desc": "ЛЕГЕНДА · +2 ОД · +3к · КД 5",
        "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): +2 ОД, добор 3 карт, +40% к Криту на 2 хода и +20% Ярости.",
        "flavor": "Время сбилось — Таня ходит дважды за секунду.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"energy": 2, "draw": 3, "crit_turns": 2, "crit_pct": 0.40, "rage": 20, "short_desc": "ЛЕГЕНДА · +2 ОД · +3к · КД 5", "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): +2 ОД, добор 3 карт, +40% к Криту на 2 хода и +20% Ярости."}
        ]
    }
}

_RARITY_ASSIGNMENTS = {
    "upsell_inflave": "rare",
    "threat_contract": "rare",
    "biysk_bar": "epic",
    "poop_stamp": "rare",
    "pohui": "epic",
    "pepper_spray": "rare",
    "nokia_3310": "rare",
    "kitchen_knife": "rare",
    "pelmeni_night": "rare",
    "iron_nerves": "rare",
    "blacklist_ban": "epic",
    "energy_coffee": "epic",
    "cassette_rewind": "rare",
    "biysk_fist": "epic",
    "toxic_gossip": "rare",
}
for _cid, _cobj in CARDS.items():
    if "rarity" not in _cobj:
        _cobj["rarity"] = _RARITY_ASSIGNMENTS.get(_cid, "common")


# --- Этап 3: +30 карт из спеки 5.6 (30 существующих = 60 базовых) ---

_NEW_CARDS = {
    "stazher_karaulnoy": {
        "id": "stazher_karaulnoy",
        "name": "Стажёр с Караульной",
        "cost": 1,
        "type": "summon",
        "rarity": "common",
        "art": "/game/assets/cards/card_stazher_karaulnoy.png",
        "short_desc": "Призыв 3/10",
        "desc": "Призывает Стажёра (3 АТК / 10 HP): бьёт в конце хода.",
        "starter": False,
        "copies": 1,
        "levels": [{"summon": {"id": "trainee", "name": "Стажёр", "atk": 3, "hp": 10, "tags": []}}],
    },
    "chek_100k_bez_sdachi": {
        "id": "chek_100k_bez_sdachi",
        "name": "Чек на 100к без сдачи",
        "cost": 1,
        "type": "control",
        "rarity": "common",
        "art": "/game/assets/cards/card_chek_100k_bez_sdachi.png",
        "short_desc": "5 урона · кража 5 щита",
        "desc": "5 урона, крадёт 5 щита врага и снимает 2 АТК.",
        "starter": False,
        "copies": 1,
        "levels": [{"dmg": 5, "shield_steal": 5, "atk_strip": 2}],
    },
    "tyson_bez_skidki": {
        "id": "tyson_bez_skidki",
        "name": "Тайсон без скидки",
        "cost": 1,
        "type": "toxic",
        "rarity": "common",
        "art": "/game/assets/cards/card_tyson_bez_skidki.png",
        "short_desc": "4 урона · Ожог 4",
        "desc": "4 урона и Ожог 4: 4 ур./ход 2 хода, сначала выжигает Щит врага.",
        "starter": False,
        "copies": 1,
        "levels": [{"dmg": 4, "burn": 4}],
    },
    "moroz_v_lenske": {
        "id": "moroz_v_lenske",
        "name": "Мороз в Ленске (-35°)",
        "cost": 1,
        "type": "defense",
        "rarity": "common",
        "art": "/game/assets/cards/card_moroz_v_lenske.png",
        "short_desc": "+9 щита · Мороз 2 х.",
        "desc": "+9 Щита и Мороз 2 х.: враг лечится вдвое слабее и бьёт на 25% тише.",
        "flavor": "«В Ленске минус тридцать пять — и это ещё считается тепло».",
        "starter": False,
        "copies": 1,
        "levels": [{"block": 9, "frost": 2}],
    },
    "ochered_v_pyaterochke": {
        "id": "ochered_v_pyaterochke",
        "name": "Очередь в пятерочке",
        "cost": 1,
        "type": "attack",
        "rarity": "common",
        "art": "/game/assets/cards/card_ochered_v_pyaterochke.png",
        "short_desc": "7 урона · +2 за карту",
        "desc": "7 урона, +2 за каждую сыгранную карту в этом ходе.",
        "starter": False,
        "copies": 1,
        "levels": [{"dmg": 7, "dmg_per_played": 2}],
    },
    "soniki_5_layt": {
        "id": "soniki_5_layt",
        "name": "Соники 5% (лайтовые)",
        "cost": 0,
        "type": "tactic",
        "rarity": "common",
        "cooldown": 2,
        "art": "/game/assets/cards/card_soniki_5_layt.png",
        "short_desc": "+1 ОД · +1 карта · КД 2",
        "desc": "+1 ОД на карты атаки/токсика и добор 1 карты.",
        "starter": False,
        "copies": 1,
        "levels": [{"energy": 1, "draw": 1}],
    },
    "zvonok_ot_kamila": {
        "id": "zvonok_ot_kamila",
        "name": "Звонок от Камила",
        "cost": 1,
        "type": "control",
        "rarity": "common",
        "cooldown": 2,
        "art": "/game/assets/cards/card_zvonok_ot_kamila.png",
        "short_desc": "3 штрафа · уязв.",
        "desc": "Вешает 3 Штрафа и Уязвимость на 1 ход.",
        "starter": False,
        "copies": 1,
        "levels": [{"penalty": 3, "vuln": 1}],
    },
    "plov_na_obshchey_kuhne": {
        "id": "plov_na_obshchey_kuhne",
        "name": "Плов на общей кухне",
        "cost": 1,
        "type": "support",
        "rarity": "common",
        "art": "/game/assets/cards/card_plov_na_obshchey_kuhne.png",
        "short_desc": "+6 HP · суммонам +4",
        "desc": "+6 HP ГГ и +4 HP всем вашим суммонам.",
        "starter": False,
        "copies": 1,
        "levels": [{"heal": 6, "heal_summons": 4}],
    },
    "korobki_na_priyomke": {
        "id": "korobki_na_priyomke",
        "name": "Коробки на приёмке",
        "cost": 2,
        "type": "summon",
        "rarity": "rare",
        "cooldown": 2,
        "art": "/game/assets/cards/card_korobki_na_priyomke.png",
        "short_desc": "Призыв 1/18 · таунт",
        "desc": "Призывает Баррикаду коробок (1 АТК / 18 HP) с Провокацией.",
        "starter": False,
        "copies": 1,
        "levels": [{"summon": {"id": "boxes", "name": "Баррикада коробок", "atk": 1, "hp": 18, "tags": ["taunt"]}}],
    },
    "kasik_ok_opta": {
        "id": "kasik_ok_opta",
        "name": "Касик с «Ок Опта»",
        "cost": 1,
        "type": "toxic",
        "rarity": "rare",
        "cooldown": 2,
        "art": "/game/assets/cards/card_kasik_ok_opta.png",
        "short_desc": "6 урона · Ожог 5",
        "desc": "6 урона и Ожог 5 (5 ур./ход, выжигает Щит); если у врага есть Щит — Ожог 7.",
        "flavor": "«Опт — это когда берёшь ящик, а платишь как за полтора».",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 6, "burn": 5, "burn_bonus_if_shield": 2, "short_desc": "6 урона · Ожог 5 (7 при щите)", "desc": "6 урона и Ожог 5; если у врага есть Щит — Ожог 7."},
            {"dmg": 9, "burn": 7, "burn_bonus_if_shield": 2, "short_desc": "9 урона · Ожог 7 (9 при щите)", "desc": "9 урона и Ожог 7; если у врага есть Щит — Ожог 9."},
            {"dmg": 12, "burn": 9, "burn_bonus_if_shield": 2, "short_desc": "12 урона · Ожог 9 (11 при щите)", "desc": "12 урона и Ожог 9; если у врага есть Щит — Ожог 11!"}
        ],
    },
    "marshrutka_na_pokrovku": {
        "id": "marshrutka_na_pokrovku",
        "name": "Маршрутка на Покровку",
        "cost": 1,
        "type": "tactic",
        "rarity": "rare",
        "cooldown": 3,
        "art": "/game/assets/cards/card_marshrutka_na_pokrovku.png",
        "short_desc": "+2 карты · -2 КД",
        "desc": "Добирает 2 карты и снижает КД одной карты в руке на -2.",
        "starter": False,
        "copies": 1,
        "levels": [{"draw": 2, "cd_reduce": 2}],
    },
    "frost_dush": {
        "id": "frost_dush",
        "name": "Холодный душ от бывшей",
        "cost": 1,
        "type": "toxic",
        "rarity": "rare",
        "art": "/game/assets/cards/card_frost_dush.png",
        "short_desc": "6 урона · Мороз 2 х.",
        "desc": "6 урона и Мороз 2 х.: враг лечится вдвое слабее и бьёт на 25% тише.",
        "flavor": "«Остынь» — и больше ничего объяснять не стала.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 6, "frost": 2},
            {"dmg": 12, "frost": 3}
        ],
    },
    "energos_tornado": {
        "id": "energos_tornado",
        "name": "Энергос «Торнадо»",
        "cost": 0,
        "type": "support",
        "rarity": "rare",
        "cooldown": 3,
        "art": "/game/assets/cards/card_energos_tornado.png",
        "short_desc": "+1 ОД · +15% крит · -3 HP",
        "desc": "+1 ОД, +15% Крита и -3 HP себе.",
        "starter": False,
        "copies": 1,
        "levels": [{"energy": 1, "crit": 0.15, "self_dmg": 3}],
    },
    "nochnaya_smena_12_chasov": {
        "id": "nochnaya_smena_12_chasov",
        "name": "Ночная смена 12 часов",
        "cost": 1,
        "type": "toxic",
        "rarity": "rare",
        "art": "/game/assets/cards/card_nochnaya_smena_12_chasov.png",
        "short_desc": "5 урона · Ожог 3 · +2 щита",
        "desc": "5 урона, Ожог 3 и +2 Щита — до утра ещё дожить надо.",
        "flavor": "Смена с восьми вечера до восьми утра, а на кассе всё ещё очередь.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 5, "burn": 3, "block": 2},
            {"dmg": 9, "burn": 6, "block": 4}
        ],
    },
    "balans_kassy_soshelsya": {
        "id": "balans_kassy_soshelsya",
        "name": "Баланс кассы сошёлся",
        "cost": 2,
        "type": "defense",
        "rarity": "rare",
        "cooldown": 2,
        "art": "/game/assets/cards/card_balans_kassy_soshelsya.png",
        "short_desc": "+15 щита · +1 ОД след.",
        "desc": "+15 Щита, +1 ОД на следующий ход и +4 HP.",
        "starter": False,
        "copies": 1,
        "levels": [{"block": 15, "energy_next": 1, "heal": 4}],
    },
    "zapas_na_sayany": {
        "id": "zapas_na_sayany",
        "name": "Запас на Саяны",
        "cost": 1,
        "type": "tactic",
        "rarity": "rare",
        "cooldown": 3,
        "art": "/game/assets/cards/card_zapas_na_sayany.png",
        "short_desc": "+10 брони · не сгорает",
        "desc": "Копит 10 брони на следующий ход (броня не сгорает).",
        "starter": False,
        "copies": 1,
        "levels": [{"block": 10, "block_retain": True}],
    },
    "ukurok_na_krylce": {
        "id": "ukurok_na_krylce",
        "name": "Укурок на крыльце",
        "cost": 2,
        "type": "summon",
        "rarity": "rare",
        "cooldown": 2,
        "art": "/game/assets/cards/card_ukurok_na_krylce.png",
        "short_desc": "Призыв 5/14 · яд",
        "desc": "Призывает Укурка (5 АТК / 14 HP): +2 Яда при атаке.",
        "starter": False,
        "copies": 1,
        "levels": [{"summon": {"id": "ukurok", "name": "Укурок", "atk": 5, "hp": 14, "tags": ["poison"], "value": 2}}],
    },
    "krivaya_reviziya": {
        "id": "krivaya_reviziya",
        "name": "Кривая ревизия",
        "cost": 2,
        "type": "toxic",
        "rarity": "rare",
        "cooldown": 3,
        "art": "/game/assets/cards/card_krivaya_reviziya.png",
        "short_desc": "Ожог x2",
        "desc": "Удваивает урон Ожога (и обновляет длительность) или перекидывает 50% Ожога в Яд.",
        "starter": False,
        "copies": 1,
        "levels": [{"burn_double": True}],
    },
    "teplaya_pizhama_vb": {
        "id": "teplaya_pizhama_vb",
        "name": "Тёплая пижама с ВБ",
        "cost": 1,
        "type": "support",
        "rarity": "epic",
        "cooldown": 3,
        "art": "/game/assets/cards/card_teplaya_pizhama_vb.png",
        "short_desc": "Чистка · +12 щита · крит",
        "desc": "Чистит ВСЕ дебаффы, +12 Щита и следующая карта критует 100%.",
        "starter": False,
        "copies": 1,
        "levels": [{"cleanse": True, "block": 12, "guaranteed_crit": True}],
    },
    "pirat_ilya_156": {
        "id": "pirat_ilya_156",
        "name": "Пират Илья со 156-й",
        "cost": 2,
        "type": "summon",
        "rarity": "epic",
        "cooldown": 4,
        "art": "/game/assets/cards/card_pirat_ilya_156.png",
        "short_desc": "Призыв 9/16 · кража щита",
        "desc": "Призывает Пирата Илью (9 АТК / 16 HP): крадёт 4 щита врага при атаке.",
        "starter": False,
        "copies": 1,
        "levels": [{"summon": {"id": "pirate_ilya", "name": "Пират Илья", "atk": 9, "hp": 16, "tags": ["steal_shield"], "value": 4}}],
    },
    "vnezapnyy_audit_kkt": {
        "id": "vnezapnyy_audit_kkt",
        "name": "Внезапный аудит ККТ",
        "cost": 2,
        "type": "control",
        "rarity": "epic",
        "cooldown": 4,
        "art": "/game/assets/cards/card_vnezapnyy_audit_kkt.png",
        "short_desc": "Сброс АТК · 6 штрафа",
        "desc": "Сбивает 100% АТК баффов, вешает 6 Штрафа и -35% АТК на 2 х.",
        "starter": False,
        "copies": 1,
        "levels": [{"atk_strip_total": True, "penalty": 6, "weak": 2}],
    },
    "ohrana_iz_discoveri": {
        "id": "ohrana_iz_discoveri",
        "name": "Охрана из Дискавери",
        "cost": 2,
        "type": "summon",
        "rarity": "epic",
        "cooldown": 4,
        "art": "/game/assets/cards/card_ohrana_iz_discoveri.png",
        "short_desc": "Призыв 6/24 · таунт",
        "desc": "Призывает Охранника (6 АТК / 24 HP) с Таунтом и отдачей 4 урона.",
        "starter": False,
        "copies": 1,
        "levels": [{"summon": {"id": "guard", "name": "Охранник", "atk": 6, "hp": 24, "tags": ["taunt"], "value": 4}}],
    },
    "infekcionka_s_resepshna": {
        "id": "infekcionka_s_resepshna",
        "name": "Инфекционка с ресепшна",
        "cost": 2,
        "type": "toxic",
        "rarity": "epic",
        "cooldown": 3,
        "art": "/game/assets/cards/card_infekcionka_s_resepshna.png",
        "short_desc": "Урон = яд+ожог · +5 яда",
        "desc": "Наносит урон = сумме Яда и Ожога на цели и кидает +5 Яда.",
        "starter": False,
        "copies": 1,
        "levels": [{"dmg_from_dots": True, "poison": 5}],
    },
    "uvolitsya_po_tihomu": {
        "id": "uvolitsya_po_tihomu",
        "name": "Уволиться по-тихому",
        "cost": 1,
        "type": "tactic",
        "rarity": "epic",
        "cooldown": 4,
        "art": "/game/assets/cards/card_uvolitsya_po_tihomu.png",
        "short_desc": "Уклон · -2 КД · +2 карты",
        "desc": "Уклон на 1 удар, откат 2 КД и добор 2 карт.",
        "starter": False,
        "copies": 1,
        "levels": [{"evade": 1, "cd_reduce_all": 2, "draw": 2}],
    },
    "patchout_zhirlione": {
        "id": "patchout_zhirlione",
        "name": "Патчноут Жирлионе",
        "cost": 2,
        "type": "attack",
        "rarity": "epic",
        "cooldown": 3,
        "art": "/game/assets/cards/card_patchout_zhirlione.png",
        "short_desc": "22 пробив · повтор 50%",
        "desc": "22 пробивного урона; если сыграна синергия — повтор удара на 50%.",
        "starter": False,
        "copies": 1,
        "levels": [{"dmg": 22, "pierce": True, "repeat_if_synergy": 0.5}],
    },
    "leg_akula_pirat_156": {
        "id": "leg_akula_pirat_156",
        "name": "ЛЕГЕНДА: Акула-Пират 156",
        "cost": 2,
        "type": "summon",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_akula_pirat_156.png",
        "short_desc": "ЛЕГЕНДА · 13/28 · таунт+пробой",
        "desc": "Призывает Акулу-Пирата (13 АТК / 28 HP): Таунт, удар сквозь щит, предсмертный залп 20.",
        "starter": False,
        "copies": 1,
        "levels": [{"summon": {"id": "shark_pirate", "name": "Акула-Пират", "atk": 13, "hp": 28, "tags": ["taunt", "pierce", "deathrattle"], "deathrattle_dmg": 20}}],
    },
    "leg_25_chasov_v_dotke": {
        "id": "leg_25_chasov_v_dotke",
        "name": "ЛЕГЕНДА: 25 Часов в Дотке",
        "cost": 1,
        "type": "tactic",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_25_chasov_v_dotke.png",
        "short_desc": "ЛЕГЕНДА · +2 ОД · +3 карты",
        "desc": "+2 ОД, добор 3 карт, -2 КД всех карт и обоих Напарников.",
        "starter": False,
        "copies": 1,
        "levels": [{"energy": 2, "draw": 3, "cd_reduce_all": 2, "ally_cd_reduce": 2}],
    },
    "leg_dvuhmetrovoe_odeyalo": {
        "id": "leg_dvuhmetrovoe_odeyalo",
        "name": "ЛЕГЕНДА: Двухметровое Одеяло",
        "cost": 2,
        "type": "defense",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_dvuhmetrovoe_odeyalo.png",
        "short_desc": "ЛЕГЕНДА · +30 щита · +15 HP",
        "desc": "+30 Щита, +15 HP, иммунитет к дебаффам 2 х.; броня не сгорает.",
        "starter": False,
        "copies": 1,
        "levels": [{"block": 30, "heal": 15, "debuff_immune": 2, "block_retain": True}],
    },
    "leg_razgrom_vitriny": {
        "id": "leg_razgrom_vitriny",
        "name": "ЛЕГЕНДА: Разгром Витрины",
        "cost": 2,
        "type": "attack",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_razgrom_vitriny.png",
        "short_desc": "ЛЕГЕНДА · 4x10 крит · стан",
        "desc": "4 критовых удара по 10, гарантированный Стан и +25% Ярости.",
        "starter": False,
        "copies": 1,
        "levels": [{"dmg": 10, "hits": 4, "crit": 1.0, "stun": 1.0, "rage": 25}],
    },
    "leg_chumnoy_prigovor": {
        "id": "leg_chumnoy_prigovor",
        "name": "ЛЕГЕНДА: Чумной Приговор",
        "cost": 2,
        "type": "toxic",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_chumnoy_prigovor.png",
        "short_desc": "ЛЕГЕНДА · Ожог 14 · тик дотов x2",
        "desc": "Ожог 14 (14 ур./ход, выжигает Щит) и мгновенный двойной тик всех дотов.",
        "flavor": "Приговор зачитан. Обжалованию не подлежит — только догорает.",
        "starter": False,
        "copies": 1,
        "levels": [{"burn": 14, "tick_dots": 2}],
    },
    "frost_balkon": {
        "id": "frost_balkon",
        "name": "Закалить балкон (-38°)",
        "cost": 1,
        "type": "defense",
        "rarity": "common",
        "art": "/game/assets/cards/card_frost_balkon.png",
        "short_desc": "+6 щита · Мороз 2 х.",
        "desc": "+6 Щита и Мороз 2 х.: враг лечится вдвое слабее и бьёт на 25% тише.",
        "flavor": "Балкон обледенел насквозь — теперь это броня, а не лоджия.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 6, "frost": 2},
            {"block": 11, "frost": 3}
        ],
    },
    "frost_kolotun": {
        "id": "frost_kolotun",
        "name": "Колотун с Немировича",
        "cost": 2,
        "type": "toxic",
        "rarity": "rare",
        "art": "/game/assets/cards/card_frost_kolotun.png",
        "short_desc": "8 урона · Мороз 3 х.",
        "desc": "8 урона и Мороз 3 х.: враг лечится вдвое слабее и бьёт на 25% тише.",
        "flavor": "С Немировича ветер такой, что колотит до костей.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 8, "frost": 3},
            {"dmg": 15, "frost": 4}
        ],
    },
    "frost_holodilnik": {
        "id": "frost_holodilnik",
        "name": "Морозилка на общей кухне",
        "cost": 1,
        "type": "defense",
        "rarity": "rare",
        "cooldown": 2,
        "art": "/game/assets/cards/card_frost_holodilnik.png",
        "short_desc": "+10 щита · Мороз 1 х.",
        "desc": "+10 Щита и Мороз 1 х.: враг лечится вдвое слабее и бьёт на 25% тише.",
        "flavor": "Полка с чужими пельменями — святое. Но дверь всё равно не держит.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 10, "frost": 1},
            {"block": 16, "frost": 2}
        ],
    },
    "lightning_girlyanda": {
        "id": "lightning_girlyanda",
        "name": "Гирлянда на балконе",
        "cost": 1,
        "type": "attack",
        "rarity": "common",
        "art": "/game/assets/cards/card_lightning_girlyanda.png",
        "short_desc": "4 урона · Молния",
        "desc": "4 урона Молнией: бьёт врага и всех его суммонов, +1 сквозь каждую ед. Щита врага.",
        "flavor": "Двадцать лампочек, один удлинитель и сосед-электрик.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 4, "lightning": True},
            {"dmg": 9, "lightning": True}
        ],
    },
    "lightning_probok": {
        "id": "lightning_probok",
        "name": "Пробки в щитке",
        "cost": 1,
        "type": "attack",
        "rarity": "common",
        "art": "/game/assets/cards/card_lightning_probok.png",
        "short_desc": "6 урона · Молния",
        "desc": "6 урона Молнией: бьёт врага и всех его суммонов, +1 сквозь каждую ед. Щита врага.",
        "flavor": "Выбило весь подъезд — зато врагу досталось.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 6, "lightning": True},
            {"dmg": 12, "lightning": True}
        ],
    },
    "lightning_fen": {
        "id": "lightning_fen",
        "name": "Фен в ванной",
        "cost": 2,
        "type": "attack",
        "rarity": "rare",
        "cooldown": 2,
        "art": "/game/assets/cards/card_lightning_fen.png",
        "short_desc": "10 урона · Молния · КД 2",
        "desc": "10 урона Молнией: бьёт врага и всех его суммонов, +1 сквозь каждую ед. Щита врага.",
        "flavor": "«Я только волосы посушить» — последние слова Жени.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 10, "lightning": True},
            {"dmg": 18, "lightning": True}
        ],
    },
    "lightning_perenapryazhenie": {
        "id": "lightning_perenapryazhenie",
        "name": "Перенапряжение сети",
        "cost": 3,
        "type": "attack",
        "rarity": "epic",
        "cooldown": 3,
        "art": "/game/assets/cards/card_lightning_perenapryazhenie.png",
        "short_desc": "14 урона · Молния · КД 3",
        "desc": "14 урона Молнией: бьёт врага и всех его суммонов, +1 сквозь каждую ед. Щита врага.",
        "flavor": "Весь дом разом включил обогреватели — сеть не выдержала.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 14, "lightning": True},
            {"dmg": 24, "lightning": True}
        ],
    },
    "lightning_chajnik": {
        "id": "lightning_chajnik",
        "name": "Электрочайник на ресепшне",
        "cost": 2,
        "type": "attack",
        "rarity": "epic",
        "cooldown": 3,
        "art": "/game/assets/cards/card_lightning_chajnik.png",
        "short_desc": "8 урона · Молния · КД 3",
        "desc": "8 урона Молнией: бьёт врага и всех его суммонов, +1 сквозь каждую ед. Щита врага.",
        "flavor": "Женя с ресепшна кипятит воду и всех вокруг.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 8, "lightning": True},
            {"dmg": 16, "lightning": True}
        ],
    },
}

CARDS.update(_NEW_CARDS)

# --- Прогрессия Ур. 1..10: авторские уровни не трогаем, 4..10 (или 2..10) генерим ---

_MAX_CARD_LEVEL = 10
_LEVEL10_TARGET = 1.9  # Ур.10 ≈ 1.9x Ур.1 (спека 5.2: 1.75-1.9x)

_GROW_KEYS = ("dmg", "base", "block", "poison", "burn", "heal", "heal_summons",
              "shield_steal", "penalty", "dmg_per_played")
_CHANCE_LIMITS = {"stun": 0.95, "crit": 1.0, "crit_next": 1.0, "hp_pct": 0.9,
                  "strip_pct": 1.0, "repeat_if_synergy": 0.8}
_SECONDARY_KEYS = ("weak", "vuln", "draw", "energy", "crit_turns", "reflect",
                   "atk_strip", "poison", "burn", "heal", "block")
SUMMON_TAG_LABELS = {"taunt": "таунт", "poison": "яд", "burn": "ожог", "heal": "хил",
                     "deathrattle": "предсмертный", "pierce": "пробой", "steal_shield": "кража щита"}


def _level_mult(last_v, base_v, i, last_i):
    """Множитель от последнего авторского уровня к цели Ур.10 (монотонно)."""
    last_mult = last_v / base_v
    step = max(0.0, (_LEVEL10_TARGET - last_mult) / (_MAX_CARD_LEVEL - 1 - last_i))
    return last_mult + step * (i - last_i)


def _level_text(card: dict, lv: dict, num: int) -> tuple[str, str]:
    parts: list[str] = []
    if "base" in lv and "mult" in lv:
        parts.append(f"{int(lv['base'])}+{round(float(lv['mult']), 2)}x урона")
    elif lv.get("dmg_from_dots"):
        parts.append("урон = яд + ожог")
    elif lv.get("dmg"):
        txt = f"{int(lv['dmg'])} урона"
        if lv.get("pierce"):
            txt += " сквозь щит"
        if int(lv.get("hits", 1)) > 1:
            txt += f" x{int(lv['hits'])}"
        parts.append(txt)
    if lv.get("shield_steal"):
        parts.append(f"кража {int(lv['shield_steal'])} щита")
    if lv.get("block"):
        parts.append(f"+{int(lv['block'])} щита")
    if lv.get("heal"):
        parts.append(f"+{int(lv['heal'])} HP")
    if lv.get("heal_summons"):
        parts.append(f"+{int(lv['heal_summons'])} HP суммонам")
    if lv.get("poison"):
        parts.append(f"+{int(lv['poison'])} яда")
    if lv.get("burn"):
        parts.append(f"ожог {int(lv['burn'])}/ход")
    if lv.get("burn_bonus_if_shield"):
        parts.append(f"+{int(lv['burn_bonus_if_shield'])} ожога при щите")
    if lv.get("burn_double"):
        parts.append("ожог x2")
    if lv.get("frost"):
        parts.append(f"мороз {int(lv['frost'])} х.")
    if lv.get("lightning"):
        parts.append("молния (АоЕ + пробой щита)")
    if lv.get("tick_dots"):
        parts.append(f"тик дотов x{int(lv['tick_dots'])}")
    if lv.get("weak"):
        parts.append(f"слабость {int(lv['weak'])} х.")
    if lv.get("vuln"):
        parts.append(f"уязвимость {int(lv['vuln'])} х.")
    if lv.get("atk_strip"):
        parts.append(f"-{int(lv['atk_strip'])} АТК")
    if lv.get("atk_strip_total"):
        parts.append("сброс баффов АТК")
    if lv.get("penalty"):
        parts.append(f"{int(lv['penalty'])} штрафа")
    if lv.get("stun"):
        parts.append(f"{int(round(float(lv['stun']) * 100))}% стан")
    if isinstance(lv.get("summon"), dict):
        sm = lv["summon"]
        sm_txt = f"призыв {sm.get('name', '')} {int(sm.get('atk', 0))}/{int(sm.get('hp', 0))}"
        tags = [SUMMON_TAG_LABELS[t] for t in sm.get("tags") or [] if t in SUMMON_TAG_LABELS]
        if tags:
            sm_txt += f" ({', '.join(tags)})"
        parts.append(sm_txt)
    if isinstance(lv.get("summon_buff"), dict):
        sb = lv["summon_buff"]
        parts.append(f"суммоны +{int(sb.get('atk', 0))}/+{int(sb.get('hp', 0))}")
    if lv.get("energy"):
        parts.append(f"+{int(lv['energy'])} ОД")
    if lv.get("energy_next"):
        parts.append(f"+{int(lv['energy_next'])} ОД след.")
    if lv.get("draw"):
        parts.append(f"+{int(lv['draw'])} карт")
    if lv.get("cd_reduce"):
        parts.append(f"-{int(lv['cd_reduce'])} КД")
    if lv.get("cd_reduce_all"):
        parts.append(f"-{int(lv['cd_reduce_all'])} КД всем")
    if lv.get("ally_cd_reduce"):
        parts.append(f"-{int(lv['ally_cd_reduce'])} КД напарникам")
    if lv.get("crit_turns"):
        parts.append(f"крит {int(lv['crit_turns'])} х.")
    elif lv.get("crit"):
        parts.append(f"+{int(round(float(lv['crit']) * 100))}% крит")
    if lv.get("crit_next"):
        parts.append(f"+{int(round(float(lv['crit_next']) * 100))}% крит след.")
    if lv.get("guaranteed_crit"):
        parts.append("след. крит 100%")
    if lv.get("rage"):
        parts.append(f"+{int(lv['rage'])}% ярости")
    if lv.get("debuff_immune"):
        parts.append(f"иммунитет {int(lv['debuff_immune'])} х.")
    if lv.get("evade"):
        parts.append(f"уклон {int(lv['evade'])} х.")
    if lv.get("cleanse"):
        parts.append("чистка дебаффов")
    if lv.get("block_retain"):
        parts.append("броня не сгорает")
    if lv.get("dmg_per_played"):
        parts.append(f"+{int(lv['dmg_per_played'])} за карту в ходе")
    if lv.get("draw_if_poisoned"):
        parts.append(f"+{int(lv['draw_if_poisoned'])} карт если цель в яде")
    if lv.get("repeat_if_synergy"):
        parts.append(f"повтор {int(round(float(lv['repeat_if_synergy']) * 100))}% при синергии")
    if lv.get("self_dmg"):
        parts.append(f"себе -{int(lv['self_dmg'])} HP")
    if lv.get("hp_pct"):
        parts.append(f"если HP<={int(round(float(lv['hp_pct']) * 100))}%")
    cd = int(lv.get("cooldown") or 0)
    short = f"{num} ур. · " + " · ".join(parts[:2]) if parts else f"{num} ур."
    if cd:
        short += f" · КД {cd}"
    desc = f"Ур. {num}" + (f", КД {cd}" if cd else "") + ": " + (", ".join(parts) if parts else "—") + "."
    if card.get("exhaust"):
        desc += " (1 раз за бой)"
    return short, desc


def _scale_nested(base_src: dict, last_src: dict, i: int, last_i: int) -> dict:
    out = copy.deepcopy(last_src)
    for key in ("atk", "hp", "value", "deathrattle_dmg"):
        bv, lv_ = base_src.get(key), last_src.get(key)
        if isinstance(bv, (int, float)) and isinstance(lv_, (int, float)) and not isinstance(bv, bool):
            out[key] = int(lv_) if bv <= 0 else max(1, int(round(bv * _level_mult(lv_, bv, i, last_i))))
    return out


def _expand_levels(card: dict) -> None:
    """Достраивает уровни до 10 от последнего авторского, сохраняя авторские как есть."""
    levels = card["levels"]
    if len(levels) >= _MAX_CARD_LEVEL:
        return
    last_i = len(levels) - 1
    base_lv, last_lv = levels[0], levels[-1]
    cd = int(card.get("cooldown") or 0)
    for i in range(last_i + 1, _MAX_CARD_LEVEL):
        lv = copy.deepcopy(last_lv)
        for key in _GROW_KEYS:
            bv, lv_ = base_lv.get(key), last_lv.get(key)
            if isinstance(bv, (int, float)) and isinstance(lv_, (int, float)) \
                    and not isinstance(bv, bool) and not isinstance(lv_, bool):
                lv[key] = int(lv_) if bv <= 0 else max(1, int(round(bv * _level_mult(lv_, bv, i, last_i))))
        if isinstance(base_lv.get("mult"), float) and isinstance(last_lv.get("mult"), float):
            lv["mult"] = round(base_lv["mult"] * _level_mult(last_lv["mult"], base_lv["mult"], i, last_i), 2)
        for key in ("summon", "summon_buff"):
            if isinstance(base_lv.get(key), dict) and isinstance(last_lv.get(key), dict):
                lv[key] = _scale_nested(base_lv[key], last_lv[key], i, last_i)
        bumps = (1 if i >= 4 else 0) + (1 if i >= 9 else 0)
        if bumps:
            bumped = False
            for key in _SECONDARY_KEYS:
                if key in lv:
                    lv[key] = int(lv.get(key, 0)) + bumps
                    bumped = True
                    break
            if not bumped and isinstance(lv.get("summon"), dict) and lv["summon"].get("value"):
                lv["summon"]["value"] = int(lv["summon"]["value"]) + bumps
                bumped = True
            if not bumped:
                for key, limit in _CHANCE_LIMITS.items():
                    if key in lv and not isinstance(lv[key], bool) and float(lv[key]) < limit:
                        lv[key] = round(float(lv[key]) + 0.05 * bumps, 2)
                        break
        if cd:
            lv["cooldown"] = max(1, cd - (1 if i >= 4 else 0) - (1 if i >= 9 else 0))
        lv["short_desc"], lv["desc"] = _level_text(card, lv, i + 1)
        levels.append(lv)


for _card in CARDS.values():
    _expand_levels(_card)


# --- Парные синергии (спека 5.4) ---

SYNERGIES = [
    {"a": "fact", "b": "steal_plates", "name": "Спизженный факт",
     "desc": "+50% урона и Уязвимость на 2 хода.", "bonus": {"dmg_mult": 1.5, "vuln": 2}},
    {"a": "tarelochnitsa", "b": "threat_contract", "name": "Угроза по тарелке",
     "desc": "Урон по уёбищности бьёт сквозь всю броню.", "bonus": {"pierce": True}},
    {"a": "balms_6", "b": "pepper_spray", "name": "Двойная доза",
     "desc": "+4 стака Яда и моментальный токсичный урон 8.", "bonus": {"poison": 4, "detonate_dots": 8}},
    {"a": "energy_coffee", "b": "upsell_inflave", "name": "План 22к",
     "desc": "+1 ОД и откат КД союзника на -1.", "bonus": {"energy": 1, "ally_cd_reduce": 1}},
    {"a": "balms_6", "b": "tyson_bez_skidki", "name": "Токсичный взрыв",
     "desc": "Снимает щиты и взрывает 2x (Яд + Ожог).", "bonus": {"detonate_dots": 2, "shield_steal": 20}},
    {"a": "korobki_na_priyomke", "b": "support_tea", "name": "Коробки на подхвате",
     "desc": "Призванный суммон сразу бьёт вне очереди.", "bonus": {"summon_attack": True}},
    {"a": "stazher_karaulnoy", "b": "zvonok_ot_kamila", "name": "Стажёр за зарплату",
     "desc": "Все ваши суммоны получают +3/+3.", "bonus": {"summon_buff": {"atk": 3, "hp": 3}}},
    {"a": "chair_pgvgv", "b": "biysk_fist", "name": "Бийский замах",
     "desc": "Шанс стана до 85% и возврат 1 ОД.", "bonus": {"stun": 0.85, "energy": 1}},
    {"a": "idi_v_pen", "b": "iron_nerves", "name": "Стальные пни",
     "desc": "+6 щита и -2 АТК врага.", "bonus": {"block": 6, "atk_strip": 2}},
    {"a": "true_crime", "b": "support_tea", "name": "Тру-крайм и чай",
     "desc": "+5 HP и +3 щита.", "bonus": {"heal": 5, "block": 3}},
    {"a": "pohui", "b": "poop_stamp", "name": "Похуизм на метку",
     "desc": "+4 щита и Уязвимость на 1 ход.", "bonus": {"block": 4, "vuln": 1}},
    {"a": "toxic_gossip", "b": "kasik_ok_opta", "name": "Слив с Ок Опта",
     "desc": "+5 Яда и +1 карта.", "bonus": {"poison": 5, "draw": 1}},
    {"a": "leg_venereal_storm", "b": "infekcionka_s_resepshna", "name": "Букет с ресепшна",
     "desc": "+6 Яда и моментальный тик дотов.", "bonus": {"poison": 6, "tick_dots": 1}},
    {"a": "biysk_bar", "b": "nochnaya_smena_12_chasov", "name": "Ночная смена в баре",
     "desc": "+1 ОД и +10% Ярости.", "bonus": {"energy": 1, "rage": 10}},
    {"a": "energy_coffee", "b": "leg_25_chasov_v_dotke", "name": "25 часов на кофеине",
     "desc": "+2 ОД и -1 КД всем картам.", "bonus": {"energy": 2, "cd_reduce_all": 1}},
    {"a": "steal_plates", "b": "pirat_ilya_156", "name": "Пиратский налёт",
     "desc": "Крадёт 4 щита и +25% урона.", "bonus": {"shield_steal": 4, "dmg_mult": 1.25}},
    {"a": "nokia_3310", "b": "leg_grandma_bat", "name": "Кирпич и бита",
     "desc": "+50% шанса стана и +30% урона.", "bonus": {"stun": 0.5, "dmg_mult": 1.3}},
    {"a": "support_makeup", "b": "leg_razgrom_vitriny", "name": "Мейкап на витрину",
     "desc": "+30% урона и +10% Ярости.", "bonus": {"dmg_mult": 1.3, "rage": 10}},
    {"a": "pelmeni_night", "b": "plov_na_obshchey_kuhne", "name": "Ночной плов",
     "desc": "+6 HP и +1 ОД.", "bonus": {"heal": 6, "energy": 1}},
    {"a": "leg_akula_pirat_156", "b": "leg_dvuhmetrovoe_odeyalo", "name": "Акула в одеяле",
     "desc": "Суммоны +4/+4 и +10 щита.", "bonus": {"summon_buff": {"atk": 4, "hp": 4}, "block": 10}},
]
