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
    "max_hp": 90,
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
        "cooldown": 5,
        "initial_cd": 1,
        "quote": "Ц. А минусы будут?",
        "skills": [
            {
                "id": "liza_shield",
                "name": "Черствая тварь",
                "desc": "+14 Брони, Отражение 50% урона на 1 ход и 6 урона язвой",
                "art": "/game/assets/cards/card_liza_shield.jpg"
            },
            {
                "id": "liza_table",
                "name": "Где табличка?!",
                "desc": "Снимает броню и ярость босса, 8 урона и -35% атаки врага (2 х.)",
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
        "cooldown": 5,
        "initial_cd": 1,
        "quote": "Бабушка сказала: бита лишней не будет!",
        "skills": [
            {
                "id": "rita_bat",
                "name": "Бита от бабушки",
                "desc": "18 урона (26 по 8-10/10!) сквозь броню и -35% атаки врага (2 х.)",
                "art": "/game/assets/cards/card_bat.jpg"
            },
            {
                "id": "rita_carbonara",
                "name": "Домашняя карбонара",
                "desc": "Лечит +18 HP (спасает от гастрита) и снимает все дебаффы",
                "art": "/game/assets/cards/card_carbonara.jpg"
            }
        ],
        "ult": {
            "id": "rita_ult",
            "name": "Банкет с битой бабушки",
            "desc": "+22 HP, +16 Щита, +1 ОД, снимает ВСЕ дебаффы (вкл. Депрессию!), 24 (30 по 8-10/10!) ур. сквозь броню и СТАН!",
            "art": "/game/assets/cards/card_ult_rita.jpg",
            "required_uses": 3,
            "heal": 22,
            "block": 16,
            "energy": 1,
            "dmg": 24,
            "dmg_high": 30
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
        "short_desc": "15 ур. · 25% стан",
        "desc": "15 урона. Шанс 25% оглушить бывшего на 1 ход.",
        "flavor": "«Работала в Бийске в пгвгв — отхуярила мужика стулом»",
        "starter": True,
        "copies": 2,
        "levels": [
            {"dmg": 15, "stun": 0.25, "rage": 15, "short_desc": "15 ур. · 25% стан", "desc": "15 урона. Шанс 25% оглушить врага на 1 ход."},
            {"dmg": 19, "stun": 0.35, "rage": 18, "short_desc": "19 ур. · 35% стан", "desc": "19 урона. Шанс 35% оглушить врага на 1 ход."},
            {"dmg": 24, "stun": 0.45, "rage": 20, "short_desc": "24 ур. · 45% стан", "desc": "24 урона. Шанс 45% оглушить врага на 1 ход!"}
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
            {"dmg": 6, "block": 7, "atk_strip": 3, "rage": 8, "short_desc": "6 ур. · +7 щит", "desc": "6 урона, +7 Брони и снимает до 3 усиления атаки врага."},
            {"dmg": 8, "block": 10, "atk_strip": 4, "rage": 10, "short_desc": "8 ур. · +10 щит", "desc": "8 урона, +10 Брони и снимает до 4 усиления атаки врага."},
            {"dmg": 11, "block": 13, "atk_strip": 6, "rage": 12, "short_desc": "11 ур. · +13 щит", "desc": "11 урона, +13 Брони и снимает до 6 усиления атаки врага!"}
        ]
    },
    "fact": {
        "id": "fact",
        "name": "Факт",
        "cost": 0,
        "type": "attack",
        "art": "/game/assets/cards/card_fact.jpg",
        "short_desc": "5 пробив · +1 ОД",
        "desc": "5 урона сквозь броню. Если у врага ≤50% HP: +1 Энергия.",
        "flavor": "Коротко, сухо и не поспоришь.",
        "starter": True,
        "copies": 2,
        "levels": [
            {"dmg": 5, "energy": 1, "hp_pct": 0.50, "short_desc": "5 пробив · +1 ОД", "desc": "5 урона сквозь броню. Если у врага <=50% HP: +1 ОД."},
            {"dmg": 7, "energy": 1, "hp_pct": 0.55, "short_desc": "7 пробив · +1 ОД", "desc": "7 урона сквозь броню. Если у врага <=55% HP: +1 ОД."},
            {"dmg": 10, "energy": 1, "hp_pct": 0.60, "short_desc": "10 пробив · +1 ОД", "desc": "10 урона сквозь броню. Если у врага <=60% HP: +1 ОД!"}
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
            {"dmg": 12, "block": 8, "short_desc": "Кража+8 · 12 ур.", "desc": "Крадёт всю броню врага себе, ещё +8 Брони и 12 урона."},
            {"dmg": 16, "block": 12, "short_desc": "Кража+12 · 16 ур.", "desc": "Крадёт всю броню врага себе, ещё +12 Брони и 16 урона!"}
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
            {"poison": 7, "short_desc": "7 стаков Яда", "desc": "Вешает 7 стаков Яда (враг теряет HP каждый ход)."},
            {"poison": 9, "short_desc": "9 стаков Яда", "desc": "Вешает 9 стаков Яда (мощнейшее отравление!)."}
        ]
    },
    "true_crime": {
        "id": "true_crime",
        "name": "Тру-крайм",
        "cost": 1,
        "type": "heal",
        "art": "/game/assets/cards/card_truecrime.jpg",
        "short_desc": "+6 HP · +5 щит",
        "desc": "+6 HP Выдержки, +5 Брони и +15% Ярости Бийска.",
        "flavor": "Книга про мумии успокаивает нервы лучше валерьянки.",
        "starter": True,
        "copies": 1,
        "levels": [
            {"heal": 6, "block": 5, "rage": 15, "short_desc": "+6 HP · +5 щит", "desc": "+6 HP Выдержки, +5 Брони и +15% Ярости Бийска."},
            {"heal": 8, "block": 7, "rage": 18, "short_desc": "+8 HP · +7 щит", "desc": "+8 HP Выдержки, +7 Брони и +18% Ярости Бийска."},
            {"heal": 11, "block": 10, "rage": 22, "short_desc": "+11 HP · +10 щит", "desc": "+11 HP Выдержки, +10 Брони и +22% Ярости!"}
        ]
    },
    # Карты наград после побед
    "upsell_inflave": {
        "id": "upsell_inflave",
        "name": "Апселл Инфлейва",
        "cost": 1,
        "type": "skill",
        "art": "/game/assets/cards/card_vape.jpg",
        "short_desc": "+10 щит · +8 HP · +2к",
        "desc": "+10 Брони, +8 HP и добор 2 карт. План 22к выполнен!",
        "flavor": "«Вместо Игнайта попробуй Инфлейв»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 10, "heal": 8, "draw": 2, "short_desc": "+10 щит · +8 HP · +2к", "desc": "+10 Брони, +8 HP и добор 2 карт. План 22к выполнен!"},
            {"block": 13, "heal": 10, "draw": 2, "short_desc": "+13 щит · +10 HP · +2к", "desc": "+13 Брони, +10 HP и добор 2 карт!"},
            {"block": 16, "heal": 13, "draw": 2, "short_desc": "+16 щит · +13 HP · +2к", "desc": "+16 Брони, +13 HP и добор 2 карт!"}
        ]
    },
    "threat_contract": {
        "id": "threat_contract",
        "name": "Угроза по найму",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_knife.jpg",
        "short_desc": "12+1.5x уёб. ур.",
        "desc": "12 + (1.5 × рейтинг уёбищности) урона! По Никите — 27!",
        "flavor": "«Меня девочки используют как угрозу их парням»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"base": 12, "mult": 1.5, "rage": 15, "short_desc": "12+1.5x уёб. ур.", "desc": "12 + (1.5 × рейтинг врага) урона. +15% Ярости."},
            {"base": 15, "mult": 1.8, "rage": 18, "short_desc": "15+1.8x уёб. ур.", "desc": "15 + (1.8 × рейтинг врага) урона. +18% Ярости."},
            {"base": 19, "mult": 2.2, "rage": 22, "short_desc": "19+2.2x уёб. ур.", "desc": "19 + (2.2 × рейтинг врага) урона. +22% Ярости!"}
        ]
    },
    "biysk_bar": {
        "id": "biysk_bar",
        "name": "Бар в Бийске",
        "cost": 1,
        "type": "attack",
        "art": "/game/assets/cards/card_bar.jpg",
        "short_desc": "13 ур. · +2 ОД · -5 HP",
        "desc": "13 урона, себе -5 HP, но +2 Энергии и +25% Ярости!",
        "flavor": "«Губу разъебала, зато весело было ХАХАХА»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"dmg": 13, "self_dmg": 5, "energy": 2, "rage": 25, "short_desc": "13 ур. · +2 ОД · -5 HP", "desc": "13 урона, себе -5 HP, +2 Энергии и +25% Ярости!"},
            {"dmg": 17, "self_dmg": 4, "energy": 2, "rage": 30, "short_desc": "17 ур. · +2 ОД · -4 HP", "desc": "17 урона, себе -4 HP, +2 Энергии и +30% Ярости!"},
            {"dmg": 22, "self_dmg": 4, "energy": 3, "rage": 35, "short_desc": "22 ур. · +3 ОД · -4 HP", "desc": "22 урона, себе -4 HP, +3 Энергии и +35% Ярости!"}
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
            {"vuln": 2, "draw": 1, "dmg": 0, "short_desc": "Врагу +35% ур. · +1к", "desc": "Ставит Метку: враг получает +35% урона на 2 хода + 1 карта."},
            {"vuln": 3, "draw": 1, "dmg": 3, "short_desc": "3 ур. · 3х +35% · +1к", "desc": "3 урона и Метка (+35% урона на 3 хода) + 1 карта."},
            {"vuln": 4, "draw": 2, "dmg": 5, "short_desc": "5 ур. · 4х +35% · +2к", "desc": "5 урона и Метка (+35% урона на 4 хода) + 2 карты!"}
        ]
    },
    "pohui": {
        "id": "pohui",
        "name": "Похуизм",
        "cost": 1,
        "type": "defense",
        "art": "/game/assets/cards/card_pen.jpg",
        "short_desc": "+15 щит · чистка",
        "desc": "+15 Брони, снимает все дебаффы и добирает 1 карту.",
        "flavor": "«Мне похуй. Так оно и есть.»",
        "starter": False,
        "copies": 1,
        "levels": [
            {"block": 15, "draw": 1, "rage": 0, "short_desc": "+15 щит · чистка", "desc": "+15 Брони, снимает все дебаффы и добирает 1 карту."},
            {"block": 19, "draw": 2, "rage": 0, "short_desc": "+19 щит · +2к · чист.", "desc": "+19 Брони, снимает все дебаффы и добирает 2 карты."},
            {"block": 24, "draw": 2, "rage": 12, "short_desc": "+24 щит · +2к · чист.", "desc": "+24 Брони, снимает все дебаффы, +2 карты и +12% Ярости!"}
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
        "max_hp": 60,
        "score_reward": 150,
        "avatar": "/game/assets/chars/vanya.jpg",
        "intro": "«Да я вообще не это имел в виду...» — разминка у подъезда.",
        "trait": "Ссоры на пустом месте, но без грязи.",
        "creeps": [
            {
                "id": "creep_vanya_1",
                "name": "Душнила у домофона",
                "subtitle": "Шестёрка 1/2 · Ванин кент у двери",
                "max_hp": 28,
                "score_reward": 60,
                "avatar": "/game/assets/chars/creep_vanya_1.jpg",
                "intro": "«Слышь, ты куда ломишься? Ваня щас всё объяснит!»",
                "trait": "Нудный знакомый Вани у подъезда: бьёт слабо, но любит прикрываться щитом.",
                "moves": [
                    {"id": "door_hold", "name": "Держать домофон", "type": "attack", "dmg": 5, "msg": "Душнила задерживает дверь и выводит из себя"},
                    {"id": "lecture", "name": "Нотация на 40 мин", "type": "buff", "block": 5, "dmg": 4, "msg": "Душнила читает мораль и прячется за козырьком"}
                ]
            },
            {
                "id": "creep_vanya_2",
                "name": "Адвокат Вани",
                "subtitle": "Шестёрка 2/2 · Защитник пустых ссор",
                "max_hp": 34,
                "score_reward": 75,
                "avatar": "/game/assets/chars/creep_vanya_2.jpg",
                "intro": "«Он вообще-то хороший парень, это ты накричала!»",
                "trait": "Оправдывает Ваню и с каждым разом разгоняет свою атаку (+2 АТК) — лучше не затягивать.",
                "moves": [
                    {"id": "excuse", "name": "Отмазать Ваню", "type": "attack", "dmg": 7, "msg": "Адвокат Вани давит на чувство вины"},
                    {"id": "blame_shift", "name": "Перевести стрелки", "type": "buff_atk", "dmg": 5, "atk_up": 2, "msg": "Адвокат переворачивает ситуацию и наглеет (+2 АТК)"}
                ]
            }
        ],
        "moves": [
            {"id": "argue", "name": "Спор ни о чём", "type": "attack", "dmg": 9, "msg": "Ваня заводит шарманку на пустом месте"},
            {"id": "slam", "name": "Хлопнуть дверью", "type": "attack_self", "dmg": 12, "self_dmg": 3, "msg": "Ваня хлопнул дверью и сам поймал косяк"},
            {"id": "sulk", "name": "Надуться в углу", "type": "buff", "block": 8, "dmg": 7, "msg": "Ваня обиделся и встал в защиту"}
        ]
    },
    {
        "id": "vova",
        "stage": 2,
        "name": "Вова",
        "rating": 3,
        "subtitle": "3/10 · Два толчка, контроль и ревность к воздуху",
        "max_hp": 88,
        "score_reward": 250,
        "avatar": "/game/assets/chars/vova.jpg",
        "intro": "«А чё это ты на воздух так посмотрела?!» — нервный спринтер.",
        "trait": "Бьёт серией «Два толчка» первые 2 хода, но на 3-й ход выдыхается.",
        "creeps": [
            {
                "id": "creep_vova_1",
                "name": "Ревнивый Сквозняк",
                "subtitle": "Шестёрка 1/2 · Форточка-параноик",
                "max_hp": 38,
                "score_reward": 90,
                "avatar": "/game/assets/chars/creep_vova_1.jpg",
                "intro": "«Почему ты на меня так косо смотришь?!»",
                "trait": "Холодный поток из окна: может продуть шею и повесить Яд (+2).",
                "moves": [
                    {"id": "draft_hit", "name": "Ледяной сквозняк", "type": "attack", "dmg": 8, "msg": "Ревнивый Сквозняк дует в спину"},
                    {"id": "chill_neck", "name": "Продуть шею", "type": "poison", "dmg": 6, "poison": 2, "msg": "Сквозняк травит простудой (Яд +2)"}
                ]
            },
            {
                "id": "creep_vova_2",
                "name": "Секундомер Вовы",
                "subtitle": "Шестёрка 2/2 · Спринтер на 15 сек",
                "max_hp": 44,
                "score_reward": 105,
                "avatar": "/game/assets/chars/creep_vova_2.jpg",
                "intro": "«Засекаю время! Два толчка — и финиш!»",
                "trait": "Бьёт серией «Полтора толчка» (2 удара за ход) и обжигается при фальстарте.",
                "moves": [
                    {"id": "half_push", "name": "Полтора толчка", "type": "multi", "hits": 2, "dmg": 5, "msg": "Секундомер бьёт быстрой двойкой!"},
                    {"id": "false_start", "name": "Фальстарт", "type": "attack_self", "dmg": 10, "self_dmg": 3, "msg": "Секундомер рвётся вперёд и сам ломает стрелку"}
                ]
            }
        ],
        "moves": [
            {"id": "two_pushes", "name": "Два толчка!", "type": "multi", "hits": 2, "dmg": 7, "msg": "Вова спешно выдает «два толчка»!"},
            {"id": "air_jealous", "name": "Ревность к воздуху", "type": "buff_atk", "dmg": 10, "atk_up": 3, "msg": "Вова приревновал тебя к сквозняку!"},
            {"id": "psycho", "name": "Псих из-за хуйни", "type": "attack_discard", "dmg": 12, "msg": "Вова взбесился из-за мелочи и сбил настрой"}
        ]
    },
    {
        "id": "egor",
        "stage": 3,
        "name": "Егор",
        "rating": 4,
        "subtitle": "4/10 · Самый первый · Друзья, ругань и контроль",
        "max_hp": 128,
        "score_reward": 350,
        "avatar": "/game/assets/chars/egor.jpg",
        "intro": "«Я с пацанами в гаражах, сама сиди дома».",
        "trait": "Прячется за спинами друзей и давит контролем.",
        "creeps": [
            {
                "id": "creep_egor_1",
                "name": "Пацан с пивасом",
                "subtitle": "Шестёрка 1/2 · Гаражный кент",
                "max_hp": 54,
                "score_reward": 120,
                "avatar": "/game/assets/chars/creep_egor_1.jpg",
                "intro": "«Егор ща занят, у нас тут девятка на яме!»",
                "trait": "Охраняет гараж: прикрывается пивными бутылками (Щит +8) и травит перегаром (Яд +2).",
                "moves": [
                    {"id": "beer_guard", "name": "Кент на шухере", "type": "buff", "block": 9, "dmg": 9, "msg": "Пацан прикрывает гараж пустыми бутылками"},
                    {"id": "burp_cloud", "name": "Перегар в лицо", "type": "poison", "dmg": 9, "poison": 2, "msg": "Пацан выдыхает тёплую полторашку (Яд +2)"}
                ]
            },
            {
                "id": "creep_egor_2",
                "name": "Механик Гаражный",
                "subtitle": "Шестёрка 2/2 · Авторитет с ключом",
                "max_hp": 60,
                "score_reward": 140,
                "avatar": "/game/assets/chars/creep_egor_2.jpg",
                "intro": "«Трубку бери быстрее, когда мужики звонят!»",
                "trait": "Бьёт гаечным ключом и накладывает телефонный контроль (+1 ОД к следующей карте!).",
                "moves": [
                    {"id": "wrench", "name": "Разводным по двери", "type": "attack", "dmg": 12, "msg": "Механик лупит гаечным ключом"},
                    {"id": "spam_call", "name": "Дозвон из ямы", "type": "tax", "dmg": 9, "msg": "Механик трезвонит без конца (следующая карта +1 ОД!)"}
                ]
            }
        ],
        "moves": [
            {"id": "friends", "name": "Свалить к кентам", "type": "buff", "block": 16, "dmg": 14, "msg": "Егор прикрылся толпой пацанов у падика"},
            {"id": "control", "name": "Контроль по телефону", "type": "tax", "dmg": 15, "msg": "Егор звонит и капает на мозги (следующая карта +1 ОД!)"},
            {"id": "nostalgia", "name": "Давить на прошлое", "type": "drain", "dmg": 14, "heal": 10, "msg": "Егор вспоминает «самого первого» и отжирается"}
        ]
    },
    {
        "id": "denis",
        "stage": 4,
        "name": "Денис",
        "rating": 5,
        "subtitle": "5/10 · За компом: контроль и чипсы в запеканке",
        "max_hp": 182,
        "score_reward": 500,
        "avatar": "/game/assets/chars/denis.jpg",
        "intro": "«Я временно живу. И вообще, закрой рот и делай как я сказал».",
        "trait": "Отжимает вентилятор, портит еду чипсами и сидит в наушниках.",
        "creeps": [
            {
                "id": "creep_denis_1",
                "name": "Рак №1 (Тиммейт)",
                "subtitle": "Шестёрка 1/2 · Кибер-нытик с мида",
                "max_hp": 72,
                "score_reward": 160,
                "avatar": "/game/assets/chars/creep_denis_1.jpg",
                "intro": "«Не мешайте катку! Денис щас 1 в 9 тащит (0/12)!»",
                "trait": "Вечно фидит на миде, орёт в дискорд и вешает токсичный Яд (+3).",
                "moves": [
                    {"id": "discord_rage", "name": "Ор в дискорде", "type": "attack", "dmg": 15, "msg": "Рак №1 орёт в дешёвый микрофон на весь подъезд"},
                    {"id": "toxic_mid", "name": "Токсик на миде", "type": "poison", "dmg": 12, "poison": 3, "msg": "Рак №1 сливает катку и отравляет нервы (Яд +3)"}
                ]
            },
            {
                "id": "creep_denis_2",
                "name": "Рак №2 (Крошка чипсов)",
                "subtitle": "Шестёрка 2/2 · Клавиатурный жир",
                "max_hp": 80,
                "score_reward": 180,
                "avatar": "/game/assets/chars/creep_denis_2.jpg",
                "intro": "«Мы тут запеканку с Лейсом заточили, мыть посуду не будем!»",
                "trait": "Сыпет крошки чипсов в еду (Яд +3 и режет следующий хил Тани вдвое!) и прячется за монитором.",
                "moves": [
                    {"id": "crunch_mic", "name": "Хруст в микрофон", "type": "poison", "dmg": 13, "poison": 3, "msg": "Рак №2 крошит чипсы прямо в еду (лечение -50%!)"},
                    {"id": "af_guard", "name": "Щит из монитора", "type": "buff", "block": 14, "dmg": 13, "msg": "Рак №2 прячется за системником Дениса"}
                ]
            }
        ],
        "moves": [
            {"id": "chips", "name": "Чипсы в запеканке", "type": "poison", "dmg": 17, "poison": 4, "msg": "Денис насыпал ЧИПСОВ в запеканку! Яд и лечение режется вдвое!"},
            {"id": "fan", "name": "Забрать вентилятор", "type": "burn", "dmg": 16, "burn": 5, "block": 14, "msg": "Денис унёс вентилятор и закрылся! Духота пока есть броня!"},
            {"id": "boss_around", "name": "Указывать что делать", "type": "lock", "dmg": 19, "msg": "Денис включает режим душного контроля и блокирует карту!"},
            {"id": "room_hide", "name": "Обидеться в комнате", "type": "buff", "block": 22, "dmg": 15, "msg": "Денис закрылся с компом и накинул броню"}
        ]
    },
    {
        "id": "vlad1",
        "stage": 5,
        "name": "Влад",
        "rating": 8,
        "subtitle": "8/10 · Первый Влад: измена и расстояние",
        "max_hp": 235,
        "score_reward": 750,
        "avatar": "/game/assets/chars/vlad1.jpg",
        "intro": "«Да это просто знакомая, между нами километры, ты накручиваешь».",
        "trait": "Уходит в туман на расстоянии (-40% от прямых атак) и бьёт в спину.",
        "creeps": [
            {
                "id": "creep_vlad1_1",
                "name": "Фейк-подружка",
                "subtitle": "Шестёрка 1/2 · «Просто знакомая»",
                "max_hp": 88,
                "score_reward": 210,
                "avatar": "/game/assets/chars/creep_vlad1_1.jpg",
                "intro": "«Ой, мы с Владиком только по учёбе переписываемся!»",
                "trait": "Прячется в уклонении (-40% прямого урона) и травит ночными лайками (Яд +3).",
                "moves": [
                    {"id": "like_spam", "name": "Лайк в 2 ночи", "type": "poison", "dmg": 15, "poison": 3, "msg": "Фейк-подружка оставляет сердечки (Яд +3)"},
                    {"id": "blur_hide", "name": "Смазанный туман", "type": "evade", "block": 13, "dmg": 15, "msg": "Фейк-подружка скрывается в фильтре (уклонение!)"}
                ]
            },
            {
                "id": "creep_vlad1_2",
                "name": "Призрак Километров",
                "subtitle": "Шестёрка 2/2 · Вечный мороз",
                "max_hp": 96,
                "score_reward": 230,
                "avatar": "/game/assets/chars/creep_vlad1_2.jpg",
                "intro": "«Связь плохая, алло, не слышно, я перезвоню...»",
                "trait": "Сбрасывает звонки и может заморозить случайную карту в руке Тани на 1 ход.",
                "moves": [
                    {"id": "hangup", "name": "Сброс на 1-м гудке", "type": "attack", "dmg": 19, "msg": "Призрак сбрасывает звонок прямо в ухо"},
                    {"id": "chat_freeze", "name": "Игнор в мессенджере", "type": "lock", "dmg": 16, "msg": "Призрак морозится и блокирует случайную карту!"}
                ]
            }
        ],
        "moves": [
            {"id": "distance", "name": "Мороз на расстоянии", "type": "evade", "block": 20, "dmg": 23, "msg": "Влад сливается в оффлайн — по нему тяжелее попасть"},
            {"id": "cheat", "name": "Удар изменой", "type": "pierce", "dmg": 31, "msg": "Влад наносит подлый удар сквозь половину блока!"},
            {"id": "ghost", "name": "Сбросить звонок", "type": "attack_discard", "dmg": 24, "msg": "Влад звонит по видео, сбрасывает и удаляет историю"}
        ]
    },
    {
        "id": "tolya",
        "stage": 6,
        "name": "Толя",
        "rating": 8,
        "subtitle": "8/10 · Уебище: лазил в телефон, измены и слухи",
        "max_hp": 262,
        "score_reward": 950,
        "avatar": "/game/assets/chars/tolya.jpg",
        "intro": "«Я просто время посмотрел, а друзьям рассказал как есть».",
        "trait": "Шарит по телефону ночью (-1 карта в руке и хил) и травит слухами.",
        "creeps": [
            {
                "id": "creep_tolya_1",
                "name": "Бабка у подъезда",
                "subtitle": "Шестёрка 1/2 · Главная по сплетням",
                "max_hp": 100,
                "score_reward": 260,
                "avatar": "/game/assets/chars/creep_tolya_1.jpg",
                "intro": "«А вот Толик сказал мне по секрету, что...»",
                "trait": "Разносит слухи по двору — Таня получает +25% урона на 2 хода.",
                "moves": [
                    {"id": "whisper", "name": "Шёпот по району", "type": "vulnerable", "dmg": 17, "msg": "Бабка разносит толины слухи (Таня уязвимее +25%!)"},
                    {"id": "glare", "name": "Косой взгляд", "type": "attack", "dmg": 21, "msg": "Бабка тычет сумкой-тележкой по коленям"}
                ]
            },
            {
                "id": "creep_tolya_2",
                "name": "Шпион из контактов",
                "subtitle": "Шестёрка 2/2 · Крыса в ночном режиме",
                "max_hp": 108,
                "score_reward": 280,
                "avatar": "/game/assets/chars/creep_tolya_2.jpg",
                "intro": "«Экран разблокирован? Почитаем переписки в 3 ночи!»",
                "trait": "Лазит по галерее: сжигает 1 карту на следующий ход и сам лечится на +10 HP.",
                "moves": [
                    {"id": "gallery_spy", "name": "Пролистать галерею", "type": "steal_card", "dmg": 18, "msg": "Шпион лезет в фото и сжигает 1 карту на след. ход!"},
                    {"id": "chat_leak", "name": "Слив переписки", "type": "attack", "dmg": 22, "msg": "Шпион пересылает скрины друзьям во двор"}
                ]
            }
        ],
        "moves": [
            {"id": "phone_spy", "name": "Полез в телефон ночью", "type": "steal_card", "dmg": 26, "msg": "Толя роется в телефоне пока спишь — сжигает 1 карту на след. ход и лечится!"},
            {"id": "rumors", "name": "Пустить слухи", "type": "vulnerable", "dmg": 25, "msg": "Толя распускает сплетни по району — Таня уязвимее (+25% урона)!"},
            {"id": "cheat_rat", "name": "Крысиная измена", "type": "poison", "dmg": 27, "poison": 5, "msg": "Толя подло изменяет и травит нервы!"}
        ]
    },
    {
        "id": "vlad2",
        "stage": 7,
        "name": "Влад №2",
        "rating": 9,
        "subtitle": "9/10 · Бил, изменял · Бешеный тиран",
        "max_hp": 310,
        "score_reward": 1350,
        "avatar": "/game/assets/chars/vlad2.jpg",
        "intro": "«Ещё слово скажешь — пожалеешь».",
        "trait": "Ниже 50% HP срывает маску и впадает в звериную агрессию (+7 к атаке).",
        "creeps": [
            {
                "id": "creep_vlad2_1",
                "name": "Вышибала Влада",
                "subtitle": "Шестёрка 1/2 · Быдло на входе",
                "max_hp": 116,
                "score_reward": 320,
                "avatar": "/game/assets/chars/creep_vlad2_1.jpg",
                "intro": "«Куда собралась? Без спроса выходить нельзя!»",
                "trait": "Жирный шкаф в коридоре: закрывается Щитом +18 и мощно толкает.",
                "moves": [
                    {"id": "block_door", "name": "Перегородить проход", "type": "buff", "block": 18, "dmg": 19, "msg": "Вышибала встаёт шкафом в коридоре"},
                    {"id": "shove", "name": "Тычка в плечо", "type": "heavy", "dmg": 25, "msg": "Вышибала толкает со всей дури"}
                ]
            },
            {
                "id": "creep_vlad2_2",
                "name": "Сломанная Дверь",
                "subtitle": "Шестёрка 2/2 · Сорванные петли",
                "max_hp": 124,
                "score_reward": 340,
                "avatar": "/game/assets/chars/creep_vlad2_2.jpg",
                "intro": "«КРЯК! Дверь выбита — Влад №2 на подходе!»",
                "trait": "Бьёт двойным ударом с ноги и сбивает дыхание (+1 ОД к цене следующей карты).",
                "moves": [
                    {"id": "kick_door", "name": "Удар с ноги", "type": "multi", "hits": 2, "dmg": 12, "msg": "Сломанная Дверь бьёт двойным тараном!"},
                    {"id": "hall_threat", "name": "Угроза в подъезде", "type": "tax", "dmg": 21, "msg": "От грохота сбивается дыхание (+1 ОД к карте!)"}
                ]
            }
        ],
        "moves": [
            {"id": "beat", "name": "Поднять руку", "type": "heavy", "dmg": 37, "msg": "Влад №2 лезет с кулаками! Нужен крепкий блок или Рита!"},
            {"id": "betray2", "name": "Грязная измена", "type": "poison", "dmg": 29, "poison": 5, "msg": "Влад №2 снова изменяет — ярость зашкаливает!"},
            {"id": "crush", "name": "Давить на психику", "type": "tax", "dmg": 30, "msg": "Влад №2 давит угрозами и сбивает дыхание (+1 ОД)!"}
        ]
    },
    {
        "id": "nikita",
        "stage": 8,
        "name": "НИКИТА",
        "rating": 10,
        "subtitle": "10/10 · ТОТАЛЬНЫЙ УЕБОК (финал)",
        "max_hp": 405,
        "score_reward": 2400,
        "avatar": "/game/assets/chars/nikita.jpg",
        "intro": "«Вы когда-нибудь были на конференции Беко?» — главный мразь-босс.",
        "trait": "Бил, хуесосил, душил, изменял. Ниже 40% HP включает режим «Пиздеть меньше будет» (+8 АТК)!",
        "creeps": [
            {
                "id": "creep_nikita_1",
                "name": "Охрана Беко",
                "subtitle": "Шестёрка 1/2 · Секьюрити форума",
                "max_hp": 135,
                "score_reward": 400,
                "avatar": "/game/assets/chars/creep_nikita_1.jpg",
                "intro": "«Бейджик на конференцию Беко предъявите или на выход!»",
                "trait": "Держит щит +22 и пробивает половину брони Тани при вышибании из зала.",
                "moves": [
                    {"id": "badge_check", "name": "Проверка пропуска", "type": "buff", "block": 22, "dmg": 22, "msg": "Охрана Беко встаёт в турникет и держит щит"},
                    {"id": "kick_hall", "name": "Выкинуть из зала", "type": "pierce", "dmg": 27, "msg": "Охрана Беко пробивает сквозь половину брони!"}
                ]
            },
            {
                "id": "creep_nikita_2",
                "name": "Стенд Братвы",
                "subtitle": "Шестёрка 2/2 · Пиздёж на презентации",
                "max_hp": 146,
                "score_reward": 450,
                "avatar": "/game/assets/chars/creep_nikita_2.jpg",
                "intro": "«Посмотрите на наш слайд: Никита вообще ни в чём не виноват!»",
                "trait": "Вешает уязвимость (+25% урона по Тане) и может заблокировать случайную карту в руке.",
                "moves": [
                    {"id": "corp_lie", "name": "Корпоративная лапша", "type": "vulnerable", "dmg": 24, "msg": "Стенд пудрит мозги слайдами (+25% урона по Тане!)"},
                    {"id": "seal_exit", "name": "Замкнуть зал", "type": "lock", "dmg": 27, "msg": "Стенд блокирует выход и одну случайную карту!"}
                ]
            }
        ],
        "moves": [
            {"id": "insult", "name": "Хуесосить в уши", "type": "vulnerable", "dmg": 33, "msg": "Никита поливает грязью — мораль проседает (+25% урона)!"},
            {"id": "beat_hard", "name": "Пиздить без тормозов", "type": "heavy", "dmg": 39, "msg": "Никита бьёт в полную силу — держи блок!"},
            {"id": "choke", "name": "Попытка задушить!", "type": "choke", "dmg": 46, "msg": "КРИТИЧЕСКАЯ АТАКА! Никита душит (-1 ОД на ход), сбей или блокируй!"},
            {"id": "beko", "name": "Пиздёж на Беко + Измена", "type": "buff_cheat", "block": 32, "dmg": 29, "msg": "Никита врёт про конференцию Беко, прячется за щитом и бьёт сквозь полблока!"}
        ]
    }
]

# Сюжетная кампания: Пролог (разговор девочек), диалоги переходов к бывшим (1-8) и Эпилог
STORY = {
    "prologue": {
        "tag": "ПРОЛОГ · VHS·94",
        "title": "Сбор у Немировича 147",
        "lines": [
            {
                "speaker": "Таня",
                "role": "Бийская Закалка",
                "avatar": "/game/assets/chars/tanya.jpg",
                "text": "Девочки, это не учебная тревога. Все мои бывшие от 1/10 до 10/10 выстроились у подъезда и требуют реванш!"
            },
            {
                "speaker": "Лиза",
                "role": "Бессердечная черствая тварь",
                "avatar": "/game/assets/chars/liza.jpg",
                "text": "Ц. Я уже открыла табличку — плюсов там ноль, одни жирные минусы. Значит, раскладываем по порядку."
            },
            {
                "speaker": "Рита",
                "role": "Аристократка с битой",
                "avatar": "/game/assets/chars/rita.jpg",
                "text": "Карбонара на плите, бабушкина бита в руках. Сейчас покажем, кто тут главный у подъезда — вон Ваня 1/10 уже топает!"
            },
            {
                "speaker": "Ваня",
                "role": "1/10 · Вечно ругались",
                "avatar": "/game/assets/chars/vanya.jpg",
                "text": "Тань, ну я вообще не это имел в виду... Мы же можем спокойно поговорить, зачем сразу стул?!"
            },
            {
                "speaker": "Таня",
                "role": "Бийская Закалка",
                "avatar": "/game/assets/chars/tanya.jpg",
                "text": "Поговоришь с подъездом, Ваня. Девочки, разминаемся на нём!"
            }
        ]
    },
    "chapters": {
        "vanya": {
            "tag": "ГЛАВА 1/8 · 1/10",
            "title": "Разминка на Ване",
            "lines": [
                {
                    "speaker": "Ваня",
                    "role": "1/10 · Вечно ругались",
                    "avatar": "/game/assets/chars/vanya.jpg",
                    "text": "Тань, да я вообще не это имел в виду... Почему ты сразу достала стул из ПГВГВ?!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Спор ни о чём — в другой двор. Погнали разминаться!"
                }
            ]
        },
        "vova": {
            "tag": "ГЛАВА 2/8 · 3/10",
            "title": "Ваня улетел — вышел Вова!",
            "lines": [
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Минус один! Ваня 1/10 официально отправлен в архив — но смотри, у лавочки уже дёргается Вова 3/10."
                },
                {
                    "speaker": "Вова",
                    "role": "3/10 · Два толчка",
                    "avatar": "/game/assets/chars/vova.jpg",
                    "text": "А чё это вы на воздух так посмотрели?! И телефон покажи — кто там мимо подъезда дышит?!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "У тебя запала ровно на «два толчка», на третий ход сам выдохнешься. Следующий!"
                }
            ]
        },
        "egor": {
            "tag": "ГЛАВА 3/8 · 4/10",
            "title": "Вова сдулся — звонит Егор!",
            "lines": [
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Спринтер Вова закончился быстрее, чем сварились спагетти! Но у падика толпа из гаражей с Егором..."
                },
                {
                    "speaker": "Егор",
                    "role": "4/10 · Самый первый",
                    "avatar": "/game/assets/chars/egor.jpg",
                    "text": "Я самый первый, алло! Сижу с кентами в гаражах, а ты телефон не выпускай и отвечай с первого гудка!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Прикрылся пацанами в броню и капает на мозги? Сейчас я табличкой ему всю защиту спилю!"
                }
            ]
        },
        "denis": {
            "tag": "ГЛАВА 4/8 · 5/10",
            "title": "Экватор: Денис и вентилятор!",
            "lines": [
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Егора отправили обратно в гаражи. Дальше полпути — Денис! Он там в наушниках сидит и портит еду."
                },
                {
                    "speaker": "Денис",
                    "role": "5/10 · Временный жилец",
                    "avatar": "/game/assets/chars/denis.jpg",
                    "text": "Я тут временно живу! Вентилятор уношу к компу, в запеканку насыпал чипсов — и вообще закрой рот!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Будешь душнить за щитом и блокировать карты — сниму номера с твоей машины и заберу вентилятор обратно!"
                }
            ]
        },
        "vlad1": {
            "tag": "ГЛАВА 5/8 · 8/10",
            "title": "Выходим в 8/10: Первый Влад",
            "lines": [
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Победа над Денисом, воздух в квартире свежий! Но дальше начинается тяжёлая артиллерия — категория 8/10."
                },
                {
                    "speaker": "Влад",
                    "role": "8/10 · Дистанция",
                    "avatar": "/game/assets/chars/vlad1.jpg",
                    "text": "Да это просто знакомая, между нами километры — ты сама себе всё накрутила и устроила концерт!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Прячется в тумане дистанции от прямых ударов? Подключаем биту, бальзамы и «Факт» сквозь щиты!"
                }
            ]
        },
        "tolya": {
            "tag": "ГЛАВА 6/8 · 8/10",
            "title": "Второй из 8/10: Толя-крыса",
            "lines": [
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Первого Влада унесли. А вон в темноте Толя уже тянет лапы к твоему телефону!"
                },
                {
                    "speaker": "Толя",
                    "role": "8/10 · Ночной шпион",
                    "avatar": "/game/assets/chars/tolya.jpg",
                    "text": "Я ночью просто время посмотрел! А пацанам во дворе рассказал всё как было, без обид..."
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Ворует карты из руки и пускает слухи? За такое — стул из ПГВГВ и Метка Ботяры прямо в лоб!"
                }
            ]
        },
        "vlad2": {
            "tag": "ГЛАВА 7/8 · 9/10",
            "title": "Шаг до финала: Влад №2",
            "lines": [
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Толю раскатали! Остались двое самых отбитых — и вот выходит Влад №2 на 9/10. Девочки, держим Щит плотно!"
                },
                {
                    "speaker": "Влад №2",
                    "role": "9/10 · Бешеный тиран",
                    "avatar": "/game/assets/chars/vlad2.jpg",
                    "text": "Ещё одно слово скажешь — пожалеешь! Сейчас быстро покажу, кто здесь решает!"
                },
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "Ниже 50% HP он срывается в бешенство — самое время копить Ярость и бахнуть его с биты!"
                }
            ]
        },
        "nikita": {
            "tag": "ФИНАЛ 8/8 · 10/10",
            "title": "Главный мразь-босс: Никита",
            "lines": [
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Даже Влад №2 (9/10) повержен! На горизонте остался последний — 10/10, Никита собственной персоной."
                },
                {
                    "speaker": "Никита",
                    "role": "10/10 · Тотальный босс",
                    "avatar": "/game/assets/chars/nikita.jpg",
                    "text": "Вы вообще когда-нибудь были на конференции Беко?! Кому вы тут нужны — сейчас разберусь с вами!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Он маленький, ему ещё жить... Но за все удушающие и измены пощады сегодня не будет!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Пиздеть меньше будет! Закрываем историю на Немировича 147 — включаем «Бийский разнос»!"
                }
            ]
        }
    },
    "epilogue": {
        "tag": "ЭПИЛОГ · ПОБЕДА",
        "title": "На Немировича снова спокойно",
        "lines": [
            {
                "speaker": "Никита",
                "role": "10/10 · Опущен в историю",
                "avatar": "/game/assets/chars/nikita.jpg",
                "text": "Всё-всё, понял, ухожу... Про конференцию Беко больше никому ни слова!"
            },
            {
                "speaker": "Рита",
                "role": "Подруга на подхвате",
                "avatar": "/game/assets/chars/rita.jpg",
                "text": "Чипсы в мусорку, вентилятор на месте, карбонара разложена по тарелкам — отмечаем победу!"
            },
            {
                "speaker": "Таня",
                "role": "Бийская Закалка",
                "avatar": "/game/assets/chars/tanya.jpg",
                "text": "Все 8 бывших от 1/10 до 10/10 официально закрыты. В чате Дым'Ок и в Бийске снова порядок. Факт!"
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
        "body": "Подруги готовы! Раз в 5 ходов зови Лизу или Риту (0 ОД). После 3 применений подруги открывается её УЛЬТА на 1 раз!",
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


def get_client_game_config() -> dict:
    return {
        "hero": HERO_TANYA,
        "allies": ALLIES,
        "cards": CARDS,
        "bosses": BOSSES,
        "story": STORY,
        "tutorial": TUTORIAL_STEPS
    }
