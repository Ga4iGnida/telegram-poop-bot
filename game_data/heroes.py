# 6 Playable Main Heroes (passives, ults, unique cards) + 6 Allies (4 skills + 1 team ult, Lv 1..10)

MAX_ALLY_LEVEL = 10
_ALLY_XP_REQ = [30, 50, 80, 120, 170, 230, 300, 390, 500]


def ally_xp_to_next(level: int) -> int:
    if level >= MAX_ALLY_LEVEL:
        return 0
    return _ALLY_XP_REQ[max(0, min(len(_ALLY_XP_REQ) - 1, int(level) - 1))]


def _u_card(cid, name, cost, ctype, short_desc, desc, flavor, effect, cooldown=0):
    return {
        "id": cid,
        "name": name,
        "cost": cost,
        "type": ctype,
        "rarity": "unique",
        "cooldown": cooldown,
        "art": f"/game/assets/cards/card_{cid}.png",
        "short_desc": short_desc,
        "desc": desc,
        "flavor": flavor,
        "levels": [{**effect, "short_desc": short_desc, "desc": desc}],
    }


HEROES = {
    "tanya": {
        "id": "tanya",
        "name": "Таня",
        "title": "Бийская Закалка · Немировича 147",
        "max_hp": 84,
        "energy_per_turn": 3,
        "avatar": "/game/assets/chars/tanya.jpg",
        "quote": "Иди в пень. Факт.",
        "passive": {
            "id": "tanya_fury_150",
            "name": "150 см Ярости",
            "desc": "Атака, которая пробила Щит или ударила Критом, даёт +6% Ярости.",
        },
        "ult": {
            "name": "БИЙСКИЙ РАЗНОС: 4 УДАРА СТУЛОМ",
            "hits": 4,
            "dmg": 9,
            "dmg_high": 9,
            "block": 0,
            "effect_chance": 0.33,
            "desc": "4 нарастающих удара стулом по 9/12/15/18 урона сквозь Щит. Каждый удар с шансом 33% вешает один случайный эффект: Стан на 1 ход, Ожог 4, Уязвимость на 2 х. или Раскол Щита (Щит врага ÷2, АТК −3, максимум −4).",
            "flavor": "При 100% Ярости Бийска в ход идёт проверенный стул из ПГВГВ.",
        },
        "unique_cards": [
            _u_card(
                "u_tanya_chair", "Стул ПГВГВ (Коронный)", 2, "attack",
                "15 урона · 100% крит по голому", "15 урона и +12% Ярости. Если у врага 0 Щита — 100% КРИТ!",
                "Любимый аргумент с Немировича 147.", {"dmg": 15, "crit_if_no_shield": 1, "rage": 12},
            ),
            _u_card(
                "u_tanya_cutlets", "Котлетки с пивком", 1, "support",
                "+8 HP · +8 щит · +15% Ярость", "+8 HP, +8 Щита и +15% Ярости.",
                "После смены — самое то.", {"heal": 8, "block": 8, "rage": 15}, cooldown=3,
            ),
        ],
    },
    "rita": {
        "id": "rita",
        "name": "Рита",
        "title": "Аристократка · Немировича 156",
        "max_hp": 82,
        "energy_per_turn": 3,
        "avatar": "/game/assets/chars/rita.jpg",
        "quote": "Бабушка сказала: бита лишней не будет!",
        "passive": {
            "id": "rita_dark_vamp",
            "name": "Дарк-романтизм",
            "desc": "Атаки по врагам с любым дебаффом лечат Риту на +2 HP.",
        },
        "ult": {
            "name": "РИТА-СТРАПОННЕССА",
            "stun": 1,
            "steal_shield": 1,
            "steal_atk": 1,
            "comp_pct": 0.15,
            "comp_turns": 2,
            "art": "/game/assets/chars/rita_straponessa.jpg?v=5",
            "desc": "Доминирование: Стан на 1 ход, забирает ВЕСЬ оставшийся Щит врага и всё усиление АТК, перенося его на ГГ до конца боя. Если у врага нет ни Щита, ни баффа АТК — компенсация +15% урона на 2 хода.",
            "flavor": "Та самая секретная вещь из чемодана.",
        },
        "unique_cards": [
            _u_card(
                "u_rita_novel", "Дарк-роман на смене", 1, "attack",
                "9 урона · Вампиризм · +1к", "9 урона, лечит 5 HP и добирает 1 карту.",
                "Спокойное чтение на Немировича 156.", {"dmg": 9, "heal": 5, "draw": 1},
            ),
            _u_card(
                "u_rita_husky", "Резерв «Хаски» и Карбонара", 1, "support",
                "+10 HP · Чистка · +25% крит", "+10 HP, снимает все дебаффы и +25% к Криту на 2 хода.",
                "Главное — не добавлять грибы.", {"heal": 10, "cleanse": 1, "crit_turns": 2, "crit_pct": 0.25}, cooldown=3,
            ),
        ],
    },
    "liza": {
        "id": "liza",
        "name": "Лиза",
        "title": "Язва Красного 45 · Рекорд 33 087",
        "max_hp": 76,
        "energy_per_turn": 3,
        "avatar": "/game/assets/chars/liza.jpg",
        "quote": "Ц. А минусы будут?",
        "passive": {
            "id": "liza_innate_ulcer",
            "name": "Врождённая язва",
            "desc": "Каждое наложение Яда кладёт +2 стака сверху.",
        },
        "ult": {
            "name": "БУКЕТ КРАСНОГО 45",
            "dmg_shield_pct": 0.5,
            "no_shield_dmg": 18,
            "heal_pct": 0.5,
            "desc": "Счёт на оплату: враг платит 50% своего текущего Щита уроном (Щит обнуляется), ГГ лечится на 50% нанесённого. Если Щита нет — 18 чистого урона и хил 9.",
            "flavor": "Токсичный привет с Красного проспекта.",
        },
        "unique_cards": [
            _u_card(
                "u_liza_table", "Табличка выручек 33 087", 1, "skill",
                "Срыв щита · 8 урона · +4 Яд", "Снимает весь Щит врага, наносит 8 урона и +4 Яда.",
                "У всех выручки, а у меня табличка!", {"dmg": 8, "poison": 4, "strip_all_shield": 1},
            ),
            _u_card(
                "u_liza_candle", "Свечка и кружочек ЛП", 0, "support",
                "+5 щит · +3 Яд · +1к", "+5 Щита, +3 Яда врагу и добор 1 карты.",
                "Свечка на удачу и пара кружочков.", {"block": 5, "poison": 3, "draw": 1}, cooldown=3,
            ),
        ],
    },
    "artem": {
        "id": "artem",
        "name": "Артём",
        "title": "Оптовый менеджер · Кальянщик",
        "max_hp": 92,
        "energy_per_turn": 3,
        "avatar": "/game/assets/chars/artem_hero.jpg",
        "quote": "Лично мне феноменально похуй.",
        "passive": {
            "id": "artem_pohui",
            "name": "Феноменальный Похуизм",
            "desc": "50% шанс обратить входящий дебафф в +6 Щита и контр-удар.",
        },
        "ult": {
            "name": "МНЕ СУПЕР ПОХУЙ",
            "skip_enemy_turn": 1,
            "dmg_buff_pct": 0.5,
            "dmg_buff_turns": 1,
            "desc": "Полный похуизм: следующий ход врага игнорируется целиком (0 урона, 0 дебаффов), а в свой следующий ход ГГ наносит +50% урона.",
            "flavor": "Никакая истерика не пробьёт этот дзен.",
        },
        "unique_cards": [
            _u_card(
                "u_artem_hookah", "Забивка на фанелке", 1, "defense",
                "+10 щит · Ожог 5 · -35% АТК", "+10 Щита, Ожог 5 (5 урона/ход, выжигает Щит) и -35% АТК на 1 ход.",
                "Работал кальянщиком, но сам не курит.", {"block": 10, "burn": 5, "weak": 1},
            ),
            _u_card(
                "u_artem_101k", "Списание долга 101к", 2, "attack",
                "14 + 50% щита в урон", "14 урона + 50% вашего текущего Щита сверху!",
                "На опте разберёмся по остаткам.", {"dmg": 14, "shield_to_dmg_pct": 0.50}, cooldown=3,
            ),
        ],
    },
    "jenya": {
        "id": "jenya",
        "name": "Женя",
        "title": "Рыжий Приколист · Ставка на крит",
        "max_hp": 78,
        "energy_per_turn": 3,
        "avatar": "/game/assets/chars/jenya_hero.jpg",
        "quote": "Я просто пиздец как обожаю побеждать!",
        "passive": {
            "id": "jenya_swing",
            "name": "Эмоциональные качели",
            "desc": "+15% к базовому шансу Крита.",
            "crit": 0.15,
        },
        "ult": {
            "name": "Я ОБОЖАЮ ПОБЕЖДАТЬ!",
            "slot": [
                {"id": "dmg", "val": 6},
                {"id": "shield", "val": 6},
                {"id": "poison", "val": 4},
                {"id": "burn", "val": 4},
                {"id": "frost", "turns": 2},
                {"id": "stun", "turns": 1},
            ],
            "desc": "Слот-машина: 3 независимых барабана, каждый равновероятно даёт Урон 6 / Щит +6 / Яд +4 / Ожог 4 / Мороз 2 х. / Стан 1 х. Эффект применяется сразу. Джекпот — все три барабана совпали: выпавший эффект срабатывает трижды.",
            "flavor": "Сок этой жизни на ночной маршрутке.",
        },
        "unique_cards": [
            _u_card(
                "u_jenya_pajama", "Плюшевая аниме-пижама", 1, "support",
                "+8 щит · +35% крит · +1к", "+8 Щита, +35% к Криту на 2 хода и +1 карта.",
                "Заказал на ВБ — тепло и уютно.", {"block": 8, "crit_turns": 2, "draw": 1, "crit_pct": 0.35}, cooldown=2,
            ),
            _u_card(
                "u_jenya_discovery", "Разборка у Дискавери", 1, "attack",
                "16 урона · -3 HP · +15% Ярость", "16 урона, себе -3 HP и +15% Ярости.",
                "Консультант в центре без тормозов.", {"dmg": 16, "self_dmg": 3, "rage": 15},
            ),
        ],
    },
    "ruslan": {
        "id": "ruslan",
        "name": "Руслан",
        "title": "Дон Жирлионе · Старший по розницам",
        "max_hp": 80,
        "energy_per_turn": 3,
        "extra_legendary_slots": 1,
        "avatar": "/game/assets/chars/ruslan_hero.jpg",
        "quote": "А минусы будут? Штраф в следующую ЗП.",
        "passive": {
            "id": "ruslan_don",
            "name": "Вайб Дона (+1 Лега)",
            "desc": "+1 слот под Легендарную карту, +1 ОД в 1-й ход, КД напарников -1 в начале боя. Дебаффы на Руслане вешают на босса +3 Штрафа (бьёт его при атаке/баффе).",
            "turn1_energy": 1,
        },
        "ult": {
            "name": "РЕВИЗИЯ И ШТРАФ ПО СТАТЬЕ",
            "fine_pct": 0.05,
            "fine_turns": 3,
            "fine_heal": 3,
            "desc": "Штраф по статье: 3 хода враг платит 5% своего макс. HP в конце каждого хода сквозь Щит, ГГ лечится на 3 за тик.",
            "flavor": "Живу на энергосах, ебашу в дотку 25 часов в сутки.",
        },
        "unique_cards": [
            _u_card(
                "u_ruslan_exam", "Экзамен по макулатуре", 1, "skill",
                "+2 карты · КД напарников -1", "Добор 2 карт и -1 КД у напарников.",
                "Экзамен можно сдать только по бумажкам.", {"draw": 2, "ally_cd_reduce": 1}, cooldown=3,
            ),
            _u_card(
                "u_ruslan_fine", "Штраф из будущей ЗП", 1, "debuff",
                "8 урона · +4 Штраф · +1 ОД при дебаффе", "8 урона, +4 Штрафа и +1 ОД, если у врага уже есть дебафф.",
                "Сразу минус премия за косяк на витрине.", {"dmg": 8, "penalty": 4, "energy_if_debuff": 1},
            ),
        ],
    },
}

HERO_TANYA = HEROES["tanya"]


def _sk(sid, name, desc, art=None, **stats):
    return {"id": sid, "name": name, "desc": desc, "art": f"/game/assets/skills/{sid}.jpg", **stats}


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
            _sk("liza_shield", "Черствая тварь", "+11 Щита, Отражение 50% урона на 1 ход и 5 урона язвой", "/game/assets/cards/card_liza_shield.jpg", block=11, dmg=5),
            _sk("liza_table", "Где табличка?!", "Снимает щит и ярость босса, 7 урона и -35% атаки врага (2 х.)", "/game/assets/cards/card_liza_table.jpg", dmg=7, weak=2, strip=True),
            _sk("liza_candle", "Свечка на Красном 45", "Лечит +9 HP, снимает 1 дебафф и вешает +5 стаков Яда", "/game/assets/cards/card_tea.jpg", heal=9, poison=5, cleanse_one=1),
            _sk("liza_lashes", "Реснички до экзамена", "+25% к шансу Крита на 2 хода и Уязвимость врагу на 2 хода", "/game/assets/cards/card_makeup.jpg", crit_turns=2, vuln=2),
        ],
        "ult": {
            "id": "liza_ult",
            "name": "Снова дать Кириллу",
            "desc": "Единственное воскрешение: отменяет смерть ГГ 1 раз за бой и поднимает его на 50% HP.",
            "art": "/game/assets/skills/liza_ult.jpg",
            "required_uses": 3,
            "revive_pct": 0.5,
            # legacy-ключи для админ-оверрайдов (game_data/__init__.py)
            "poison_instant": 0,
            "poison_stacks": 0,
            "depression_turns": 0,
        },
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
            _sk("rita_bat", "Бита от бабушки", "15 урона (21 с 8-го ур.) сквозь Щит и -35% атаки врага (2 х.)", "/game/assets/cards/card_bat.jpg", dmg=15, dmg_high=21, weak=2),
            _sk("rita_carbonara", "Домашняя карбонара", "Лечит +14 HP (спасает от гастрита) и снимает все дебаффы", "/game/assets/cards/card_carbonara.jpg", heal=14, cleanse=True),
            _sk("rita_suitcase", "Секрет из чемодана", "Вешает Уязвимость (2 х.) и наносит 12 чистого урона с вампиризмом +6 HP", "/game/assets/cards/card_ult_rita.jpg", dmg=12, heal=6, vuln=2),
            _sk("rita_novel", "Глава из дарк-романа", "+12 Щита, +20% Крита и +12% Ярости ГГ", "/game/assets/cards/card_truecrime.jpg", block=12, crit_turns=2, rage=12),
        ],
        "ult": {
            "id": "rita_ult",
            "name": "БАНКЕТ С БАБУШКИНОЙ БИТОЙ",
            "desc": "АоЕ 12 по всем врагам и суммонам + Стан суммонам на 1 ход.",
            "art": "/game/assets/skills/rita_ult.jpg",
            "required_uses": 3,
            "aoe": 12,
            "summon_stun": 1,
            # legacy-ключи для админ-оверрайдов (game_data/__init__.py)
            "heal": 0,
            "block": 0,
            "energy": 0,
            "dmg": 0,
            "dmg_high": 0,
        },
    },
    "tanya": {
        "id": "tanya",
        "name": "Таня",
        "title": "Бийская Закалка · 150 см Ярости",
        "avatar": "/game/assets/chars/tanya.jpg",
        "cooldown": 6,
        "initial_cd": 1,
        "quote": "Ща стулом переебу, и похуй!",
        "skills": [
            _sk("tanya_chair_hit", "Удар стулом с порога", "14 урона и снимает до 4 усиления АТК врага", "/game/assets/cards/card_chair.jpg", dmg=14, atk_strip=4),
            _sk("tanya_fury_boost", "Подгон из Бийска", "+16% Ярости ГГ и +9 Щита", "/game/assets/cards/card_bar.jpg", rage=16, block=9),
            _sk("tanya_fact_check", "Слив аргументов", "11 урона сквозь Щит и Уязвимость врага на 2 хода", "/game/assets/cards/card_fact.jpg", dmg=11, vuln=2),
            _sk("tanya_stone", "Режим камня", "+14 Щита и 100% Отражение 50% урона на 1 ход", "/game/assets/cards/card_iron_nerves.jpg", block=14, reflect=0.5),
        ],
        "ult": {
            "id": "tanya_ally_ult",
            "name": "БИЙСКИЙ ВЛЕТ",
            "desc": "22 чистого урона сквозь Щит + Раскол Щита (Щит врага ÷2, АТК −3, максимум −4).",
            "art": "/game/assets/skills/tanya_ally_ult.jpg",
            "required_uses": 3,
            "dmg": 22,
        },
    },
    "artem": {
        "id": "artem",
        "name": "Артём",
        "title": "Пофигист-Кальянщик",
        "avatar": "/game/assets/chars/artem_hero.jpg",
        "cooldown": 6,
        "initial_cd": 1,
        "quote": "Похуй, я удар на себя возьму.",
        "skills": [
            _sk("artem_shield", "Удар на себя беру", "+14 Щита и +4 шипов отдачи на 1 ход", "/game/assets/cards/card_pen.jpg", block=14, dmg=4),
            _sk("artem_coals", "Обдув углей", "Наносит 9 урона и вешает Ожог 5 (5 урона/ход, выжигает Щит)", "/game/assets/cards/card_pepper.jpg", dmg=9, burn=5),
            _sk("artem_sleep", "Проспал до 12", "Снимает все дебаффы с ГГ и лечит +10 HP", "/game/assets/cards/card_tea.jpg", heal=10, cleanse=True),
            _sk("artem_zero", "Ноль реакции", "+1 ОД в этот ход и +8 Щита", "/game/assets/cards/card_coffee.jpg", energy=1, block=8),
        ],
        "ult": {
            "id": "artem_ally_ult",
            "name": "АБСОЛЮТНЫЙ ПОХУИЗМ",
            "desc": "Следующий ход врага наносит команде −50% урона. Дебаффы проходят как обычно — это не иммунитет.",
            "art": "/game/assets/skills/artem_ally_ult.jpg",
            "required_uses": 3,
            "team_dmg_reduction": 0.5,
        },
    },
    "jenya": {
        "id": "jenya",
        "name": "Женя",
        "title": "Рыжий Приколист с маршрутки",
        "avatar": "/game/assets/chars/jenya_hero.jpg",
        "cooldown": 6,
        "initial_cd": 1,
        "quote": "Я рыжий Женёк, я обожаю побеждать!",
        "skills": [
            _sk(
                "jenya_win", "Обожаю побеждать!",
                "Рулетка эмоций: от «полный тильт» (ничего или -4 HP) до +65% Крита, 18 урона и +1 ОД!",
                "/game/assets/cards/card_fist.jpg",
                random_outcomes=[
                    {"weight": 22, "note": "Нихуя не прокнуло (чистый тильт)"},
                    {"weight": 23, "self_dmg": 4, "rage": 10, "note": "Психанул: -4 HP себе, но +10% Ярости"},
                    {"weight": 35, "crit_turns": 2, "crit_pct": 0.40, "dmg": 10},
                    {"weight": 20, "crit_turns": 2, "crit_pct": 0.65, "dmg": 18, "energy": 1, "note": "ДЖЕКПОТ!"},
                ],
            ),
            _sk(
                "jenya_bus", "Угар в маршрутке",
                "Рандом маршрутки: от позора (-3 HP) или пустоты до 26 урона сквозь Щит и Стана!",
                "/game/assets/cards/card_knife.jpg",
                random_outcomes=[
                    {"weight": 20, "note": "Маршрутка проехала мимо (ничего)"},
                    {"weight": 20, "self_dmg": 3, "dmg": 5, "note": "Высадили на конечной"},
                    {"weight": 40, "dmg": 16, "vuln": 2},
                    {"weight": 20, "dmg": 26, "stun": 1.0, "note": "УГАР ВЕСЬ САЛОН!"},
                ],
            ),
            _sk(
                "jenya_plush", "Плюшевый плед ПНД",
                "Уют или духота: от 0 эффекта до +20 HP, +14 Щита и полной чистки дебаффов!",
                "/game/assets/cards/card_pelmeni.jpg",
                random_outcomes=[
                    {"weight": 20, "note": "Плед сполз (ничего не дало)"},
                    {"weight": 25, "heal": 6},
                    {"weight": 35, "heal": 13, "block": 9},
                    {"weight": 20, "heal": 20, "block": 14, "cleanse": True, "note": "МЕГА-УЮТ!"},
                ],
            ),
            _sk(
                "jenya_thief", "Вор у витрины!",
                "Авантюра: либо спалился (-4 HP и 0 толку), либо срыв щита, +2 ОД и +2 карты!",
                "/game/assets/cards/card_numbers.jpg",
                random_outcomes=[
                    {"weight": 22, "self_dmg": 4, "note": "Спалился у витрины: -4 HP себе"},
                    {"weight": 20, "note": "Охранник рядом — ушёл с пустыми руками"},
                    {"weight": 38, "strip": True, "energy": 1, "draw": 1},
                    {"weight": 20, "strip": True, "energy": 2, "draw": 2, "dmg": 12, "note": "ВЫНЕС КАССУ!"},
                ],
            ),
        ],
        "ult": {
            "id": "jenya_ally_ult",
            "name": "ЭМОЦИОНАЛЬНЫЙ ДЖЕКПОТ",
            "desc": "Командная рулетка: один общий ролл на всю команду — случайный сильный бафф из пяти.",
            "art": "/game/assets/skills/jenya_ally_ult.jpg",
            "required_uses": 3,
            "team_buffs": [
                {"id": "crit", "name": "КРИТ-ЭЙФОРИЯ", "crit_turns": 2, "crit_pct": 0.25, "desc": "+25% Крита на 2 хода"},
                {"id": "rage", "name": "ЯРОСТЬ МАРШРУТКИ", "rage": 20, "desc": "+20% Ярости ГГ"},
                {"id": "shield", "name": "ЩИТ ИЗ ПЛЕДА", "block": 12, "desc": "+12 Щита"},
                {"id": "energy", "name": "ЭНЕРГОС С ЗАПРАВКИ", "energy": 1, "draw": 1, "desc": "+1 ОД и +1 карта"},
                {"id": "dmg", "name": "УДАРНАЯ ДОЗА", "dmg_buff_pct": 0.18, "dmg_buff_turns": 2, "desc": "+18% урона на 2 хода"},
            ],
        },
    },
    "ruslan": {
        "id": "ruslan",
        "name": "Руслан",
        "title": "Дон Жирлионе · Начальник",
        "avatar": "/game/assets/chars/ruslan_hero.jpg",
        "cooldown": 6,
        "initial_cd": 1,
        "quote": "Выписываю штраф в следующую ЗП.",
        "skills": [
            _sk("ruslan_fine", "Выписать штраф", "10 урона и Уязвимость врага (+35% урона) на 2 хода", "/game/assets/cards/card_poop.jpg", dmg=10, vuln=2),
            _sk("ruslan_energy", "Подгон энергоса", "+1 ОД в этот ход и +7 HP ГГ", "/game/assets/cards/card_coffee.jpg", energy=1, heal=7),
            _sk("ruslan_roast", "Токсичный подъёб", "Ослабляет врага (-35% АТК на 2 х.) и даёт +10% Ярости", "/game/assets/cards/card_gossip.jpg", weak=2, rage=10),
            _sk("ruslan_audit", "Внеплановая ревизия", "Снимает щит врага, 12 урона и добор 1 карты", "/game/assets/cards/card_blacklist.jpg", dmg=12, draw=1, strip=True),
        ],
        "ult": {
            "id": "ruslan_ally_ult",
            "name": "ДОН ЖИРЛИОНЕ: ПОЛНЫЙ УВОЛ",
            "desc": "Массовая ревизия: снимает ВСЕ баффы со всех врагов (Щиты, АТК-баффы, ярость) и включает «Заморозку счетов» — враги не получают новые баффы 2 хода.",
            "art": "/game/assets/skills/ruslan_ally_ult.jpg",
            "required_uses": 3,
            "purge_buffs": 1,
            "buff_ban_turns": 2,
        },
    },
}
