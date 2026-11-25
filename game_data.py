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


# --- Конфиг персонажей и карт (90-е, чат Дым'Ок + реальные истории) ---

HERO_TANYA = {
    "id": "tanya",
    "name": "Таня",
    "title": "Бийская Закалка · Немировича 147",
    "max_hp": 100,
    "energy_per_turn": 3,
    "avatar": "/game/assets/chars/tanya.jpg",
    "quote": "Иди в пень. Факт."
}

ALLIES = {
    "liza": {
        "id": "liza",
        "name": "Лиза",
        "title": "Бессердечная черствая тварь",
        "avatar": "/game/assets/chars/liza.jpg",
        "cooldown": 3,
        "quote": "Ц. А минусы будут? 😐",
        "skills": [
            {
                "id": "liza_shield",
                "name": "Черствая тварь",
                "desc": "+18 Брони, Отражение 50% урона на 2 хода и 10 урона язвой",
                "art": "/game/assets/cards/card_liza_shield.jpg"
            },
            {
                "id": "liza_table",
                "name": "Где табличка?!",
                "desc": "Снимает все баффы босса, 12 урона и -30% урона врага на 2 хода",
                "art": "/game/assets/cards/card_liza_table.jpg"
            }
        ]
    },
    "rita": {
        "id": "rita",
        "name": "Рита",
        "title": "Аристократка с битой от бабушки",
        "avatar": "/game/assets/chars/rita.jpg",
        "cooldown": 3,
        "quote": "Бабушка сказала: бита лишней не будет 🐥",
        "skills": [
            {
                "id": "rita_bat",
                "name": "Бита от бабушки",
                "desc": "22 урона (36 по уебкам 8-10/10!), пробивает броню и снижает атаку врага на 25%",
                "art": "/game/assets/cards/card_bat.jpg"
            },
            {
                "id": "rita_carbonara",
                "name": "Домашняя карбонара",
                "desc": "Лечит +26 HP (спасает от гастрита) и снимает все дебаффы",
                "art": "/game/assets/cards/card_carbonara.jpg"
            }
        ]
    }
}

# Базовая колода и карты наград
CARDS = {
    "chair_pgvgv": {
        "id": "chair_pgvgv",
        "name": "Стул из ПГВГВ",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_chair.jpg",
        "desc": "20 урона. Шанс 45% оглушить бывшего на 1 ход.",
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
        "desc": "9 урона, +10 Брони и снимает с врага Ярость/Усиление.",
        "flavor": "Коронный бийский приговор любому нытью.",
        "starter": True,
        "copies": 3
    },
    "fact": {
        "id": "fact",
        "name": "Факт",
        "cost": 0,
        "type": "attack",
        "art": "/game/assets/cards/card_fact.jpg",
        "desc": "8 урона сквозь броню. Если у врага ≤50% HP: +1 Энергия.",
        "flavor": "Коротко, сухо и не поспоришь.",
        "starter": True,
        "copies": 2
    },
    "tarelochnitsa": {
        "id": "tarelochnitsa",
        "name": "Я тарелочница",
        "cost": 1,
        "type": "debuff",
        "art": "/game/assets/cards/card_plates.jpg",
        "desc": "Враг слабеет на 45% на 2 хода и теряет 6 HP от жадности.",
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
        "desc": "Крадёт всю броню врага себе, сбивает его атаку и бьёт на 12.",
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
        "desc": "Вешает 6 стаков Яда (бывший теряет HP каждый ход).",
        "flavor": "«Забыла у бывшего со словами: жопу будешь мазать...»",
        "starter": True,
        "copies": 1
    },
    "true_crime": {
        "id": "true_crime",
        "name": "Тру-крайм на ночь",
        "cost": 1,
        "type": "heal",
        "art": "/game/assets/cards/card_truecrime.jpg",
        "desc": "+14 HP Выдержки, +7 Брони и +18% Ярости Бийска.",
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
        "desc": "+12 Брони, +10 HP и добор 2 карт. План 22к выполнен!",
        "flavor": "«Вместо Игнайта попробуй Инфлейв»",
        "starter": False,
        "copies": 1
    },
    "threat_contract": {
        "id": "threat_contract",
        "name": "Угроза по контракту",
        "cost": 2,
        "type": "attack",
        "art": "/game/assets/cards/card_knife.jpg",
        "desc": "14 + (2 × рейтинг уёбищности босса) урона! По Никите — 34!",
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
        "desc": "16 урона, себе -4 HP, но +2 Энергии и +30% Ярости!",
        "flavor": "«Губу разъебала, зато весело было ХАХАХА»",
        "starter": False,
        "copies": 1
    },
    "poop_stamp": {
        "id": "poop_stamp",
        "name": "Метка Ботяры 💩",
        "cost": 0,
        "type": "debuff",
        "art": "/game/assets/cards/card_poop.jpg",
        "desc": "Ставит 💩: враг получает +35% урона на 2 хода + добор 1 карты.",
        "flavor": "Фирменная авто-какашка от @Ga4iGnida_bot.",
        "starter": False,
        "copies": 1
    },
    "pohui": {
        "id": "pohui",
        "name": "Железный похуизм",
        "cost": 1,
        "type": "defense",
        "art": "/game/assets/cards/card_pen.jpg",
        "desc": "+22 Брони, снимает все дебаффы и +1 карту.",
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
        "max_hp": 55,
        "score_reward": 150,
        "avatar": "/game/assets/chars/vanya.jpg",
        "intro": "«Да я вообще не это имел в виду...» — разминка у подъезда.",
        "trait": "Ссоры на пустом месте, но без грязи.",
        "moves": [
            {"id": "argue", "name": "Спор ни о чём", "type": "attack", "dmg": 7, "msg": "Ваня заводит шарманку на пустом месте"},
            {"id": "slam", "name": "Хлопнуть дверью", "type": "attack_self", "dmg": 10, "self_dmg": 3, "msg": "Ваня хлопнул дверью и сам поймал косяк"},
            {"id": "sulk", "name": "Надуться в углу", "type": "buff", "block": 8, "dmg": 4, "msg": "Ваня обиделся и встал в защиту"}
        ]
    },
    {
        "id": "vova",
        "stage": 2,
        "name": "Вова",
        "rating": 3,
        "subtitle": "3/10 · Два толчка, контроль и ревность к воздуху",
        "max_hp": 78,
        "score_reward": 250,
        "avatar": "/game/assets/chars/vova.jpg",
        "intro": "«А чё это ты на воздух так посмотрела?!» — нервный спринтер.",
        "trait": "Бьёт серией «Два толчка» первые 2 хода, но на 3-й ход выдыхается.",
        "moves": [
            {"id": "two_pushes", "name": "Два толчка!", "type": "multi", "hits": 2, "dmg": 6, "msg": "Вова спешно выдает «два толчка»!"},
            {"id": "air_jealous", "name": "Ревность к воздуху", "type": "buff_atk", "dmg": 7, "atk_up": 3, "msg": "Вова приревновал тебя к сквозняку!"},
            {"id": "psycho", "name": "Псих из-за хуйни", "type": "attack_discard", "dmg": 9, "msg": "Вова взбесился из-за мелочи и сбил настрой"}
        ]
    },
    {
        "id": "egor",
        "stage": 3,
        "name": "Егор",
        "rating": 4,
        "subtitle": "4/10 · Самый первый · Друзья, ругань и контроль",
        "max_hp": 94,
        "score_reward": 350,
        "avatar": "/game/assets/chars/egor.jpg",
        "intro": "«Я с пацанами в гаражах, сама сиди дома».",
        "trait": "Прячется за спинами друзей и давит контролем.",
        "moves": [
            {"id": "friends", "name": "Свалить к кентам", "type": "buff", "block": 12, "dmg": 6, "msg": "Егор прикрылся толпой пацанов у падика"},
            {"id": "control", "name": "Контроль по телефону", "type": "tax", "dmg": 9, "msg": "Егор звонит и капает на мозги (дорожает следующая карта!)"},
            {"id": "nostalgia", "name": "Давить на прошлое", "type": "drain", "dmg": 8, "heal": 7, "msg": "Егор вспоминает «самого первого» и отжирается"}
        ]
    },
    {
        "id": "denis",
        "stage": 4,
        "name": "Денис",
        "rating": 5,
        "subtitle": "5/10 · За компом: контроль и чипсы в запеканке",
        "max_hp": 115,
        "score_reward": 500,
        "avatar": "/game/assets/chars/denis.jpg",
        "intro": "«Я временно живу. И вообще, закрой рот и делай как я сказал».",
        "trait": "Отжимает вентилятор, портит еду чипсами и сидит в наушниках.",
        "moves": [
            {"id": "chips", "name": "Чипсы в запеканке", "type": "poison", "dmg": 8, "poison": 4, "msg": "Денис насыпал ЧИПСОВ в запеканку! Отвращение и яд!"},
            {"id": "fan", "name": "Забрать вентилятор", "type": "burn", "dmg": 7, "burn": 4, "msg": "Денис унёс вентилятор — на точке духота!"},
            {"id": "boss_around", "name": "Указывать что делать", "type": "lock", "dmg": 11, "msg": "Денис включает режим душного контроля!"},
            {"id": "room_hide", "name": "Обидеться в комнате", "type": "buff", "block": 18, "dmg": 5, "msg": "Денис закрылся с компом и накинул броню"}
        ]
    },
    {
        "id": "vlad1",
        "stage": 5,
        "name": "Влад",
        "rating": 8,
        "subtitle": "8/10 · Первый Влад: измена и расстояние",
        "max_hp": 138,
        "score_reward": 750,
        "avatar": "/game/assets/chars/vlad1.jpg",
        "intro": "«Да это просто знакомая, между нами километры, ты накручиваешь».",
        "trait": "Уходит в туман на расстоянии (уклоняется от части урона) и бьёт в спину.",
        "moves": [
            {"id": "distance", "name": "Мороз на расстоянии", "type": "evade", "block": 14, "dmg": 8, "msg": "Влад сливается в оффлайн — по нему тяжелее попасть"},
            {"id": "cheat", "name": "Удар изменой", "type": "pierce", "dmg": 15, "msg": "Влад наносит подлый удар сквозь половину блока!"},
            {"id": "ghost", "name": "Сбросить звонок", "type": "attack_discard", "dmg": 11, "msg": "Влад звонит по видео, сбрасывает и удаляет историю"}
        ]
    },
    {
        "id": "tolya",
        "stage": 6,
        "name": "Толя",
        "rating": 8,
        "subtitle": "8/10 · Уебище: лазил в телефон, измены и слухи",
        "max_hp": 152,
        "score_reward": 950,
        "avatar": "/game/assets/chars/tolya.jpg",
        "intro": "«Я просто время посмотрел, а друзьям рассказал как есть».",
        "trait": "Шарит по телефону ночью и травит слухами после расставания.",
        "moves": [
            {"id": "phone_spy", "name": "Полез в телефон ночью", "type": "steal_card", "dmg": 11, "msg": "Толя роется в твоём телефоне пока спишь — сжигает карту и лечится!"},
            {"id": "rumors", "name": "Пустить слухи", "type": "vulnerable", "dmg": 10, "msg": "Толя распускает сплетни по району — Таня уязвимее!"},
            {"id": "cheat_rat", "name": "Крысиная измена", "type": "poison", "dmg": 14, "poison": 4, "msg": "Толя подло изменяет и травит нервы!"}
        ]
    },
    {
        "id": "vlad2",
        "stage": 7,
        "name": "Влад №2",
        "rating": 9,
        "subtitle": "9/10 · Бил, изменял · Бешеный тиран",
        "max_hp": 178,
        "score_reward": 1300,
        "avatar": "/game/assets/chars/vlad2.jpg",
        "intro": "«Ещё слово скажешь — пожалеешь».",
        "trait": "Снаружи маскируется, ниже 50% HP впадает в звериную агрессию.",
        "moves": [
            {"id": "beat", "name": "Поднять руку", "type": "heavy", "dmg": 20, "msg": "Влад №2 лезет с кулаками! Нужен крепкий блок или Рита!"},
            {"id": "betray2", "name": "Грязная измена", "type": "poison", "dmg": 14, "poison": 5, "msg": "Влад №2 снова изменяет — ярость зашкаливает!"},
            {"id": "crush", "name": "Давить на психику", "type": "tax", "dmg": 15, "msg": "Влад №2 давит угрозами и сбивает дыхание!"}
        ]
    },
    {
        "id": "nikita",
        "stage": 8,
        "name": "НИКИТА",
        "rating": 10,
        "subtitle": "10/10 · ТОТАЛЬНЫЙ УЕБОК (финал)",
        "max_hp": 225,
        "score_reward": 2200,
        "avatar": "/game/assets/chars/nikita.jpg",
        "intro": "«Вы когда-нибудь были на конференции Беко?» — главный мразь-босс.",
        "trait": "Бил, хуесосил, чуть не задушил, изменял. На 40% HP включает режим «Пиздеть меньше будет»!",
        "moves": [
            {"id": "insult", "name": "Хуесосить в уши", "type": "vulnerable", "dmg": 14, "msg": "Никита поливает грязью — мораль проседает!"},
            {"id": "beat_hard", "name": "Пиздить без тормозов", "type": "heavy", "dmg": 21, "msg": "Никита бьёт в полную силу — держи блок!"},
            {"id": "choke", "name": "Попытка задушить!", "type": "choke", "dmg": 26, "msg": "⚠️ КРИТИЧЕСКАЯ АТАКА! Никита душит (-1 ОД на ход), сбей или блокируй!"},
            {"id": "beko", "name": "Пиздёж на Беко + Измена", "type": "buff_cheat", "block": 24, "dmg": 13, "msg": "Никита врёт про конференцию Беко, прячется за щитом и изменяет!"}
        ]
    }
]


def get_client_game_config() -> dict:
    return {
        "hero": HERO_TANYA,
        "allies": ALLIES,
        "cards": CARDS,
        "bosses": BOSSES
    }
