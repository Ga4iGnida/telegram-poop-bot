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

# 8 Боссов + по 2 уникальных крипа-шестёрки перед каждым боссом (как в Shadow Fight 2)
BOSSES = [
    {
        "id": "vanya",
        "stage": 1,
        "name": "Ваня",
        "rating": 1,
        "subtitle": "1/10 · Вечно ругались",
        "max_hp": 78,
        "score_reward": 150,
        "avatar": "/game/assets/chars/vanya.jpg",
        "intro": "«Да я вообще не это имел в виду...» — разминка у подъезда.",
        "trait": "Ссоры на пустом месте. Старт: +8 Щита. Фаза 2 (<=50% HP): +12 Щита и ответная «Обида» (3 ур. при получении атаки).",
        "mechanic": {"id": "start_shield", "val": 8, "label": "Старт +8 Щита", "desc": "Начинает бой с +8 Щита у подъезда."},
        "phase2": {
            "threshold": 0.50,
            "title": "РЕЖИМ ОБИЖЕНКИ",
            "shield": 12,
            "reflect": 3,
            "desc": "Ваня надулся до предела: +12 Щита и отражает 3 урона при ударах! Открыт приём «Игнор-стена».",
            "extra_move": {"id": "p2_ignore_wall", "name": "Игнор-стена", "type": "buff", "block": 12, "dmg": 11, "msg": "Ваня строит стену обид и прикрывается щитом!"}
        },
        "creeps": [
            {
                "id": "creep_vanya_1",
                "name": "Душнила у домофона",
                "subtitle": "Шестёрка 1/2 · Ванин кент у двери",
                "max_hp": 30,
                "score_reward": 60,
                "avatar": "/game/assets/chars/creep_vanya_1.jpg",
                "intro": "«Слышь, ты куда ломишься? Ваня щас всё объяснит!»",
                "trait": "Нудный знакомый Вани у подъезда. Механика: начинает бой с +6 Щита за дверью домофона.",
                "mechanic": {"id": "start_shield", "val": 6, "label": "Старт +6 Щита", "desc": "Встречает за железной дверью: начинает бой с +6 Щита."},
                "moves": [
                    {"id": "door_hold", "name": "Держать домофон", "type": "attack", "dmg": 6, "msg": "Душнила задерживает дверь и выводит из себя"},
                    {"id": "lecture", "name": "Нотация на 40 мин", "type": "buff", "block": 5, "dmg": 5, "msg": "Душнила читает мораль и прячется за козырьком"}
                ]
            },
            {
                "id": "creep_vanya_2",
                "name": "Адвокат Вани",
                "subtitle": "Шестёрка 2/2 · Защитник пустых ссор",
                "max_hp": 36,
                "score_reward": 75,
                "avatar": "/game/assets/chars/creep_vanya_2.jpg",
                "intro": "«Он вообще-то хороший парень, это ты накричала!»",
                "trait": "Оправдывает Ваню. Механика: при каждом прямом ударе наглеет и получает +1 АТК до конца боя.",
                "mechanic": {"id": "enrage_on_hit", "val": 1, "label": "+1 АТК от удара", "desc": "Каждый прямой удар по нему повышает его атаку на +1!"},
                "moves": [
                    {"id": "excuse", "name": "Отмазать Ваню", "type": "attack", "dmg": 8, "msg": "Адвокат Вани давит на чувство вины"},
                    {"id": "blame_shift", "name": "Перевести стрелки", "type": "buff_atk", "dmg": 6, "atk_up": 2, "msg": "Адвокат переворачивает ситуацию и наглеет (+2 АТК)"}
                ]
            }
        ],
        "moves": [
            {"id": "argue", "name": "Спор ни о чём", "type": "attack", "dmg": 10, "msg": "Ваня заводит шарманку на пустом месте"},
            {"id": "slam", "name": "Хлопнуть дверью", "type": "attack_self", "dmg": 13, "self_dmg": 3, "msg": "Ваня хлопнул дверью и сам поймал косяк"},
            {"id": "sulk", "name": "Надуться в углу", "type": "buff", "block": 8, "dmg": 8, "msg": "Ваня обиделся и встал в защиту"}
        ]
    },
    {
        "id": "vova",
        "stage": 2,
        "name": "Вова",
        "rating": 3,
        "subtitle": "3/10 · Два толчка, контроль и ревность к воздуху",
        "max_hp": 126,
        "score_reward": 250,
        "avatar": "/game/assets/chars/vova.jpg",
        "intro": "«А чё это ты на воздух так посмотрела?!» — нервный спринтер.",
        "trait": "Бьёт серией «Два толчка» первые 2 хода (+3 АТК на 1-м ходу), на 3-й выдыхается. Фаза 2 (<=50% HP): +1 доп. удар к атакам.",
        "mechanic": {"id": "haste_turn1", "val": 3, "label": "Рывок +3 АТК (1 х.)", "desc": "На 1-м ходу торопится и бьёт на +3 АТК больнее."},
        "phase2": {
            "threshold": 0.50,
            "title": "ТУРБО-РЕВНОСТЬ",
            "shield": 12,
            "extra_hit": True,
            "desc": "Вова впадает в турбо-панику: +12 Щита, а все его атаки бьют на 1 удар больше (но сам теряет по 3 HP)!",
            "extra_move": {"id": "p2_window_slam", "name": "Хлопнуть форточкой", "type": "buff", "block": 16, "dmg": 11, "msg": "Вова захлопывает окно, прячется в щит и наносит серию!"}
        },
        "creeps": [
            {
                "id": "creep_vova_1",
                "name": "Ревнивый Сквозняк",
                "subtitle": "Шестёрка 1/2 · Форточка-параноик",
                "max_hp": 44,
                "score_reward": 90,
                "avatar": "/game/assets/chars/creep_vova_1.jpg",
                "intro": "«Почему ты на меня так косо смотришь?!»",
                "trait": "Холодный поток из окна. Механика: замораживает аптечку — любое лечение Тани в этом бою слабее на 30%.",
                "mechanic": {"id": "anti_heal", "val": 0.30, "label": "Хил -30%", "desc": "Морозный сквозняк снижает всё лечение Тани на 30%."},
                "moves": [
                    {"id": "draft_hit", "name": "Ледяной сквозняк", "type": "attack", "dmg": 9, "msg": "Ревнивый Сквозняк дует в спину"},
                    {"id": "chill_neck", "name": "Продуть шею", "type": "poison", "dmg": 7, "poison": 2, "msg": "Сквозняк травит простудой (Яд +2)"}
                ]
            },
            {
                "id": "creep_vova_2",
                "name": "Секундомер Вовы",
                "subtitle": "Шестёрка 2/2 · Спринтер на 15 сек",
                "max_hp": 50,
                "score_reward": 105,
                "avatar": "/game/assets/chars/creep_vova_2.jpg",
                "intro": "«Засекаю время! Два толчка — и финиш!»",
                "trait": "Бьёт серией «Полтора толчка». Механика: на 1-м ходу торопится и получает +3 к атаке на стартовый удар.",
                "mechanic": {"id": "haste_turn1", "val": 3, "label": "Рывок 1 хода +3", "desc": "Спешит с секундомером: +3 АТК на первый ход боя."},
                "moves": [
                    {"id": "half_push", "name": "Полтора толчка", "type": "multi", "hits": 2, "dmg": 6, "msg": "Секундомер бьёт быстрой двойкой!"},
                    {"id": "false_start", "name": "Фальстарт", "type": "attack_self", "dmg": 11, "self_dmg": 3, "msg": "Секундомер рвётся вперёд и сам ломает стрелку"}
                ]
            }
        ],
        "moves": [
            {"id": "two_pushes", "name": "Два толчка!", "type": "multi", "hits": 2, "dmg": 9, "msg": "Вова спешно выдает «два толчка»!"},
            {"id": "window_shield", "name": "Щит из форточки", "type": "buff", "block": 14, "dmg": 10, "msg": "Вова прикрывается створкой окна (+14 Щита)"},
            {"id": "air_jealous", "name": "Ревность к воздуху", "type": "buff_atk", "dmg": 12, "atk_up": 3, "msg": "Вова приревновал тебя к сквозняку!"},
            {"id": "psycho", "name": "Псих из-за хуйни", "type": "attack_discard", "dmg": 14, "msg": "Вова взбесился из-за мелочи и сбил настрой"}
        ]
    },
    {
        "id": "egor",
        "stage": 3,
        "name": "Егор",
        "rating": 4,
        "subtitle": "4/10 · Самый первый · Друзья, ругань и контроль",
        "max_hp": 190,
        "score_reward": 350,
        "avatar": "/game/assets/chars/egor.jpg",
        "intro": "«Я с пацанами в гаражах, сама сиди дома».",
        "trait": "Если к концу хода у Егора остался Щит, он лечится на +6 HP. Фаза 2 (<=50% HP): +24 Щита и +6 Щита/ход пока броня цела!",
        "mechanic": {"id": "shield_regen_hp", "val": 6, "label": "+6 HP при Щите", "desc": "Если к концу хода остался Щит, лечится на +6 HP."},
        "phase2": {
            "threshold": 0.50,
            "title": "СХОДКА В ГАРАЖЕ",
            "shield": 24,
            "regen_shield": 6,
            "desc": "Кенты подтягиваются из гаража: Егор получает +24 Щита и добирает по +6 Щита каждый ход, пока ты не пробьёшь броню!",
            "extra_move": {"id": "p2_garage_lock", "name": "Запереть гараж", "type": "buff", "block": 22, "dmg": 19, "msg": "Егор закрывает ворота гаража и прячется за кентами!"}
        },
        "creeps": [
            {
                "id": "creep_egor_1",
                "name": "Пацан с пивасом",
                "subtitle": "Шестёрка 1/2 · Гаражный кент",
                "max_hp": 66,
                "score_reward": 120,
                "avatar": "/game/assets/chars/creep_egor_1.jpg",
                "intro": "«Егор ща занят, у нас тут девятка на яме!»",
                "trait": "Охраняет гараж. Механика: битые бутылки возвращают Тане 2 урона при каждой прямой атаке.",
                "mechanic": {"id": "thorns", "val": 2, "label": "Шипы 2 ур.", "desc": "Осколки бутылок ранят при прямом ударе (-2 HP/Щит)."},
                "moves": [
                    {"id": "beer_guard", "name": "Кент на шухере", "type": "buff", "block": 11, "dmg": 11, "msg": "Пацан прикрывает гараж пустыми бутылками"},
                    {"id": "burp_cloud", "name": "Перегар в лицо", "type": "poison", "dmg": 11, "poison": 2, "msg": "Пацан выдыхает тёплую полторашку (Яд +2)"}
                ]
            },
            {
                "id": "creep_egor_2",
                "name": "Механик Гаражный",
                "subtitle": "Шестёрка 2/2 · Авторитет с ключом",
                "max_hp": 72,
                "score_reward": 140,
                "avatar": "/game/assets/chars/creep_egor_2.jpg",
                "intro": "«Трубку бери быстрее, когда мужики звонят!»",
                "trait": "Бьёт гаечным ключом. Механика: если Таня завершает ход без Щита, теряет 2 HP от дозвона из ямы.",
                "mechanic": {"id": "no_shield_ping", "val": 2, "label": "Штраф без щита -2", "desc": "Если у Тани 0 Щита к концу её хода — звонок из ямы бьёт на 2 HP."},
                "moves": [
                    {"id": "wrench", "name": "Разводным по двери", "type": "attack", "dmg": 14, "msg": "Механик лупит гаечным ключом"},
                    {"id": "spam_call", "name": "Дозвон из ямы", "type": "tax", "dmg": 11, "msg": "Механик трезвонит без конца (следующая карта +1 ОД!)"}
                ]
            }
        ],
        "moves": [
            {"id": "friends", "name": "Свалить к кентам", "type": "buff", "block": 20, "dmg": 17, "msg": "Егор прикрылся толпой пацанов у падика"},
            {"id": "control", "name": "Контроль по телефону", "type": "tax", "dmg": 18, "msg": "Егор звонит и капает на мозги (следующая карта +1 ОД!)"},
            {"id": "nostalgia", "name": "Давить на прошлое", "type": "drain", "dmg": 17, "heal": 10, "msg": "Егор вспоминает «самого первого» и отжирается"}
        ]
    },
    {
        "id": "denis",
        "stage": 4,
        "name": "Денис",
        "rating": 5,
        "subtitle": "5/10 · За компом: контроль и чипсы в запеканке",
        "max_hp": 260,
        "score_reward": 500,
        "avatar": "/game/assets/chars/denis.jpg",
        "intro": "«Я временно живу. И вообще, закрой рот и делай как я сказал».",
        "trait": "Режет шанс Крита Тани на 15% с начала боя. Фаза 2 (<=50% HP): +28 Щита, ещё -20% Крита и +3 Жара, пока стоит щит!",
        "mechanic": {"id": "anti_crit", "val": 0.15, "label": "Анти-крит -15%", "desc": "Кибер-духота снижает шанс Крита Тани на 15% с начала боя."},
        "phase2": {
            "threshold": 0.50,
            "title": "КИБЕР-ТАНК НА МИДУ",
            "shield": 28,
            "anti_crit": 0.20,
            "passive_burn": 3,
            "desc": "Денис врубает RGB-броню (+28 Щита): пока щит цел, твой Крит снижен на 20% и тикает +3 Жара!",
            "extra_move": {"id": "p2_rgb_fort", "name": "RGB-Крепость", "type": "burn", "block": 26, "dmg": 22, "burn": 5, "msg": "Денис прячется за системником и гонит горячий воздух!"}
        },
        "creeps": [
            {
                "id": "creep_denis_1",
                "name": "Рак №1 (Тиммейт)",
                "subtitle": "Шестёрка 1/2 · Кибер-нытик с мида",
                "max_hp": 92,
                "score_reward": 160,
                "avatar": "/game/assets/chars/creep_denis_1.jpg",
                "intro": "«Не мешайте катку! Денис щас 1 в 9 тащит (0/12)!»",
                "trait": "Вечно фидит на миде. Механика: своим нытьём в дискорде сжигает 8% Ярости Тани при каждой атаке.",
                "mechanic": {"id": "rage_drain_hit", "val": 8, "label": "Слив Ярости -8%", "desc": "Каждая атака Рака сжигает 8% накопленной Ярости."},
                "moves": [
                    {"id": "discord_rage", "name": "Ор в дискорде", "type": "attack", "dmg": 19, "msg": "Рак №1 орёт в дешёвый микрофон на весь подъезд"},
                    {"id": "toxic_mid", "name": "Токсик на миде", "type": "poison", "dmg": 16, "poison": 3, "msg": "Рак №1 сливает катку и отравляет нервы (Яд +3)"}
                ]
            },
            {
                "id": "creep_denis_2",
                "name": "Рак №2 (Крошка чипсов)",
                "subtitle": "Шестёрка 2/2 · Клавиатурный жир",
                "max_hp": 100,
                "score_reward": 180,
                "avatar": "/game/assets/chars/creep_denis_2.jpg",
                "intro": "«Мы тут запеканку с Лейсом заточили, мыть посуду не будем!»",
                "trait": "Сыпет крошки чипсов в еду. Механика: если Таня бьёт его без Щита, разлетается крошка и вешает +1 Яда.",
                "mechanic": {"id": "poison_on_hit", "val": 1, "label": "Крошки +1 Яд", "desc": "При прямом ударе по нему без Щита у Тани вешает +1 Яда."},
                "moves": [
                    {"id": "crunch_mic", "name": "Хруст в микрофон", "type": "poison", "dmg": 17, "poison": 3, "msg": "Рак №2 крошит чипсы прямо в еду (лечение -50%!)"},
                    {"id": "af_guard", "name": "Щит из монитора", "type": "buff", "block": 17, "dmg": 17, "msg": "Рак №2 прячется за системником Дениса"}
                ]
            }
        ],
        "moves": [
            {"id": "chips", "name": "Чипсы в запеканке", "type": "poison", "dmg": 22, "poison": 4, "msg": "Денис насыпал ЧИПСОВ в запеканку! Яд и лечение режется вдвое!"},
            {"id": "fan", "name": "Забрать вентилятор", "type": "burn", "dmg": 21, "burn": 5, "block": 20, "msg": "Денис унёс вентилятор и закрылся! Духота пока есть броня!"},
            {"id": "boss_around", "name": "Указывать что делать", "type": "lock", "dmg": 24, "msg": "Денис включает режим душного контроля и блокирует карту!"},
            {"id": "room_hide", "name": "Обидеться в комнате", "type": "buff", "block": 28, "dmg": 20, "msg": "Денис закрылся с компом и накинул броню"}
        ]
    },
    {
        "id": "vlad1",
        "stage": 5,
        "name": "Влад",
        "rating": 8,
        "subtitle": "8/10 · Первый Влад: измена и расстояние",
        "max_hp": 310,
        "score_reward": 750,
        "avatar": "/game/assets/chars/vlad1.jpg",
        "intro": "«Да это просто знакомая, между нами километры, ты накручиваешь».",
        "trait": "Начинает бой в Уклонении (-40% от прямых атак). Фаза 2 (<=45% HP): +26 Щита, авто-уклон каждые 2 х. и слив 10% Ярости!",
        "mechanic": {"id": "evade_start", "val": 1, "label": "Старт Уклон (1 х.)", "desc": "Начинает бой в Уклонении (-40% от прямых атак)."},
        "phase2": {
            "threshold": 0.45,
            "title": "РЕЖИМ НЕВИДИМКИ",
            "shield": 26,
            "rage_drain": 10,
            "auto_evade": True,
            "desc": "Влад растворяется в километрах: +26 Щита, каждые 2 хода уходит в Уклон и сжигает по 10% Ярости при попадании!",
            "extra_move": {"id": "p2_full_ghost", "name": "Полный игнор", "type": "evade", "block": 30, "dmg": 32, "msg": "Влад уходит в глубокий оффлайн и бьёт из тени!"}
        },
        "creeps": [
            {
                "id": "creep_vlad1_1",
                "name": "Фейк-подружка",
                "subtitle": "Шестёрка 1/2 · «Просто знакомая»",
                "max_hp": 116,
                "score_reward": 210,
                "avatar": "/game/assets/chars/creep_vlad1_1.jpg",
                "intro": "«Ой, мы с Владиком только по учёбе переписываемся!»",
                "trait": "Прячется в фильтрах. Механика: начинает бой сразу в Уклонении на 2 хода (-40% от прямых атак).",
                "mechanic": {"id": "evade_start", "val": 2, "label": "Старт Уклон (2 х.)", "desc": "Первые 2 хода прячется в тумане (-40% от прямых атак)."},
                "moves": [
                    {"id": "like_spam", "name": "Лайк в 2 ночи", "type": "poison", "dmg": 20, "poison": 3, "msg": "Фейк-подружка оставляет сердечки (Яд +3)"},
                    {"id": "blur_hide", "name": "Смазанный туман", "type": "evade", "block": 17, "dmg": 20, "msg": "Фейк-подружка скрывается в фильтре (уклонение!)"}
                ]
            },
            {
                "id": "creep_vlad1_2",
                "name": "Призрак Километров",
                "subtitle": "Шестёрка 2/2 · Вечный мороз",
                "max_hp": 124,
                "score_reward": 230,
                "avatar": "/game/assets/chars/creep_vlad1_2.jpg",
                "intro": "«Связь плохая, алло, не слышно, я перезвоню...»",
                "trait": "Сбрасывает звонки. Механика: ледяной игнор снижает шанс Крита Тани на 15% на весь бой.",
                "mechanic": {"id": "anti_crit", "val": 0.15, "label": "Анти-крит -15%", "desc": "Холодный мороз режет твой шанс Крита на 15%."},
                "moves": [
                    {"id": "hangup", "name": "Сброс на 1-м гудке", "type": "attack", "dmg": 24, "msg": "Призрак сбрасывает звонок прямо в ухо"},
                    {"id": "chat_freeze", "name": "Игнор в мессенджере", "type": "lock", "dmg": 21, "msg": "Призрак морозится и блокирует случайную карту!"}
                ]
            }
        ],
        "moves": [
            {"id": "distance", "name": "Мороз на расстоянии", "type": "evade", "block": 28, "dmg": 29, "msg": "Влад сливается в оффлайн — по нему тяжелее попасть"},
            {"id": "cheat", "name": "Удар изменой", "type": "pierce", "dmg": 37, "msg": "Влад наносит подлый удар сквозь половину блока!"},
            {"id": "ghost", "name": "Сбросить звонок", "type": "attack_discard", "dmg": 30, "msg": "Влад звонит по видео, сбрасывает и удаляет историю"}
        ]
    },
    {
        "id": "tolya",
        "stage": 6,
        "name": "Толя",
        "rating": 8,
        "subtitle": "8/10 · Уебище: лазил в телефон, измены и слухи",
        "max_hp": 365,
        "score_reward": 950,
        "avatar": "/game/assets/chars/tolya.jpg",
        "intro": "«Я просто время посмотрел, а друзьям рассказал как есть».",
        "trait": "Если сыграть 3+ карты за ход, вешает Уязвимость (+25% урона по Тане). Фаза 2 (<=45% HP): +32 Щита и крадёт до 6 Щита Тани!",
        "mechanic": {"id": "gossip_vuln", "val": 3, "label": "Сплетни от 3+ карт", "desc": "Если сыграть 3+ карты за ход, Толя вешает Уязвимость на 1 х."},
        "phase2": {
            "threshold": 0.45,
            "title": "ТОТАЛЬНАЯ ПРОСЛУШКА",
            "shield": 32,
            "shield_steal": 6,
            "desc": "Толя подключает прослушку: +32 Щита, а в конце хода крадёт до 6 твоего Щита себе (или вешает Уязвимость)!",
            "extra_move": {"id": "p2_wipe_chats", "name": "Стереть улики", "type": "buff", "block": 34, "dmg": 31, "msg": "Толя чистит переписки и прячется за алиби (+34 Щита)!"}
        },
        "creeps": [
            {
                "id": "creep_tolya_1",
                "name": "Бабка у подъезда",
                "subtitle": "Шестёрка 1/2 · Главная по сплетням",
                "max_hp": 134,
                "score_reward": 260,
                "avatar": "/game/assets/chars/creep_tolya_1.jpg",
                "intro": "«А вот Толик сказал мне по секрету, что...»",
                "trait": "Разносит слухи. Механика: если Таня играет 3+ карты за ход, бабка вешает Уязвимость (+25% урона по Тане на 1 х.).",
                "mechanic": {"id": "gossip_vuln", "val": 3, "label": "Сплетни от 3+ карт", "desc": "Если сыграть 3+ карты за ход, бабка вешает Уязвимость на 1 х."},
                "moves": [
                    {"id": "whisper", "name": "Шёпот по району", "type": "vulnerable", "dmg": 23, "msg": "Бабка разносит толины слухи (Таня уязвимее +25%!)"},
                    {"id": "glare", "name": "Косой взгляд", "type": "attack", "dmg": 27, "msg": "Бабка тычет сумкой-тележкой по коленям"}
                ]
            },
            {
                "id": "creep_tolya_2",
                "name": "Шпион из контактов",
                "subtitle": "Шестёрка 2/2 · Крыса в ночном режиме",
                "max_hp": 142,
                "score_reward": 280,
                "avatar": "/game/assets/chars/creep_tolya_2.jpg",
                "intro": "«Экран разблокирован? Почитаем переписки в 3 ночи!»",
                "trait": "Лазит по галерее. Механика: в конце своего хода подсматривает переписки и отхиливается на +5 HP.",
                "mechanic": {"id": "regen_hp", "val": 5, "label": "Реген +5 HP/ход", "desc": "Каждый ход восстанавливает +5 HP, пока не вынесен."},
                "moves": [
                    {"id": "gallery_spy", "name": "Пролистать галерею", "type": "steal_card", "dmg": 24, "msg": "Шпион лезет в фото и сжигает 1 карту на след. ход!"},
                    {"id": "chat_leak", "name": "Слив переписки", "type": "attack", "dmg": 28, "msg": "Шпион пересылает скрины друзьям во двор"}
                ]
            }
        ],
        "moves": [
            {"id": "phone_spy", "name": "Полез в телефон ночью", "type": "steal_card", "dmg": 33, "msg": "Толя роется в телефоне пока спишь — сжигает 1 карту на след. ход и лечится!"},
            {"id": "hide_history", "name": "Алиби и блок", "type": "buff", "block": 30, "dmg": 30, "msg": "Толя отмазывается перед всеми и прячется в +30 Щита!"},
            {"id": "rumors", "name": "Пустить слухи", "type": "vulnerable", "dmg": 32, "msg": "Толя распускает сплетни по району — Таня уязвимее (+25% урона)!"},
            {"id": "cheat_rat", "name": "Крысиная измена", "type": "poison", "dmg": 34, "poison": 5, "msg": "Толя подло изменяет и травит нервы!"}
        ]
    },
    {
        "id": "vlad2",
        "stage": 7,
        "name": "Влад №2",
        "rating": 9,
        "subtitle": "9/10 · Бил, изменял · Бешеный тиран",
        "max_hp": 435,
        "score_reward": 1350,
        "avatar": "/game/assets/chars/vlad2.jpg",
        "intro": "«Ещё слово скажешь — пожалеешь».",
        "trait": "Каждый ход разгоняется (+2 АТК, если не ослаблен и не оглушён). Фаза 2 (<=50% HP): +38 Щита, +6 АТК и пробивает 50% блока Тани!",
        "mechanic": {"id": "enrage_turn", "val": 2, "label": "+2 АТК/ход", "desc": "Если не оглушён и не ослаблен, получает +2 АТК в конце хода."},
        "phase2": {
            "threshold": 0.50,
            "title": "ЗВЕРИНЫЙ ТИРАН",
            "shield": 38,
            "atk_up": 6,
            "pierce_all": True,
            "desc": "Влад №2 срывает маску: +38 Щита, +6 к атаке и его удары пробивают 50% твоего блока (пока он не ослаблен)!",
            "extra_move": {"id": "p2_slam_door", "name": "Запереться тираном", "type": "buff", "block": 36, "dmg": 37, "msg": "Влад №2 захлопывает дверь и впадает в ярость (+36 Щита)!"}
        },
        "creeps": [
            {
                "id": "creep_vlad2_1",
                "name": "Вышибала Влада",
                "subtitle": "Шестёрка 1/2 · Быдло на входе",
                "max_hp": 158,
                "score_reward": 320,
                "avatar": "/game/assets/chars/creep_vlad2_1.jpg",
                "intro": "«Куда собралась? Без спроса выходить нельзя!»",
                "trait": "Жирный шкаф в коридоре. Механика: толстый кожаный пуховик гасит любой прямой урон на -4.",
                "mechanic": {"id": "heavy_armor", "val": 4, "label": "Броня -4 ур.", "desc": "Гасит любой прямой урон от карт на 4 (мин. 1 ур.)."},
                "moves": [
                    {"id": "block_door", "name": "Перегородить проход", "type": "buff", "block": 24, "dmg": 26, "msg": "Вышибала встаёт шкафом в коридоре"},
                    {"id": "shove", "name": "Тычка в плечо", "type": "heavy", "dmg": 32, "msg": "Вышибала толкает со всей дури"}
                ]
            },
            {
                "id": "creep_vlad2_2",
                "name": "Сломанная Дверь",
                "subtitle": "Шестёрка 2/2 · Сорванные петли",
                "max_hp": 166,
                "score_reward": 340,
                "avatar": "/game/assets/chars/creep_vlad2_2.jpg",
                "intro": "«КРЯК! Дверь выбита — Влад №2 на подходе!»",
                "trait": "Бьёт двойным тараном. Механика: щепки от двери пробивают 30% Брони Тани при каждой атаке!",
                "mechanic": {"id": "pierce_30", "val": 0.30, "label": "Пробив 30% щита", "desc": "Все атаки пробивают 30% твоего Щита."},
                "moves": [
                    {"id": "kick_door", "name": "Удар с ноги", "type": "multi", "hits": 2, "dmg": 19, "msg": "Сломанная Дверь бьёт двойным тараном!"},
                    {"id": "hall_threat", "name": "Угроза в подъезде", "type": "tax", "dmg": 28, "msg": "От грохота сбивается дыхание (+1 ОД к карте!)"}
                ]
            }
        ],
        "moves": [
            {"id": "beat", "name": "Поднять руку", "type": "heavy", "dmg": 41, "msg": "Влад №2 лезет с кулаками! Нужен крепкий блок или Рита!"},
            {"id": "door_barricade", "name": "Запереть выход", "type": "buff", "block": 34, "dmg": 31, "msg": "Влад №2 перегораживает коридор (+34 Щита)!"},
            {"id": "betray2", "name": "Грязная измена", "type": "poison", "dmg": 33, "poison": 5, "msg": "Влад №2 снова изменяет — ярость зашкаливает!"},
            {"id": "crush", "name": "Давить на психику", "type": "tax", "dmg": 34, "msg": "Влад №2 давит угрозами и сбивает дыхание (+1 ОД)!"}
        ]
    },
    {
        "id": "nikita",
        "stage": 8,
        "name": "НИКИТА",
        "rating": 10,
        "subtitle": "10/10 · ТОТАЛЬНЫЙ УЕБОК (финал)",
        "max_hp": 540,
        "score_reward": 2400,
        "avatar": "/game/assets/chars/nikita.jpg",
        "intro": "«Вы вообще помните, что я здесь 10/10?!» — главный уёбок, 24 годика.",
        "trait": "Пробивает 25% Брони Тани с начала боя. Ниже 40% HP: +49 Щита, +7 АТК, +12 Щита/ход и сброс Яда (поломка щита даёт +14 ур.)!",
        "mechanic": {"id": "pierce_25", "val": 0.25, "label": "Пробив 25% щита", "desc": "Все атаки пробивают 25% Брони Тани с начала боя."},
        "phase2": {
            "threshold": 0.40,
            "title": "КОРОЛЬ КРИНЖА 10/10",
            "shield": 49,
            "atk_up": 7,
            "rage_gift": 35,
            "regen_shield": 12,
            "cleanse_poison": 1,
            "desc": "Никита срывается в финальный разгон: +49 Щита, +7 АТК, каждый ход +12 Щита и сброс Яда. Зато поломка его щита даёт взрывной урон!",
            "extra_move": {"id": "p2_gaslight_overdrive", "name": "Тотальный газлайт", "type": "buff_cheat", "block": 50, "dmg": 41, "msg": "Никита включает максимальные понты (+50 Щита) и бьёт сквозь половину блока!"}
        },
        "creeps": [
            {
                "id": "creep_nikita_1",
                "name": "Охранник Его Понтов",
                "subtitle": "Шестёрка 1/2 · ЧСВ на турникете",
                "max_hp": 185,
                "score_reward": 400,
                "avatar": "/game/assets/chars/creep_nikita_1.jpg",
                "intro": "«Без пропуска к Никите не подходить — он занят важными делами!»",
                "trait": "Подставной кент у турникета. Механика: в конце своего хода стабильно накидывает себе +6 Щита.",
                "mechanic": {"id": "shield_every_turn", "val": 6, "label": "+6 Щита/ход", "desc": "В конце каждого своего хода поднимает турникет (+6 Щита)."},
                "moves": [
                    {"id": "ego_check", "name": "Проверка ЧСВ", "type": "buff", "block": 29, "dmg": 30, "msg": "Охранник встаёт в турникет и прикрывается понтами"},
                    {"id": "push_gate", "name": "Толкнуть за турникет", "type": "pierce", "dmg": 35, "msg": "Охранник пробивает сквозь половину брони!"}
                ]
            },
            {
                "id": "creep_nikita_2",
                "name": "Штаб Отмазок",
                "subtitle": "Шестёрка 2/2 · Совет подпевал",
                "max_hp": 196,
                "score_reward": 450,
                "avatar": "/game/assets/chars/creep_nikita_2.jpg",
                "intro": "«Посмотрите на график: Никита вообще ангел, это ты всё надумала!»",
                "trait": "Подпевалы с графиками. Механика: в конце каждого хода сбрасывает с себя 1 стак Яда и 1 ход Уязвимости.",
                "mechanic": {"id": "cleanse_debuff", "val": 1, "label": "Чистка дебаффов", "desc": "В конце хода скидывает по 1 стаку Яда и Уязвимости."},
                "moves": [
                    {"id": "gaslight_chart", "name": "График вранья", "type": "vulnerable", "dmg": 32, "msg": "Штаб отмазок тычет в красный график (+25% урона по Тане!)"},
                    {"id": "lock_booth", "name": "Красный скотч", "type": "lock", "dmg": 35, "msg": "Подпевалы перематывают выход и блокируют одну карту!"}
                ]
            }
        ],
        "moves": [
            {"id": "insult", "name": "Хуесосить в уши", "type": "vulnerable", "dmg": 38, "msg": "Никита поливает грязью — мораль проседает (+25% урона)!"},
            {"id": "beat_hard", "name": "Пиздить без тормозов", "type": "heavy", "dmg": 44, "msg": "Никита бьёт в полную силу — держи блок!"},
            {"id": "choke", "name": "Попытка задушить!", "type": "choke", "dmg": 51, "msg": "КРИТИЧЕСКАЯ АТАКА! Никита душит (-1 ОД на ход), сбей или блокируй!"},
            {"id": "fake_status", "name": "Понты + Грязная измена", "type": "buff_cheat", "block": 46, "dmg": 34, "msg": "Никита корчит из себя серьёзного типа, закрывается понтами и бьёт изменой сквозь полблока!"}
        ]
    }
]

# Сюжетная кампания: Пролог, вставки на всех 16 шестёрок, выходы 8 бывших-боссов и Эпилог
STORY = {
    "prologue": {
        "tag": "ПРОЛОГ · VHS·94",
        "title": "Сходка у Немировича 147",
        "lines": [
            {
                "speaker": "Таня",
                "role": "Бийская Закалка",
                "avatar": "/game/assets/chars/tanya.jpg",
                "text": "Девочки, это не учебная тревога. Вся моя коллекция бывших от 1/10 до 10/10 собралась у подъезда на Немировича 147 и требует реванш!"
            },
            {
                "speaker": "Лиза",
                "role": "Бессердечная черствая тварь",
                "avatar": "/game/assets/chars/liza.jpg",
                "text": "Ц. Я сверила табличку: плюсов там ноль, одни долги и кринж. Причём эти трусы даже сами лезть боятся — вперёд выставили по две своих шестёрки!"
            },
            {
                "speaker": "Рита",
                "role": "Аристократка с битой",
                "avatar": "/game/assets/chars/rita.jpg",
                "text": "Карбонара на плите, бабушкина бита при мне. Сметаем шестёрок, добираемся до каждого бывшего — и в финале закрываем самого Никиту!"
            }
        ]
    },
    "creeps": {
        "creep_vanya_1": {
            "tag": "ЭТАП 1/8 · ШЕСТЁРКА 1/2",
            "title": "Дверь держит Душнила",
            "lines": [
                {
                    "speaker": "Душнила у домофона",
                    "role": "Шестёрка Вани (1/2)",
                    "avatar": "/game/assets/chars/creep_vanya_1.jpg",
                    "text": "Стоять! Ваня щас сформулирует мысль минут на сорок — без нотации у подъезда вы никуда не пройдёте!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Отойди от домофона, пока я твой козырёк не сложила. Девочки, разминаемся на первом кенте!"
                }
            ]
        },
        "creep_vanya_2": {
            "tag": "ЭТАП 1/8 · ШЕСТЁРКА 2/2",
            "title": "Выскочил Адвокат Вани",
            "lines": [
                {
                    "speaker": "Адвокат Вани",
                    "role": "Шестёрка Вани (2/2)",
                    "avatar": "/game/assets/chars/creep_vanya_2.jpg",
                    "text": "Душнила перегнул, но Ваня вообще-то хороший парень! Это ты первая на него накричала и спровоцировала!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Переводит стрелки и разгоняет атаку каждый ход? Сейчас открою табличку и уберу адвокатишку — пусть Ваня сам выходит!"
                }
            ]
        },
        "creep_vova_1": {
            "tag": "ЭТАП 2/8 · ШЕСТЁРКА 1/2",
            "title": "Ваня сдулся — подул Сквозняк",
            "lines": [
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Ваня 1/10 официально отправлен в подъездный архив! Но у следующей лавки уже трясётся Вова 3/10 — и натравил на нас форточку."
                },
                {
                    "speaker": "Ревнивый Сквозняк",
                    "role": "Шестёрка Вовы (1/2)",
                    "avatar": "/game/assets/chars/creep_vova_1.jpg",
                    "text": "У-у-у... Почему ты так на окно посмотрела?! Щас продует шею — будешь знать, как глазами стрелять!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Он серьёзно ревнует к воздуху... Закрываем окно стулом из ПГВГВ и снимаем Яд!"
                }
            ]
        },
        "creep_vova_2": {
            "tag": "ЭТАП 2/8 · ШЕСТЁРКА 2/2",
            "title": "На старт вышел Секундомер",
            "lines": [
                {
                    "speaker": "Секундомер Вовы",
                    "role": "Шестёрка Вовы (2/2)",
                    "avatar": "/game/assets/chars/creep_vova_2.jpg",
                    "text": "Внимание! Марш! Засекаю пятнадцать секунд — полтора толчка и дело закрыто!"
                },
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "На фальстарте сам себе стрелку погнёт. Добивай, Тань, а то Вова уже в кустах нервничает!"
                }
            ]
        },
        "creep_egor_1": {
            "tag": "ЭТАП 3/8 · ШЕСТЁРКА 1/2",
            "title": "Гаражный переулок: Егор на яме",
            "lines": [
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Спринтер Вова закончился быстрее, чем закипел чайник! Дальше гаражи — там сидит «самый первый» Егор, а вход сторожит кент с полторашкой."
                },
                {
                    "speaker": "Пацан с пивасом",
                    "role": "Шестёрка Егора (1/2)",
                    "avatar": "/game/assets/chars/creep_egor_1.jpg",
                    "text": "Слышь, Егор занят — у нас девятка на яме, карбюратор продуваем! Не мешай, а то тёплой балтикой дыхну!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Щит из пустых бутылок и перегар? Выносим кента, чтобы вытащить Егора из-под машины!"
                }
            ]
        },
        "creep_egor_2": {
            "tag": "ЭТАП 3/8 · ШЕСТЁРКА 2/2",
            "title": "Механик с разводным ключом",
            "lines": [
                {
                    "speaker": "Механик Гаражный",
                    "role": "Шестёрка Егора (2/2)",
                    "avatar": "/game/assets/chars/creep_egor_2.jpg",
                    "text": "Трубку с первого гудка бери! Егор сказал не отходить от телефона, пока мужики в гараже сидят!"
                },
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Гаечный ключ против биты? Накидывает +1 ОД к карте — сносим быстрее и зовём самого Егора!"
                }
            ]
        },
        "creep_denis_1": {
            "tag": "ЭТАП 4/8 · ШЕСТЁРКА 1/2",
            "title": "Экватор: вопли из-за двери Дениса",
            "lines": [
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Гаражных разогнали! Вышли на экватор — хата, где «временно» завис Денис 5/10. Слышите крики? Это его тиммейт по катке."
                },
                {
                    "speaker": "Рак №1 (Тиммейт)",
                    "role": "Шестёрка Дениса (1/2)",
                    "avatar": "/game/assets/chars/creep_denis_1.jpg",
                    "text": "ЗАТКНИТЕСЬ В ХАТЕ! Денис щас 1 в 9 тащит на миде со счётом ноль-двенадцать! Мам, закрой дверь!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Сливает катку и орёт на весь подъезд в дешёвый микрофон. Выдернем ему шнур от роутера!"
                }
            ]
        },
        "creep_denis_2": {
            "tag": "ЭТАП 4/8 · ШЕСТЁРКА 2/2",
            "title": "Крошки чипсов на клавиатуре",
            "lines": [
                {
                    "speaker": "Рак №2 (Крошка чипсов)",
                    "role": "Шестёрка Дениса (2/2)",
                    "avatar": "/game/assets/chars/creep_denis_2.jpg",
                    "text": "Мы тут в запеканку Лейса насыпали и похрустим в микрофон! Посуду мыть не будем — темно и не видно!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Он режет мне лечение вдвое этой отравой в запеканке! Забирай свой монитор и проваливай с кухни!"
                }
            ]
        },
        "creep_vlad1_1": {
            "tag": "ЭТАП 5/8 · ШЕСТЁРКА 1/2",
            "title": "Лига 8/10: ночь в переписках",
            "lines": [
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Денис выселен, вентилятор возвращён! Дальше тяжёлая лига 8/10 — Первый Влад, вечный мастер тумана на расстоянии. А вот и его «знакомая»."
                },
                {
                    "speaker": "Фейк-подружка",
                    "role": "Шестёрка Влада (1/2)",
                    "avatar": "/game/assets/chars/creep_vlad1_1.jpg",
                    "text": "Ой, мы с Владиком просто по учёбе в два ночи переписываемся! И сердечки под фотками — чисто дружеские!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Ага, «по учёбе». Врубаем Яд от Лизы и биту — в тумане не спрячется!"
                }
            ]
        },
        "creep_vlad1_2": {
            "tag": "ЭТАП 5/8 · ШЕСТЁРКА 2/2",
            "title": "Вечный мороз по связи",
            "lines": [
                {
                    "speaker": "Призрак Километров",
                    "role": "Шестёрка Влада (2/2)",
                    "avatar": "/game/assets/chars/creep_vlad1_2.jpg",
                    "text": "Алло... не слышно... связь пропадает... перезвоню через неделю, а пока поморожусь в онлайне!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Блокирует карты и сбрасывает вызов? Быстро сносим призрака и вытаскиваем Влада на прямой разговор!"
                }
            ]
        },
        "creep_tolya_1": {
            "tag": "ЭТАП 6/8 · ШЕСТЁРКА 1/2",
            "title": "Скамейка сплетен имени Толи",
            "lines": [
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Первый Влад забанен в телефоне! На очереди второй 8/10 — Толя-крыса. По пути ко двору он уже завёл свою уличную агентуру."
                },
                {
                    "speaker": "Бабка у подъезда",
                    "role": "Шестёрка Толи (1/2)",
                    "avatar": "/game/assets/chars/creep_tolya_1.jpg",
                    "text": "А Толик мне вчера по секрету всё-ё-ё доложил! Щас весь район узнает, с кем ты там ходишь!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Ещё и уязвимость слухами вешает (+25% урона)! Снимаем бабусю со скамейки аккуратно, но быстро!"
                }
            ]
        },
        "creep_tolya_2": {
            "tag": "ЭТАП 6/8 · ШЕСТЁРКА 2/2",
            "title": "Ночная крыса в телефоне",
            "lines": [
                {
                    "speaker": "Шпион из контактов",
                    "role": "Шестёрка Толи (2/2)",
                    "avatar": "/game/assets/chars/creep_tolya_2.jpg",
                    "text": "Пароль подсмотрел! Полистаю галерею в три ночи, сожгу карту в руке и солью скрины пацанам!"
                },
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Ворует карты и подлечивается?! Бей «Фактом» и карбонарой — сейчас сам Толя вылезет!"
                }
            ]
        },
        "creep_vlad2_1": {
            "tag": "ЭТАП 7/8 · ШЕСТЁРКА 1/2",
            "title": "Предфинал 9/10: шкаф в коридоре",
            "lines": [
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Толю с позором выгнали! Остались двое самых отбитых. Влад №2 (9/10) поставил на проходе здорового быдло-вышибалу."
                },
                {
                    "speaker": "Вышибала Влада",
                    "role": "Шестёрка Влада №2 (1/2)",
                    "avatar": "/game/assets/chars/creep_vlad2_1.jpg",
                    "text": "Куда пошла?! Без разрешения Влада №2 никто из этого коридора не выйдет — я сказал!"
                },
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Тяжело толкает и закрывается в +18 щита. Береги HP и копи Ярость перед самим Владом №2!"
                }
            ]
        },
        "creep_vlad2_2": {
            "tag": "ЭТАП 7/8 · ШЕСТЁРКА 2/2",
            "title": "Выбитые с петель двери",
            "lines": [
                {
                    "speaker": "Сломанная Дверь",
                    "role": "Шестёрка Влада №2 (2/2)",
                    "avatar": "/game/assets/chars/creep_vlad2_2.jpg",
                    "text": "КРЯК! Петли с мясом вырваны — сейчас двойным тараном выбьем последний воздух!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Зато за этой дверью прячется сам Влад №2. Проламываем остатки косяка и заходим на тирана!"
                }
            ]
        },
        "creep_nikita_1": {
            "tag": "ФИНАЛ 8/8 · ШЕСТЁРКА 1/2",
            "title": "Турникеты перед главным уёбком",
            "lines": [
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Даже Влад №2 (9/10) вынесен вперёд ногами! Остался финальный этаж — Никита 10/10, 24 годика, который вообще не относится к нормальным ребятам с Дым'Ка."
                },
                {
                    "speaker": "Охранник Его Понтов",
                    "role": "Шестёрка Никиты (1/2)",
                    "avatar": "/game/assets/chars/creep_nikita_1.jpg",
                    "text": "Пропуск предъявите! Никита слишком важная персона — разворачивайтесь у турникета или пробью блок!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Его родная мать не любит, а он ещё охрану с понтами выставил?! Выносим этого пиджака и ломаем турникет!"
                }
            ]
        },
        "creep_nikita_2": {
            "tag": "ФИНАЛ 8/8 · ШЕСТЁРКА 2/2",
            "title": "Штаб отмазок и вранья",
            "lines": [
                {
                    "speaker": "Штаб Отмазок",
                    "role": "Шестёрка Никиты (2/2)",
                    "avatar": "/game/assets/chars/creep_nikita_2.jpg",
                    "text": "Взгляните на красный график: по бумагам Никита вообще святой! Это Таня всё сама нафантазировала!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Нарисовали график вранья и тянут красную ленту? Спиливаем подпевал табличкой — дальше в зале один Никита!"
                }
            ]
        }
    },
    "chapters": {
        "vanya": {
            "tag": "ГЛАВА 1/8 · 1/10",
            "title": "Разминка: выходит Ваня",
            "lines": [
                {
                    "speaker": "Ваня",
                    "role": "1/10 · Вечно ругались",
                    "avatar": "/game/assets/chars/vanya.jpg",
                    "text": "Моих пацанов положили?! Тань, да я вообще не это имел в виду... Почему ты сразу достала стул из ПГВГВ?!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Хватит ныть у двери и хлопать ей — твои шестёрки уже отдыхают. Показывай, чего стоишь на 1/10!"
                }
            ]
        },
        "vova": {
            "tag": "ГЛАВА 2/8 · 3/10",
            "title": "Босс 2/8: Вова без тормозов",
            "lines": [
                {
                    "speaker": "Вова",
                    "role": "3/10 · Два толчка",
                    "avatar": "/game/assets/chars/vova.jpg",
                    "text": "Хватит ломать мои секундомеры! Чё вы на воздух у подъезда так посмотрели?! И телефон покажи — кто там дышит рядом?!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Запала ровно на «два толчка»! Первые два хода держим щит, а на третий сам выдохнешься. Поехали!"
                }
            ]
        },
        "egor": {
            "tag": "ГЛАВА 3/8 · 4/10",
            "title": "Босс 3/8: Егор вылез из гаража",
            "lines": [
                {
                    "speaker": "Егор",
                    "role": "4/10 · Самый первый",
                    "avatar": "/game/assets/chars/egor.jpg",
                    "text": "Пацанов моих раскидали?! Я твой самый первый, алло! Сиди дома пока я в гаражах и отвечай с первого гудка!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Набрал брони и накручивает звонки? Сейчас я ему табличкой всю гаражную защиту под ноль сниму!"
                }
            ]
        },
        "denis": {
            "tag": "ГЛАВА 4/8 · 5/10",
            "title": "Босс 4/8: Денис и вентилятор",
            "lines": [
                {
                    "speaker": "Денис",
                    "role": "5/10 · Временный жилец",
                    "avatar": "/game/assets/chars/denis.jpg",
                    "text": "Моих тиммейтов вырубили?! Всё, я тут временно живу — вентилятор забираю себе к компу, рот закрой и делай как сказано!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Духота, чипсы в запеканке и заблокированные карты? Сниму номера с твоей тачки и утащу вентилятор обратно!"
                }
            ]
        },
        "vlad1": {
            "tag": "ГЛАВА 5/8 · 8/10",
            "title": "Босс 5/8: Первый Влад (Дистанция)",
            "lines": [
                {
                    "speaker": "Влад",
                    "role": "8/10 · Дистанция",
                    "avatar": "/game/assets/chars/vlad1.jpg",
                    "text": "Ну подумаешь, подружка в чатах! Между нами километры — ты сама себе концерт устроила и всё выдумала!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Прячется в уклонении от прямых ударов? Подключаем биту, бальзамы и «Факт» сквозь любой туман!"
                }
            ]
        },
        "tolya": {
            "tag": "ГЛАВА 6/8 · 8/10",
            "title": "Босс 6/8: Толя-крыса 8/10",
            "lines": [
                {
                    "speaker": "Толя",
                    "role": "8/10 · Ночной шпион",
                    "avatar": "/game/assets/chars/tolya.jpg",
                    "text": "Я ночью в телефоне только время смотрел! А пацанам рассказал как есть — чё сразу крыса-то, без обид..."
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Крадёт карты из руки и разносит сплетни? За такое — «Метка Ботяры» и стул прямо в лоб!"
                }
            ]
        },
        "vlad2": {
            "tag": "ГЛАВА 7/8 · 9/10",
            "title": "Босс 7/8: Бешеный тиран Влад №2",
            "lines": [
                {
                    "speaker": "Влад №2",
                    "role": "9/10 · Бешеный тиран",
                    "avatar": "/game/assets/chars/vlad2.jpg",
                    "text": "Ещё слово скажешь — пожалеешь! Всех моих разнесли?! Щас без разговоров покажу, кто здесь хозяин!"
                },
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Ниже 50% HP он срывается в дикое бешенство! Стакаем Щит, хилимся карбонарой и валим тирана с биты!"
                }
            ]
        },
        "nikita": {
            "tag": "ФИНАЛ 8/8 · 10/10",
            "title": "Финальный босс: Никита 10/10",
            "lines": [
                {
                    "speaker": "Никита",
                    "role": "10/10 · Тотальный уёбок",
                    "avatar": "/game/assets/chars/nikita.jpg",
                    "text": "Охрану и штаб отмазок разнесли?! Вы вообще берега попутали?! Я здесь 10/10 — сейчас быстро объясню кто кого!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Помните, девочки, вы ещё его защищали, чтобы я его не зарезала?!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Ну... он маленький, ему ещё жить. Но за все крики, измены и удушающие приёмы сегодня пощады точно не будет!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Его родная мать не любит, а на Немировича 147 тем более не ждут. Пиздеть меньше будет — врубаем «Бийский разнос»!"
                }
            ]
        }
    },
    "epilogue": {
        "tag": "ЭПИЛОГ · ПОБЕДА",
        "title": "На Немировича 147 снова порядок",
        "lines": [
            {
                "speaker": "Никита",
                "role": "10/10 · Опущен в историю",
                "avatar": "/game/assets/chars/nikita.jpg",
                "text": "Всё-всё, понял, ухожу навсегда... Я к ребятам с Дым'Ка вообще никакого отношения не имею!"
            },
            {
                "speaker": "Таня",
                "role": "Бийская Закалка",
                "avatar": "/game/assets/chars/tanya.jpg",
                "text": "Шесть бальзамов, правда, остались на память прошлому — пусть мажет, куда заслужил. Зато все восемь бывших закрыты!"
            },
            {
                "speaker": "Рита",
                "role": "Подруга на подхвате",
                "avatar": "/game/assets/chars/rita.jpg",
                "text": "Чипсы в мусорку, вентилятор на месте, горячая карбонара по тарелкам — отмечаем чистую победу!"
            },
            {
                "speaker": "Лиза",
                "role": "Бессердечная черствая тварь",
                "avatar": "/game/assets/chars/liza.jpg",
                "text": "Все 16 шестёрок и 8 бывших от 1/10 до 10/10 списаны в утиль. В Дым'Ке и в Бийске снова спокойно. Факт!"
            }
        ]
    }
}

TUTORIAL_STEPS = [
    {
        "id": "pick_card",
        "mode": "wait",
        "target": "hand",
        "pos": "top",
        "pointer": "ТАПНИ ПО КАРТЕ",
        "title": "ШАГ 1/6 · ВЫБЕРИ КАРТУ",
        "icons": [
            {"icon": "energy", "label": "3 ОД"},
            {"icon": "sword", "label": "Удар"},
            {"icon": "shield", "label": "Щит"}
        ],
        "body": "Нажми на любую карту в руке! Откроется её полное описание и стоимость в ОД (правый верхний угол карты).",
        "tip": "Попробуй прямо сейчас — тапни по одной из 4 карт ниже."
    },
    {
        "id": "play_card",
        "mode": "wait",
        "target": "play_btn",
        "pos": "top",
        "pointer": "ЖМИ «СЫГРАТЬ»",
        "title": "ШАГ 2/6 · ПРИМЕНИ КАРТУ",
        "icons": [
            {"icon": "energy", "label": "Цена в ОД"},
            {"icon": "sword", "label": "Эффект"}
        ],
        "body": "Внизу показан эффект и цена карты. Нажми кнопку «СЫГРАТЬ» (или тапни по той же карте второй раз), чтобы ударить Ваню или набрать Щит!",
        "tip": "Некоторые карты («Факт») стоят 0 ОД и не тратят Энергию."
    },
    {
        "id": "boss_intent",
        "mode": "ack",
        "target": "boss_intent",
        "pos": "bottom",
        "pointer": "АТАКА ВРАГА",
        "title": "ШАГ 3/6 · НАМЕРЕНИЕ И ЩИТ",
        "icons": [
            {"icon": "sword", "label": "Урон босса"},
            {"icon": "shield", "label": "Защита"}
        ],
        "body": "Красная строка под HP бывшего показывает, СКОЛЬКО урона он ударит в конце хода. Твой Щит поглотит этот удар, но держится только 1 ход!",
        "tip": "Пока остались ОД — можешь сыграть ещё карты перед концом хода."
    },
    {
        "id": "end_turn",
        "mode": "wait",
        "target": "end_turn",
        "pos": "top",
        "pointer": "ЖМИ «КОНЕЦ ХОДА»",
        "title": "ШАГ 4/6 · ПЕРЕДАЙ ХОД",
        "icons": [
            {"icon": "next", "label": "Конец хода"},
            {"icon": "energy", "label": "Обновление ОД"}
        ],
        "body": "Когда закончила ход — жми «КОНЕЦ ХОДА»! Ваня выполнит свою атаку, а к тебе придут 4 новые карты и вернётся энергия 3/3 ОД.",
        "tip": "В начале 2-го хода проснутся Лиза и Рита — жми «КОНЕЦ ХОДА»!"
    },
    {
        "id": "call_ally",
        "mode": "wait",
        "target": "allies",
        "pos": "bottom",
        "pointer": "ПОЗОВИ ПОДРУГУ",
        "title": "ШАГ 5/6 · ЛИЗА И РИТА (0 ОД)",
        "icons": [
            {"avatar": "/game/assets/chars/liza.jpg", "label": "Лиза"},
            {"avatar": "/game/assets/chars/rita.jpg", "label": "Рита"}
        ],
        "body": "Подруги готовы! Раз в 6 ходов зови Лизу или Риту (0 ОД). После 3 применений подруги открывается её УЛЬТА на 1 раз!",
        "tip": "У Лизы ульта бьёт ядом (но даёт Тане депрессию), а у Риты лечит, снимает дебаффы и станит!"
    },
    {
        "id": "rage_ult",
        "mode": "ack",
        "target": "rage",
        "pos": "bottom",
        "pointer": "ЯРОСТЬ И УЛЬТА",
        "title": "ШАГ 6/6 · УЛЬТА И ПРОКАЧКА",
        "icons": [
            {"icon": "rage", "label": "100% Ярости"},
            {"icon": "poop", "label": "Крипы -> Босс"}
        ],
        "body": "Получая урон и играя карты, Таня копит Ярость Бийска на «БИЙСКИЙ РАЗНОС». Сначала убери двух шестёрок бывшего, потом бей самого Босса!",
        "tip": "После каждой победы выбирай новую карту или бери дубль, чтобы ПРОКАЧАТЬ её уровень (+1 / +2)!"
    }
]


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


RAID_EVENT = {
    "id": "vlad_husband",
    "title": "Бывший Муж Риты",
    "boss": {
        "id": "vlad_event",
        "name": "Владосос",
        "rating": 20,
        "rating_label": "20/10 уёбищности",
        "art": "/game/assets/chars/vlad_event.jpg?v=3",
        "bio": "Хаванов, почти бывший муж Риты: 24/7 за компом и в тиктоках, работать впадлу (выходил только на кредит), бил, изменял, запрещал общаться с подругами, долбился в окна к бабушке Риты и при дикой ревности сам же предложил ЖММ-тройничок. АНТИ-СТАН: после оглушения 1 ход невосприимчив к новому стану!",
        "antistun": True,
        "phases": [
            {
                "phase": 1,
                "min_pct": 80,
                "max_pct": 100,
                "name": "Фаза 1: Заявление в ЗАГС и долбёжка в окна",
                "art": "/game/assets/chars/vlad_event.jpg?v=3",
                "mech": "Анти-стан (1 х.) · Бюрократия +24 Щита · 3+ карт за ход = Уязвимость + Налог · Шипы штампа (3 ур. пока есть Щит).",
                "barks": [
                    "Открой дверь у бабушки, нам надо поговорить!",
                    "У нас штамп в паспорте, полиция даже не поедет!",
                    "Верни чемодан из хаты, там моё... ой, твоё!",
                    "Я всё ещё твой муж, Хаванова!",
                ],
                "mechanics": [
                    {"id": "p1_start_shield", "val": 24, "label": "Старт +24 Щита", "desc": "В начале фазы прикрывается стопкой заявлений в ЗАГС и повестками (+24 Щита)."},
                    {"id": "p1_combo_tax", "val": 3, "label": "Налог 3+ карт", "desc": "Если сыграть 3+ карты за ход — вешает Уязвимость и Налог +1 ОД."},
                    {"id": "p1_thorn_stamp", "val": 3, "label": "Шипы штампа 3", "desc": "Пока у Владососа есть Щит, каждая прямая атака ранит Таню на 3 урона."},
                ],
                "moves": [
                    {"name": "Штамп без спроса", "kind": "attack_tax", "dmg": 16, "tax": 1, "intent": "Атака 16 + Налог 1 ОД"},
                    {"name": "Долбиться в окна к бабке", "kind": "attack_block", "dmg": 15, "block": 20, "intent": "Атака 15 + Блок 20"},
                    {"name": "Контроль телефона", "kind": "debuff_vuln", "dmg": 18, "vuln": 2, "intent": "Атака 18 + Уязвимость 2 х."},
                ],
            },
            {
                "phase": 2,
                "min_pct": 60,
                "max_pct": 80,
                "name": "Фаза 2: Кредитный тунеядец в тиктоках",
                "art": "/game/assets/chars/vlad_event_p2.jpg?v=2",
                "mech": "Анти-стан (1 х.) · Откат 50% от снятого HP в Щит · Толстокожий (-4 прямого ур.) · При 0 ОД в конце хода крадёт 8% Ярости + 8 Щита.",
                "barks": [
                    "Скинь на кредит, у меня смен нет... и не будет!",
                    "Я не бездельник, я в тиктоках темки изучаю!",
                    "Там ЗП 8-го или аванс 22-го? Переведи мужу!",
                    "Самогон свой отдай, мне с похмелья надо!",
                ],
                "mechanics": [
                    {"id": "p2_shield_siphon", "val": 0.50, "label": "Кража в Щит 50%", "desc": "Половину от нанесённого по HP Тани урона забирает себе в Щит."},
                    {"id": "p2_heavy_armor", "val": 4, "label": "Шкура -4 ур.", "desc": "Гасит 4 урона от каждой прямой атаки карт (мин. 1)."},
                    {"id": "p2_empty_energy_punish", "val": 8, "label": "Побор при 0 ОД", "desc": "Если Таня закончила ход с 0 ОД — сжигает 8% Ярости и берёт +8 Щита."},
                ],
                "moves": [
                    {"name": "Сижу за компом 24/7", "kind": "steal_block_hit", "dmg": 19, "intent": "Крадёт 50% Щита + Атака 19"},
                    {"name": "Вышел на день ради кредита", "kind": "attack_block", "dmg": 20, "block": 24, "intent": "Атака 20 + Блок 24"},
                    {"name": "Дай денег с Дым'Ок", "kind": "attack_energy_drain", "dmg": 18, "drain": 1, "intent": "Атака 18 + -1 ОД след. ход"},
                ],
            },
            {
                "phase": 3,
                "min_pct": 40,
                "max_pct": 60,
                "name": "Фаза 3: Запрет на Лизу и Таню",
                "art": "/game/assets/chars/vlad_event_p3.jpg?v=2",
                "mech": "Анти-стан (1 х.) · Анти-крит -20% · Вызов подруги даёт ему +2 АТК и +10 Щита · Каждые 2 хода блокирует карту в руке.",
                "barks": [
                    "Почему ты опять на Красном 45 у Лизы торчишь?!",
                    "Эта полторашка с Немировича 147 тебя плохому учит!",
                    "Какая ещё поездка в Красноярск после 10 мая?!",
                    "Я запрещаю тебе записывать им кружочки!",
                ],
                "mechanics": [
                    {"id": "p3_anti_crit", "val": 0.20, "label": "Анти-крит -20%", "desc": "Снижает шанс Крита Тани на 20%."},
                    {"id": "p3_ally_jam", "val": 2, "label": "Ревность к подругам", "desc": "При вызове Лизы или Риты Владосос получает +2 АТК и +10 Щита!"},
                    {"id": "p3_card_shackle", "val": 2, "label": "Замок каждые 2 х.", "desc": "Каждые 2 хода насильно блокирует 1 случайную карту в руке."},
                ],
                "moves": [
                    {"name": "Ни с кем не общайся", "kind": "lock_ally_cd", "dmg": 20, "intent": "Атака 20 + Замок + КД подруг +1"},
                    {"name": "Скандал под камерами", "kind": "multi_attack", "dmg": 11, "hits": 2, "intent": "Двойной удар 11x2"},
                    {"name": "Чё за кружочки с Лизой?!", "kind": "debuff_depress", "dmg": 22, "intent": "Атака 22 + Депрессия (-25% ур.)"},
                ],
            },
            {
                "phase": 4,
                "min_pct": 20,
                "max_pct": 40,
                "name": "Фаза 4: Измены и тройничок-газлайт",
                "art": "/game/assets/chars/vlad_event_p4.jpg?v=2",
                "mech": "Анти-стан (1 х.) · Скидывает 2 Яда/1 дебафф за ход · Чётные ходы в Уклоне (-40% ур.) · Яд/Ожог на Тане жгут 6% Ярости.",
                "barks": [
                    "Тебе показалось, я ни с кем не переписывался!",
                    "Ревную пиздец, но ЖММ — это другое, ты не поняла!",
                    "Подумаешь изменил — сама виновата, дарк-романы читаешь!",
                    "Мои кенты к тебе просто по-дружески в обнимку лезут!",
                ],
                "mechanics": [
                    {"id": "p4_cleanse_debuff", "val": 2, "label": "Газлайт-чистка", "desc": "В конце хода сбрасывает с себя 2 Яда и 1 ход Ослабления/Уязвимости."},
                    {"id": "p4_auto_evade", "val": 2, "label": "Уклон на чётных", "desc": "Каждый чётный ход прячется в Уклон (-40% от прямых атак)."},
                    {"id": "p4_burn_fury", "val": 6, "label": "Прессинг Ярости", "desc": "Если у Тани остался Яд или Ожог — сжигает 6% Ярости и +1 Ожога."},
                ],
                "moves": [
                    {"name": "Предлагаю ЖММ на ревности", "kind": "poison_burn", "dmg": 20, "poison": 4, "burn": 4, "intent": "20 + 4 Яд + 4 Ожог"},
                    {"name": "Левые переписки", "kind": "multi_attack", "dmg": 13, "hits": 2, "intent": "Двойной удар 13x2"},
                    {"name": "Враньё в глаза", "kind": "debuff_depress", "dmg": 23, "intent": "Атака 23 + Депрессия"},
                ],
            },
            {
                "phase": 5,
                "min_pct": 0,
                "max_pct": 20,
                "name": "Фаза 5: Агония арбузера перед разводом",
                "art": "/game/assets/chars/vlad_event_p5.jpg?v=3",
                "mech": "Анти-стан (1 х.) · +3 АТК и +14 Щита каждый ход · Пробив 35% Щита · Не-крит удар ранит Таню на 4! (Ульты бьют +25%)",
                "barks": [
                    "Я не дам развод до июня, через суд затаскаю!",
                    "У меня проблемы с головой, я сам это признаю!",
                    "Отойди от травмпункта, кому я сказал!",
                    "ЧТО РИТА ДОСТАЛА ИЗ СЕКРЕТНОГО ЧЕМОДАНА?!",
                ],
                "mechanics": [
                    {"id": "p5_berserk_turn", "val": 3, "label": "Ярость +3 АТК/ход", "desc": "Если не оглушён, в конце хода получает +3 АТК и +14 Щита!"},
                    {"id": "p5_pierce_35", "val": 0.35, "label": "Пробив 35% Щита", "desc": "Все атаки пробивают 35% Брони Тани."},
                    {"id": "p5_noncrit_counter", "val": 4, "label": "Отдача по не-криту", "desc": "Каждый не-критовый прямой удар ранит Таню на 4 (сквозь 50% брони)."},
                ],
                "moves": [
                    {"name": "Кулак арбузера", "kind": "pierce_attack", "dmg": 26, "intent": "Удар сквозь 50% Щита (26)"},
                    {"name": "Истерика под дверью", "kind": "multi_attack", "dmg": 15, "hits": 2, "intent": "Двойной удар 15x2"},
                    {"name": "Последний газлайт", "kind": "poison_burn", "dmg": 23, "poison": 5, "burn": 5, "intent": "23 + 5 Яд + 5 Ожог"},
                ],
            },
        ],
    },
    "story_order": ["intro", "phase_1", "phase_2", "phase_3", "phase_4", "phase_5"],
    "story": {
        "intro": {
            "tag": "ИВЕНТ · БЫВШИЙ МУЖ РИТЫ",
            "title": "Пролог: Побег из хаты Хавановых",
            "lines": [
                {"speaker": "Рита", "role": "Марго · Немировича 156", "avatar": "/game/assets/chars/rita.jpg", "text": "Девочки, всё — он наконец ушёл из хаты. Я забрала только самое ценное, свой недобитый рукав и... одну секретную вещь. До конца июня точно развожусь с этим Хавановым, но он уже в окна к моей бабушке долбится."},
                {"speaker": "Лиза", "role": "Красный пр. 45/1 · Паника", "avatar": "/game/assets/chars/liza.jpg", "text": "Я вообще в шоке, НЛО пролетело! Все кругом расходятся, я пойду свечку ставить! Марго, держись, мы своих не бросаем — щас ещё кружочков запишу и пойдём разносить его!"},
                {"speaker": "Таня", "role": "Немировича 147 · 150 см ярости", "avatar": "/game/assets/chars/tanya.jpg", "text": "Я хоть и сама против брака и детей, но этого тунеядца-арбузера мы укатаем. Щас доем котлетки, допью пиво — и в бой! Заодно напомню Тёме про мой косарь. Погнали выбивать кентов Хаванова!"},
                {"speaker": "Владосос", "role": "Муж Риты (Хаванов) · 20/10", "avatar": "/game/assets/chars/vlad_event.jpg?v=3", "text": "Куда собралась, Хаванова?! Пока штамп в паспорте, ты никуда не денешься. Парни, держите подъезд — пусть сначала через вас пройдёт!"},
            ],
        },
        "phase_1": {
            "tag": "ФАЗА 1 · 100%-80% HP",
            "title": "Штамп в ЗАГСе и окна бабушки",
            "lines": [
                {"speaker": "Владосос", "role": "Хаванов · Бюрократ-сталкер", "avatar": "/game/assets/chars/vlad_event.jpg?v=3", "text": "Я заявление в ЗАГС вообще без спроса подал, а теперь вы меня выгнать хотите? Ментам похуй, пока мы в браке! Открывай дверь у бабки!"},
                {"speaker": "Рита", "role": "Не ест грибы · Пьёт водку", "avatar": "/game/assets/chars/rita.jpg", "text": "У меня дикое похмелье после пол-литра Хаски, а ты ещё под окнами орёшь! Не смей пугать старушку, уёбище!"},
                {"speaker": "Таня", "role": "На смене после 10 утра", "avatar": "/game/assets/chars/tanya.jpg", "text": "Завали ебало! У меня от твоих дешёвых цветов и выходок скоро отёк Квинке начнётся. Девочки, сносим ему стопку заявлений!"},
            ],
        },
        "phase_2": {
            "tag": "ФАЗА 2 · 80%-60% HP",
            "title": "Жил за её счёт и 24/7 в тиктоках",
            "lines": [
                {"speaker": "Владосос", "role": "Хаванов · Кредитный лентяй", "avatar": "/game/assets/chars/vlad_event_p2.jpg?v=2", "text": "Ты видела сколько билет из Новосиба стоит — 6 700 рублей?! Лучше мне на кредит скинь! Я вчера чуть не вышел на смену, но устал тиктоки листать."},
                {"speaker": "Рита", "role": "Продавец «Дым'Ок»", "avatar": "/game/assets/chars/rita.jpg", "text": "Я пашу на Немировича 156, учу эту ебучую ККТ и жду аванса 22-го и ЗП 8-го, пока ты дома сидишь и нихуя не делаешь! На те деньги я лучше в запой уйду!"},
                {"speaker": "Лиза", "role": "В теме правил шопа", "avatar": "/game/assets/chars/liza.jpg", "text": "Ещё и скидку 20% у нас клянчит! Дорогуша, мы тут вообще-то с характером — выбиваем из него всю спесь!"},
            ],
        },
        "phase_3": {
            "tag": "ФАЗА 3 · 60%-40% HP",
            "title": "Запрет на общение с подругами",
            "lines": [
                {"speaker": "Владосос", "role": "Хаванов · Контролёр-ревнивец", "avatar": "/game/assets/chars/vlad_event_p3.jpg?v=2", "text": "Никакой Лизы с Красного, никакой Тани-пацанки! Ты опять у неё на точке просиживаешь, чтоб домой не идти?! Удали их из чата!"},
                {"speaker": "Лиза", "role": "Лучшая подруга Риты", "avatar": "/game/assets/chars/liza.jpg", "text": "Слышь, у меня 8 мая день рождения, а ты нам всю тусовку портишь! Рита — моя ЛП, ясно? Девчонки, не даём ему гасить наших подруг!"},
                {"speaker": "Таня", "role": "Свинина, пиво и ножи", "avatar": "/game/assets/chars/tanya.jpg", "text": "Мне похуй на твои запреты, я вообще не покроюсь и ноги никому мыть не собираюсь! Бейте его, пока он телефон не отобрал!"},
            ],
        },
        "phase_4": {
            "tag": "ФАЗА 4 · 40%-20% HP",
            "title": "Измены и парадокс ЖММ",
            "lines": [
                {"speaker": "Владосос", "role": "Хаванов · Мастер газлайта", "avatar": "/game/assets/chars/vlad_event_p4.jpg?v=2", "text": "Ты сама себе надумала! Ну подумаешь изменил, ну предложил на ревности ЖММ-тройничок — так ты ж половину всё равно не помнишь!"},
                {"speaker": "Рита", "role": "Читает дарк-романы", "avatar": "/game/assets/chars/rita.jpg", "text": "Господи, как же стыдно, что я это терпела... Я в своих дарк-романах и то адекватнее мужиков видела, чем тебя, Хаванов!"},
                {"speaker": "Таня", "role": "Профессионал в разносе", "avatar": "/game/assets/chars/tanya.jpg", "text": "У меня бывший тоже хуйнёй страдал, но этот пробил дно. Рита, не смей его жалеть и давать «последний шанс» — добиваем!"},
            ],
        },
        "phase_5": {
            "tag": "ФАЗА 5 · 20%-0% HP",
            "title": "Травмпункт и Страпоннесса",
            "lines": [
                {"speaker": "Владосос", "role": "Хаванов · Агония", "avatar": "/game/assets/chars/vlad_event_p5.jpg?v=3", "text": "Ах вы суки! Я щас вам устрою! Никакого развода до конца июня, никуда ты не улетишь!"},
                {"speaker": "Рита", "role": "Достала секретную вещь", "avatar": "/game/assets/chars/rita.jpg", "text": "Боишься, что побои в травмпункте сниму и заяву напишу? Поздно, Хаванов. Помнишь, что я вынесла из хаты? Таня, жми кнопку Риты-Страпоннессы!"},
                {"speaker": "Лиза", "role": "Готова праздновать", "avatar": "/game/assets/chars/liza.jpg", "text": "Вот это концовка! Давай, Марго, покажи ему, у кого тут настоящие яйца!"},
            ],
        },
        "epilogue": {
            "tag": "ФИНАЛ ИВЕНТА · РАЗВОД ОФОРМЛЕН",
            "title": "Владосос повержен! Свобода Риты",
            "lines": [
                {"speaker": "Рита", "role": "Скоро без фамилии Хаванова", "avatar": "/game/assets/chars/rita.jpg", "text": "Всё. Заявление на развод подано, вещи забраны, а этот арбузер с кентами свалил в закат. Самогонный аппарат цел, Steam ждёт It Takes Two, а после 10 мая я наконец улетаю из Новосиба!"},
                {"speaker": "Лиза", "role": "Счастливая ЛП", "avatar": "/game/assets/chars/liza.jpg", "text": "Урааа, девчонки, свечка сработала! Я вас всех люблю, сучки! Отмечаем мой ДР 8 мая и свободу Риты!"},
                {"speaker": "Таня", "role": "Победительница подъезда", "avatar": "/game/assets/chars/tanya.jpg", "text": "Красиво разнесли! Пойду пиво открою дома... и Тёма, блять, верни косарь! Всем спасибо за рейд!"},
            ],
        },
    },
    "kents": [
        {
            "id": "jora",
            "name": "Жора",
            "rating": 3,
            "rating_label": "3/10 кент Хаванова",
            "art": "/game/assets/chars/kent_jora.jpg?v=2",
            "max_hp": 235,
            "desc": "Кореш бывшего мужа Риты: лапал Риту прямо на следующий день после свадьбы, пока Влад выходил, а сейчас подкатывает «в обнимку уснём».",
            "mech": "Липкие руки друга мужа: крадёт ОД и вешает Налог, раз в 3 хода лезет целоваться (тяжёлый удар + Отвращение).",
            "barks": [
                "Приезжай, поговорим, в обнимку уснём...",
                "Я очень хочу тебя поцеловать, Влад не узнает!",
                "Ну чё ты, мы же с твоим мужем лучшие кенты!",
            ],
            "moves": [
                {"name": "Приезжай, в обнимку уснём", "kind": "attack_tax", "dmg": 19, "tax": 1, "intent": "Атака 19 + Налог +1 ОД"},
                {"name": "Пока Хаванов вышел", "kind": "attack_energy_drain", "dmg": 20, "drain": 1, "intent": "Атака 20 + -1 ОД след. ход"},
                {"name": "Лезет целоваться", "kind": "debuff_depress", "dmg": 23, "intent": "Атака 23 + Отвращение (-20% ур.)"},
            ],
        },
        {
            "id": "lesha",
            "name": "Лёша",
            "rating": 6,
            "rating_label": "6/10 шантажист",
            "art": "/game/assets/chars/kent_lesha.jpg?v=2",
            "max_hp": 220,
            "desc": "Дружок Влада-Хаванова, перенявший все его приёмы газлайта: писал Рите что хочет убиться и она должна срочно приехать и ему дать.",
            "mech": "Эмоциональный шантаж: вешает Депрессию и прячется за толстым Щитом жалости к себе.",
            "barks": [
                "Если не приедешь прямо щас — я за себя не ручаюсь!",
                "Вы все злые, мне хуже, чем Хаванову!",
                "Ну пожалей меня, Ритусь, чё ты как неродная!",
            ],
            "moves": [
                {"name": "Я щас убьюсь...", "kind": "debuff_depress", "dmg": 18, "intent": "Атака 18 + Депрессия"},
                {"name": "Срочно приезжай!", "kind": "attack_block", "dmg": 17, "block": 20, "intent": "Атака 17 + Блок 20"},
                {"name": "Грязный шантаж", "kind": "poison_burn", "dmg": 17, "poison": 4, "burn": 3, "intent": "17 + 4 Яд + 3 Ожог"},
            ],
        },
        {
            "id": "nikita_temshik",
            "name": "Никита темщик",
            "rating": 7,
            "rating_label": "7см · 2 минуты",
            "art": "/game/assets/chars/kent_nikita.jpg?v=2",
            "max_hp": 230,
            "desc": "Главный советчик Хаванова по «темкам и безделью»: 7 сантиметров, 2 минуты, море пафоса и ноль реальных дел, кроме как звать Риту «поговорить».",
            "mech": "Темка на 2 минуты: бьёт быстрыми двойными ударами, но быстро выдыхается.",
            "barks": [
                "Мы с Владосом скоро миллион поднимем, зуб даю!",
                "Семь сантиметров — это вообще-то стандарт премиум!",
                "Две минуты — и я пошёл тиктоки смотреть!",
            ],
            "moves": [
                {"name": "Две минуты позора", "kind": "multi_attack", "dmg": 12, "hits": 2, "intent": "Быстрый удар 12x2"},
                {"name": "Семь сантиметров пафоса", "kind": "pierce_attack", "dmg": 21, "intent": "Удар сквозь 50% Щита (21)"},
                {"name": "Выдохся и слился", "kind": "attack_block", "dmg": 14, "block": 18, "intent": "Отдых: Атака 14 + Блок 18"},
            ],
        },
        {
            "id": "jenya",
            "name": "Женя",
            "rating": 5,
            "rating_label": "Клубный прилипала",
            "art": "/game/assets/chars/kent_jenya.jpg?v=2",
            "max_hp": 200,
            "desc": "Ещё один кент из компании Хаванова: лапал баб прямо в клубе, пока делал вид, что «мы просто пообщаться», а теперь написывает Рите после разрыва.",
            "mech": "Клубный угар: травит палёным шотом (Яд + Ожог) и прячется за барной стойкой.",
            "barks": [
                "Случайно рукой задел, в темноте не видно!",
                "Разводишься? Ну заезжай, утешу по-братски!",
                "Хаванов сам виноват, но ты всё равно ко мне садись!",
            ],
            "moves": [
                {"name": "Палёный шот", "kind": "poison_burn", "dmg": 15, "poison": 4, "burn": 3, "intent": "15 + 4 Яд + 3 Ожог"},
                {"name": "Лапает в темноте", "kind": "multi_attack", "dmg": 10, "hits": 2, "intent": "Двойной удар 10x2"},
                {"name": "Прячется в толпе", "kind": "attack_block", "dmg": 16, "block": 20, "intent": "Атака 16 + Блок 20"},
            ],
        },
        {
            "id": "sasha",
            "name": "Саша",
            "rating": 6,
            "rating_label": "Дачный начальник",
            "art": "/game/assets/chars/kent_sasha.jpg?v=2",
            "max_hp": 210,
            "desc": "Собутыльник Владососа: пьяный в хлам выёбывался на даче, что он начальник и денег дохуя, врал что ему изменила невеста, а сам пошёл крысить и клеиться к Рите.",
            "mech": "Пьяный понт: раздувает огромный Щит начальника и наносит тяжёлые пьяные удары с Уязвимостью.",
            "barks": [
                "Я тут начальник, я и Хаванова прикрою!",
                "Денег дохуя, щас кредит за вас обоих закрою... завтра!",
                "Да это мне изменили, я вообще жертва!",
            ],
            "moves": [
                {"name": "Я тут начальник!", "kind": "attack_block", "dmg": 16, "block": 22, "intent": "Атака 16 + Блок 22"},
                {"name": "Враньё про невесту", "kind": "debuff_vuln", "dmg": 18, "vuln": 2, "intent": "Атака 18 + Уязвимость"},
                {"name": "Пьяный дебош на даче", "kind": "pierce_attack", "dmg": 19, "intent": "Удар сквозь 50% Щита (19)"},
            ],
        },
    ],
    "roulette_bonuses": [
        {"id": "max_hp_15", "name": "+15 Макс. HP", "desc": "+15 к Макс. HP и мгновенный хил на 15 HP", "stat": "max_hp", "val": 15},
        {"id": "dmg_pct_20", "name": "+20% Урона", "desc": "+20% ко всему урону карт в этом рейде", "stat": "dmg_pct", "val": 0.20},
        {"id": "crit_15", "name": "+15% Шанс Крита", "desc": "+15% к базовому шансу крита", "stat": "crit", "val": 0.15},
        {"id": "energy_1", "name": "+1 Энергия", "desc": "+1 ОД каждый ход до конца рейда", "stat": "energy", "val": 1},
        {"id": "start_block_5", "name": "+5 Щита в ход", "desc": "+5 Щита автоматически в начале каждого хода", "stat": "turn_block", "val": 5},
        {"id": "vamp_2", "name": "Вампиризм +2", "desc": "Каждая сыгранная атака лечит +2 HP", "stat": "lifesteal", "val": 2},
        {"id": "poison_hit_2", "name": "Яд на клинках +2", "desc": "Каждая атака дополнительно вешает +2 Яда", "stat": "on_hit_poison", "val": 2},
        {"id": "ally_haste_1", "name": "Ускорение подруг", "desc": "-1 ход к перезарядке Лизы и Риты (мин. 1)", "stat": "ally_cd_reduce", "val": 1},
        {"id": "rage_50", "name": "Бешенство +50%", "desc": "+50% к скорости набора Ярости", "stat": "rage_mult", "val": 0.50},
        {"id": "ult_boost_35", "name": "Мощь ульты +35%", "desc": "+35% к урону ульты Тани", "stat": "ult_mult", "val": 0.35},
    ],
    "secret_ult": {
        "name": "РИТА-СТРАПОННЕССА!",
        "art": "/game/assets/chars/rita_straponessa.jpg?v=5",
        "required_rita_uses": 5,
        "dmg": 180,
        "block": 30,
        "duration_ms": 5000,
        "subtitle": "Рита отстрапонила жёстко Влада!",
        "desc": "180 чистого урона сквозь броню, +30 Щита и СТАН Владососа!",
    },
}


_CFG_CACHE: tuple[str, dict] | None = None


def get_admin_settings() -> dict:
    """Быстрый доступ к admin_settings без глубокого копирования всего конфига."""
    ov = _load_db_overrides()
    settings_ov = ov.get("settings") or {}
    return {
        "maintenance": bool(settings_ov.get("maintenance", False)),
        "maintenance_msg": str(settings_ov.get("maintenance_msg") or "Игра на техобслуживании — скоро вернёмся!"),
        "freeze_leaderboard": bool(settings_ov.get("freeze_leaderboard", False)),
        "announcement": str(settings_ov.get("announcement") or "").strip(),
        "patch_note_id": str(settings_ov.get("patch_note_id") or "").strip(),
        "patch_note_text": str(settings_ov.get("patch_note_text") or "").strip(),
    }


def get_client_game_config(overrides: dict | None = None) -> dict:
    """Возвращает конфиг игры с учётом динамических правок баланса и настроек из БД."""
    global _CFG_CACHE
    if overrides is None:
        try:
            import database as _db
            raw_key = _db.get_setting("game_overrides", "")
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
        "freeze_leaderboard": bool(settings_ov.get("freeze_leaderboard", False)),
        "announcement": str(settings_ov.get("announcement") or "").strip(),
        "patch_note_id": str(settings_ov.get("patch_note_id") or "").strip(),
        "patch_note_text": str(settings_ov.get("patch_note_text") or "").strip(),
    }

    result = {
        "hero": hero,
        "allies": allies,
        "cards": cards,
        "bosses": bosses,
        "story": STORY,
        "tutorial": TUTORIAL_STEPS,
        "multipliers": {
            "enemy_hp": enemy_hp_mult,
            "enemy_dmg": enemy_dmg_mult,
            "player_dmg": player_dmg_mult,
            "score": score_mult,
        },
        "admin_settings": admin_settings,
        "raid_event": copy.deepcopy(RAID_EVENT),
    }
    if overrides is None and raw_key is not None:
        _CFG_CACHE = (raw_key, result)
    return result
