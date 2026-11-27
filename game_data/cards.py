# Cards data

CARDS = {
    "chair_pgvgv": {
        "id": "chair_pgvgv",
        "name": "Стул из ПГВГВ",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_chair.jpg",
        "short_desc": "14 ур. · 20% стан",
        "desc": "14 урона (+12% к шансу Крита). Шанс 20% оглушить бывшего на 1 ход.",
        "flavor": "«Работала в Бийске в пгвгв — отхуярила мужика стулом»",
        "starter": True,
        "copies": 2,
        "levels": [
            {"dmg": 14, "stun": 0.20, "crit": 0.12, "rage": 12, "short_desc": "14 ур. · 20% стан · крит+", "desc": "14 урона (+12% к шансу Крита). Шанс 20% оглушить врага на 1 ход."},
            {"dmg": 17, "stun": 0.28, "crit": 0.16, "rage": 15, "short_desc": "17 ур. · 28% стан · крит+", "desc": "17 урона (+16% к шансу Крита). Шанс 28% оглушить врага на 1 ход."},
            {"dmg": 21, "stun": 0.35, "crit": 0.22, "rage": 18, "short_desc": "21 ур. · 35% стан · крит+", "desc": "21 урона (+22% к шансу Крита). Шанс 35% оглушить врага на 1 ход!"}
        ]
    },
    "idi_v_pen": {
        "id": "idi_v_pen",
        "name": "Иди в пень",
        "cost": 1,
        "type": "defense",
        "art": "/game/assets/cards/card_pen.jpg",
        "short_desc": "6 ур. · +7 щит",
        "desc": "6 урона, +7 Брони и снимает до 3 усиления атаки врага.",
        "flavor": "Коронный бийский приговор любому нытью.",
        "starter": True,
        "copies": 2,
        "levels": [
            {"dmg": 6, "block": 7, "atk_strip": 3, "rage": 7, "short_desc": "6 ур. · +7 щит", "desc": "6 урона, +7 Брони и снимает до 3 усиления атаки врага."},
            {"dmg": 8, "block": 9, "atk_strip": 4, "rage": 9, "short_desc": "8 ур. · +9 щит", "desc": "8 урона, +9 Брони и снимает до 4 усиления атаки врага."},
            {"dmg": 10, "block": 12, "atk_strip": 5, "rage": 11, "short_desc": "10 ур. · +12 щит", "desc": "10 урона, +12 Брони и снимает до 5 усиления атаки врага!"}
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
        "type": "debuff",
        "art": "/game/assets/cards/card_plates.jpg",
        "short_desc": "4 ур. · -35% АТК",
        "desc": "4 урона и ослабляет атаки врага на 35% на 2 хода.",
        "flavor": "«Нужны только деньги и подарки — сбежит в моменте»",
        "starter": True,
        "copies": 1,
        "levels": [
            {"dmg": 4, "weak": 2, "short_desc": "4 ур. · -35% АТК", "desc": "4 урона и ослабляет атаки врага на 35% на 2 хода."},
            {"dmg": 6, "weak": 3, "short_desc": "6 ур. · 3х -35% АТК", "desc": "6 урона и ослабляет атаки врага на 35% на 3 хода."},
            {"dmg": 9, "weak": 3, "short_desc": "9 ур. · 3х -35% АТК", "desc": "9 урона и ослабляет атаки врага на 35% на 3 хода!"}
        ]
    },
    "steal_plates": {
        "id": "steal_plates",
        "name": "Спиздить номера",
        "cost": 2,
        "type": "skill",
        "art": "/game/assets/cards/card_numbers.jpg",
        "short_desc": "Кража щита · 9 ур.",
        "desc": "Крадёт всю броню врага себе, ещё +5 Брони и 9 урона.",
        "flavor": "«Вчера у Дениса номера с машины спиздила и спрятала)))»",
        "starter": True,
        "copies": 1,
        "levels": [
            {"dmg": 9, "block": 5, "short_desc": "Кража щита · 9 ур.", "desc": "Крадёт всю броню врага себе, ещё +5 Брони и 9 урона."},
            {"dmg": 11, "block": 7, "short_desc": "Кража+7 · 11 ур.", "desc": "Крадёт всю броню врага себе, ещё +7 Брони и 11 урона."},
            {"dmg": 14, "block": 10, "short_desc": "Кража+10 · 14 ур.", "desc": "Крадёт всю броню врага себе, ещё +10 Брони и 14 урона!"}
        ]
    },
    "balms_6": {
        "id": "balms_6",
        "name": "6 бальзамов",
        "cost": 1,
        "type": "debuff",
        "art": "/game/assets/cards/card_balms.jpg",
        "short_desc": "5 стаков Яда",
        "desc": "Вешает 5 стаков Яда (враг теряет HP каждый ход).",
        "flavor": "«Забыла у бывшего со словами: жопу будешь мазать...»",
        "starter": True,
        "copies": 1,
        "levels": [
            {"poison": 5, "short_desc": "5 стаков Яда", "desc": "Вешает 5 стаков Яда (враг теряет HP каждый ход)."},
            {"poison": 6, "short_desc": "6 стаков Яда", "desc": "Вешает 6 стаков Яда (враг теряет HP каждый ход)."},
            {"poison": 8, "short_desc": "8 стаков Яда", "desc": "Вешает 8 стаков Яда (мощнейшее отравление!)."}
        ]
    },
    "true_crime": {
        "id": "true_crime",
        "name": "Тру-крайм",
        "cost": 1,
        "type": "heal",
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
        "type": "skill",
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
        "short_desc": "11+1.4x уёб. ур.",
        "desc": "11 + (1.4 × рейтинг уёбищности) урона! По Никите — 25!",
        "flavor": "«Меня девочки используют как угрозу их парням»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"base": 11, "mult": 1.4, "rage": 12, "short_desc": "11+1.4x уёб. ур.", "desc": "11 + (1.4 × рейтинг врага) урона. +12% Ярости."},
            {"base": 14, "mult": 1.7, "rage": 15, "short_desc": "14+1.7x уёб. ур.", "desc": "14 + (1.7 × рейтинг врага) урона. +15% Ярости."},
            {"base": 18, "mult": 2.0, "rage": 18, "short_desc": "18+2.0x уёб. ур.", "desc": "18 + (2.0 × рейтинг врага) урона. +18% Ярости!"}
        ]
    },
    "biysk_bar": {
        "id": "biysk_bar",
        "name": "Бар в Бийске",
        "cost": 1,
        "type": "attack",
        "exhaust": True,
        "art": "/game/assets/cards/card_bar.jpg",
        "short_desc": "11 ур. · +2 ОД · 1/бой",
        "desc": "11 урона, себе -7 HP, +2 Энергии и +20% Ярости! (Сгорает до конца боя)",
        "flavor": "«Губу разъебала, зато весело было ХАХАХА»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 11, "self_dmg": 7, "energy": 2, "rage": 20, "short_desc": "11 ур. · +2 ОД · 1/бой", "desc": "11 урона, себе -7 HP, +2 Энергии и +20% Ярости! (1 раз за бой)"},
            {"dmg": 14, "self_dmg": 6, "energy": 2, "rage": 24, "short_desc": "14 ур. · +2 ОД · 1/бой", "desc": "14 урона, себе -6 HP, +2 Энергии и +24% Ярости! (1 раз за бой)"},
            {"dmg": 18, "self_dmg": 5, "energy": 2, "rage": 28, "short_desc": "18 ур. · +2 ОД · 1/бой", "desc": "18 урона, себе -5 HP, +2 Энергии и +28% Ярости! (1 раз за бой)"}
        ]
    },
    "poop_stamp": {
        "id": "poop_stamp",
        "name": "Метка Ботяры",
        "cost": 0,
        "type": "debuff",
        "art": "/game/assets/cards/card_poop.jpg",
        "short_desc": "Врагу +35% ур. · +1к",
        "desc": "Ставит Метку: враг получает +35% урона на 2 хода + добор 1 карты.",
        "flavor": "Фирменная авто-какашка от @Ga4iGnida_bot.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"vuln": 2, "draw": 1, "dmg": 0, "short_desc": "Врагу +35% ур. · +20% крит", "desc": "Ставит Метку: враг получает +35% урона и +20% к Криту по нему на 2 хода + 1 карта."},
            {"vuln": 2, "draw": 1, "dmg": 3, "short_desc": "3 ур. · 2х +35% · +20% крит", "desc": "3 урона и Метка (+35% урона, +20% крит на 2 хода) + 1 карта."},
            {"vuln": 3, "draw": 1, "dmg": 5, "short_desc": "5 ур. · 3х +35% · +20% крит", "desc": "5 урона и Метка (+35% урона, +20% крит на 3 хода) + 1 карта!"}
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
        "type": "debuff",
        "art": "/game/assets/cards/card_pepper.jpg",
        "short_desc": "5 ур. · 4 Яд · -35% АТК",
        "desc": "5 урона, +4 Яда и -35% АТК врага на 1 ход.",
        "flavor": "Бийская классика для незваных гостей.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 5, "poison": 4, "weak": 1, "short_desc": "5 ур. · 4 Яд · -35% АТК", "desc": "5 урона, +4 Яда и -35% АТК врага на 1 ход."},
            {"dmg": 7, "poison": 6, "weak": 2, "short_desc": "7 ур. · 6 Яд · -35% АТК", "desc": "7 урона, +6 Яда и -35% АТК врага на 2 хода."},
            {"dmg": 10, "poison": 8, "weak": 2, "short_desc": "10 ур. · 8 Яд · -35% АТК", "desc": "10 урона, +8 Яда и -35% АТК врага на 2 хода!"}
        ]
    },
    "nokia_3310": {
        "id": "nokia_3310",
        "name": "Кирпич 90-х",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_nokia.jpg",
        "short_desc": "16 ур. · 30% стан",
        "desc": "16 урона. Шанс 30% оглушить врага на 1 ход.",
        "flavor": "Неубиваемый аргумент весом в полкило.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 16, "stun": 0.30, "rage": 14, "short_desc": "16 ур. · 30% стан", "desc": "16 урона. Шанс 30% оглушить врага на 1 ход."},
            {"dmg": 20, "stun": 0.40, "rage": 16, "short_desc": "20 ур. · 40% стан", "desc": "20 урона. Шанс 40% оглушить врага на 1 ход."},
            {"dmg": 25, "stun": 0.50, "rage": 20, "short_desc": "25 ур. · 50% стан", "desc": "25 урона. Шанс 50% оглушить врага на 1 ход!"}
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
        "type": "debuff",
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
        "type": "support",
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
        "type": "support",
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
        "short_desc": "18 ур. · +20% крит",
        "desc": "18 урона (+20% к Криту) и сбивает до 3 АТК врага.",
        "flavor": "Поставленный удар с района.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 18, "crit": 0.20, "atk_strip": 3, "short_desc": "18 ур. · +20% крит", "desc": "18 урона (+20% к Криту) и сбивает до 3 АТК врага."},
            {"dmg": 23, "crit": 0.25, "atk_strip": 4, "short_desc": "23 ур. · +25% крит", "desc": "23 урона (+25% к Криту) и сбивает до 4 АТК врага."},
            {"dmg": 29, "crit": 0.30, "atk_strip": 5, "short_desc": "29 ур. · +30% крит", "desc": "29 урона (+30% к Криту) и сбивает до 5 АТК врага!"}
        ]
    },
    "toxic_gossip": {
        "id": "toxic_gossip",
        "name": "Слив в чатик",
        "cost": 1,
        "type": "debuff",
        "art": "/game/assets/cards/card_gossip.jpg",
        "short_desc": "4 ур. · Уязв. · +4 Яд",
        "desc": "4 урона, Уязвимость (+35% урона) на 2 хода и +4 Яда.",
        "flavor": "Один скриншот в общий чат — и репутации конец.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 4, "vuln": 2, "poison": 4, "short_desc": "4 ур. · Уязв. · +4 Яд", "desc": "4 урона, Уязвимость (+35% урона) на 2 хода и +4 Яда."},
            {"dmg": 6, "vuln": 2, "poison": 6, "short_desc": "6 ур. · Уязв. · +6 Яд", "desc": "6 урона, Уязвимость (+35% урона) на 2 хода и +6 Яда."},
            {"dmg": 8, "vuln": 3, "poison": 8, "short_desc": "8 ур. · 3х Уязв. · +8 Яд", "desc": "8 урона, Уязвимость (+35% урона) на 3 хода и +8 Яда!"}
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
        "type": "debuff",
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
        "short_desc": "ЛЕГЕНДА · 26 ур.+СТАН · КД 5",
        "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 26 урона сквозь броню, 100% СТАН на 1 ход и обнуляет бонус АТК врага.",
        "flavor": "Реликвия, пережившая все девяностые.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 26, "short_desc": "ЛЕГЕНДА · 26 ур.+СТАН · КД 5", "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): 26 урона сквозь броню, 100% СТАН на 1 ход и обнуляет бонус АТК врага."}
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
        "type": "support",
        "rarity": "legendary",
        "cooldown": 5,
        "art": "/game/assets/cards/card_leg_vhs.jpg",
        "short_desc": "ЛЕГЕНДА · +2 ОД · +3к · КД 5",
        "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): +2 ОД, добор 3 карт, +40% к Криту на 2 хода и +20% Ярости.",
        "flavor": "Время сбилось — Таня ходит дважды за секунду.",
        "starter": False,
        "copies": 1,
        "levels": [
            {"energy": 2, "draw": 3, "crit_turns": 2, "rage": 20, "short_desc": "ЛЕГЕНДА · +2 ОД · +3к · КД 5", "desc": "ЛЕГЕНДАРНАЯ (КД 5 х.): +2 ОД, добор 3 карт, +40% к Криту на 2 хода и +20% Ярости."}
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
