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
        ]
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
        ]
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
        "copies": 2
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
        "copies": 2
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
        "copies": 2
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
        "copies": 1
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
        "copies": 1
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
        "copies": 1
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
        "copies": 1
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
        "copies": 1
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
        "copies": 1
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
        "copies": 1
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
        "copies": 1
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
        "copies": 1
    }
}

# 8 Боссов — строго по возрастанию шкалы уёбищности (1/10 -> 10/10)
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
        "max_hp": 115,
        "score_reward": 350,
        "avatar": "/game/assets/chars/egor.jpg",
        "intro": "«Я с пацанами в гаражах, сама сиди дома».",
        "trait": "Прячется за спинами друзей и давит контролем.",
        "moves": [
            {"id": "friends", "name": "Свалить к кентам", "type": "buff", "block": 14, "dmg": 12, "msg": "Егор прикрылся толпой пацанов у падика"},
            {"id": "control", "name": "Контроль по телефону", "type": "tax", "dmg": 14, "msg": "Егор звонит и капает на мозги (следующая карта +1 ОД!)"},
            {"id": "nostalgia", "name": "Давить на прошлое", "type": "drain", "dmg": 12, "heal": 9, "msg": "Егор вспоминает «самого первого» и отжирается"}
        ]
    },
    {
        "id": "denis",
        "stage": 4,
        "name": "Денис",
        "rating": 5,
        "subtitle": "5/10 · За компом: контроль и чипсы в запеканке",
        "max_hp": 145,
        "score_reward": 500,
        "avatar": "/game/assets/chars/denis.jpg",
        "intro": "«Я временно живу. И вообще, закрой рот и делай как я сказал».",
        "trait": "Отжимает вентилятор, портит еду чипсами и сидит в наушниках.",
        "moves": [
            {"id": "chips", "name": "Чипсы в запеканке", "type": "poison", "dmg": 13, "poison": 4, "msg": "Денис насыпал ЧИПСОВ в запеканку! Яд и лечение режется вдвое!"},
            {"id": "fan", "name": "Забрать вентилятор", "type": "burn", "dmg": 12, "burn": 5, "block": 10, "msg": "Денис унёс вентилятор и закрылся! Духота пока есть броня!"},
            {"id": "boss_around", "name": "Указывать что делать", "type": "lock", "dmg": 15, "msg": "Денис включает режим душного контроля и блокирует карту!"},
            {"id": "room_hide", "name": "Обидеться в комнате", "type": "buff", "block": 18, "dmg": 11, "msg": "Денис закрылся с компом и накинул броню"}
        ]
    },
    {
        "id": "vlad1",
        "stage": 5,
        "name": "Влад",
        "rating": 8,
        "subtitle": "8/10 · Первый Влад: измена и расстояние",
        "max_hp": 185,
        "score_reward": 750,
        "avatar": "/game/assets/chars/vlad1.jpg",
        "intro": "«Да это просто знакомая, между нами километры, ты накручиваешь».",
        "trait": "Уходит в туман на расстоянии (-40% от прямых атак) и бьёт в спину.",
        "moves": [
            {"id": "distance", "name": "Мороз на расстоянии", "type": "evade", "block": 16, "dmg": 18, "msg": "Влад сливается в оффлайн — по нему тяжелее попасть"},
            {"id": "cheat", "name": "Удар изменой", "type": "pierce", "dmg": 24, "msg": "Влад наносит подлый удар сквозь половину блока!"},
            {"id": "ghost", "name": "Сбросить звонок", "type": "attack_discard", "dmg": 19, "msg": "Влад звонит по видео, сбрасывает и удаляет историю"}
        ]
    },
    {
        "id": "tolya",
        "stage": 6,
        "name": "Толя",
        "rating": 8,
        "subtitle": "8/10 · Уебище: лазил в телефон, измены и слухи",
        "max_hp": 205,
        "score_reward": 950,
        "avatar": "/game/assets/chars/tolya.jpg",
        "intro": "«Я просто время посмотрел, а друзьям рассказал как есть».",
        "trait": "Шарит по телефону ночью (-1 карта в руке и хил) и травит слухами.",
        "moves": [
            {"id": "phone_spy", "name": "Полез в телефон ночью", "type": "steal_card", "dmg": 20, "msg": "Толя роется в телефоне пока спишь — сжигает 1 карту на след. ход и лечится!"},
            {"id": "rumors", "name": "Пустить слухи", "type": "vulnerable", "dmg": 19, "msg": "Толя распускает сплетни по району — Таня уязвимее (+25% урона)!"},
            {"id": "cheat_rat", "name": "Крысиная измена", "type": "poison", "dmg": 21, "poison": 5, "msg": "Толя подло изменяет и травит нервы!"}
        ]
    },
    {
        "id": "vlad2",
        "stage": 7,
        "name": "Влад №2",
        "rating": 9,
        "subtitle": "9/10 · Бил, изменял · Бешеный тиран",
        "max_hp": 245,
        "score_reward": 1350,
        "avatar": "/game/assets/chars/vlad2.jpg",
        "intro": "«Ещё слово скажешь — пожалеешь».",
        "trait": "Ниже 50% HP срывает маску и впадает в звериную агрессию (+7 к атаке).",
        "moves": [
            {"id": "beat", "name": "Поднять руку", "type": "heavy", "dmg": 29, "msg": "Влад №2 лезет с кулаками! Нужен крепкий блок или Рита!"},
            {"id": "betray2", "name": "Грязная измена", "type": "poison", "dmg": 22, "poison": 5, "msg": "Влад №2 снова изменяет — ярость зашкаливает!"},
            {"id": "crush", "name": "Давить на психику", "type": "tax", "dmg": 23, "msg": "Влад №2 давит угрозами и сбивает дыхание (+1 ОД)!"}
        ]
    },
    {
        "id": "nikita",
        "stage": 8,
        "name": "НИКИТА",
        "rating": 10,
        "subtitle": "10/10 · ТОТАЛЬНЫЙ УЕБОК (финал)",
        "max_hp": 310,
        "score_reward": 2400,
        "avatar": "/game/assets/chars/nikita.jpg",
        "intro": "«Вы когда-нибудь были на конференции Беко?» — главный мразь-босс.",
        "trait": "Бил, хуесосил, душил, изменял. Ниже 40% HP включает режим «Пиздеть меньше будет» (+8 АТК)!",
        "moves": [
            {"id": "insult", "name": "Хуесосить в уши", "type": "vulnerable", "dmg": 25, "msg": "Никита поливает грязью — мораль проседает (+25% урона)!"},
            {"id": "beat_hard", "name": "Пиздить без тормозов", "type": "heavy", "dmg": 31, "msg": "Никита бьёт в полную силу — держи блок!"},
            {"id": "choke", "name": "Попытка задушить!", "type": "choke", "dmg": 38, "msg": "КРИТИЧЕСКАЯ АТАКА! Никита душит (-1 ОД на ход), сбей или блокируй!"},
            {"id": "beko", "name": "Пиздёж на Беко + Измена", "type": "buff_cheat", "block": 26, "dmg": 22, "msg": "Никита врёт про конференцию Беко, прячется за щитом и бьёт сквозь полблока!"}
        ]
    }
]

# Сюжетная кампания: Пролог, предбоевые сценки с бывшими (1-8) и Эпилог
STORY = {
    "prologue": {
        "tag": "ПРОЛОГ · VHS·94",
        "title": "Сходка у Немировича 147",
        "lines": [
            {
                "speaker": "Таня",
                "role": "Бийская Закалка",
                "avatar": "/game/assets/chars/tanya.jpg",
                "text": "Девочки, это не учебная тревога. Все бывшие от Вани (1/10) до Никиты (10/10) собрались у подъезда и требуют реванш."
            },
            {
                "speaker": "Лиза",
                "role": "Бессердечная черствая тварь",
                "avatar": "/game/assets/chars/liza.jpg",
                "text": "Ц. Табличка с минусами уже открыта. Плюсов там ровно ноль — значит, сразу вычеркиваем каждого."
            },
            {
                "speaker": "Рита",
                "role": "Аристократка с битой",
                "avatar": "/game/assets/chars/rita.jpg",
                "text": "Карбонара на плите, бабушкина бита в руках. Выносим мусор строго по шкале от 1/10 до 10/10!"
            }
        ]
    },
    "chapters": {
        "vanya": {
            "tag": "ГЛАВА 1/8 · 1/10",
            "title": "Разминка у падика",
            "lines": [
                {
                    "speaker": "Ваня",
                    "role": "1/10 · Вечно ругались",
                    "avatar": "/game/assets/chars/vanya.jpg",
                    "text": "Тань, да я вообще не это имел в виду... Почему ты опять всё в штыки воспринимаешь?!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Спор ни о чём — это в другой двор. Разминаемся на тебе, Ваня: иди в пень!"
                }
            ]
        },
        "vova": {
            "tag": "ГЛАВА 2/8 · 3/10",
            "title": "Ревность к сквозняку",
            "lines": [
                {
                    "speaker": "Вова",
                    "role": "3/10 · Два толчка",
                    "avatar": "/game/assets/chars/vova.jpg",
                    "text": "А чё это ты сейчас на воздух так посмотрела?! И телефон покажи — кто там в воздухе дышит?!"
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "У тебя ровно два толчка запала, а на третий ход сам сдуешься. Держи стул из ПГВГВ!"
                }
            ]
        },
        "egor": {
            "tag": "ГЛАВА 3/8 · 4/10",
            "title": "Гаражные пацаны",
            "lines": [
                {
                    "speaker": "Егор",
                    "role": "4/10 · Самый первый",
                    "avatar": "/game/assets/chars/egor.jpg",
                    "text": "Сама дома сиди, я с кентами в гаражах. И трубку бери сразу, когда звоню!"
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Прячется за спинами пацанов и капает на мозги? Сейчас я табличкой ему всю броню обнулю."
                }
            ]
        },
        "denis": {
            "tag": "ГЛАВА 4/8 · 5/10",
            "title": "Война за вентилятор",
            "lines": [
                {
                    "speaker": "Денис",
                    "role": "5/10 · Временный жилец",
                    "avatar": "/game/assets/chars/denis.jpg",
                    "text": "Я здесь временно живу! Вентилятор забираю в комнату за комп, а в запеканку уже насыпал чипсов."
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Вентилятор вернём, броню собьём, а номера с твоей машины я прямо сейчас откручу!"
                }
            ]
        },
        "vlad1": {
            "tag": "ГЛАВА 5/8 · 8/10",
            "title": "Мороз на километрах",
            "lines": [
                {
                    "speaker": "Влад",
                    "role": "8/10 · Дистанция",
                    "avatar": "/game/assets/chars/vlad1.jpg",
                    "text": "Да это просто знакомая, между нами километры — ты сама себе всё накрутила и устроила драму."
                },
                {
                    "speaker": "Рита",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/rita.jpg",
                    "text": "От прямых атак он прячется в тумане, зато моя бита и бальзамы достают сквозь любые километры!"
                }
            ]
        },
        "tolya": {
            "tag": "ГЛАВА 6/8 · 8/10",
            "title": "Ночной шмон и слухи",
            "lines": [
                {
                    "speaker": "Толя",
                    "role": "8/10 · Крысиные сплетни",
                    "avatar": "/game/assets/chars/tolya.jpg",
                    "text": "Я ночью просто время в твоём телефоне глянул! А друзьям рассказал только то, что сам видел."
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Ворует карты из руки и разносит сплетни? За такое лечишься битой и Меткой Ботяры в лоб!"
                }
            ]
        },
        "vlad2": {
            "tag": "ГЛАВА 7/8 · 9/10",
            "title": "Предфинальный тиран",
            "lines": [
                {
                    "speaker": "Влад №2",
                    "role": "9/10 · Бешеный тиран",
                    "avatar": "/game/assets/chars/vlad2.jpg",
                    "text": "Ещё слово скажешь — пожалеешь. Сейчас увидишь, что бывает, когда мне перечат."
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Ниже половины HP он звереет. Набираем Щит заранее и копим Ярость на «Бийский разнос»!"
                }
            ]
        },
        "nikita": {
            "tag": "ФИНАЛ 8/8 · 10/10",
            "title": "Конференция Беко",
            "lines": [
                {
                    "speaker": "Никита",
                    "role": "10/10 · Тотальный босс",
                    "avatar": "/game/assets/chars/nikita.jpg",
                    "text": "Вы вообще когда-нибудь были на конференции Беко?! Сейчас быстро объясню, кто тут главный."
                },
                {
                    "speaker": "Лиза",
                    "role": "Подруга на подхвате",
                    "avatar": "/game/assets/chars/liza.jpg",
                    "text": "Он маленький, ему ещё жить... Но за все выкрутасы пощады не будет."
                },
                {
                    "speaker": "Таня",
                    "role": "Бийская Закалка",
                    "avatar": "/game/assets/chars/tanya.jpg",
                    "text": "Пиздеть меньше будет! Ловим удушающий в щит и добиваем главным Бийским разносом!"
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
                "text": "Всё-всё, понял, ухожу... Про Беко больше никому ни слова!"
            },
            {
                "speaker": "Рита",
                "role": "Подруга на подхвате",
                "avatar": "/game/assets/chars/rita.jpg",
                "text": "Чипсы в мусорку, вентилятор на месте, карбонара разложена по тарелкам!"
            },
            {
                "speaker": "Таня",
                "role": "Бийская Закалка",
                "avatar": "/game/assets/chars/tanya.jpg",
                "text": "Все 8 бывших от 1/10 до 10/10 официально закрыты. В чате Дым'Ок и в Бийске наведён порядок. Факт!"
            }
        ]
    }
}

TUTORIAL_STEPS = [
    {
        "id": "cards_energy",
        "target_id": "hand-cards",
        "pos": "top",
        "title": "1. КАРТЫ И ЭНЕРГИЯ (ОД)",
        "icons": [
            {"icon": "energy", "label": "3 ОД за ход"},
            {"icon": "sword", "label": "Атака"},
            {"icon": "shield", "label": "Защита"}
        ],
        "body": "Каждый ход Таня получает 3 ОД (Энергии) и добирает карты. Цена карты написана в её правом верхнем углу. Когда энергия закончилась — жми «КОНЕЦ ХОДА».",
        "tip": "Один тап по карте откроет полное описание внизу. Второй тап (или кнопка «СЫГРАТЬ») — сразу применяет карту!"
    },
    {
        "id": "boss_intent",
        "target_id": "boss-zone",
        "pos": "bottom",
        "title": "2. НАМЕРЕНИЕ ВРАГА И ЩИТ",
        "icons": [
            {"icon": "sword", "label": "Атака босса"},
            {"icon": "shield", "label": "Твой щит"},
            {"icon": "hp", "label": "Выдержка"}
        ],
        "body": "Красная полоса под HP бывшего заранее показывает его удар на конец этого хода. Выставляй Щит, чтобы заблокировать урон и не тратить драгоценные HP!",
        "tip": "Щит держится только 1 ход (до начала твоего следующего хода) — не перебирай лишнего, если враг ОГЛУШЁН."
    },
    {
        "id": "allies",
        "target_id": "allies-col",
        "pos": "bottom",
        "title": "3. ЛИЗА И РИТА НА ПОДХВАТЕ",
        "icons": [
            {"avatar": "/game/assets/chars/liza.jpg", "label": "Лиза (КД 5)"},
            {"avatar": "/game/assets/chars/rita.jpg", "label": "Рита (КД 5)"}
        ],
        "body": "Раз в 5 ходов вызывай подруг — они не тратят Энергию! Лиза снимает броню/усиления босса и даёт Отражение. Рита лечит +18 HP карбонарой или бьёт битой сквозь щит.",
        "tip": "Если HP Тани упадёт ниже 26 — Лиза один раз за бой запаникует и сама даст +12 HP и +1 ОД!"
    },
    {
        "id": "ult",
        "target_id": "hero-stats-box",
        "pos": "bottom",
        "title": "4. ЯРОСТЬ БИЙСКА И УЛЬТА",
        "icons": [
            {"icon": "rage", "label": "100% Ярости"},
            {"icon": "shield", "label": "+12 Щита"}
        ],
        "body": "Получая урон или играя карты, Таня копит Ярость Бийска. На 100% загорится «УЛЬТА!» — «БИЙСКИЙ РАЗНОС» бьёт 28 (38 по 8-10/10!) сквозь броню, даёт +12 Щита и СТАН!",
        "tip": "Нажми «УЛЬТА ?» или на саму полосу Ярости в любой момент, чтобы посмотреть описание и урон ульты."
    },
    {
        "id": "statuses",
        "target_id": "battle-log",
        "pos": "bottom",
        "title": "5. ЯД, МЕТКА И ЗАМОК",
        "icons": [
            {"icon": "poison", "label": "Яд"},
            {"icon": "poop", "label": "Метка +35%"},
            {"icon": "lock", "label": "Замок"}
        ],
        "body": "Все эффекты видны значками под портретами. Яд тикает каждый ход, Метка Ботяры увеличивает урон по врагу на +35%, а Денис может повесить Замок на случайную карту.",
        "tip": "«Железный похуизм» и «Домашняя карбонара» полностью очищают Таню от яда, духоты, слухов и чипсов."
    },
    {
        "id": "progression",
        "target_id": None,
        "pos": "center",
        "title": "6. ПОДГОНЫ И ПУТЬ ДО 10/10",
        "icons": [
            {"icon": "poop", "label": "8 бывших"},
            {"icon": "trophy", "label": "Топ чата"}
        ],
        "body": "После каждой победы выбирай новую карту в колоду или +18 HP на кухне у Риты. Чем быстрее и здоровее побеждаешь бывшего — тем выше твой счёт в таблице чата!",
        "tip": "Против Влада (8/10) и Никиты (10/10) особенно ценны пробивающие карты («Факт», бита Риты) и Ульта."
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
