import asyncio
import hmac
import html
import json
import logging
import math
import os
import re
import random
import collections
import time
from pathlib import Path
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, types, F
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup, any_state
from aiogram.client.default import DefaultBotProperties
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
    ChatMemberUpdated,
    MessageReactionUpdated,
    ReactionTypeEmoji,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    CallbackQuery,
    CallbackGame,
    WebAppInfo,
    InlineQuery,
    InlineQueryResultGame,
    InlineQueryResultArticle,
    InputTextMessageContent,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiohttp import web

from game_data import (
    sign_game_token,
    verify_game_token,
    get_client_game_config,
    get_admin_settings,
    normalize_maintenance_testers,
    summarize_game_overrides,
    HERO_TANYA,
    ALLIES,
    CARDS,
    BOSSES,
    RAID_EVENTS,
)

from database import (
    init_db,
    is_postgres,
    get_pg_connection,
    save_message,
    get_user_messages,
    get_last_chat_for_user,
    get_recent_chat_users,
    upsert_chat_member,
    remove_chat_member,
    get_chat_member_candidates,
    get_known_game_player_ids,
    get_all_game_player_ids,
    get_all_group_chat_ids,
    get_dm_blocked_uids,
    set_dm_blocked_uids,
    mark_dm_reachable,
    get_all_target_profiles,
    get_target_profile,
    create_target_profile,
    delete_target_profile,
    toggle_profile_auto_poop,
    add_profile_sticker,
    clear_profile_stickers,
    set_profile_triggers,
    get_db_admin_data,
    save_db_admin_data,
    submit_game_run,
    get_game_leaderboard,
    get_endless_leaderboard,
    get_game_leaderboard_meta,
    get_player_game_stats,
    get_game_overrides,
    save_game_overrides,
    get_setting,
    set_setting,
    reset_all_game_scores_keep_names,
    reset_all_player_progress_keep_names,
    admin_reset_single_player_keep_name,
    admin_delete_game_player,
    admin_update_player_score,
    get_game_aggregate_stats,
    save_game_run,
    save_game_deck,
    get_game_deck,
    get_game_run,
    clear_game_run,
    get_raid_event,
    update_raid_event,
    get_active_event_id,
    set_event_status,
    set_active_event,
    get_event_solo_stats,
    get_raid_solo_run,
    get_raid_participant,
    save_raid_progress_state,
    sync_raid_damage,
    get_raid_leaderboard,
    reset_raid_event,
    admin_set_raid_participant_damage,
    get_or_create_meta_profile,
    get_talents_state,
    get_player_cards,
    get_player_allies,
    get_meta_aggregate_stats,
    admin_update_meta,
    admin_meta_action,
    log_admin_action,
    PRESET_LIZA,
    PRESET_TANYA
)

# .env должен быть загружен ДО импорта admin_panel: он читает ADMIN_ID/ADMIN_USERNAME
# при импорте (DEFAULT_ADMIN_ID/USERNAME).
load_dotenv()

import admin_panel
from admin_panel import (  # noqa: E402 — авторизация и дашборд живут в admin_panel.py
    ADMIN_FILE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_USERNAME,
    _env_admin_id,
    _env_admin_username,
    get_admin_data,
    save_admin_data,
    is_admin,
    _is_admin_identity,
    is_maintenance_tester,
    has_maintenance_access,
    has_maintenance_user_access,
    _save_maintenance_testers,
    _toggle_maintenance_tester,
    _normalize_target_username,
    _USERNAME_RE,
    ensure_owner_setup_code,
    try_claim_owner,
    render_admin_home,
)

TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise ValueError("BOT_TOKEN не задан! Проверьте файл .env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

LOG_BUFFER = collections.deque(maxlen=2000)

class WebLogHandler(logging.Handler):
    def emit(self, record):
        try:
            formatted = self.format(record)
            if TOKEN:
                formatted = formatted.replace(TOKEN, "[REDACTED]")
            LOG_BUFFER.append(formatted)
        except Exception:
            pass

_web_log_handler = WebLogHandler()
_web_log_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.getLogger().addHandler(_web_log_handler)

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

_PENDING_MEDIA_BY_USER: dict[int, dict] = {}
_PENDING_MEDIA_TTL = 3600.0
_PENDING_MEDIA_MAX = 100
_NON_MEMBER_CACHE: dict[int, set[int]] = {}
_NON_MEMBER_CHAT_MAX = 200
_NON_MEMBER_PER_CHAT_MAX = 2000
_EVERYONE_COOLDOWN: dict[int, float] = {}
_EVERYONE_COOLDOWN_MAX = 500
_BACKGROUND_TASKS: set[asyncio.Task] = set()
_API_RATE_LIMITS: dict[tuple[int, str], collections.deque] = {}
_API_RATE_LIMIT_MAX_KEYS = 2000
_RAID_HIT_FEED: collections.deque = collections.deque(maxlen=80)
_RAID_HIT_SEQ: int = 0
_AVATAR_CACHE: collections.OrderedDict[int, tuple[float, bytes | None]] = collections.OrderedDict()
_AVATAR_CACHE_MAX = 250
_AVATAR_MAX_BYTES = 2 * 1024 * 1024

SYSTEM_USER_IDS = {777000, 1087968824, 136817688}
EVERYONE_COOLDOWN_SEC = 10
EVERYONE_CHUNK_SIZE = 5

# Единая админ-панель: дашборд, ивенты, инструменты (callback-префикс adm:).
admin_panel.register(dp, {
    "bot_username": lambda: _BOT_USERNAME,
    "log_buffer": LOG_BUFFER,
})


def _add_non_member_cache(chat_id: int, uid: int):
    if chat_id not in _NON_MEMBER_CACHE and len(_NON_MEMBER_CACHE) >= _NON_MEMBER_CHAT_MAX:
        _NON_MEMBER_CACHE.pop(next(iter(_NON_MEMBER_CACHE)), None)
    s = _NON_MEMBER_CACHE.setdefault(chat_id, set())
    if len(s) >= _NON_MEMBER_PER_CHAT_MAX:
        s.clear()
    s.add(uid)


def track_telegram_user(chat: types.Chat | None, user: types.User | None):
    """Запоминает участника группового чата для команды /everyone."""
    if not chat or not user or chat.type not in ("group", "supergroup"):
        return
    if user.id in SYSTEM_USER_IDS:
        return
    _NON_MEMBER_CACHE.get(chat.id, set()).discard(user.id)
    upsert_chat_member(
        chat_id=chat.id,
        user_id=user.id,
        username=user.username or "",
        full_name=user.full_name or user.first_name or "",
        is_bot=bool(user.is_bot),
    )


@dp.message.outer_middleware()
async def track_message_members_mw(handler, event: types.Message, data: dict):
    """Фиксирует отправителей, упомянутых в reply, вступивших и вышедших участников."""
    if event.chat and event.chat.type in ("group", "supergroup"):
        track_telegram_user(event.chat, event.from_user)
        if event.reply_to_message:
            track_telegram_user(event.chat, event.reply_to_message.from_user)
        if event.new_chat_members:
            for member in event.new_chat_members:
                track_telegram_user(event.chat, member)
        if event.left_chat_member:
            remove_chat_member(event.chat.id, event.left_chat_member.id)
    return await handler(event, data)


@dp.callback_query.outer_middleware()
async def track_callback_members_mw(handler, event: types.CallbackQuery, data: dict):
    if event.message and event.message.chat.type in ("group", "supergroup"):
        track_telegram_user(event.message.chat, event.from_user)
    return await handler(event, data)


# --- FSM Состояния ---
class UserFlow(StatesGroup):
    waiting_for_new_target = State()
    waiting_for_trigger_phrase = State()
    waiting_for_custom_count = State()


class GameAdminFlow(StatesGroup):
    waiting_for_value = State()


# --- Проверка фраз-триггеров ---

def matches_profile_triggers(text: str, triggers: list[str]) -> bool:
    if not text or not triggers:
        return False

    lower_text = text.lower().strip()

    for trig in triggers:
        t = trig.strip()
        if not t:
            continue

        # 1. Эмодзи и спецсимволы (без букв и цифр)
        if not any(ch.isalnum() for ch in t):
            if t in text:
                return True
            continue

        # 2. Капс (например, ХАХАХАХАХА)
        if t.isupper() and len(t) > 1:
            if t in text:
                return True
            continue

        t_lower = t.lower()

        # 3. Цыканье: "ц"
        if t_lower == "ц" and re.fullmatch(r"[цЦ]+[!\.\?]*", text.strip()):
            return True

        # 4. Смех: "хаха", "ахах" (включая нечётную длину: "ахаха", "хахах", "ахахаха")
        if t_lower in ["хаха", "ахах"] and re.search(r"\b(?:(?:а?ха){2,}х?|ах(?:ах)+а?)\b", lower_text):
            return True

        # 5. Короткие слова (например "да", "ток", "кст", "хз", "збс", "сиб")
        if len(t_lower) <= 4 and " " not in t_lower:
            pattern = rf"(?:\b|^){re.escape(t_lower)}(?:\b|$)"
            if re.search(pattern, lower_text):
                return True
        else:
            # Фразы ("добро пожаловать в нашу фэмили") или длинные слова ("вообще")
            if t_lower in lower_text:
                return True

    return False


# --- Авто-удаление сообщений в группах ---

def schedule_delete(msg: types.Message | None, delay: int = 5):
    if not msg:
        return
    if msg.chat.type in ["group", "supergroup"]:
        async def _delete_task():
            try:
                await asyncio.sleep(delay)
                await msg.delete()
                logging.info(f"🗑 Удалено сообщение бота {msg.message_id} в чате {msg.chat.id} (спустя {delay}с)")
            except Exception as e:
                logging.debug(f"Не удалось удалить сообщение {msg.message_id}: {e}")

        task = asyncio.create_task(_delete_task())
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)


async def reply_with_autodelete(message: types.Message, text: str, reply_markup=None, delay: int = 5) -> types.Message:
    sent = await message.reply(text, reply_markup=reply_markup)
    schedule_delete(sent, delay=delay)
    return sent


# --- Клавиатуры ---

def get_root_reply_keyboard() -> ReplyKeyboardMarkup:
    """Верхнеуровневый выбор режима управления: Реакции или Игры."""
    builder = ReplyKeyboardBuilder()
    builder.button(text="💩 Реакции")
    builder.button(text="🎮 Игры")
    builder.button(text="ℹ️ Помощь")
    builder.adjust(2, 1)
    return builder.as_markup(resize_keyboard=True)


def get_reactions_reply_keyboard() -> ReplyKeyboardMarkup:
    """Панель нижних кнопок раздела Реакции и стикеры."""
    builder = ReplyKeyboardBuilder()
    builder.button(text="👱‍♀️ Лиза")
    builder.button(text="👩 Таня")
    builder.button(text="🎯 Мои цели")
    builder.button(text="➕ Добавить цель")
    builder.button(text="⚡ Авто-говно")
    builder.button(text="🖼 Стикеры")
    builder.button(text="💩 Забомбить N")
    builder.button(text="🧹 Снять реакции")
    builder.button(text="⬅️ Выбор режима")
    builder.adjust(2, 2, 2, 2, 1)
    return builder.as_markup(resize_keyboard=True)


def get_games_reply_keyboard() -> ReplyKeyboardMarkup:
    """Панель нижних кнопок раздела Игры и админ-панель."""
    builder = ReplyKeyboardBuilder()
    builder.button(text="🎮 Запустить игру")
    builder.button(text="🏆 Глобальный рейтинг")
    builder.button(text="🛠 Админ-панель игры")
    builder.button(text="⚙️ Баланс (ХП/Урон)")
    builder.button(text="🧹 Сбросить рейтинг")
    builder.button(text="📊 Сводка игроков")
    builder.button(text="⬅️ Выбор режима")
    builder.adjust(2, 2, 2, 1)
    return builder.as_markup(resize_keyboard=True)


def get_main_reply_keyboard() -> ReplyKeyboardMarkup:
    return get_reactions_reply_keyboard()


def get_root_admin_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎛 Главная панель", callback_data="adm")],
        [
            InlineKeyboardButton(text="💩 Реакции и стикеры", callback_data="menu_mode:reactions"),
            InlineKeyboardButton(text="🎮 Игры и админ-панель", callback_data="menu_mode:games"),
        ],
    ])


def get_all_profiles_inline_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    profiles = get_all_target_profiles()

    if profiles:
        for u, prof in sorted(profiles.items()):
            auto_icon = "🟢" if prof.get("auto_poop") else "🔴"
            stk_count = len(prof.get("stickers", []))
            builder.button(
                text=f"{auto_icon} @{u} (🖼 {stk_count})",
                callback_data=f"prof_view:{u}"
            )
        builder.adjust(2)

    builder.row(
        InlineKeyboardButton(text="➕ Добавить новую цель", callback_data="btn_add_target")
    )
    builder.row(
        InlineKeyboardButton(text="⬅️ Выбор режима", callback_data="menu_mode:root")
    )
    return builder.as_markup()


def get_profile_card_keyboard(username: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    prof = get_target_profile(username)
    is_auto = prof.get("auto_poop", False) if prof else False

    auto_text = "⚡ Авто-говно: 🟢 ВКЛ" if is_auto else "⚡ Авто-говно: 🔴 ВЫКЛ"

    builder.row(
        InlineKeyboardButton(text=auto_text, callback_data=f"prof_toggle_auto:{username}")
    )
    builder.row(
        InlineKeyboardButton(text="💩 Забомбить N", callback_data=f"prof_poop_n:{username}"),
        InlineKeyboardButton(text="🧹 Снять реакции", callback_data=f"prof_unpoop_n:{username}")
    )
    builder.row(
        InlineKeyboardButton(text="🖼 Стикеры", callback_data=f"prof_stickers:{username}"),
        InlineKeyboardButton(text="📝 Фразы-триггеры", callback_data=f"prof_triggers:{username}")
    )
    builder.row(
        InlineKeyboardButton(text="❌ Удалить цель", callback_data=f"prof_delete:{username}"),
        InlineKeyboardButton(text="⬅️ Все цели", callback_data="btn_show_all_profiles")
    )
    return builder.as_markup()


def get_count_select_keyboard(action: str, target: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    counts = [5, 10, 20, 50, 100]

    for c in counts:
        verb = "💩" if action == "poop" else "🧹"
        builder.button(
            text=f"{verb} {c} шт.",
            callback_data=f"exec:{action}:{target}:{c}"
        )
    builder.adjust(3, 2)

    builder.row(
        InlineKeyboardButton(text="✍️ Ввести своё число (до 100)", callback_data=f"custom_count:{action}:{target}")
    )
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад в профиль", callback_data=f"prof_view:{target}")
    )
    return builder.as_markup()


def get_triggers_menu_keyboard(username: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="➕ Добавить фразу", callback_data=f"trg_add:{username}"),
        InlineKeyboardButton(text="🗑 Очистить фразы", callback_data=f"trg_clear:{username}")
    )
    builder.row(
        InlineKeyboardButton(text="👱‍♀️ Пресет Лизы", callback_data=f"trg_preset_liza:{username}"),
        InlineKeyboardButton(text="👩 Пресет Тани", callback_data=f"trg_preset_tanya:{username}")
    )
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад в профиль", callback_data=f"prof_view:{username}")
    )
    return builder.as_markup()


# --- Логика реакций ---

async def apply_reactions(chat_id: int, message_ids: list[int], add_poop: bool) -> int:
    reaction = [ReactionTypeEmoji(emoji="💩")] if add_poop else []
    success_count = 0

    for msg_id in message_ids:
        try:
            await bot.set_message_reaction(
                chat_id=chat_id,
                message_id=msg_id,
                reaction=reaction,
                is_big=False
            )
            success_count += 1
            await asyncio.sleep(0.08)
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                await bot.set_message_reaction(
                    chat_id=chat_id,
                    message_id=msg_id,
                    reaction=reaction,
                    is_big=False
                )
                success_count += 1
            except Exception:
                pass
        except TelegramBadRequest as e:
            logging.debug(f"Ошибка реакции на {msg_id}: {e}")
        except Exception as e:
            logging.debug(f"Общая ошибка реакции: {e}")

    return success_count


# --- Команда /start ---

def _get_root_menu_text() -> str:
    profiles = get_all_target_profiles()
    auto_on = sum(1 for p in profiles.values() if p.get("auto_poop"))
    agg = get_game_aggregate_stats()
    cfg = get_client_game_config()
    st = cfg.get("admin_settings", {})
    maint_txt = "🔴 ТЕХРАБОТЫ" if st.get("maintenance") else "🟢 онлайн"
    return (
        "🎛 <b>Главное меню управления ботом</b>\n\n"
        f"💩 <b>Реакции и стикеры:</b> целей {len(profiles)} (авто-💩 вкл: {auto_on})\n"
        f"🎮 <b>Игры («Таня vs Бывшие»):</b> статус {maint_txt} · игроков {agg['total_players']} · побед {agg['total_wins']}\n\n"
        "👇 <b>Выберите раздел для управления:</b>"
    )


def _get_reactions_menu_text() -> str:
    return (
        "💩 <b>Раздел управления: Реакции и стикеры</b>\n\n"
        "• Авто-💩 на новые сообщения целей\n"
        "• Бомбардировка / снятие на 5–100 последних сообщений\n"
        "• Стикеры и фразы-триггеры Лизы, Тани и других целей\n\n"
        "👇 Нажмите на цель для настройки:"
    )


@dp.message(CommandStart(), any_state)
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    if not user:
        return
    if message.chat.type == "private":
        mark_dm_reachable(user.id)

    admin = get_admin_data()
    if not admin["id"] and not admin["username"]:
        # Безопасный первый запуск: владельцем становится только тот, кто знает
        # одноразовый код из консоли сервера. Случайный /start права не даёт.
        payload = (message.text or "").split(maxsplit=1)
        code = payload[1].strip() if len(payload) > 1 else ""
        if code and try_claim_owner(code, user):
            admin = get_admin_data()
            logging.info(f"Владелец назначен по setup-коду: {user.first_name} (ID: {user.id})")
        else:
            ensure_owner_setup_code()
            if message.chat.type == "private":
                hint = (
                    "🔐 <b>Первичная настройка владельца</b>\n\n"
                    "Владелец ещё не назначен, автоматическая выдача прав отключена.\n\n"
                    "Как получить доступ:\n"
                    "1. Откройте консоль сервера с логами бота — там напечатан одноразовый код.\n"
                    "2. Отправьте сюда: <code>/start КОД</code>\n\n"
                    "Если вы потеряли доступ — задайте ADMIN_ID или ADMIN_USERNAME "
                    "в переменных окружения: они имеют высший приоритет."
                )
                await message.reply(hint)
            return

    if is_admin(user):
        # Единая главная панель администратора; при недоступной БД — старое меню.
        try:
            text, kb = render_admin_home()
        except Exception as e:
            logging.error(f"Dashboard render failed on /start: {e}")
            text, kb = _get_root_menu_text(), get_root_admin_inline_keyboard()
        await message.reply(text, reply_markup=kb)
        if message.chat.type == "private":
            await message.answer("👇 Кнопки быстрых разделов:", reply_markup=get_root_reply_keyboard())
    else:
        if message.chat.type == "private" and message.from_user:
            payload = (message.text or "").split(maxsplit=1)
            payload = payload[1].strip().lower() if len(payload) > 1 else ""
            text = _GAME_AUTH_OK_TEXT if payload == "game" else (
                "🔔 <b>Уведомления об обновах включены!</b>\n"
                "Теперь бот сможет писать тебе в ЛС, когда выходят новые ивенты и апдейты. Жми кнопку ниже, чтобы ворваться в игру:"
            )
            if payload == "game":
                await _send_game_card(message.chat.id)
            await message.reply(text, reply_markup=build_game_reply_markup(message.from_user, private=True))
        else:
            sent = await message.reply("👋 Привет! Я бот-реактор 💩. Для запуска игры используй <code>/game</code> или <code>/top</code>, управление ботом доступно только владельцу.")
            schedule_delete(sent, delay=5)


# --- Команда /everyone ---

async def _probe_chat_member(sem: asyncio.Semaphore, chat_id: int, uid: int) -> tuple[int, types.ChatMember | None, str]:
    """Проверяет актуальный статус участника в чате с ограничением параллелизма."""
    async with sem:
        for attempt in range(2):
            try:
                member = await bot.get_chat_member(chat_id=chat_id, user_id=uid)
                status = getattr(member, "status", "")
                if status in ("left", "kicked"):
                    return uid, None, "gone"
                return uid, member, "ok"
            except TelegramRetryAfter as e:
                if attempt == 0:
                    await asyncio.sleep(min(e.retry_after, 5))
                    continue
                return uid, None, "error"
            except TelegramBadRequest as e:
                err = str(e.message).lower()
                if any(k in err for k in ("user not found", "participant_id_invalid", "user_id_invalid", "member not found")):
                    return uid, None, "gone"
                return uid, None, "error"
            except Exception:
                return uid, None, "error"
    return uid, None, "error"


async def _collect_active_chat_humans(chat_id: int) -> tuple[list[dict], int]:
    """Собирает и актуализирует всех известных боту живых участников чата."""
    candidates = get_chat_member_candidates(chat_id)
    non_members = _NON_MEMBER_CACHE.setdefault(chat_id, set())

    admins_res, count_res = await asyncio.gather(
        bot.get_chat_administrators(chat_id),
        bot.get_chat_member_count(chat_id),
        return_exceptions=True,
    )

    total_chat_count = count_res if isinstance(count_res, int) else 0
    verified_admins: dict[int, dict] = {}
    known_bot_ids: set[int] = set()
    if bot.id:
        known_bot_ids.add(bot.id)

    if isinstance(admins_res, list):
        for admin_member in admins_res:
            u = admin_member.user
            if not u or u.id in SYSTEM_USER_IDS:
                continue
            full_name = (u.full_name or u.first_name or "").strip()
            uname = (u.username or "").strip()
            upsert_chat_member(chat_id, u.id, uname, full_name, bool(u.is_bot))
            non_members.discard(u.id)
            if u.is_bot:
                known_bot_ids.add(u.id)
            else:
                verified_admins[u.id] = {
                    "user_id": u.id,
                    "username": uname,
                    "full_name": full_name,
                }
            candidates.pop(u.id, None)

    probe_ids: list[int] = []
    extra_probe_ids: set[int] = set()
    for uid, info in candidates.items():
        if uid in SYSTEM_USER_IDS:
            continue
        if info.get("is_bot"):
            known_bot_ids.add(uid)
            continue
        probe_ids.append(uid)

    known_count_so_far = len(verified_admins) + len(probe_ids) + len(known_bot_ids)
    if not total_chat_count or known_count_so_far < total_chat_count:
        for player in get_known_game_player_ids():
            pid = player["user_id"]
            if pid in SYSTEM_USER_IDS or pid in verified_admins or pid in candidates or pid in non_members:
                continue
            probe_ids.append(pid)
            extra_probe_ids.add(pid)

    active_by_id: dict[int, dict] = dict(verified_admins)
    if probe_ids:
        sem = asyncio.Semaphore(8)
        results = await asyncio.gather(*(_probe_chat_member(sem, chat_id, uid) for uid in probe_ids))
        for uid, member_obj, tag in results:
            if tag == "ok" and member_obj and member_obj.user:
                u = member_obj.user
                full_name = (u.full_name or u.first_name or "").strip()
                uname = (u.username or "").strip()
                if not (uname or full_name):
                    continue
                upsert_chat_member(chat_id, u.id, uname, full_name, bool(u.is_bot))
                non_members.discard(u.id)
                if u.is_bot:
                    known_bot_ids.add(u.id)
                else:
                    active_by_id[u.id] = {
                        "user_id": u.id,
                        "username": uname,
                        "full_name": full_name,
                    }
            elif tag == "gone":
                if uid in extra_probe_ids:
                    _add_non_member_cache(chat_id, uid)
                else:
                    remove_chat_member(chat_id, uid)
            elif tag == "error" and uid in candidates and not candidates[uid].get("is_bot"):
                info = candidates[uid]
                if info.get("username") or info.get("full_name"):
                    active_by_id[uid] = info

    active_humans = list(active_by_id.values())
    approx_humans = max(len(active_humans), total_chat_count - max(1, len(known_bot_ids))) if total_chat_count else len(active_humans)
    return active_humans, approx_humans


def _format_member_mention(member: dict, allow_id_link: bool = True) -> str:
    username = (member.get("username") or "").strip().lstrip("@")
    if username:
        return f"@{html.escape(username)}"
    label = html.escape((member.get("full_name") or "").strip() or "Участник")
    if not allow_id_link:
        return label
    return f'<a href="tg://user?id={member["user_id"]}">{label}</a>'


async def _send_html_safely(message: types.Message, text: str, reply_to_cmd: bool):
    for attempt in range(2):
        try:
            if reply_to_cmd:
                try:
                    await message.reply(text, disable_web_page_preview=True)
                    return
                except TelegramBadRequest as e:
                    if "message to be replied not found" in str(e.message).lower():
                        await message.answer(text, disable_web_page_preview=True)
                        return
                    raise
            await message.answer(text, disable_web_page_preview=True)
            return
        except TelegramRetryAfter as e:
            if attempt == 0:
                await asyncio.sleep(min(e.retry_after, 10))
                continue
            raise


async def _send_everyone_chunk(
    message: types.Message,
    chunk: list[dict],
    header: str,
    footer: str,
    reply_to_cmd: bool,
):
    mentions = " ".join(_format_member_mention(m, allow_id_link=True) for m in chunk)
    text = f"{header}{mentions}{footer}"
    try:
        await _send_html_safely(message, text, reply_to_cmd=reply_to_cmd)
    except TelegramBadRequest as e:
        logging.warning(f"/everyone fallback for chunk ({e.message})")
        safe_mentions = " ".join(
            _format_member_mention(m, allow_id_link=False)
            if not (m.get("username") or "").strip()
            else _format_member_mention(m, allow_id_link=True)
            for m in chunk
        )
        fallback_text = f"{header}{safe_mentions}{footer}".strip()
        if fallback_text:
            await _send_html_safely(message, fallback_text, reply_to_cmd=reply_to_cmd)


async def is_group_admin_or_owner(message: types.Message) -> bool:
    """Проверяет, является ли отправитель администратором группы или владельцем бота."""
    if is_admin(message.from_user):
        return True
    if message.sender_chat and message.sender_chat.id == message.chat.id:
        return True
    if not message.from_user:
        return False

    for attempt in range(2):
        try:
            member = await bot.get_chat_member(chat_id=message.chat.id, user_id=message.from_user.id)
            return getattr(member, "status", "") in ("administrator", "creator")
        except TelegramRetryAfter as e:
            if attempt == 0:
                await asyncio.sleep(min(e.retry_after, 5))
                continue
            return False
        except Exception as e:
            logging.warning(f"Не удалось проверить права админа в чате {message.chat.id}: {e}")
            return False
    return False


@dp.message(Command(commands=["everyone"]), any_state)
async def cmd_everyone(message: types.Message, state: FSMContext):
    await state.clear()
    if message.chat.type not in ("group", "supergroup"):
        await message.reply(
            "📢 Команда <code>/everyone</code> работает только в групповых чатах!\n"
            "Добавьте бота в группу и отправьте там <code>/everyone</code> "
            "(можно добавить текст, например: <code>/everyone общий сбор!</code>)."
        )
        return

    if not await is_group_admin_or_owner(message):
        await reply_with_autodelete(
            message,
            "⛔ Команда <code>/everyone</code> доступна только администраторам группы.",
            delay=5,
        )
        return

    chat_id = message.chat.id
    now = time.monotonic()
    last_used = _EVERYONE_COOLDOWN.get(chat_id, 0.0)
    if not is_admin(message.from_user) and (now - last_used) < EVERYONE_COOLDOWN_SEC:
        wait_sec = int(EVERYONE_COOLDOWN_SEC - (now - last_used)) + 1
        await reply_with_autodelete(
            message,
            f"⏳ Команду <code>/everyone</code> можно вызывать раз в {EVERYONE_COOLDOWN_SEC} сек. Подождите еще <b>{wait_sec} сек.</b>",
            delay=5,
        )
        return
    if len(_EVERYONE_COOLDOWN) >= _EVERYONE_COOLDOWN_MAX:
        cutoff = now - (EVERYONE_COOLDOWN_SEC * 2)
        for k in [cid for cid, ts in _EVERYONE_COOLDOWN.items() if ts < cutoff]:
            _EVERYONE_COOLDOWN.pop(k, None)
        if len(_EVERYONE_COOLDOWN) >= _EVERYONE_COOLDOWN_MAX:
            _EVERYONE_COOLDOWN.pop(next(iter(_EVERYONE_COOLDOWN)), None)
    _EVERYONE_COOLDOWN[chat_id] = now

    try:
        await bot.send_chat_action(chat_id=chat_id, action="typing")
    except Exception:
        pass

    active_humans, approx_humans = await _collect_active_chat_humans(chat_id)
    caller_id = message.from_user.id if message.from_user else None
    targets = [m for m in active_humans if m["user_id"] != caller_id]

    if not targets:
        sent = await message.reply(
            "🤷 Пока я не знаю других участников этого чата.\n"
            "Чтобы попасть в список <code>/everyone</code>, участникам достаточно отправить хотя бы одно сообщение или поставить реакцию!"
        )
        schedule_delete(sent, delay=10)
        return

    targets.sort(key=lambda m: ((m.get("username") or m.get("full_name") or "").lower(), m["user_id"]))

    raw_text = (message.text or "").strip()
    parts = raw_text.split(maxsplit=1)
    custom_note = parts[1].strip() if len(parts) > 1 else ""

    chunks = [targets[i:i + EVERYONE_CHUNK_SIZE] for i in range(0, len(targets), EVERYONE_CHUNK_SIZE)]
    missing_note = ""
    if approx_humans > len(active_humans) + 1:
        missing_note = (
            f"\n\n<i>ℹ️ Отмечены известные боту участники ({len(active_humans)} из ~{approx_humans}). "
            "Остальных бот запомнит после их первого сообщения или реакции.</i>"
        )

    for idx, chunk in enumerate(chunks):
        if idx == 0:
            header = (
                f"📢 <b>{html.escape(custom_note)}</b>\n\n"
                if custom_note
                else f"📢 <b>Общий сбор ({len(targets)}):</b>\n\n"
            )
        else:
            header = ""
        footer = missing_note if idx == len(chunks) - 1 else ""
        await _send_everyone_chunk(
            message=message,
            chunk=chunk,
            header=header,
            footer=footer,
            reply_to_cmd=(idx == 0),
        )
        if idx < len(chunks) - 1:
            await asyncio.sleep(0.35)


# --- Быстрый переход к Лизе ---
@dp.message(F.text.startswith("👱‍♀️ Лиза") | F.text.in_({"Лиза", "👱‍♀️ Лиза"}), any_state)
async def cmd_quick_liza(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return
    username = "gromovae1v"
    if not get_target_profile(username):
        create_target_profile(username, triggers=PRESET_LIZA)
    await show_profile_card(message, username)


# --- Быстрый переход к Тане ---
@dp.message(F.text.startswith("👩 Таня") | F.text.in_({"Таня", "👩 Таня"}), any_state)
async def cmd_quick_tanya(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return
    username = "durman_zxz"
    if not get_target_profile(username):
        create_target_profile(username, triggers=PRESET_TANYA)
    await show_profile_card(message, username)


async def show_profile_card(message: types.Message, username: str):
    prof = get_target_profile(username)
    is_auto = prof.get("auto_poop", False) if prof else False
    auto_status = "🟢 <b>ВКЛЮЧЕНО</b> (ставит 💩 на каждое сообщение)" if is_auto else "🔴 <b>ВЫКЛЮЧЕНО</b> (только разово)"
    stk_count = len(prof.get("stickers", [])) if prof else 0
    trg_count = len(prof.get("triggers", [])) if prof else 0

    text = (
        f"👤 <b>Карточка цели: @{html.escape(username)}</b>\n\n"
        f"⚡ <b>Авто-говно:</b> {auto_status}\n"
        f"🖼 <b>Персональных стикеров:</b> {stk_count} шт.\n"
        f"📝 <b>Фраз-триггеров:</b> {trg_count} шт.\n\n"
        "Выберите действие для этой цели:"
    )
    await message.reply(text, reply_markup=get_profile_card_keyboard(username))


# --- Список всех целей ---
@dp.message(F.text.in_({"🎯 Мои цели", "👥 Сохранённые цели", "👥 Список целей", "🎯 Список целей", "Мои цели"}), any_state)
@dp.message(Command(commands=["targets", "list"]), any_state)
async def cmd_show_all_targets(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    profiles = get_all_target_profiles()
    text = (
        "🎯 <b>Список ваших целей:</b>\n\n"
        "🟢 — авто-говно включено\n"
        "🔴 — авто-говно выключено\n\n"
        "Нажмите на любого человека, чтобы открыть его карточку (настроить авто-говно, фразы или стикеры):"
    )

    if message.chat.type == "private":
        await message.reply(text, reply_markup=get_all_profiles_inline_keyboard())
        await message.answer("👇 Панель управления целями:", reply_markup=get_main_reply_keyboard())
    else:
        sent = await message.reply(text, reply_markup=get_all_profiles_inline_keyboard())
        schedule_delete(sent, delay=15)


# --- Быстрая кнопка Стикеры ---
@dp.message(F.text.in_({"🖼 Стикеры", "🖼 Стикеры Лизы", "Стикеры"}), any_state)
@dp.message(Command(commands=["stickers"]), any_state)
async def cmd_stickers_btn(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return
    profiles = get_all_target_profiles()
    lines = []
    builder = InlineKeyboardBuilder()
    for u, prof in sorted(profiles.items()):
        stk_count = len(prof.get("stickers", []))
        lines.append(f"• <b>@{u}</b>: {stk_count} стикеров")
        builder.button(text=f"🖼 @{u} ({stk_count})", callback_data=f"prof_stickers:{u}")
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text="⬅️ Все цели", callback_data="btn_show_all_profiles"))

    text = (
        "🖼 <b>Управление персональными стикерами:</b>\n\n"
        + "\n".join(lines) +
        "\n\n👉 <b>Как добавить новый стикер:</b>\n"
        "Просто <b>отправьте любой стикер или фото боту</b> в этот чат — бот спросит, к кому его привязать!\n\n"
        "Или выберите цель ниже, чтобы посмотреть или очистить её стикеры:"
    )
    await message.reply(text, reply_markup=builder.as_markup())


# --- Быстрая кнопка Авто-говно ---
@dp.message(F.text.in_({"⚡ Авто-говно", "Авто-говно"}), any_state)
@dp.message(F.text.contains("Авто-💩"), any_state)
@dp.message(F.text.contains("Авто-говно"), any_state)
async def cmd_autopoop_btn(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    profiles = get_all_target_profiles()
    lines = []
    builder = InlineKeyboardBuilder()
    for u, prof in sorted(profiles.items()):
        is_on = prof.get("auto_poop", False)
        status = "🟢 ВКЛЮЧЕНО" if is_on else "🔴 ВЫКЛЮЧЕНО"
        btn_action = "🔴 Выключить" if is_on else "🟢 Включить"
        lines.append(f"• <b>@{u}</b>: {status}")
        builder.button(text=f"@{u}: {btn_action}", callback_data=f"quick_toggle_auto:{u}")

    builder.adjust(1)
    builder.row(InlineKeyboardButton(text="⬅️ Все цели", callback_data="btn_show_all_profiles"))

    text = (
        "⚡ <b>Быстрое управление авто-говном:</b>\n\n"
        + "\n".join(lines) +
        "\n\nНажмите на кнопку ниже, чтобы мгновенно включить или выключить авто-говно:"
    )
    await message.reply(text, reply_markup=builder.as_markup())


@dp.callback_query(F.data.startswith("quick_toggle_auto:"))
async def cb_quick_toggle_auto(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    new_state = toggle_profile_auto_poop(username)
    verb = "ВКЛЮЧЕНО 🟢" if new_state else "ВЫКЛЮЧЕНО 🔴"
    await callback.answer(f"Авто-говно для @{username}: {verb}")

    profiles = get_all_target_profiles()
    lines = []
    builder = InlineKeyboardBuilder()
    for u, prof in sorted(profiles.items()):
        is_on = prof.get("auto_poop", False)
        status = "🟢 ВКЛЮЧЕНО" if is_on else "🔴 ВЫКЛЮЧЕНО"
        btn_action = "🔴 Выключить" if is_on else "🟢 Включить"
        lines.append(f"• <b>@{u}</b>: {status}")
        builder.button(text=f"@{u}: {btn_action}", callback_data=f"quick_toggle_auto:{u}")

    builder.adjust(1)
    builder.row(InlineKeyboardButton(text="⬅️ Все цели", callback_data="btn_show_all_profiles"))

    text = (
        "⚡ <b>Быстрое управление авто-говном:</b>\n\n"
        + "\n".join(lines) +
        "\n\nНажмите на кнопку ниже, чтобы мгновенно включить или выключить авто-говно:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup())
    except Exception:
        pass


# --- Добавление новой цели ---
@dp.message(F.text.in_({"➕ Добавить цель", "➕ Добавить человека", "Добавить цель", "➕ Добавить"}), any_state)
@dp.message(Command(commands=["add", "target"]), any_state)
async def cmd_add_target_prompt(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    parts = (message.text or "").split()[1:]
    if parts:
        clean = _normalize_target_username(parts[0])
        if clean:
            create_target_profile(clean)
            await message.reply(
                f"✅ Цель <b>@{html.escape(clean)}</b> успешно добавлена!\nОткрываю карточку управления:",
                reply_markup=get_profile_card_keyboard(clean)
            )
            return
        await message.reply("⚠️ Некорректный юзернейм. Используйте латиницу, цифры и <code>_</code> (1–32 символа).")
        return

    await state.set_state(UserFlow.waiting_for_new_target)
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="btn_cancel")
    await message.reply(
        "✍️ <b>Отправьте юзернейм нового человека</b> (например: <code>@username</code>):",
        reply_markup=builder.as_markup()
    )


@dp.message(UserFlow.waiting_for_new_target, F.text)
async def process_new_target_username(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user):
        await state.clear()
        return

    raw = (message.text or "").strip()
    if raw.startswith("/") or raw == "❌ Отмена":
        await state.clear()
        await message.reply("Отменено.", reply_markup=get_main_reply_keyboard())
        return

    clean = _normalize_target_username(raw)
    if clean:
        create_target_profile(clean)
        await state.clear()
        await message.reply(
            f"✅ Цель <b>@{html.escape(clean)}</b> успешно создана!\nВот её карточка управления:",
            reply_markup=get_profile_card_keyboard(clean)
        )
    else:
        await message.reply("Некорректный юзернейм. Используйте латиницу, цифры и <code>_</code> (1–32 символа). Попробуйте еще раз.")


# --- Команды быстрой привязки Тани и Лизы ---
@dp.message(Command(commands=["set_tanya"]))
async def cmd_set_tanya(message: types.Message):
    if not is_admin(message.from_user):
        return
    parts = (message.text or "").split()[1:]
    target = "durman_zxz"
    if parts:
        clean = _normalize_target_username(parts[0])
        if not clean:
            await message.reply("⚠️ Некорректный юзернейм.")
            return
        target = clean

    create_target_profile(target, triggers=PRESET_TANYA)
    await message.reply(
        f"✅ Таня (<b>@{html.escape(target)}</b>) успешно добавлена с готовым пресетом её фраз!\n"
        "Открываю её карточку управления:",
        reply_markup=get_profile_card_keyboard(target)
    )


@dp.message(Command(commands=["set_liza"]))
async def cmd_set_liza(message: types.Message):
    if not is_admin(message.from_user):
        return
    parts = (message.text or "").split()[1:]
    target = "gromovae1v"
    if parts:
        clean = _normalize_target_username(parts[0])
        if not clean:
            await message.reply("⚠️ Некорректный юзернейм.")
            return
        target = clean

    create_target_profile(target, triggers=PRESET_LIZA)
    await message.reply(
        f"✅ Лиза (<b>@{html.escape(target)}</b>) успешно добавлена с готовым пресетом её фраз!\n"
        "Открываю её карточку управления:",
        reply_markup=get_profile_card_keyboard(target)
    )


# --- Callback'и управления карточкой цели ---

_KNOWN_MEDIA_TYPES = ("sticker", "photo", "animation", "video", "video_note", "document")


def _parse_profile_media(item: str) -> tuple[str, str]:
    if isinstance(item, str) and ":" in item:
        kind, fid = item.split(":", 1)
        if kind in _KNOWN_MEDIA_TYPES and fid:
            return kind, fid
    return "sticker", str(item)


async def _send_profile_media(chat_id: int, item: str, reply_to_message_id: int | None = None):
    kind, file_id = _parse_profile_media(item)
    kwargs = {"chat_id": chat_id}
    if reply_to_message_id is not None:
        kwargs["reply_to_message_id"] = reply_to_message_id
    if kind == "sticker":
        return await bot.send_sticker(sticker=file_id, **kwargs)
    if kind == "photo":
        return await bot.send_photo(photo=file_id, **kwargs)
    if kind == "animation":
        return await bot.send_animation(animation=file_id, **kwargs)
    if kind == "video":
        return await bot.send_video(video=file_id, **kwargs)
    if kind == "video_note":
        return await bot.send_video_note(video_note=file_id, **kwargs)
    return await bot.send_document(document=file_id, **kwargs)


@dp.callback_query(F.data.startswith("prof_view:"))
async def cb_view_profile(callback: CallbackQuery, answer_text: str = ""):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    if not prof:
        await callback.answer("Цель не найдена", show_alert=True)
        return

    is_auto = prof.get("auto_poop", False)
    auto_status = "🟢 <b>ВКЛЮЧЕНО</b> (ставит 💩 на каждое сообщение)" if is_auto else "🔴 <b>ВЫКЛЮЧЕНО</b> (только разово)"
    stk_count = len(prof.get("stickers", []))
    trg_count = len(prof.get("triggers", []))

    text = (
        f"👤 <b>Карточка цели: @{html.escape(username)}</b>\n\n"
        f"⚡ <b>Авто-говно:</b> {auto_status}\n"
        f"🖼 <b>Персональных стикеров:</b> {stk_count} шт.\n"
        f"📝 <b>Фраз-триггеров:</b> {trg_count} шт.\n\n"
        "Выберите действие для этой цели:"
    )

    try:
        await callback.message.edit_text(text, reply_markup=get_profile_card_keyboard(username))
    except Exception:
        await callback.message.answer(text, reply_markup=get_profile_card_keyboard(username))
    await callback.answer(answer_text)


@dp.callback_query(F.data == "btn_show_all_profiles")
async def cb_show_all(callback: CallbackQuery, answer_text: str = ""):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    text = (
        "🎯 <b>Список ваших целей:</b>\n\n"
        "🟢 — авто-говно включено\n"
        "🔴 — авто-говно выключено\n\n"
        "Выберите человека:"
    )
    await callback.message.edit_text(text, reply_markup=get_all_profiles_inline_keyboard())
    await callback.answer(answer_text)


@dp.callback_query(F.data == "btn_add_target")
async def cb_add_target_btn(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    await state.set_state(UserFlow.waiting_for_new_target)
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="btn_cancel")
    await callback.message.answer(
        "✍️ <b>Отправьте юзернейм нового человека</b> (например: <code>@username</code>):",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("prof_toggle_auto:"))
async def cb_toggle_profile_auto(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    new_state = toggle_profile_auto_poop(username)
    verb = "ВКЛЮЧЕНО 🟢" if new_state else "ВЫКЛЮЧЕНО 🔴"

    await cb_view_profile(callback, answer_text=f"Авто-говно для @{username}: {verb}")


@dp.callback_query(F.data.startswith("prof_delete:"))
async def cb_delete_profile(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    stk_count = len(prof.get("stickers", [])) if prof else 0
    trg_count = len(prof.get("triggers", [])) if prof else 0
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Да, удалить @{username}", callback_data=f"prof_delete_ok:{username}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"prof_view:{username}")],
    ])
    await callback.message.edit_text(
        f"⚠️ <b>Удалить цель @{html.escape(username)}?</b>\n\n"
        f"Будут стёрты: {stk_count} стикеров и {trg_count} фраз-триггеров. "
        "Действие необратимо.",
        reply_markup=kb,
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("prof_delete_ok:"))
async def cb_delete_profile_ok(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    delete_target_profile(username)
    await cb_show_all(callback, answer_text=f"@{username} удалён из целей!")


@dp.callback_query(F.data.startswith("prof_poop_n:"))
async def cb_prompt_poop_n(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    username = callback.data.split(":")[1]
    text = f"💩 <b>Сколько сообщений @{html.escape(username)} забомбить реакцией 💩?</b>"
    await callback.message.edit_text(text, reply_markup=get_count_select_keyboard("poop", username))
    await callback.answer()


@dp.callback_query(F.data.startswith("prof_unpoop_n:"))
async def cb_prompt_unpoop_n(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    username = callback.data.split(":")[1]
    text = f"🧹 <b>С какого количества сообщений @{html.escape(username)} снять реакции?</b>"
    await callback.message.edit_text(text, reply_markup=get_count_select_keyboard("unpoop", username))
    await callback.answer()


# --- Управление стикерами цели ---

@dp.callback_query(F.data.startswith("prof_stickers:"))
async def cb_profile_stickers(callback: CallbackQuery, answer_text: str = ""):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    stickers = prof.get("stickers", []) if prof else []

    builder = InlineKeyboardBuilder()
    if stickers:
        builder.row(
            InlineKeyboardButton(text="🗑 Очистить все стикеры", callback_data=f"stk_clear:{username}")
        )
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад в профиль", callback_data=f"prof_view:{username}")
    )

    safe_u = html.escape(username)
    text = (
        f"🖼 <b>Стикеры для @{safe_u}:</b>\n\n"
        f"Загружено стикеров: <b>{len(stickers)} шт.</b>\n\n"
        "👉 <b>Как добавить новый стикер:</b>\n"
        f"Просто отправьте любой стикер или фото боту в этот чат, и нажмите «Привязать к @{safe_u}»!"
    )
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup())
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup())

    if stickers and callback.message.chat.type == "private":
        try:
            await _send_profile_media(callback.message.chat.id, stickers[-1])
        except Exception:
            pass
    await callback.answer(answer_text)


@dp.callback_query(F.data.startswith("stk_clear:"))
async def cb_clear_stickers(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    username = callback.data.split(":")[1]
    clear_profile_stickers(username)
    await cb_profile_stickers(callback, answer_text="Стикеры очищены!")


# --- Управление триггерами цели ---

@dp.callback_query(F.data.startswith("prof_triggers:"))
async def cb_profile_triggers(callback: CallbackQuery, answer_text: str = ""):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    triggers = prof.get("triggers", []) if prof else []

    sample = ", ".join([f"«{html.escape(t)}»" for t in triggers[:8]])
    if len(triggers) > 8:
        sample += f" ...и ещё {len(triggers) - 8} шт."

    text = (
        f"📝 <b>Фразы-триггеры для @{html.escape(username)}:</b>\n\n"
        f"Всего триггеров: <b>{len(triggers)} шт.</b>\n"
        f"Примеры: {sample if triggers else 'нет фраз'}\n\n"
        "Выберите действие:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_triggers_menu_keyboard(username))
    except Exception:
        await callback.message.answer(text, reply_markup=get_triggers_menu_keyboard(username))
    await callback.answer(answer_text)


@dp.callback_query(F.data.startswith("trg_clear:"))
async def cb_clear_triggers(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    username = callback.data.split(":")[1]
    set_profile_triggers(username, [])
    await cb_profile_triggers(callback, answer_text="Фразы-триггеры очищены!")


@dp.callback_query(F.data.startswith("trg_preset_liza:"))
async def cb_preset_liza(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    username = callback.data.split(":")[1]
    set_profile_triggers(username, PRESET_LIZA)
    await cb_profile_triggers(callback, answer_text="Установлен пресет Лизы!")


@dp.callback_query(F.data.startswith("trg_preset_tanya:"))
async def cb_preset_tanya(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    username = callback.data.split(":")[1]
    set_profile_triggers(username, PRESET_TANYA)
    await cb_profile_triggers(callback, answer_text="Установлен пресет Тани!")


@dp.callback_query(F.data.startswith("trg_add:"))
async def cb_prompt_add_trigger(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    username = callback.data.split(":")[1]
    await state.set_state(UserFlow.waiting_for_trigger_phrase)
    await state.update_data(target=username)

    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data=f"prof_triggers:{username}")
    await callback.message.answer(
        f"✍️ Напишите фразу или слово для <b>@{html.escape(username)}</b> (можно через запятую несколько):",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.message(UserFlow.waiting_for_trigger_phrase)
async def process_trigger_input(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user):
        await state.clear()
        return
    data = await state.get_data()
    username = data.get("target")
    await state.clear()

    raw = (message.text or "").strip()
    if raw.startswith("/") or raw == "❌ Отмена":
        await message.reply("Отменено.")
        return

    new_triggers = [x.strip() for x in raw.split(",") if x.strip()]
    prof = get_target_profile(username)
    current = prof.get("triggers", []) if prof else []
    for nt in new_triggers:
        if nt not in current:
            current.append(nt)

    set_profile_triggers(username, current)
    await message.reply(
        f"✅ Фразы успешно добавлены для <b>@{html.escape(str(username))}</b>! (Всего: {len(current)} шт.)",
        reply_markup=get_profile_card_keyboard(username)
    )


# --- Загрузка стикера / фото / видео-стикера и привязка к ЛЮБОМУ юзеру ---

@dp.message(F.chat.type == "private", F.sticker | F.photo | F.document | F.animation | F.video_note | F.video, any_state)
async def handle_incoming_sticker_or_media(message: types.Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    if message.chat.type != "private":
        return

    if not is_admin(user):
        await message.reply("⚠️ Доступ только для владельца бота.")
        return

    file_id = None
    media_type = "sticker"
    media_name = "стикер"
    if message.sticker:
        file_id = message.sticker.file_id
        media_type = "sticker"
        media_name = "стикер"
    elif message.photo:
        file_id = message.photo[-1].file_id
        media_type = "photo"
        media_name = "фото"
    elif message.animation:
        file_id = message.animation.file_id
        media_type = "animation"
        media_name = "анимацию"
    elif message.video_note:
        file_id = message.video_note.file_id
        media_type = "video_note"
        media_name = "кругляшок"
    elif message.video:
        file_id = message.video.file_id
        media_type = "video"
        media_name = "видео"
    elif message.document:
        file_id = message.document.file_id
        media_type = "document"
        media_name = "документ"

    if not file_id:
        return

    now = time.time()
    for uid_k in [k for k, v in _PENDING_MEDIA_BY_USER.items() if now - v.get("ts", 0) > _PENDING_MEDIA_TTL]:
        _PENDING_MEDIA_BY_USER.pop(uid_k, None)
    if len(_PENDING_MEDIA_BY_USER) >= _PENDING_MEDIA_MAX:
        _PENDING_MEDIA_BY_USER.pop(next(iter(_PENDING_MEDIA_BY_USER)), None)
    _PENDING_MEDIA_BY_USER[user.id] = {
        "file_id": file_id,
        "media_type": media_type,
        "media_name": media_name,
        "ts": now,
    }

    profiles = get_all_target_profiles()
    if not profiles:
        create_target_profile("gromovae1v", triggers=PRESET_LIZA)
        create_target_profile("durman_zxz", triggers=PRESET_TANYA)
        profiles = get_all_target_profiles()

    builder = InlineKeyboardBuilder()
    for u in sorted(profiles.keys()):
        label = f"👱‍♀️ Лиза (@{u})" if "gromova" in u else (f"👩 Таня (@{u})" if "durman" in u else f"👤 @{u}")
        builder.button(text=label, callback_data=f"bind_stk:{u}")
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel"))

    try:
        await message.reply(
            f"🎯 <b>К какому человеку привязать этот {media_name}?</b>\n"
            "Выберите цель из списка ниже:",
            reply_markup=builder.as_markup()
        )
    except Exception as e:
        logging.error(f"Ошибка отправки меню стикера: {e}")
        await message.reply(f"Ошибка при обработке стикера: {html.escape(str(e))}")


@dp.callback_query(F.data.startswith("bind_stk:"))
async def cb_bind_sticker(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    parts = callback.data.split(":")
    username = parts[1]
    pending = _PENDING_MEDIA_BY_USER.get(callback.from_user.id)

    if not pending:
        await callback.answer("⚠️ Медиа устарело. Отправьте стикер заново!", show_alert=True)
        return

    file_id = pending["file_id"]
    media_type = pending.get("media_type", "sticker")
    media_name = pending.get("media_name", "стикер")
    stored_item = f"{media_type}:{file_id}"

    add_profile_sticker(username, stored_item)
    _PENDING_MEDIA_BY_USER.pop(callback.from_user.id, None)

    prof = get_target_profile(username)
    total = len(prof.get("stickers", [])) if prof else 1

    safe_u = html.escape(username)
    await callback.message.edit_text(
        f"✅ <b>{media_name.capitalize()} успешно привязан к @{safe_u}!</b>\n\n"
        f"📊 Всего стикеров у @{safe_u}: <b>{total} шт.</b>\n"
        "Теперь бот будет отправлять его при срабатывании фраз-триггеров этого человека.",
        reply_markup=None
    )
    try:
        await _send_profile_media(callback.message.chat.id, stored_item)
    except Exception as e:
        logging.debug(f"Не удалось отправить тестовый стикер: {e}")

    await callback.answer("Стикер успешно сохранён!", show_alert=True)


# --- Быстрые команды разовой бомбардировки ---

@dp.message(F.text.in_({"💩 Забомбить N", "💩 Поставить говно", "Забомбить N"}), any_state)
@dp.message(Command(commands=["poop"]), any_state)
async def cmd_poop_shortcut(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    if message.reply_to_message and message.reply_to_message.from_user:
        target_user = message.reply_to_message.from_user
        parts = (message.text or "").split()
        count = 100
        if len(parts) > 1 and parts[1].isdigit():
            count = max(1, min(int(parts[1]), 100))

        if target_user.username:
            username = target_user.username.lower()
            create_target_profile(username)
            await execute_reaction_action(message, message.chat.id, username, count, is_poop=True)
        else:
            label = target_user.full_name or str(target_user.id)
            await execute_reaction_action(
                message, message.chat.id, label, count, is_poop=True, target_user_id=target_user.id
            )
        return

    parts = (message.text or "").split()[1:]
    if parts:
        target = None
        count = 100
        for p in parts:
            if p.isdigit():
                count = max(1, min(int(p), 100))
            else:
                clean = _normalize_target_username(p)
                if clean:
                    target = clean

        if target:
            create_target_profile(target)
            await execute_reaction_action(message, message.chat.id, target, count, is_poop=True)
            return

    await message.reply(
        "💩 <b>Кого забомбить реакцией 💩?</b>\nВыберите человека:",
        reply_markup=get_all_profiles_inline_keyboard()
    )


@dp.message(F.text.in_({"🧹 Снять реакции", "🧹 Снять говно", "Снять реакции"}), any_state)
@dp.message(Command(commands=["unpoop"]), any_state)
async def cmd_unpoop_shortcut(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    if message.reply_to_message and message.reply_to_message.from_user:
        target_user = message.reply_to_message.from_user
        parts = (message.text or "").split()
        count = 100
        if len(parts) > 1 and parts[1].isdigit():
            count = max(1, min(int(parts[1]), 100))

        if target_user.username:
            username = target_user.username.lower()
            await execute_reaction_action(message, message.chat.id, username, count, is_poop=False)
        else:
            label = target_user.full_name or str(target_user.id)
            await execute_reaction_action(
                message, message.chat.id, label, count, is_poop=False, target_user_id=target_user.id
            )
        return

    parts = (message.text or "").split()[1:]
    if parts:
        target = None
        count = 100
        for p in parts:
            if p.isdigit():
                count = max(1, min(int(p), 100))
            else:
                clean = _normalize_target_username(p)
                if clean:
                    target = clean

        if target:
            await execute_reaction_action(message, message.chat.id, target, count, is_poop=False)
            return

    await message.reply(
        "🧹 <b>У кого снять реакции?</b>\nВыберите человека:",
        reply_markup=get_all_profiles_inline_keyboard()
    )


# Быстрая команда авто-говна: /autopoop @username
@dp.message(Command(commands=["autopoop"]))
async def cmd_autopoop_user(message: types.Message):
    if not is_admin(message.from_user):
        return

    parts = (message.text or "").split()[1:]
    target = None
    if parts:
        target = _normalize_target_username(parts[0])
    elif message.reply_to_message and message.reply_to_message.from_user:
        target = _normalize_target_username(message.reply_to_message.from_user.username)

    if not target:
        await message.reply("Использование: <code>/autopoop @username</code> (или ответом на сообщение пользователя с @username)")
        return

    new_val = toggle_profile_auto_poop(target)
    status_text = "🟢 ВКЛЮЧЕНО (на каждое сообщение)" if new_val else "🔴 ВЫКЛЮЧЕНО"
    sent = await message.reply(f"⚡ Авто-говно для <b>@{html.escape(target)}</b>: {status_text}")
    schedule_delete(sent, delay=5)


# Исполнение какашек по кнопке
@dp.callback_query(F.data.startswith("exec:"))
async def cb_execute_count(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1]
    target = parts[2]
    count = int(parts[3])
    is_poop = (action == "poop")

    chat_id = callback.message.chat.id
    if callback.message.chat.type == "private":
        target_chat_id = get_last_chat_for_user(username=target)
        if not target_chat_id:
            await callback.answer("В базе пока нет сообщений этого человека!", show_alert=True)
            return
        chat_id = target_chat_id

    verb = "Ставлю 💩" if is_poop else "Снимаю реакции"
    await callback.answer(f"{verb} на {count} сообщ...")

    msg_ids = get_user_messages(chat_id, username=target, limit=count)
    if not msg_ids:
        sent = await callback.message.answer(f"ℹ️ В базе чата не найдено сообщений от <b>@{target}</b>.")
        schedule_delete(sent, delay=5)
        return

    status_msg = await callback.message.answer(f"⏳ {verb} на {len(msg_ids)} сообщений @{target}...")
    success = await apply_reactions(chat_id, msg_ids, add_poop=is_poop)

    done_verb = "поставлены на" if is_poop else "удалены с"
    await status_msg.edit_text(
        f"✅ Реакции 💩 успешно {done_verb} <b>{success}</b> из {len(msg_ids)} сообщений от <b>@{target}</b>!"
    )
    schedule_delete(status_msg, delay=5)
    schedule_delete(callback.message, delay=1)


@dp.callback_query(F.data.startswith("custom_count:"))
async def cb_custom_count_prompt(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    parts = callback.data.split(":")
    action = parts[1]
    target = parts[2]

    await state.set_state(UserFlow.waiting_for_custom_count)
    await state.update_data(action=action, target=target, chat_id=callback.message.chat.id)

    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data=f"prof_view:{target}")
    sent = await callback.message.answer(
        f"✍️ Напишите число сообщений для @{html.escape(target)} (от 1 до 100):",
        reply_markup=builder.as_markup()
    )
    schedule_delete(sent, delay=15)
    await callback.answer()


@dp.message(UserFlow.waiting_for_custom_count)
async def process_custom_count_input(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user):
        await state.clear()
        return

    text = (message.text or "").strip()
    if not text.isdigit():
        sent = await message.reply("Пожалуйста, отправьте число (например: 15):")
        schedule_delete(sent, delay=5)
        return

    count = max(1, min(int(text), 100))
    data = await state.get_data()
    action = data.get("action", "poop")
    target = data.get("target")
    chat_id = data.get("chat_id", message.chat.id)
    await state.clear()

    await execute_reaction_action(message, chat_id, target, count, is_poop=(action == "poop"))


async def execute_reaction_action(
    message: types.Message,
    chat_id: int,
    target: str,
    count: int,
    is_poop: bool,
    target_user_id: int | None = None,
):
    display_target = html.escape(target) if target_user_id is not None else f"@{html.escape(target)}"
    if message.chat.type == "private":
        target_chat_id = get_last_chat_for_user(user_id=target_user_id) if target_user_id is not None else get_last_chat_for_user(username=target)
        if not target_chat_id:
            sent = await message.reply(f"ℹ️ В базе пока нет сообщений от <b>{display_target}</b>.")
            schedule_delete(sent, delay=5)
            return
        chat_id = target_chat_id

    msg_ids = get_user_messages(chat_id, user_id=target_user_id, limit=count) if target_user_id is not None else get_user_messages(chat_id, username=target, limit=count)
    if not msg_ids:
        sent = await message.reply(f"ℹ️ В базе чата не найдено сообщений от <b>{display_target}</b>.")
        schedule_delete(sent, delay=5)
        return

    verb = "Ставлю 💩" if is_poop else "Снимаю реакции"
    status_msg = await message.reply(f"⏳ {verb} на {len(msg_ids)} сообщений от {display_target}...")
    success = await apply_reactions(chat_id, msg_ids, add_poop=is_poop)

    done_verb = "поставлены на" if is_poop else "удалены с"
    await status_msg.edit_text(
        f"✅ Реакции 💩 успешно {done_verb} <b>{success}</b> из {len(msg_ids)} сообщений от <b>{display_target}</b>!"
    )
    schedule_delete(status_msg, delay=5)


@dp.callback_query(F.data == "btn_cancel")
async def cb_cancel_all(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    await state.clear()
    _PENDING_MEDIA_BY_USER.pop(callback.from_user.id, None)
    await callback.answer("Отменено")
    try:
        await callback.message.delete()
    except Exception:
        pass


@dp.message(Command(commands=["help"]), any_state)
@dp.message(F.text.in_({"ℹ️ Помощь", "Помощь", "help"}), any_state)
async def cmd_help(message: types.Message, state: FSMContext):
    await state.clear()
    kb = get_root_reply_keyboard() if is_admin(message.from_user) else None
    sent = await message.reply(
        "📖 <b>Центр помощи:</b>\n\n"
        "1. <b>Выбор режима (/start, /menu):</b>\n"
        "   • «💩 Реакции» — Лиза, Таня, цели, авто-💩, бомбардировка и стикеры\n"
        "   • «🎮 Игры» — админ-панель игры «Таня vs Бывшие»: правка ХП/урона/ОД/множителей в БД, игроки, режимы, сброс очков с сохранением имён\n\n"
        "2. <b>Загрузка стикеров:</b>\n"
        "   Отправьте боту стикер, фото или анимацию в личные сообщения — он спросит, к кому привязать!\n\n"
        "3. <b>Команды в группах:</b>\n"
        "   • <code>/everyone</code> [текст] — тегнуть всех участников (для админов группы)\n"
        "   • <code>/game</code> и <code>/top</code> — мини-игра «Таня vs Бывшие» и рейтинг\n"
        "   • Сообщения админ-меню бота исчезают через 5–10 секунд!",
        reply_markup=kb
    )
    schedule_delete(sent, delay=10)


@dp.message(Command(commands=["menu"]), any_state)
async def cmd_menu(message: types.Message, state: FSMContext):
    await cmd_start(message, state)


# --- HTML5-Игра: Таня против Бывших ---

STATIC_GAME_DIR = Path(__file__).parent / "static" / "game"


def get_public_url() -> str:
    url = (
        os.getenv("PUBLIC_URL")
        or os.getenv("RENDER_EXTERNAL_URL")
        or "https://botyara-lizyara.onrender.com"
    ).strip().rstrip("/")
    return url


def get_game_short_name() -> str:
    return os.getenv("GAME_SHORT_NAME", "tanya_vs_ex").strip()


_GAME_AUTH_OK_TEXT = (
    "✅ <b>Вы успешно авторизованы!</b>\n\n"
    "Прогресс привязан к твоему Telegram-аккаунту. Открывай игру кнопкой ниже."
)


def build_user_game_url(user: types.User, chat_id: int | None = None, message_id: int | None = None, inline_message_id: str | None = None, base: str | None = None) -> str:
    payload = {
        "uid": user.id,
        "un": user.username or "",
        "fn": user.full_name or user.first_name or "Игрок",
        "cid": chat_id,
        "mid": message_id,
        "imid": inline_message_id,
    }
    token = sign_game_token(payload)
    return f"{base or get_public_url()}/game/?token={token}"


def build_game_reply_markup(user: types.User | None = None, private: bool = False) -> InlineKeyboardMarkup:
    # В личке web_app-кнопка открывает игру без зашитого token=: Telegram передаёт
    # актуальный initData того, кто нажал кнопку, а браузерная ссылка выдаётся
    # персонально нажавшему через callback_data.
    if user and private:
        game_url = f"{get_public_url()}/game/"
        rows = [
            [InlineKeyboardButton(text="🎮 Играть: Таня vs Бывшие", web_app=WebAppInfo(url=game_url))],
            [InlineKeyboardButton(text="🌐 Открыть в браузере", callback_data="game_open_browser")],
            [InlineKeyboardButton(text="🏆 Глобальный рейтинг", callback_data="game_leaderboard")],
        ]
        return InlineKeyboardMarkup(inline_keyboard=rows)
    # В группе и инлайн-сообщениях никогда не зашиваем чужой token= в общую URL-кнопку:
    # каждый нажавший получает свою личную ссылку через callback_data.
    rows = [
        [InlineKeyboardButton(text="🎮 Играть: Таня vs Бывшие", callback_game=CallbackGame())],
        [InlineKeyboardButton(text="🌐 Открыть в браузере", callback_data="game_open_browser")],
        [InlineKeyboardButton(text="🏆 Глобальный рейтинг", callback_data="game_leaderboard")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _send_game_card(chat_id: int):
    """Карточка игры с обложкой (фото из BotFather) — в личке её показывают перед кнопками запуска."""
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🎮 Играть: Таня vs Бывшие", callback_game=CallbackGame()),
    ]])
    try:
        await bot.send_game(chat_id=chat_id, game_short_name=get_game_short_name(), reply_markup=kb)
    except TelegramBadRequest as e:
        logging.warning(f"send_game card failed (short_name={get_game_short_name()}): {e.message}")


def _build_leaderboard_refresh_markup(tab: str = "global") -> InlineKeyboardMarkup:
    g_txt = "✅ 🏆 Сюжет" if tab == "global" else "🏆 Сюжет"
    e_txt = "✅ ♾ Бесконечный" if tab == "endless" else "♾ Бесконечный"
    r_txt = "✅ 👑 Ивент" if tab == "raid" else "👑 Ивент"
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=g_txt, callback_data="game_leaderboard_tab:global"),
            InlineKeyboardButton(text=e_txt, callback_data="game_leaderboard_tab:endless"),
            InlineKeyboardButton(text=r_txt, callback_data="game_leaderboard_tab:raid"),
        ],
        [InlineKeyboardButton(text="🔄 Обновить", callback_data=f"game_leaderboard_refresh:{tab}")],
    ])


def format_endless_leaderboard_text(
    rows: list[dict],
    requester_id: int | None = None,
) -> str:
    header = "♾ <b>РЕЙТИНГ: БЕСКОНЕЧНЫЙ РЕЖИМ</b>\n"
    if not rows:
        return header + "\nПока пусто. Зайди в Бесконечный режим и поставь рекорд!"
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = [header]
    for r in rows[:15]:
        m = medals.get(r["rank"], f"{r['rank']}.")
        name = html.escape((r.get("display_name") or "Игрок").strip() or "Игрок")
        if r.get("username"):
            name += f" (@{html.escape(r['username'])})"
        you = " ⬅️ ТЫ" if requester_id and r["user_id"] == requester_id else ""
        lines.append(
            f"{m} <b>{name}</b> — Волна <b>{r.get('endless_best_wave', 0)}</b> · <b>{r.get('endless_best_score', 0)}</b> очк.{you}"
        )
    return "\n".join(lines)


def format_raid_leaderboard_text(
    rows: list[dict],
    requester_id: int | None = None,
    ev: dict | None = None,
) -> str:
    ev = ev or get_raid_event()
    cur_hp = int(ev.get("current_hp", 0) or 0)
    max_hp = max(1, int(ev.get("max_hp", 500000) or 500000))
    pct = round((cur_hp / max_hp) * 100, 1)
    header = (
        f"👑 <b>РЕЙТИНГ ИВЕНТА: {html.escape(ev.get('boss_name') or 'ВЛАДОСОС')}</b>\n"
        f"<i>HP босса: {cur_hp:,} / {max_hp:,} ({pct}%)</i>\n"
    ).replace(",", " ")
    if not rows:
        return header + "\nПока никто не нанёс урон. Запусти <code>/game</code> и врывайся в рейд!"
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = [header]
    for r in rows[:15]:
        m = medals.get(r["rank"], f"{r['rank']}.")
        name = html.escape((r.get("display_name") or "Игрок").strip() or "Игрок")
        if r.get("username"):
            name += f" (@{html.escape(r['username'])})"
        you = " ⬅️ ТЫ" if requester_id and r["user_id"] == requester_id else ""
        total_dmg = f"{int(r.get('total_damage', 0)):,}".replace(",", " ")
        best_dmg = f"{int(r.get('best_run_damage', 0)):,}".replace(",", " ")
        lines.append(
            f"{m} <b>{name}</b> — <b>{total_dmg}</b> урона (макс: {best_dmg}, кентов: {r.get('kents_killed', 0)}){you}"
        )
    return "\n".join(lines)


def format_leaderboard_text(
    rows: list[dict],
    requester_id: int | None = None,
    meta: dict | None = None,
) -> str:
    if not rows:
        return "🏆 <b>Рейтинг «Таня vs Бывшие» пуст!</b>\n\nЗапусти <code>/game</code> и стань первым, кто пройдёт до Никиты (10/10)!"

    total_players = meta["total_players"] if meta and meta.get("total_players") else len(rows)
    player_rank = meta.get("player_rank") if meta else None

    boss_by_stage = {b["stage"]: f"{b['name']} ({b['rating']}/10)" for b in BOSSES}
    lines = [
        "🏆 <b>ГЛОБАЛЬНЫЙ РЕЙТИНГ: ТАНЯ VS БЫВШИЕ (90-е)</b>",
        f"<i>Общий по всем чатам · Игроков: {total_players}</i>\n",
    ]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    shown_ids = set()
    for r in rows[:15]:
        shown_ids.add(r["user_id"])
        m = medals.get(r["rank"], f"{r['rank']}.")
        name = html.escape((r.get("display_name") or "Игрок").strip() or "Игрок")
        if r.get("username"):
            name += f" (@{html.escape(r['username'])})"
        stage = r["max_stage"]
        stage_label = "👑 ВСЕХ РАЗЪЕБАЛА" if stage >= 8 and r["wins_count"] > 0 else (
            f"до {boss_by_stage.get(stage, f'ур.{stage}')}" if stage > 0 else "старт"
        )
        turns_txt = f" · ⚡ {r['best_turns']} х." if r.get("best_turns") else ""
        you = " ⬅️ ТЫ" if requester_id and r["user_id"] == requester_id else ""
        score_val = int(r.get("leaderboard_score") or r.get("best_score") or 0)
        lines.append(
            f"{m} <b>{name}</b> — <b>{score_val}</b> очк. ({stage_label}, побед: {r['wins_count']}{turns_txt}){you}"
        )
    if requester_id and player_rank and requester_id not in shown_ids:
        lines.append(f"\n📍 <b>Твоё место в мире: #{player_rank}</b>")
    return "\n".join(lines)


def format_leaderboard_alert(
    rows: list[dict],
    requester_id: int | None = None,
    meta: dict | None = None,
) -> str:
    """Компактная сводка глобального рейтинга (<= 200 символов) для inline-сообщений."""
    if not rows:
        return "🏆 Глобальный рейтинг пока пуст!\nЖми «Играть» и стань первым до Никиты (10/10)!"

    total_players = meta["total_players"] if meta and meta.get("total_players") else len(rows)
    player_rank = meta.get("player_rank") if meta else None
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}

    header = f"🏆 ГЛОБАЛЬНЫЙ РЕЙТИНГ ({total_players})"
    row_lines = []
    for r in rows[:4]:
        m = medals.get(r["rank"], f"{r['rank']}.")
        raw_name = (r.get("display_name") or r.get("username") or "Игрок").strip() or "Игрок"
        short_name = raw_name[:12] + ("…" if len(raw_name) > 12 else "")
        crown = " 👑" if r["max_stage"] >= 8 and r["wins_count"] > 0 else ""
        mark = " ⬅" if requester_id and r["user_id"] == requester_id else ""
        score_val = int(r.get("leaderboard_score") or r.get("best_score") or 0)
        row_lines.append(f"{m} {short_name} — {score_val}{crown}{mark}")

    footer = (
        f"📍 Твоё место: #{player_rank}"
        if player_rank
        else "🎯 Сыграй партию, чтобы попасть в топ!"
    )
    hint = "Все игроки: /top или «РЕЙТИНГ» в игре"

    candidates = [
        "\n".join([header, *row_lines, footer, hint]),
        "\n".join([header, *row_lines[:3], footer, hint]),
        "\n".join([header, *row_lines[:3], footer]),
        "\n".join([header, *row_lines[:2], footer]),
    ]
    for candidate in candidates:
        if len(candidate) <= 200:
            return candidate
    return candidates[-1][:200]


async def _launch_game_in_chat(chat: types.Chat, caller: types.User, reply_to: types.Message):
    cfg = get_client_game_config()
    st = cfg.get("admin_settings", {})
    if st.get("maintenance") and not has_maintenance_user_access(caller):
        sent = await reply_to.reply(f"🛠 {html.escape(st.get('maintenance_msg') or 'Игра на техобслуживании!')}")
        schedule_delete(sent, delay=8)
        return
    short_name = get_game_short_name()
    kb = build_game_reply_markup(user=caller)
    try:
        await bot.send_game(
            chat_id=chat.id,
            game_short_name=short_name,
            reply_markup=kb
        )
    except TelegramBadRequest as e:
        logging.warning(f"send_game fallback (short_name={short_name}): {e.message}")
        direct_url = build_user_game_url(caller, chat_id=chat.id)
        fallback_rows = []
        if chat.type == "private":
            fallback_rows.append([InlineKeyboardButton(text="🎮 Открыть игру (WebApp)", web_app=WebAppInfo(url=direct_url))])
        else:
            fallback_rows.append([InlineKeyboardButton(text="🎮 Открыть игру (HTML5)", url=direct_url)])
        fallback_rows.append([InlineKeyboardButton(text="🏆 Глобальный рейтинг", callback_data="game_leaderboard")])
        await reply_to.reply(
            "🃏 <b>Таня vs Бывшие (90-е Edition)</b>\n\n"
            "Чтобы игра открывалась через встроенную карточку Telegram (<code>sendGame</code>) для всех участников группы:\n"
            "1. Откройте @BotFather → <code>/newgame</code>\n"
            "2. Выберите этого бота и задайте short name: <code>" + short_name + "</code>\n\n"
            "👇 А пока можно зайти и протестить напрямую по кнопке:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=fallback_rows)
        )


@dp.message(F.text.in_({"🎮 Игра", "🎮 Запустить игру", "Игра"}), any_state)
@dp.message(Command(commands=["game"]), any_state)
async def cmd_game(message: types.Message, state: FSMContext):
    await state.clear()
    if message.chat.type == "private" and message.from_user:
        await _send_game_card(message.chat.id)
        await message.reply(_GAME_AUTH_OK_TEXT, reply_markup=build_game_reply_markup(message.from_user, private=True))
        return
    await _launch_game_in_chat(message.chat, message.from_user, message)


@dp.callback_query(F.game_short_name)
async def cb_launch_html5_game(callback: CallbackQuery):
    cfg = get_client_game_config()
    st = cfg.get("admin_settings", {})
    if st.get("maintenance") and not has_maintenance_user_access(callback.from_user):
        await callback.answer(f"🛠 {st.get('maintenance_msg') or 'Игра на техобслуживании!'}"[:200], show_alert=True)
        return
    url = build_user_game_url(
        user=callback.from_user,
        chat_id=callback.message.chat.id if callback.message else None,
        message_id=callback.message.message_id if callback.message else None,
        inline_message_id=callback.inline_message_id
    )
    await callback.answer(url=url)


@dp.callback_query(F.data == "game_open_browser")
async def cb_game_open_browser(callback: CallbackQuery):
    if not callback.from_user:
        await callback.answer()
        return
    cfg = get_client_game_config()
    st = cfg.get("admin_settings", {})
    if st.get("maintenance") and not has_maintenance_user_access(callback.from_user):
        await callback.answer(f"🛠 {st.get('maintenance_msg') or 'Игра на техобслуживании!'}"[:200], show_alert=True)
        return
    personal_url = build_user_game_url(
        user=callback.from_user,
        chat_id=callback.message.chat.id if callback.message else None,
        message_id=callback.message.message_id if callback.message else None,
        inline_message_id=callback.inline_message_id,
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Запустить со своего профиля", url=personal_url)],
    ])
    try:
        await bot.send_message(
            chat_id=callback.from_user.id,
            text="🌐 <b>Твоя личная ссылка для игры в браузере:</b>\n(привязана только к твоему профилю)",
            reply_markup=kb,
        )
        await callback.answer("Отправил твою личную ссылку в ЛС!")
    except Exception:
        await callback.answer("Напиши боту /start в личку, чтобы получить свою ссылку!", show_alert=True)


async def _fetch_worker_leaderboard() -> dict | None:
    """Читает актуальный рейтинг с Cloudflare Worker D1, чтобы бот совпадал с игрой."""
    import urllib.request
    base = (get_public_url() or "").rstrip("/")
    if not base.startswith("http"):
        return None
    url = f"{base}/api/game/leaderboard"
    def _get():
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "telegram-poop-bot/1.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            return json.loads(resp.read().decode("utf-8"))
    try:
        data = await asyncio.to_thread(_get)
        return data if isinstance(data, dict) and data.get("ok") else None
    except Exception as e:
        logging.debug(f"worker leaderboard fetch fallback: {e}")
        return None


def _normalize_worker_rows(rows: list | None) -> list[dict]:
    from db.game_scores import is_hidden_from_leaderboard
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        uid_val = int(r.get("user_id") or 0)
        uname_val = str(r.get("username") or "")
        if is_hidden_from_leaderboard(uid_val, uname_val):
            continue
        out.append({
            "rank": len(out) + 1,
            "user_id": uid_val,
            "username": uname_val,
            "display_name": str(r.get("display_name") or "Игрок"),
            "best_score": int(r.get("leaderboard_score") or r.get("best_score") or 0),
            "leaderboard_score": int(r.get("leaderboard_score") or r.get("best_score") or 0),
            "max_stage": int(r.get("max_stage") or 0),
            "wins_count": int(r.get("wins_count") or 0),
            "best_turns": r.get("best_turns"),
            "endless_best_wave": int(r.get("endless_best_wave") or 0),
            "endless_best_score": int(r.get("endless_best_score") or 0),
            "best_run_damage": int(r.get("best_run_damage") or 0),
            "total_damage": int(r.get("total_damage") or 0),
        })
    return out


async def _load_leaderboard_data(tab: str, uid: int | None):
    live = await _fetch_worker_leaderboard()
    if live:
        total_players = int(live.get("total_players") or 0)
        if tab == "raid":
            rows = _normalize_worker_rows(live.get("raid_leaderboard"))
            ev = live.get("raid") or get_raid_event()
            return rows, {"total_players": total_players, "player_rank": None}, ev
        if tab == "endless":
            rows = _normalize_worker_rows(live.get("endless_leaderboard"))
            return rows, {"total_players": total_players, "player_rank": None}, None
        rows = _normalize_worker_rows(live.get("leaderboard"))
        p_rank = next((r["rank"] for r in rows if uid and r["user_id"] == uid), None)
        return rows, {"total_players": total_players or len(rows), "player_rank": p_rank}, None
    if tab == "raid":
        return get_raid_leaderboard(limit=15), {}, get_raid_event()
    if tab == "endless":
        return get_endless_leaderboard(limit=15), {}, None
    return get_game_leaderboard(limit=15), get_game_leaderboard_meta(uid), None


@dp.inline_query()
async def inline_game_query(inline_query: InlineQuery):
    short_name = get_game_short_name()
    uid = inline_query.from_user.id if inline_query.from_user else None
    rows, meta, _ = await _load_leaderboard_data("global", uid)
    lb_text = format_leaderboard_text(rows, requester_id=uid, meta=meta)

    if rows:
        leader = rows[0]
        leader_name = (leader.get("display_name") or leader.get("username") or "Лидер").strip()
        lb_desc = f"Игроков: {meta['total_players']} · #1 {leader_name} ({leader['best_score']} очк.)"
    else:
        lb_desc = "Пока пусто — отправь в чат или стань первым!"

    game_result = InlineQueryResultGame(
        id=short_name,
        game_short_name=short_name,
        reply_markup=build_game_reply_markup(user=inline_query.from_user),
    )
    leaderboard_result = InlineQueryResultArticle(
        id="global_leaderboard",
        title="🏆 Глобальный рейтинг — Таня vs Бывшие",
        description=lb_desc[:120],
        input_message_content=InputTextMessageContent(
            message_text=lb_text,
            parse_mode=ParseMode.HTML,
        ),
        reply_markup=_build_leaderboard_refresh_markup(),
    )

    q = (inline_query.query or "").strip().lower()
    want_top_first = any(k in q for k in ("топ", "top", "рейт", "rank", "лидер", "таблиц"))
    results = [leaderboard_result, game_result] if want_top_first else [game_result, leaderboard_result]
    await inline_query.answer(results=results, cache_time=5, is_personal=True)


@dp.message(F.text.in_({"🏆 Рейтинг", "🏆 Глобальный рейтинг", "Рейтинг"}), any_state)
@dp.message(Command(commands=["top", "rating"]), any_state)
async def cmd_game_leaderboard(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id if message.from_user else None
    rows, meta, _ = await _load_leaderboard_data("global", uid)
    text = format_leaderboard_text(rows, requester_id=uid, meta=meta)
    await message.reply(text, reply_markup=_build_leaderboard_refresh_markup())


@dp.callback_query(F.data == "game_leaderboard")
async def cb_game_leaderboard(callback: CallbackQuery):
    uid = callback.from_user.id
    rows, meta, _ = await _load_leaderboard_data("global", uid)
    if callback.message:
        text = format_leaderboard_text(rows, requester_id=uid, meta=meta)
        await callback.message.answer(text, reply_markup=_build_leaderboard_refresh_markup())
        await callback.answer()
    else:
        alert_text = format_leaderboard_alert(rows, requester_id=uid, meta=meta)
        await callback.answer(alert_text, show_alert=True)


@dp.callback_query((F.data == "game_leaderboard_refresh") | F.data.startswith("game_leaderboard_refresh:") | F.data.startswith("game_leaderboard_tab:"))
async def cb_game_leaderboard_refresh(callback: CallbackQuery):
    uid = callback.from_user.id
    data = getattr(callback, "data", "") or ""
    tab = "raid" if data.endswith(":raid") else ("endless" if data.endswith(":endless") else "global")
    is_tab_switch = data.startswith("game_leaderboard_tab:")
    rows, meta, ev = await _load_leaderboard_data(tab, uid)
    if tab == "raid":
        text = format_raid_leaderboard_text(rows, requester_id=uid, ev=ev or get_raid_event())
    elif tab == "endless":
        text = format_endless_leaderboard_text(rows, requester_id=uid)
    else:
        text = format_leaderboard_text(rows, requester_id=uid, meta=meta)
    kb = _build_leaderboard_refresh_markup(tab)
    try:
        if callback.message:
            await callback.message.edit_text(text, reply_markup=kb)
        elif callback.inline_message_id:
            await bot.edit_message_text(
                inline_message_id=callback.inline_message_id,
                text=text,
                reply_markup=kb,
            )
        tab_answer = (
            "👑 Рейтинг ивента"
            if is_tab_switch and tab == "raid"
            else (
                "♾ Бесконечный режим"
                if is_tab_switch and tab == "endless"
                else ("🏆 Глобальный рейтинг" if is_tab_switch else "🔄 Рейтинг обновлён!")
            )
        )
        await callback.answer(tab_answer)
    except TelegramBadRequest as e:
        if "message is not modified" in str(e.message).lower():
            await callback.answer("✅ Рейтинг уже актуален!")
        else:
            logging.debug(f"game_leaderboard_refresh note: {e.message}")
            await callback.answer()


# --- Режимы меню и Админ-панель игры ---

_CARD_FIELD_META = {
    "cost": ("💰 ОД", 1, 0, 6),
    "dmg": ("⚔️ Урон", 2, 0, 500),
    "base": ("⚔️ Баз. урон", 2, 0, 500),
    "block": ("🛡 Щит", 2, 0, 500),
    "poison": ("☠️ Яд", 2, 0, 200),
    "heal": ("💚 Хил", 2, 0, 500),
    "self_dmg": ("🩸 Себе урон", 1, 0, 90),
}

_HERO_FIELD_META = {
    "max_hp": ("❤️ Макс. HP", 10, 10, 999),
    "energy_per_turn": ("⚡ ОД за ход", 1, 1, 10),
    "ult_dmg": ("🔥 Ульта (база)", 3, 1, 999),
    "ult_dmg_high": ("🔥 Ульта (8-10/10)", 3, 1, 999),
    "ult_block": ("🛡 Ульта (щит)", 2, 0, 500),
}

_ALLY_FIELD_META = {
    "liza": [
        ("cooldown", "⏳ Кулдаун (х.)", 1, 1, 10),
        ("required_uses", "🎯 До ульты", 1, 1, 10),
        ("skill1_block", "🛡 Скилл 1 Щит", 2, 0, 200),
        ("skill1_dmg", "⚔️ Скилл 1 Урон", 2, 0, 200),
        ("skill2_dmg", "⚔️ Скилл 2 Урон", 2, 0, 200),
        ("ult_dmg", "☠️ Ульта Урон", 3, 1, 500),
        ("ult_poison", "☠️ Ульта Яд", 1, 0, 100),
    ],
    "rita": [
        ("cooldown", "⏳ Кулдаун (х.)", 1, 1, 10),
        ("required_uses", "🎯 До ульты", 1, 1, 10),
        ("skill1_dmg", "🏏 Бита (база)", 2, 1, 500),
        ("skill1_dmg_high", "🏏 Бита (8-10/10)", 2, 1, 500),
        ("skill2_heal", "🍝 Карбонара Хил", 2, 0, 500),
        ("ult_heal", "💚 Ульта Хил", 2, 0, 500),
        ("ult_block", "🛡 Ульта Щит", 2, 0, 500),
        ("ult_dmg", "⚔️ Ульта (база)", 3, 1, 500),
        ("ult_dmg_high", "⚔️ Ульта (8-10/10)", 3, 1, 500),
    ],
}

_MULT_FIELD_META = {
    "enemy_hp": ("❤️ ХП врагов", 0.1, 10.0),
    "enemy_dmg": ("⚔️ Урон врагов", 0.1, 10.0),
    "player_dmg": ("💥 Урон Тани", 0.1, 10.0),
    "score": ("🏆 Очки", 0.0, 20.0),
}


def _find_enemy_in_cfg(cfg: dict, enemy_id: str) -> tuple[dict | None, int, bool]:
    for s_idx, b in enumerate(cfg.get("bosses", [])):
        if b["id"] == enemy_id:
            return b, s_idx, False
        for cr in b.get("creeps", []):
            if cr["id"] == enemy_id:
                return cr, s_idx, True
    return None, 0, False


def _get_base_cfg_no_mult(ov: dict) -> dict:
    clean_ov = dict(ov or {})
    clean_ov["multipliers"] = {}
    return get_client_game_config(clean_ov)


def _spec_back_cb(spec: str) -> str:
    parts = spec.split(":")
    kind = parts[0]
    if kind == "hero":
        return "gadmin:bal:hero"
    if kind in ("ehp", "esc"):
        return f"gadmin:en:{parts[1]}"
    if kind == "mv":
        return f"gadmin:mv:{parts[1]}:{parts[2]}"
    if kind == "cd":
        return f"gadmin:cd:{parts[1]}"
    if kind == "al":
        return f"gadmin:al:{parts[1]}"
    if kind == "mult":
        return "gadmin:bal:mult"
    if kind == "pl":
        return f"gadmin:pl:{parts[1]}"
    if kind == "meta":
        return f"gadmin:plmeta:{parts[1]}"
    if kind == "st":
        return "gadmin:settings"
    if kind == "tester":
        return "gadmin:testers:0"
    if kind == "plsearch":
        return "gadmin:players:0"
    if kind == "raid":
        return f"gadmin:raid:{parts[1]}" if len(parts) >= 3 else "gadmin:raid"
    if kind == "raiddmg":
        return f"gadmin:raid:{parts[1]}" if len(parts) >= 3 else "gadmin:raid"
    return "gadmin:home"


def _read_spec_info(spec: str) -> tuple[str, object, str, int | float, int | float]:
    """Возвращает (label, current_val, kind_type['int'|'float'|'str'], lo, hi) для любой настройки."""
    parts = spec.split(":")
    kind = parts[0]
    ov = get_game_overrides()
    base_cfg = _get_base_cfg_no_mult(ov)

    if kind == "hero":
        field = parts[1]
        label, _, lo, hi = _HERO_FIELD_META[field]
        hero = base_cfg["hero"]
        val_map = {
            "max_hp": hero["max_hp"],
            "energy_per_turn": hero["energy_per_turn"],
            "ult_dmg": hero["ult"]["dmg"],
            "ult_dmg_high": hero["ult"]["dmg_high"],
            "ult_block": hero["ult"]["block"],
        }
        return f"Таня · {label}", val_map[field], "int", lo, hi

    if kind in ("ehp", "esc"):
        eid = parts[1]
        enemy, _, _ = _find_enemy_in_cfg(base_cfg, eid)
        if not enemy:
            return eid, 0, "int", 1, 9999
        if kind == "ehp":
            return f"{enemy['name']} · ❤️ Макс. HP", enemy["max_hp"], "int", 1, 9999
        return f"{enemy['name']} · 🏆 Награда очков", enemy.get("score_reward", 0), "int", 0, 99999

    if kind == "mv":
        eid, idx, field = parts[1], int(parts[2]), parts[3]
        enemy, _, _ = _find_enemy_in_cfg(base_cfg, eid)
        mv = enemy["moves"][idx] if enemy and idx < len(enemy.get("moves", [])) else {}
        fld_lbl = {"dmg": "⚔️ Урон", "block": "🛡 Щит", "heal": "💚 Хил"}.get(field, field)
        return f"{enemy['name'] if enemy else eid} · {mv.get('name', idx)} · {fld_lbl}", mv.get(field, 0), "int", 0, 999

    if kind == "cd":
        cid, field = parts[1], parts[2]
        card = base_cfg["cards"][cid]
        label, _, lo, hi = _CARD_FIELD_META[field]
        val = card["cost"] if field == "cost" else card["levels"][0].get(field, 0)
        return f"{card['name']} · {label} (Lv1)", val, "int", lo, hi

    if kind == "al":
        aid, field = parts[1], parts[2]
        ally = base_cfg["allies"][aid]
        meta_row = next((m for m in _ALLY_FIELD_META[aid] if m[0] == field), (field, field, 1, 0, 500))
        val_map = {
            "cooldown": ally["cooldown"],
            "required_uses": ally["ult"]["required_uses"],
            "skill1_block": ally["skills"][0].get("block", 14),
            "skill1_dmg": ally["skills"][0].get("dmg", 6),
            "skill2_dmg": ally["skills"][1].get("dmg", 8),
            "ult_dmg": ally["ult"].get("poison_instant", ally["ult"].get("dmg", 20)),
            "ult_poison": ally["ult"].get("poison_stacks", 6),
            "skill1_dmg_high": ally["skills"][0].get("dmg_high", 26),
            "skill2_heal": ally["skills"][1].get("heal", 18),
            "ult_heal": ally["ult"].get("heal", 22),
            "ult_block": ally["ult"].get("block", 16),
            "ult_dmg_high": ally["ult"].get("dmg_high", 30),
        }
        return f"{ally['name']} · {meta_row[1]}", val_map.get(field, 0), "int", meta_row[3], meta_row[4]

    if kind == "mult":
        key = parts[1]
        label, lo, hi = _MULT_FIELD_META[key]
        val = float((ov.get("multipliers") or {}).get(key, 1.0))
        return f"Множитель · {label}", val, "float", lo, hi

    if kind == "pl":
        uid, field = int(parts[1]), parts[2]
        st = get_player_game_stats(uid) or {}
        if field == "display_name":
            return f"Игрок #{uid} · Имя", st.get("display_name", ""), "str", 1, 120
        bounds = {
            "best_score": ("Очки", 0, 999999),
            "max_stage": ("Макс. этап (0-12)", 0, 12),
            "wins_count": ("Победы", 0, 99999),
            "best_turns": ("Лучшие ходы", 1, 9999),
            "total_damage": ("Суммарный урон", 0, 9999999),
            "total_runs": ("Забеги", 0, 99999),
            "endless_best_score": ("Бесконечный · рекорд очков", 0, 9999999),
            "endless_best_wave": ("Бесконечный · лучшая волна", 0, 999),
        }
        lbl, lo, hi = bounds.get(field, (field, 0, 999999))
        return f"{st.get('display_name', uid)} · {lbl}", st.get(field, 0), "int", lo, hi

    if kind == "st":
        field = parts[1]
        cfg = get_client_game_config(ov)
        st = cfg["admin_settings"]
        lbl = "Текст техработ" if field == "maintenance_msg" else "Баннер события"
        return lbl, st.get(field, ""), "str", 0, 180

    if kind == "raid":
        if len(parts) >= 3:
            eid, field = parts[1], parts[2]
        else:
            eid, field = get_active_event_id(), parts[1]
        ev = get_raid_event(eid)
        if field == "max_hp":
            return f"Ивент · Макс. HP {ev['boss_name']}", ev["max_hp"], "int", 1000, 10000000
        return f"Ивент · Текущее HP {ev['boss_name']}", ev["current_hp"], "int", 0, 10000000

    if kind == "raiddmg":
        if len(parts) >= 3:
            eid, uid = parts[1], int(parts[2])
        else:
            eid, uid = get_active_event_id(), int(parts[1])
        rp = get_raid_participant(event_id=eid, user_id=uid) or {}
        return f"Рейд ({eid}) · Урон #{uid}", rp.get("best_run_damage", 0), "int", 0, 10000000

    if kind == "tester":
        return "Доступ для тестов (@username или ID)", "", "str", 1, 64

    if kind == "plsearch":
        return "Поиск игрока (имя, @username или ID)", "", "str", 1, 64

    if kind == "meta":
        uid, field = int(parts[1]), parts[2]
        mp = get_or_create_meta_profile(uid)
        meta_bounds = {
            "tugriki": ("Тугрики", mp["tugriki"], 0, 9999999),
            "level": ("Уровень (1-60)", mp["level"], 1, 60),
            "xp": ("Опыт (XP)", mp["xp"], 0, 9999999),
            "skill_points_bonus": ("Бонус SP (скиллпоинты)", int(mp["stats"].get("skill_points_bonus", 0)), 0, 999),
            "ascendancy_points_bonus": ("Бонус AP (Восхождение, 0-8)", mp["ascendancy_points_bonus"], 0, 8),
            "free_standard_cases": ("Бесплатные кейсы", int(mp["stats"].get("free_standard_cases", 0)), 0, 999),
        }
        lbl, cur_v, lo, hi = meta_bounds.get(field, (field, 0, 0, 9999999))
        return f"Мета #{uid} · {lbl}", cur_v, "int", lo, hi

    return spec, "", "str", 0, 120


def _parse_admin_number(raw_val) -> float:
    """Число из ввода админа: терпит пробелы/неразрывные пробелы и запятую («5 200 000», «1,5»)."""
    s = str(raw_val).replace(" ", "").replace("\u00a0", "").replace(",", ".")
    return float(s)


def _write_spec_value(spec: str, new_val) -> tuple[bool, str]:
    """Применяет новое значение в БД (settings.game_overrides или game_scores) с валидацией."""
    label, _, kind_type, lo, hi = _read_spec_info(spec)
    if kind_type == "int":
        parsed = max(int(lo), min(int(hi), int(round(_parse_admin_number(new_val)))))
    elif kind_type == "float":
        parsed = round(max(float(lo), min(float(hi), _parse_admin_number(new_val))), 2)
    else:
        parsed = str(new_val or "").strip()[:int(hi)]
        if lo and len(parsed) < lo:
            return False, "Значение не может быть пустым."

    parts = spec.split(":")
    kind = parts[0]
    if kind == "pl":
        uid, field = int(parts[1]), parts[2]
        res = admin_update_player_score(uid, field, parsed)
        if not res:
            return False, "Игрок не найден в БД."
        return True, f"{label} -> <b>{html.escape(str(parsed))}</b>"

    if kind == "raid":
        if len(parts) >= 3:
            eid, field = parts[1], parts[2]
        else:
            eid, field = get_active_event_id(), parts[1]
        if field == "max_hp":
            update_raid_event(eid, max_hp=parsed)
        else:
            update_raid_event(eid, current_hp=parsed)
        return True, f"{label} -> <b>{html.escape(str(parsed))}</b>"

    if kind == "raiddmg":
        if len(parts) >= 3:
            eid, uid = parts[1], int(parts[2])
        else:
            eid, uid = None, int(parts[1])
        admin_set_raid_participant_damage(eid, uid, parsed)
        return True, f"{label} -> <b>{html.escape(str(parsed))}</b>"

    if kind == "meta":
        uid, field = int(parts[1]), parts[2]
        admin_update_meta(uid, field, parsed)
        return True, f"{label} -> <b>{html.escape(str(parsed))}</b>"

    ov = get_game_overrides()
    if kind == "hero":
        ov.setdefault("hero", {})[parts[1]] = parsed
    elif kind in ("ehp", "esc"):
        eid = parts[1]
        key = "max_hp" if kind == "ehp" else "score_reward"
        ov.setdefault("enemies", {}).setdefault(eid, {})[key] = parsed
    elif kind == "mv":
        eid, idx, field = parts[1], parts[2], parts[3]
        ov.setdefault("enemies", {}).setdefault(eid, {}).setdefault("moves", {}).setdefault(idx, {})[field] = parsed
    elif kind == "cd":
        cid, field = parts[1], parts[2]
        ov.setdefault("cards", {}).setdefault(cid, {})[field] = parsed
    elif kind == "al":
        aid, field = parts[1], parts[2]
        ov.setdefault("allies", {}).setdefault(aid, {})[field] = parsed
    elif kind == "mult":
        ov.setdefault("multipliers", {})[parts[1]] = parsed
    elif kind == "st":
        ov.setdefault("settings", {})[parts[1]] = parsed
    else:
        # Неизвестный/опечатанный спек: ничего не пишем в game_overrides.
        return False, "Неизвестная настройка."

    save_game_overrides(ov)
    return True, f"{label} -> <b>{html.escape(str(parsed))}</b>"


def _render_gadmin_home() -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = get_client_game_config(ov)
    agg = get_game_aggregate_stats()
    st = cfg["admin_settings"]
    mult = cfg["multipliers"]
    diffs = summarize_game_overrides(ov)
    ev = get_raid_event()
    testers = st.get("maintenance_testers") or []

    maint_lbl = f"🔴 ВКЛ (тестеров: {len(testers)})" if st["maintenance"] else f"🟢 ВЫКЛ (тестеров: {len(testers)})"
    freeze_lbl = "❄️ ВКЛ" if st["freeze_leaderboard"] else "🟢 ВЫКЛ"
    ann_txt = f"«{html.escape(st['announcement'])}»" if st["announcement"] else "нет"
    mult_txt = f"ХП врагов x{mult['enemy_hp']} · Урон врагов x{mult['enemy_dmg']} · Таня x{mult['player_dmg']} · Очки x{mult['score']}"

    text = (
        "🛠 <b>АДМИН-ПАНЕЛЬ ИГРЫ «ТАНЯ VS БЫВШИЕ»</b>\n\n"
        f"👥 Игроков: <b>{agg['total_players']}</b> (забегов: {agg['total_runs']}, побед: {agg['total_wins']})\n"
        f"♾ Бесконечный: <b>{agg['endless_players']}</b> чел. (макс. волна: <b>{agg['max_endless_wave']}</b>)\n"
        f"⚔️ Актуальный ивент: <b>{html.escape(ev['title'])}</b> ({ev['current_hp']:,}/{ev['max_hp']:,} HP)\n"
        f"⚙️ Правок баланса в БД: <b>{len(diffs)}</b>\n"
        f"⚡ Множители: <code>{mult_txt}</code>\n"
        f"🚧 Техработы: <b>{maint_lbl}</b> · Заморозка топа: <b>{freeze_lbl}</b>\n"
        f"📢 Баннер в игре: {ann_txt}\n\n"
        "👇 <b>Выберите раздел управления:</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Ивенты и Рейды (выбор актуального)", callback_data="gadmin:raid")],
        [
            InlineKeyboardButton(text="🚧 Техработы и режимы", callback_data="gadmin:settings"),
            InlineKeyboardButton(text=f"🧪 Тестеры ({len(testers)})", callback_data="gadmin:testers:0"),
        ],
        [
            InlineKeyboardButton(text="⚙️ Баланс в БД", callback_data="gadmin:balance"),
            InlineKeyboardButton(text=f"👥 Игроки ({agg['total_players']})", callback_data="gadmin:players:0"),
        ],
        [
            InlineKeyboardButton(text="♾ Бесконечный", callback_data="gadmin:endless:0"),
            InlineKeyboardButton(text="📊 Сводка БД", callback_data="gadmin:stats"),
        ],
        [
            InlineKeyboardButton(text="📣 Рассылка", callback_data="gadmin:broadcast"),
            InlineKeyboardButton(text="🧹 Обнулить топ", callback_data="gadmin:reset_prompt"),
        ],
        [
            InlineKeyboardButton(text="🎮 Запустить в чат", callback_data="gadmin:launch_here"),
            InlineKeyboardButton(text="🏠 Главная панель", callback_data="adm"),
        ],
    ])
    return text, kb


def _render_gadmin_balance() -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    diffs = summarize_game_overrides(ov)
    text = (
        "⚙️ <b>РЕДАКТОР БАЛАНСА ИГРЫ В БД</b>\n\n"
        f"🗄 БД: <b>{admin_panel.db_identity()}</b>\n"
        f"Активных правок: <b>{len(diffs)}</b>.\n"
        "Все изменения сохраняются в БД (<code>settings</code>) и <b>сразу действуют</b> в игре при следующем входе!"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👩 Таня (ХП / ОД / Ульта)", callback_data="gadmin:bal:hero")],
        [
            InlineKeyboardButton(text="😈 Боссы и Шестёрки", callback_data="gadmin:bal:enemies"),
            InlineKeyboardButton(text="🃏 Карты Тани", callback_data="gadmin:bal:cards:0"),
        ],
        [
            InlineKeyboardButton(text="👯 Лиза и Рита", callback_data="gadmin:bal:allies"),
            InlineKeyboardButton(text="⚡ Множители xN", callback_data="gadmin:bal:mult"),
        ],
        [
            InlineKeyboardButton(text=f"📋 Правки ({len(diffs)})", callback_data="gadmin:bal:diff"),
            InlineKeyboardButton(text="♻️ Сброс к базе", callback_data="gadmin:bal:reset_prompt"),
        ],
        [InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home")],
    ])
    return text, kb


def _render_gadmin_hero() -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    h = cfg["hero"]
    u = h["ult"]
    text = (
        "👩 <b>ГЕРОИНЯ ТАНЯ (базовые статы в БД)</b>\n\n"
        f"❤️ Макс. HP: <b>{h['max_hp']}</b> (стандарт: {HERO_TANYA['max_hp']})\n"
        f"⚡ Энергия за ход: <b>{h['energy_per_turn']}</b> (стандарт: {HERO_TANYA['energy_per_turn']})\n"
        f"🔥 Ульта «{u['name']}»: <b>{u['dmg']}</b> ур. (по 8-10/10: <b>{u['dmg_high']}</b>), щит <b>+{u['block']}</b>\n"
    )
    rows = []
    vals = {
        "max_hp": h["max_hp"],
        "energy_per_turn": h["energy_per_turn"],
        "ult_dmg": u["dmg"],
        "ult_dmg_high": u["dmg_high"],
        "ult_block": u["block"],
    }
    for field, (lbl, step, _, _) in _HERO_FIELD_META.items():
        cur = vals[field]
        rows.append([
            InlineKeyboardButton(text=f"-{step}", callback_data=f"gadmin:bp:hero:{field}:-{step}"),
            InlineKeyboardButton(text=f"✏️ {lbl}: {cur}", callback_data=f"gadmin:ed:hero:{field}"),
            InlineKeyboardButton(text=f"+{step}", callback_data=f"gadmin:bp:hero:{field}:{step}"),
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Баланс", callback_data="gadmin:balance")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def _render_gadmin_stages() -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    lines = ["😈 <b>БОССЫ И ШЕСТЁРКИ (этапы 1–8)</b>\nВыберите этап для правки ХП и урона:\n"]
    builder = InlineKeyboardBuilder()
    for idx, b in enumerate(cfg["bosses"]):
        cr_hp = "/".join(str(c["max_hp"]) for c in b.get("creeps", []))
        lines.append(f"{b['stage']}. <b>{b['name']}</b> ({b['rating']}/10) — HP {b['max_hp']} | Крипы: {cr_hp}")
        builder.button(text=f"{b['stage']}. {b['name']} ({b['max_hp']} HP)", callback_data=f"gadmin:st:{idx}")
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text="⬅️ Баланс", callback_data="gadmin:balance"))
    return "\n".join(lines), builder.as_markup()


def _render_gadmin_stage_detail(stage_idx: int) -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    b = cfg["bosses"][max(0, min(len(cfg["bosses"]) - 1, stage_idx))]
    lines = [f"😈 <b>ЭТАП {b['stage']}/12 · {b['name']} ({b['rating']}/10)</b>\n"]
    builder = InlineKeyboardBuilder()
    for cr_i, cr in enumerate(b.get("creeps", []), 1):
        lines.append(f"• Крип {cr_i}: <b>{cr['name']}</b> — HP {cr['max_hp']}, очки {cr.get('score_reward', 0)}")
        builder.row(InlineKeyboardButton(text=f"👾 Крип {cr_i}: {cr['name']} ({cr['max_hp']} HP)", callback_data=f"gadmin:en:{cr['id']}"))
    lines.append(f"• БОСС: <b>{b['name']}</b> — HP {b['max_hp']}, очки {b.get('score_reward', 0)}")
    builder.row(InlineKeyboardButton(text=f"👑 Босс: {b['name']} ({b['max_hp']} HP)", callback_data=f"gadmin:en:{b['id']}"))
    builder.row(InlineKeyboardButton(text="⬅️ К этапам", callback_data="gadmin:bal:enemies"))
    return "\n".join(lines), builder.as_markup()


def _render_gadmin_enemy(enemy_id: str) -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    enemy, s_idx, is_creep = _find_enemy_in_cfg(cfg, enemy_id)
    if not enemy:
        return "Враг не найден.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="gadmin:bal:enemies")]])

    kind_lbl = "Шестёрка (крип)" if is_creep else "БОСС"
    lines = [
        f"🎯 <b>{enemy['name']}</b> ({kind_lbl}, этап {s_idx + 1}/12)",
        f"❤️ Макс. HP: <b>{enemy['max_hp']}</b>",
        f"🏆 Очки за победу: <b>{enemy.get('score_reward', 0)}</b>\n",
        "<b>Атаки врага:</b>",
    ]
    rows = [
        [
            InlineKeyboardButton(text="-10", callback_data=f"gadmin:bp:ehp:{enemy_id}:-10"),
            InlineKeyboardButton(text=f"✏️ ❤️ HP: {enemy['max_hp']}", callback_data=f"gadmin:ed:ehp:{enemy_id}"),
            InlineKeyboardButton(text="+10", callback_data=f"gadmin:bp:ehp:{enemy_id}:10"),
        ],
        [
            InlineKeyboardButton(text="-25", callback_data=f"gadmin:bp:esc:{enemy_id}:-25"),
            InlineKeyboardButton(text=f"✏️ 🏆 Очки: {enemy.get('score_reward', 0)}", callback_data=f"gadmin:ed:esc:{enemy_id}"),
            InlineKeyboardButton(text="+25", callback_data=f"gadmin:bp:esc:{enemy_id}:25"),
        ],
    ]
    for m_idx, mv in enumerate(enemy.get("moves", [])):
        extra = []
        if mv.get("block"):
            extra.append(f"щит +{mv['block']}")
        if mv.get("heal"):
            extra.append(f"хил +{mv['heal']}")
        ext_txt = f" ({', '.join(extra)})" if extra else ""
        lines.append(f"{m_idx + 1}. <b>{mv['name']}</b>: урон <b>{mv.get('dmg', 0)}</b>{ext_txt}")
        rows.append([InlineKeyboardButton(text=f"⚔️ {mv['name']} ({mv.get('dmg', 0)} ур.)", callback_data=f"gadmin:mv:{enemy_id}:{m_idx}")])
    rows.append([InlineKeyboardButton(text=f"⬅️ Этап {s_idx + 1}", callback_data=f"gadmin:st:{s_idx}")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def _render_gadmin_move(enemy_id: str, mv_idx: int) -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    enemy, _, _ = _find_enemy_in_cfg(cfg, enemy_id)
    if not enemy or mv_idx >= len(enemy.get("moves", [])):
        return "Атака не найдена.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=f"gadmin:en:{enemy_id}")]])
    mv = enemy["moves"][mv_idx]
    text = (
        f"⚔️ <b>{enemy['name']} · {mv['name']}</b>\n"
        f"Тип: <code>{mv.get('type', 'attack')}</code>\n"
        f"Урон: <b>{mv.get('dmg', 0)}</b>"
        + (f" · Щит: <b>{mv['block']}</b>" if "block" in mv else "")
        + (f" · Хил: <b>{mv['heal']}</b>" if "heal" in mv else "")
    )
    rows = [[
        InlineKeyboardButton(text="-2", callback_data=f"gadmin:bp:mv:{enemy_id}:{mv_idx}:dmg:-2"),
        InlineKeyboardButton(text=f"✏️ Урон: {mv.get('dmg', 0)}", callback_data=f"gadmin:ed:mv:{enemy_id}:{mv_idx}:dmg"),
        InlineKeyboardButton(text="+2", callback_data=f"gadmin:bp:mv:{enemy_id}:{mv_idx}:dmg:2"),
    ]]
    for extra_field, lbl in (("block", "🛡 Щит"), ("heal", "💚 Хил")):
        if extra_field in mv:
            rows.append([
                InlineKeyboardButton(text="-2", callback_data=f"gadmin:bp:mv:{enemy_id}:{mv_idx}:{extra_field}:-2"),
                InlineKeyboardButton(text=f"✏️ {lbl}: {mv[extra_field]}", callback_data=f"gadmin:ed:mv:{enemy_id}:{mv_idx}:{extra_field}"),
                InlineKeyboardButton(text="+2", callback_data=f"gadmin:bp:mv:{enemy_id}:{mv_idx}:{extra_field}:2"),
            ])
    rows.append([InlineKeyboardButton(text=f"⬅️ {enemy['name']}", callback_data=f"gadmin:en:{enemy_id}")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def _render_gadmin_cards(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    all_cards = list(cfg["cards"].values())
    per_page = 6
    max_page = max(0, (len(all_cards) - 1) // per_page)
    page = max(0, min(max_page, page))
    chunk = all_cards[page * per_page:(page + 1) * per_page]

    lines = [f"🃏 <b>КАРТЫ ТАНИ ({page + 1}/{max_page + 1})</b>\nВыберите карту для правки статов (Lv2/Lv3 масштабируются автоматически):\n"]
    builder = InlineKeyboardBuilder()
    for c in chunk:
        lines.append(f"• <b>{c['name']}</b> ({c['cost']} ОД) — {c['short_desc']}")
        builder.button(text=f"🃏 {c['name']} ({c['cost']} ОД)", callback_data=f"gadmin:cd:{c['id']}")
    builder.adjust(2)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text=f"◀️ Стр. {page}", callback_data=f"gadmin:bal:cards:{page - 1}"))
    if page < max_page:
        nav.append(InlineKeyboardButton(text=f"Стр. {page + 2} ▶️", callback_data=f"gadmin:bal:cards:{page + 1}"))
    if nav:
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text="⬅️ Баланс", callback_data="gadmin:balance"))
    return "\n".join(lines), builder.as_markup()


def _render_gadmin_card_detail(card_id: str) -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    card = cfg["cards"].get(card_id)
    if not card:
        return "Карта не найдена.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К картам", callback_data="gadmin:bal:cards:0")]])

    lv0 = card["levels"][0]
    lines = [
        f"🃏 <b>{card['name']}</b> ({'стартовая' if card.get('starter') else 'награда'})",
        f"💰 Цена: <b>{card['cost']} ОД</b>",
        f"📝 Lv1: {lv0['desc']}",
    ]
    if len(card["levels"]) >= 3:
        lines.append(f"✨ Lv2: {card['levels'][1]['short_desc']} · Lv3: {card['levels'][2]['short_desc']}")

    rows = [[
        InlineKeyboardButton(text="-1", callback_data=f"gadmin:bp:cd:{card_id}:cost:-1"),
        InlineKeyboardButton(text=f"✏️ 💰 ОД: {card['cost']}", callback_data=f"gadmin:ed:cd:{card_id}:cost"),
        InlineKeyboardButton(text="+1", callback_data=f"gadmin:bp:cd:{card_id}:cost:1"),
    ]]
    for field, (lbl, step, _, _) in _CARD_FIELD_META.items():
        if field != "cost" and field in lv0:
            cur = lv0[field]
            rows.append([
                InlineKeyboardButton(text=f"-{step}", callback_data=f"gadmin:bp:cd:{card_id}:{field}:-{step}"),
                InlineKeyboardButton(text=f"✏️ {lbl}: {cur}", callback_data=f"gadmin:ed:cd:{card_id}:{field}"),
                InlineKeyboardButton(text=f"+{step}", callback_data=f"gadmin:bp:cd:{card_id}:{field}:{step}"),
            ])
    rows.append([InlineKeyboardButton(text="⬅️ К картам", callback_data="gadmin:bal:cards:0")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def _render_gadmin_allies() -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    liza, rita = cfg["allies"]["liza"], cfg["allies"]["rita"]
    text = (
        "👯 <b>ПОДРУГИ: ЛИЗА И РИТА</b>\n\n"
        f"👱‍♀️ <b>Лиза:</b> КД {liza['cooldown']} х., до ульты {liza['ult']['required_uses']} исп., ульта -{liza['ult']['poison_instant']} + {liza['ult']['poison_stacks']} яда\n"
        f"💃 <b>Рита:</b> КД {rita['cooldown']} х., до ульты {rita['ult']['required_uses']} исп., ульта +{rita['ult']['heal']} HP / +{rita['ult']['block']} щита / -{rita['ult']['dmg']} ур."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👱‍♀️ Настроить Лизу", callback_data="gadmin:al:liza"),
            InlineKeyboardButton(text="💃 Настроить Риту", callback_data="gadmin:al:rita"),
        ],
        [InlineKeyboardButton(text="⬅️ Баланс", callback_data="gadmin:balance")],
    ])
    return text, kb


def _render_gadmin_ally_detail(ally_id: str) -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    cfg = _get_base_cfg_no_mult(ov)
    ally = cfg["allies"][ally_id]
    text = (
        f"👯 <b>{ally['name']}</b> — {ally['title']}\n\n"
        f"• Скилл 1: {ally['skills'][0]['desc']}\n"
        f"• Скилл 2: {ally['skills'][1]['desc']}\n"
        f"• Ульта: {ally['ult']['desc']}"
    )
    rows = []
    for field, lbl, step, _, _ in _ALLY_FIELD_META[ally_id]:
        _, cur, _, _, _ = _read_spec_info(f"al:{ally_id}:{field}")
        rows.append([
            InlineKeyboardButton(text=f"-{step}", callback_data=f"gadmin:bp:al:{ally_id}:{field}:-{step}"),
            InlineKeyboardButton(text=f"✏️ {lbl}: {cur}", callback_data=f"gadmin:ed:al:{ally_id}:{field}"),
            InlineKeyboardButton(text=f"+{step}", callback_data=f"gadmin:bp:al:{ally_id}:{field}:{step}"),
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Подруги", callback_data="gadmin:bal:allies")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def _render_gadmin_multipliers() -> tuple[str, InlineKeyboardMarkup]:
    ov = get_game_overrides()
    mult = get_client_game_config(ov)["multipliers"]
    lines = ["⚡ <b>ГЛОБАЛЬНЫЕ МНОЖИТЕЛИ ИГРЫ</b>\nПозволяют сразу поменять сложность или запустить ивент x2 очков:\n"]
    rows = []
    for key, (lbl, _, _) in _MULT_FIELD_META.items():
        val = mult[key]
        lines.append(f"• {lbl}: <b>x{val}</b>")
        rows.append([InlineKeyboardButton(text=f"✏️ {lbl} (сейчас x{val})", callback_data=f"gadmin:ed:mult:{key}")])
        rows.append([
            InlineKeyboardButton(text="0.75x", callback_data=f"gadmin:mset:{key}:0.75"),
            InlineKeyboardButton(text="1.0x", callback_data=f"gadmin:mset:{key}:1.0"),
            InlineKeyboardButton(text="1.5x", callback_data=f"gadmin:mset:{key}:1.5"),
            InlineKeyboardButton(text="2.0x", callback_data=f"gadmin:mset:{key}:2.0"),
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Баланс", callback_data="gadmin:balance")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def _render_gadmin_players(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    players = get_game_leaderboard(limit=200)
    if not players:
        return (
            "👥 <b>ИГРОКИ В БД</b>\n\nТаблица лидеров пока пуста.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home")]]),
        )
    per_page = 6
    max_page = max(0, (len(players) - 1) // per_page)
    page = max(0, min(max_page, page))
    chunk = players[page * per_page:(page + 1) * per_page]

    lines = [f"👥 <b>ИГРОКИ В БД ({len(players)} чел., стр. {page + 1}/{max_page + 1})</b>\nНажмите на игрока для редактирования:\n"]
    builder = InlineKeyboardBuilder()
    for p in chunk:
        uname = f"@{html.escape(p['username'])}" if p["username"] else f"id:{p['user_id']}"
        lines.append(f"{p['rank']}. <b>{html.escape(p['display_name'])}</b> ({uname}) — <b>{p['best_score']}</b> очк. · эт.{p['max_stage']}/12 · поб.{p['wins_count']}")
        builder.row(InlineKeyboardButton(
            text=f"#{p['rank']} {p['display_name'][:18]} · {p['best_score']} очк.",
            callback_data=f"gadmin:pl:{p['user_id']}"
        ))
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"gadmin:players:{page - 1}"))
    if page < max_page:
        nav.append(InlineKeyboardButton(text="Дальше ▶️", callback_data=f"gadmin:players:{page + 1}"))
    if nav:
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text="🔍 Найти игрока (имя / @username / ID)", callback_data="gadmin:ed:plsearch"))
    builder.row(InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home"))
    return "\n".join(lines), builder.as_markup()


def _render_gadmin_endless(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    players = get_endless_leaderboard(limit=100)
    if not players:
        return (
            "♾ <b>БЕСКОНЕЧНЫЙ РЕЖИМ (РОГАЛИК)</b>\n\nПока нет результатов в бесконечном режиме.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home")]]),
        )
    per_page = 8
    max_page = max(0, (len(players) - 1) // per_page)
    page = max(0, min(max_page, page))
    chunk = players[page * per_page:(page + 1) * per_page]

    lines = [f"♾ <b>БЕСКОНЕЧНЫЙ РЕЖИМ ({len(players)} чел., стр. {page + 1}/{max_page + 1})</b>\nНажмите на игрока для профиля:\n"]
    builder = InlineKeyboardBuilder()
    for p in chunk:
        uname = f"@{html.escape(p['username'])}" if p["username"] else f"id:{p['user_id']}"
        lines.append(
            f"{p['rank']}. <b>{html.escape(p['display_name'])}</b> ({uname}) — "
            f"волна <b>{p['endless_best_wave']}</b> · <b>{p['endless_best_score']:,}</b> очк."
        )
        builder.row(InlineKeyboardButton(
            text=f"#{p['rank']} {p['display_name'][:16]} · В.{p['endless_best_wave']} ({p['endless_best_score']})",
            callback_data=f"gadmin:pl:{p['user_id']}",
        ))
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"gadmin:endless:{page - 1}"))
    if page < max_page:
        nav.append(InlineKeyboardButton(text="Дальше ▶️", callback_data=f"gadmin:endless:{page + 1}"))
    if nav:
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home"))
    return "\n".join(lines), builder.as_markup()


def _render_gadmin_player_detail(uid: int) -> tuple[str, InlineKeyboardMarkup]:
    p = get_player_game_stats(uid)
    if not p:
        return "Игрок не найден в БД.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К игрокам", callback_data="gadmin:players:0")]])
    uname = f"@{html.escape(p['username'])}" if p["username"] else "без username"
    turns = p["best_turns"] if p.get("best_turns") else "—"
    mp = get_or_create_meta_profile(uid)
    tl = get_talents_state(uid)
    from db.game_scores import is_hidden_from_leaderboard
    is_tester = is_maintenance_tester(uid, p.get("username", ""))
    is_hidden = is_hidden_from_leaderboard(uid, p.get("username", ""))
    tester_lbl = "✅ ВКЛ" if is_tester else "❌ ВЫКЛ"
    hidden_lbl = "🙈 СКРЫТ" if is_hidden else "👁 В ТОПЕ"
    endless_w = int(p.get("endless_best_wave") or 0)
    endless_s = int(p.get("endless_best_score") or 0)
    text = (
        f"👤 <b>{html.escape(p['display_name'])}</b> ({uname})\n"
        f"🆔 ID: <code>{p['user_id']}</code> · 🧪 Тест-доступ: <b>{tester_lbl}</b> · <b>{hidden_lbl}</b>\n\n"
        f"🏆 Лучшие очки: <b>{p['best_score']}</b>\n"
        f"📍 Макс. этап: <b>{p['max_stage']} / 12</b>\n"
        f"👑 Побед: <b>{p['wins_count']}</b> · Лучший забег: <b>{turns}</b> х.\n"
        f"♾ Бесконечный: <b>волна {endless_w} · {endless_s:,} очк.</b>\n"
        f"🎮 Всего забегов: <b>{p['total_runs']}</b> · Урон: <b>{p['total_damage']}</b>\n"
        f"💎 Мета V2: <b>Ур. {mp['level']}</b> · <b>{mp['tugriki']} Тугр.</b> · SP: <b>{tl['skill_points_avail']}/{tl['skill_points_total']}</b> · ГГ: <b>{len(mp['unlocked_heroes'])}/6</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 Мета V2.0 (Тугрики, Ур, SP, Карты)", callback_data=f"gadmin:plmeta:{uid}")],
        [InlineKeyboardButton(text=f"🧪 Тест-доступ в техработы: {'УБРАТЬ' if is_tester else 'ВЫДАТЬ'}", callback_data=f"gadmin:pl_tester:{uid}")],
        [InlineKeyboardButton(text=f"{'👁 Вернуть в таблицу лидеров' if is_hidden else '🙈 Скрыть из таблицы лидеров'}", callback_data=f"gadmin:pl_hide:{uid}")],
        [
            InlineKeyboardButton(text="-100 очк.", callback_data=f"gadmin:pladd:{uid}:-100"),
            InlineKeyboardButton(text="+100 очк.", callback_data=f"gadmin:pladd:{uid}:100"),
            InlineKeyboardButton(text="+500 очк.", callback_data=f"gadmin:pladd:{uid}:500"),
        ],
        [
            InlineKeyboardButton(text="✏️ Очки", callback_data=f"gadmin:ed:pl:{uid}:best_score"),
            InlineKeyboardButton(text="✏️ Этап (0-12)", callback_data=f"gadmin:ed:pl:{uid}:max_stage"),
        ],
        [
            InlineKeyboardButton(text="✏️ Победы", callback_data=f"gadmin:ed:pl:{uid}:wins_count"),
            InlineKeyboardButton(text="✏️ Имя в топе", callback_data=f"gadmin:ed:pl:{uid}:display_name"),
        ],
        [
            InlineKeyboardButton(text=f"✏️ ♾ Очки: {endless_s:,}", callback_data=f"gadmin:ed:pl:{uid}:endless_best_score"),
            InlineKeyboardButton(text=f"✏️ ♾ Волна: {endless_w}", callback_data=f"gadmin:ed:pl:{uid}:endless_best_wave"),
        ],
        [
            InlineKeyboardButton(text="🧹 Обнулить (оставить имя)", callback_data=f"gadmin:plreset:{uid}"),
            InlineKeyboardButton(text="🗑 Удалить", callback_data=f"gadmin:pldel:{uid}"),
        ],
        [InlineKeyboardButton(text="⬅️ К списку игроков", callback_data="gadmin:players:0")],
    ])
    return text, kb


def _render_gadmin_player_meta(uid: int) -> tuple[str, InlineKeyboardMarkup]:
    p = get_player_game_stats(uid)
    mp = get_or_create_meta_profile(uid)
    tl = get_talents_state(uid)
    cards = get_player_cards(uid)
    allies = get_player_allies(uid)
    name = html.escape(p["display_name"]) if p else f"Игрок #{uid}"
    sp_b = int(mp["stats"].get("skill_points_bonus", 0))
    free_c = int(mp["stats"].get("free_standard_cases", 0))
    max_ally_lv = max((int(a.get("level", 1)) for a in allies.values()), default=1)
    solo_parts = []
    for eid, cfg in RAID_EVENTS.items():
        sr = get_raid_solo_run(uid, eid)
        cnt = int(sr.get("completions_count", 0)) if sr else 0
        solo_parts.append(f"{cfg.get('boss', {}).get('name', eid)}: {cnt}")
    text = (
        f"💎 <b>МЕТА-ПРОФИЛЬ V2.0: {name}</b>\n"
        f"🆔 ID: <code>{uid}</code>\n\n"
        f"⭐ Уровень: <b>{mp['level']} / 60</b> · XP: <b>{mp['xp']} / {mp['xp_next']}</b>\n"
        f"🪙 Тугрики: <b>{mp['tugriki']}</b> · Беспл. кейсов: <b>{free_c}</b>\n"
        f"🌿 SP: <b>{tl['skill_points_avail']} / {tl['skill_points_total']}</b> (бонус адм.: +{sp_b})\n"
        f"⚡ AP (Восхождение): <b>{tl['ascendancy_points_avail']} / {tl['ascendancy_points_total']}</b> · Сбросов: <b>{tl['reset_count']}</b>\n"
        f"🦸 Герои: <b>{', '.join(mp['unlocked_heroes'])}</b> ({len(mp['unlocked_heroes'])}/6)\n"
        f"👯 Подруг: <b>{len(allies)}</b> (макс. ур. {max_ally_lv}) · 🎨 Косметика: <b>{len(mp['owned_cosmetics'])}</b>\n"
        f"🃏 Открыто карт: <b>{len(cards)}</b> · ⚔️ Соло-рейды: <b>{', '.join(solo_parts)}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="-500 Тугр.", callback_data=f"gadmin:madd:{uid}:tugriki:-500"),
            InlineKeyboardButton(text="+500 Тугр.", callback_data=f"gadmin:madd:{uid}:tugriki:500"),
            InlineKeyboardButton(text="+5000 Тугр.", callback_data=f"gadmin:madd:{uid}:tugriki:5000"),
        ],
        [
            InlineKeyboardButton(text="+1 Ур.", callback_data=f"gadmin:madd:{uid}:level:1"),
            InlineKeyboardButton(text="+5 Ур.", callback_data=f"gadmin:madd:{uid}:level:5"),
            InlineKeyboardButton(text="+5 SP", callback_data=f"gadmin:madd:{uid}:skill_points_bonus:5"),
        ],
        [
            InlineKeyboardButton(text="+1 Кейс", callback_data=f"gadmin:madd:{uid}:free_standard_cases:1"),
            InlineKeyboardButton(text="+5 Кейсов", callback_data=f"gadmin:madd:{uid}:free_standard_cases:5"),
            InlineKeyboardButton(text="🎨 Вся косметика", callback_data=f"gadmin:mact:{uid}:all_cosmetics"),
        ],
        [
            InlineKeyboardButton(text="✏️ Тугрики", callback_data=f"gadmin:ed:meta:{uid}:tugriki"),
            InlineKeyboardButton(text="✏️ Уровень", callback_data=f"gadmin:ed:meta:{uid}:level"),
            InlineKeyboardButton(text="✏️ Бонус SP", callback_data=f"gadmin:ed:meta:{uid}:skill_points_bonus"),
        ],
        [
            InlineKeyboardButton(text="✏️ XP", callback_data=f"gadmin:ed:meta:{uid}:xp"),
            InlineKeyboardButton(text="✏️ Бонус AP", callback_data=f"gadmin:ed:meta:{uid}:ascendancy_points_bonus"),
            InlineKeyboardButton(text="✏️ Кейсы", callback_data=f"gadmin:ed:meta:{uid}:free_standard_cases"),
        ],
        [
            InlineKeyboardButton(text="🔓 Открыть 6 ГГ", callback_data=f"gadmin:mact:{uid}:all_heroes"),
            InlineKeyboardButton(text="♻️ Сброс дерева (0 Т.)", callback_data=f"gadmin:mact:{uid}:reset_tree"),
        ],
        [
            InlineKeyboardButton(text="🃏 Все карты Ур.1", callback_data=f"gadmin:mact:{uid}:cards_1"),
            InlineKeyboardButton(text="👑 Все карты Ур.10", callback_data=f"gadmin:mact:{uid}:cards_10"),
        ],
        [
            InlineKeyboardButton(text="🏆 Владосос Топ-3", callback_data=f"gadmin:mact:{uid}:ev_vlad_top3"),
            InlineKeyboardButton(text="👑 Владосос Топ-1", callback_data=f"gadmin:mact:{uid}:ev_vlad_top1"),
        ],
        [
            InlineKeyboardButton(text="🏆 Соня Топ-3", callback_data=f"gadmin:mact:{uid}:ev_sonya_top3"),
            InlineKeyboardButton(text="👑 Соня Топ-1", callback_data=f"gadmin:mact:{uid}:ev_sonya_top1"),
        ],
        [InlineKeyboardButton(text="⬅️ К игроку", callback_data=f"gadmin:pl:{uid}")],
    ])
    return text, kb


def _render_gadmin_settings() -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_client_game_config()
    st = cfg["admin_settings"]
    testers = st.get("maintenance_testers") or []
    maint_txt = "🔴 ВКЛ (игроки не могут начать)" if st["maintenance"] else "🟢 ВЫКЛ"
    freeze_txt = "❄️ ВКЛ (очки временно не пишутся)" if st["freeze_leaderboard"] else "🟢 ВЫКЛ"
    ann_txt = html.escape(st["announcement"]) if st["announcement"] else "не задан"
    testers_preview = ", ".join(html.escape(t["label"]) for t in testers[:5])
    if len(testers) > 5:
        testers_preview += f" и ещё {len(testers) - 5}"
    text = (
        "🚧 <b>ТЕХРАБОТЫ И РЕЖИМЫ ИГРЫ</b>\n\n"
        f"🚧 <b>Техработы:</b> {maint_txt}\n"
        f"💬 <b>Сообщение техработ:</b> {html.escape(st['maintenance_msg'])}\n"
        f"🧪 <b>Доступ для тестов ({len(testers)}):</b> {testers_preview or 'никого (только владелец)'}\n\n"
        f"❄️ <b>Заморозка рейтинга:</b> {freeze_txt}\n"
        f"📢 <b>Баннер в меню игры:</b> {ann_txt}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🚧 Техработы: {'ВЫКЛЮЧИТЬ' if st['maintenance'] else 'ВКЛЮЧИТЬ'}", callback_data="gadmin:tog:maint")],
        [
            InlineKeyboardButton(text="✏️ Текст техработ", callback_data="gadmin:ed:st:maintenance_msg"),
            InlineKeyboardButton(text=f"🧪 Тестеры ({len(testers)})", callback_data="gadmin:testers:0"),
        ],
        [InlineKeyboardButton(text=f"❄️ Заморозка топа: {'РАЗМОРОЗИТЬ' if st['freeze_leaderboard'] else 'ЗАМОРОЗИТЬ'}", callback_data="gadmin:tog:freeze")],
        [
            InlineKeyboardButton(text="📢 Задать баннер", callback_data="gadmin:ed:st:announcement"),
            InlineKeyboardButton(text="🗑 Убрать баннер", callback_data="gadmin:clr:ann"),
        ],
        [InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home")],
    ])
    return text, kb


def _render_gadmin_testers(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    st = get_admin_settings()
    testers = st.get("maintenance_testers") or []
    players = get_game_leaderboard(limit=100)
    per_page = 6
    max_page = max(0, (len(players) - 1) // per_page) if players else 0
    page = max(0, min(max_page, page))
    chunk = players[page * per_page:(page + 1) * per_page] if players else []

    lines = [
        "🧪 <b>ДОСТУП ДЛЯ ТЕСТОВ (в режиме техработ)</b>\n",
        "Люди из этого списка могут запускать игру и играть во время техработ.\n",
        f"<b>Сейчас имеют доступ ({len(testers)}):</b>",
    ]
    builder = InlineKeyboardBuilder()
    if not testers:
        lines.append("• Пока никого (только владелец)")
    else:
        for idx, t in enumerate(testers):
            lbl = html.escape(t["label"])
            extra = f" (<code>{t['uid']}</code>)" if t.get("uid") and t.get("username") else ""
            lines.append(f"• {lbl}{extra}")
            builder.row(InlineKeyboardButton(text=f"❌ Убрать {t['label'][:24]}", callback_data=f"gadmin:tester_del:{idx}"))

    builder.row(InlineKeyboardButton(text="➕ Добавить по @username или ID", callback_data="gadmin:ed:tester"))
    if testers:
        builder.row(InlineKeyboardButton(text="🗑 Очистить всех тестеров", callback_data="gadmin:tester_clr"))

    if chunk:
        lines.append("\n<b>Быстро выдать/забрать игрокам из БД:</b>")
        for p in chunk:
            uid = int(p["user_id"])
            un = p.get("username") or ""
            active = is_maintenance_tester(uid, un)
            mark = "✅" if active else "➕"
            tag = f"@{un}" if un else f"id:{uid}"
            builder.row(InlineKeyboardButton(
                text=f"{mark} {p['display_name'][:18]} ({tag})",
                callback_data=f"gadmin:tester_tog:{uid}:{page}",
            ))
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"gadmin:testers:{page - 1}"))
        if page < max_page:
            nav.append(InlineKeyboardButton(text="Дальше ▶️", callback_data=f"gadmin:testers:{page + 1}"))
        if nav:
            builder.row(*nav)

    builder.row(
        InlineKeyboardButton(text="🚧 Техработы", callback_data="gadmin:settings"),
        InlineKeyboardButton(text="⬅️ Админ-панель", callback_data="gadmin:home"),
    )
    return "\n".join(lines), builder.as_markup()


def _render_gadmin_stats() -> tuple[str, InlineKeyboardMarkup]:
    agg = get_game_aggregate_stats()
    meta_agg = get_meta_aggregate_stats()
    active_eid = get_active_event_id()
    ev = get_raid_event(active_eid)
    solo_st = get_event_solo_stats(active_eid)
    stage_names = {0: "Старт (0)"}
    for b in BOSSES:
        stage_names[b["stage"]] = f"{b['stage']}. {b['name']}"
    funnel = [f"• {stage_names.get(k, f'Этап {k}')}: <b>{v}</b> чел." for k, v in sorted(agg["stage_counts"].items())]
    text = (
        "📊 <b>СВОДКА ИГРОВОЙ БД</b>\n\n"
        f"👥 Всего игроков: <b>{agg['total_players']}</b> (с забегами: <b>{agg['active_players']}</b>)\n"
        f"🎮 Всего забегов: <b>{agg['total_runs']}</b>\n"
        f"👑 Дошли до победы: <b>{agg['winners_count']}</b> (всего побед: {agg['total_wins']})\n"
        f"🏆 Абсолютный рекорд: <b>{agg['top_score']} очк.</b>\n"
        f"💥 Суммарный урон по бывшим: <b>{agg['total_damage']:,}</b>\n\n"
        f"♾ <b>Бесконечный режим:</b> {agg['endless_players']} чел. · макс. волна <b>{agg['max_endless_wave']}</b> · рекорд <b>{agg['top_endless_score']:,}</b>\n"
        f"💎 <b>Мета V2.0:</b> профилей {meta_agg['meta_players']} · макс. ур. <b>{meta_agg['max_level']}</b> · Тугриков в экономике: <b>{meta_agg['total_tugriki']:,}</b>\n"
        f"⚔️ <b>Активный ивент:</b> {html.escape(ev['title'])} (соло-побед: {solo_st['completions']})\n\n"
        "<b>Распределение по макс. этапу:</b>\n" + ("\n".join(funnel) if funnel else "пока пусто")
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить сводку", callback_data="gadmin:stats")],
        [InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home")],
    ])
    return text, kb


def _render_gadmin_reset_scores_prompt() -> tuple[str, InlineKeyboardMarkup]:
    agg = get_game_aggregate_stats()
    meta_agg = get_meta_aggregate_stats()
    text = (
        "🧹 <b>ОБНУЛЕНИЕ РЕЙТИНГА (С СОХРАНЕНИЕМ ИМЁН)</b>\n\n"
        f"🗄 БД: <b>{admin_panel.db_identity()}</b>\n"
        f"Сейчас в таблице лидеров: <b>{agg['total_players']}</b> игроков.\n\n"
        "При подтверждении у ВСЕХ игроков обнулятся:\n"
        "• очки (<code>best_score = 0</code>)\n"
        "• макс. этап (<code>max_stage = 0</code>)\n"
        "• победы, забеги, урон и лучшие ходы\n\n"
        "✅ <b>Имена и @username останутся в таблице лидеров!</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, обнулить всем (имена оставить)", callback_data="gadmin:reset_confirm")],
        [InlineKeyboardButton(text="💣 Полный сброс: очки + мета (уровни, Тугрики)", callback_data="gadmin:wipe_prompt")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="gadmin:home")],
    ])
    return text, kb


def _render_gadmin_wipe_prompt() -> tuple[str, InlineKeyboardMarkup]:
    agg = get_game_aggregate_stats()
    meta_agg = get_meta_aggregate_stats()
    text = (
        "💣 <b>ПОЛНЫЙ СБРОС ПРОГРЕССА ВСЕХ ИГРОКОВ</b>\n\n"
        f"🗄 БД: <b>{admin_panel.db_identity()}</b>\n"
        f"Игроков в БД: <b>{agg['total_players']}</b> · мета-профилей: <b>{meta_agg['meta_players']}</b> · "
        f"Тугриков в экономике: <b>{meta_agg['total_tugriki']:,}</b>\n\n"
        "Будет стёрто у <b>ВСЕХ</b> игроков:\n"
        "• очки, этапы, победы, забеги, урон, рекорды бесконечного\n"
        "• 💎 уровень и XP, 🪙 все Тугрики, SP/AP и бонусы\n"
        "• 🦸 открытые герои, 🃏 карты и их уровни, 👯 подруги\n"
        "• 🎨 косметика, 🏆 достижения, пити, кейсы, колоды, сейвы\n\n"
        "✅ Останутся только имена и Telegram ID с нулями в топе.\n"
        "⚠️ <b>Действие необратимо. Тугрики и прогресс не восстановить!</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💣 Да, стереть прогресс ВСЕМ игрокам", callback_data="gadmin:wipe_ok")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="gadmin:players:0")],
    ])
    return text, kb


async def _edit_callback_screen(callback: CallbackQuery, text: str, kb: InlineKeyboardMarkup):
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e.message).lower():
            logging.debug(f"gadmin edit note: {e.message}")


# --- Навигация выбора режима (Реакции vs Игры) ---

@dp.message(F.text.in_({"⬅️ Выбор режима", "🔙 Выбор режима", "Выбор режима"}), any_state)
async def cmd_switch_root_mode(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        return
    await message.reply(_get_root_menu_text(), reply_markup=get_root_admin_inline_keyboard())
    if message.chat.type == "private":
        await message.answer("👇 Выберите режим:", reply_markup=get_root_reply_keyboard())


@dp.message(F.text.in_({"💩 Реакции", "Реакции"}), any_state)
async def cmd_mode_reactions(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        return
    await message.reply(_get_reactions_menu_text(), reply_markup=get_all_profiles_inline_keyboard())
    if message.chat.type == "private":
        await message.answer("👇 Кнопки раздела «Реакции» готовы:", reply_markup=get_reactions_reply_keyboard())


@dp.message(F.text.in_({"🎮 Игры", "Игры"}), any_state)
async def cmd_mode_games(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        return
    text, kb = _render_gadmin_home()
    await message.reply(text, reply_markup=kb)
    if message.chat.type == "private":
        await message.answer("👇 Кнопки раздела «Игры и Админка» готовы:", reply_markup=get_games_reply_keyboard())


@dp.message(F.text == "🛠 Админ-панель игры", any_state)
async def cmd_game_admin_reply(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        return
    text, kb = _render_gadmin_home()
    await message.reply(text, reply_markup=kb)


@dp.message(F.text == "⚙️ Баланс (ХП/Урон)", any_state)
async def cmd_game_balance_reply(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        return
    text, kb = _render_gadmin_balance()
    await message.reply(text, reply_markup=kb)


@dp.message(F.text == "🧹 Сбросить рейтинг", any_state)
async def cmd_game_reset_reply(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        return
    text, kb = _render_gadmin_reset_scores_prompt()
    await message.reply(text, reply_markup=kb)


@dp.message(F.text == "📊 Сводка игроков", any_state)
async def cmd_game_stats_reply(message: types.Message, state: FSMContext):
    await state.clear()
    if not is_admin(message.from_user):
        return
    text, kb = _render_gadmin_stats()
    await message.reply(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("menu_mode:"))
async def cb_menu_mode(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ только для владельца", show_alert=True)
        return
    mode = callback.data.split(":", 1)[1]
    if mode == "reactions":
        await _edit_callback_screen(callback, _get_reactions_menu_text(), get_all_profiles_inline_keyboard())
        if callback.message and callback.message.chat.type == "private":
            await callback.message.answer("👇 Клавиатура «Реакции» включена:", reply_markup=get_reactions_reply_keyboard())
    elif mode == "games":
        text, kb = _render_gadmin_home()
        await _edit_callback_screen(callback, text, kb)
        if callback.message and callback.message.chat.type == "private":
            await callback.message.answer("👇 Клавиатура «Игры и Админка» включена:", reply_markup=get_games_reply_keyboard())
    else:
        await _edit_callback_screen(callback, _get_root_menu_text(), get_root_admin_inline_keyboard())
        if callback.message and callback.message.chat.type == "private":
            await callback.message.answer("👇 Главное меню выбора режима:", reply_markup=get_root_reply_keyboard())
    await callback.answer()


# --- Callback'и Админ-панели Игры ---

@dp.callback_query(F.data.startswith("gadmin:"))
async def cb_game_admin(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ только для владельца", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else "home"

    if action not in ("ed", "broadcast", "bcast", "bcast_go", "bcast_cancel"):
        await state.clear()

    if action == "home":
        text, kb = _render_gadmin_home()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "launch_here":
        await _launch_game_in_chat(callback.message.chat, callback.from_user, callback.message)
        await callback.answer("Карточка игры отправлена!")
        return

    if action == "balance":
        text, kb = _render_gadmin_balance()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "bal":
        sub = parts[2] if len(parts) > 2 else "hero"
        if sub == "hero":
            text, kb = _render_gadmin_hero()
        elif sub == "enemies":
            text, kb = _render_gadmin_stages()
        elif sub == "cards":
            page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
            text, kb = _render_gadmin_cards(page)
        elif sub == "allies":
            text, kb = _render_gadmin_allies()
        elif sub == "mult":
            text, kb = _render_gadmin_multipliers()
        elif sub == "diff":
            diffs = summarize_game_overrides(get_game_overrides())
            text = "📋 <b>АКТИВНЫЕ ПРАВКИ БАЛАНСА В БД:</b>\n\n" + ("\n".join(diffs) if diffs else "Все настройки по умолчанию.")
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="♻️ Сбросить всё к базе", callback_data="gadmin:bal:reset_prompt")],
                [InlineKeyboardButton(text="⬅️ Баланс", callback_data="gadmin:balance")],
            ])
        elif sub == "reset_prompt":
            text = "⚠️ <b>Сбросить баланс (ХП, урон, ОД, множители) к заводским значениям?</b>"
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Да, сбросить баланс", callback_data="gadmin:bal:reset_confirm")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="gadmin:balance")],
            ])
        elif sub == "reset_confirm":
            ov = get_game_overrides()
            kept_settings = ov.get("settings")
            save_game_overrides({"settings": kept_settings} if kept_settings else {})
            log_admin_action(callback.from_user.id, callback.from_user.username, "balance_reset", "все правки баланса сброшены к базовым значениям")
            text, kb = _render_gadmin_balance()
            await _edit_callback_screen(callback, f"✅ Баланс сброшен к стандартному!\n\n{text}", kb)
            await callback.answer("Баланс сброшен!")
            return
        else:
            text, kb = _render_gadmin_balance()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "st":
        text, kb = _render_gadmin_stage_detail(int(parts[2]))
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "en":
        text, kb = _render_gadmin_enemy(parts[2])
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "mv":
        text, kb = _render_gadmin_move(parts[2], int(parts[3]))
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "cd":
        text, kb = _render_gadmin_card_detail(parts[2])
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "al":
        text, kb = _render_gadmin_ally_detail(parts[2])
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "mset":
        key, val = parts[2], float(parts[3])
        _write_spec_value(f"mult:{key}", val)
        text, kb = _render_gadmin_multipliers()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer(f"Множитель x{val}")
        return

    if action == "bp":
        delta = int(parts[-1])
        spec = ":".join(parts[2:-1])
        _, cur_val, _, _, _ = _read_spec_info(spec)
        ok, summary = _write_spec_value(spec, int(cur_val) + delta)
        back = _spec_back_cb(spec)
        text, kb = _render_gadmin_by_cb(back)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer(re.sub(r"<[^>]+>", "", summary) if ok else summary)
        return

    if action == "ed":
        spec = ":".join(parts[2:])
        label, cur_val, kind_type, lo, hi = _read_spec_info(spec)
        back = _spec_back_cb(spec)
        await state.set_state(GameAdminFlow.waiting_for_value)
        await state.update_data(spec=spec, back=back)
        # Сценарий ввода дублируется в БД: переживает рестарт процесса (FSM в памяти теряется).
        set_setting(f"pending_input:{callback.from_user.id}", json.dumps({"spec": spec, "back": back, "ts": int(time.time())}))
        hint = f"число от {lo} до {hi}" if kind_type in ("int", "float") else f"текст (до {hi} симв.)"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data=back)]])
        await callback.message.answer(
            f"✍️ <b>Редактирование в БД:</b> {html.escape(label)}\n"
            f"Текущее значение: <code>{html.escape(str(cur_val))}</code>\n\n"
            f"Отправьте новое значение ({hint}):",
            reply_markup=kb,
        )
        await callback.answer()
        return

    if action == "players":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        text, kb = _render_gadmin_players(page)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "pl":
        text, kb = _render_gadmin_player_detail(int(parts[2]))
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "plmeta":
        text, kb = _render_gadmin_player_meta(int(parts[2]))
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "madd":
        uid, field, delta = int(parts[2]), parts[3], int(parts[4])
        mp = get_or_create_meta_profile(uid)
        cur = int(mp["stats"].get(field, 0)) if field == "skill_points_bonus" else int(mp.get(field, 0))
        admin_update_meta(uid, field, cur + delta)
        text, kb = _render_gadmin_player_meta(uid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer(f"{field}: {'+' if delta >= 0 else ''}{delta}")
        return

    if action == "mact":
        uid, act_name = int(parts[2]), parts[3]
        msg = admin_meta_action(uid, act_name)
        text, kb = _render_gadmin_player_meta(uid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer(msg, show_alert=True)
        return

    if action == "pladd":
        uid, delta = int(parts[2]), int(parts[3])
        p = get_player_game_stats(uid)
        if p:
            admin_update_player_score(uid, "best_score", p["best_score"] + delta)
        text, kb = _render_gadmin_player_detail(uid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer(f"Очки {'+' if delta >= 0 else ''}{delta}")
        return

    if action == "plreset":
        uid = int(parts[2])
        p = get_player_game_stats(uid) or {}
        nm = p.get("display_name") or f"id:{uid}"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Да, обнулить прогресс", callback_data=f"gadmin:plreset_ok:{uid}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"gadmin:pl:{uid}")],
        ])
        await _edit_callback_screen(
            callback,
            f"⚠️ <b>Обнулить все показатели игрока {html.escape(str(nm))}</b> (<code>{uid}</code>)?\n\n"
            "Будут стёрты: очки, макс. этап, победы, забеги, урон, рекорды бесконечного режима.\n"
            "✅ Имя и @username останутся в таблице лидеров.",
            kb,
        )
        await callback.answer()
        return

    if action == "plreset_ok":
        uid = int(parts[2])
        admin_reset_single_player_keep_name(uid)
        log_admin_action(callback.from_user.id, callback.from_user.username, "reset_player", f"user_id={uid}")
        text, kb = _render_gadmin_player_detail(uid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer("Прогресс обнулён, имя оставлено!")
        return

    if action == "pldel":
        uid = int(parts[2])
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Да, удалить полностью", callback_data=f"gadmin:pldelok:{uid}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"gadmin:pl:{uid}")],
        ])
        await _edit_callback_screen(callback, f"⚠️ Полностью удалить игрока <code>{uid}</code> из таблицы <code>game_scores</code>?", kb)
        await callback.answer()
        return

    if action == "pldelok":
        uid = int(parts[2])
        admin_delete_game_player(uid)
        log_admin_action(callback.from_user.id, callback.from_user.username, "delete_player", f"user_id={uid}")
        text, kb = _render_gadmin_players(0)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer("Игрок удалён из БД!")
        return

    if action == "reset_prompt":
        text, kb = _render_gadmin_reset_scores_prompt()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "reset_confirm":
        count = reset_all_game_scores_keep_names()
        log_admin_action(callback.from_user.id, callback.from_user.username, "reset_all_scores", f"players reset: {count}")
        agg_after = get_game_aggregate_stats()
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏆 Посмотреть таблицу лидеров", callback_data="gadmin:players:0")],
            [InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home")],
        ])
        await _edit_callback_screen(
            callback,
            f"✅ <b>Рейтинг обнулён у {count} игроков!</b> · 🗄 {admin_panel.db_identity()}\n\n"
            f"Проверка: макс. счёт в БД сейчас <b>{agg_after['top_score']}</b>, забегов <b>{agg_after['total_runs']}</b>.\n"
            "Все имена и <code>@username</code> сохранены в таблице с результатом <b>0 очк.</b>\n\n"
            "💡 Если в игре/топе всё ещё старые цифры — вы смотрите в другую БД (сравните хост в 🧰 Инструменты).",
            kb,
        )
        await callback.answer(f"Обнулено игроков: {count}", show_alert=True)
        return

    if action == "wipe_prompt":
        text, kb = _render_gadmin_wipe_prompt()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "wipe_ok":
        count = reset_all_player_progress_keep_names()
        log_admin_action(callback.from_user.id, callback.from_user.username, "wipe_all_players", f"players fully wiped: {count}")
        agg_after = get_game_aggregate_stats()
        meta_after = get_meta_aggregate_stats()
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏆 Посмотреть таблицу лидеров", callback_data="gadmin:players:0")],
            [InlineKeyboardButton(text="⬅️ Админ-панель игры", callback_data="gadmin:home")],
        ])
        await _edit_callback_screen(
            callback,
            f"💣 <b>Полный сброс выполнен!</b> · 🗄 {admin_panel.db_identity()}\n\n"
            f"Затронуто игроков: <b>{count}</b>\n"
            f"Проверка: макс. счёт <b>{agg_after['top_score']}</b> · мета-профилей <b>{meta_after['meta_players']}</b> · "
            f"Тугриков в экономике <b>{meta_after['total_tugriki']:,}</b>\n\n"
            "Имена и Telegram ID сохранены с нулями. Мета-профили пересоздадутся при первом входе игроков.\n"
            "💡 Если в игре всё ещё старый прогресс — вы смотрите в другую БД (см. 🧰 Инструменты).",
            kb,
        )
        await callback.answer(f"Стерто игроков: {count}", show_alert=True)
        return

    if action == "settings":
        text, kb = _render_gadmin_settings()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "testers":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        text, kb = _render_gadmin_testers(page)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "tester_del":
        idx = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else -1
        testers = list(get_admin_settings().get("maintenance_testers") or [])
        if 0 <= idx < len(testers):
            removed = testers.pop(idx)
            _save_maintenance_testers(testers)
            await callback.answer(f"Убран: {removed.get('label', '')}")
        else:
            await callback.answer("Не найдено")
        text, kb = _render_gadmin_testers(0)
        await _edit_callback_screen(callback, text, kb)
        return

    if action == "tester_tog":
        uid = int(parts[2])
        page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        p = get_player_game_stats(uid) or {}
        un = p.get("username") or ""
        lbl = f"@{un}" if un else (p.get("display_name") or f"id:{uid}")
        added, _ = _toggle_maintenance_tester(uid=uid, username=un, label=lbl)
        text, kb = _render_gadmin_testers(page)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer(f"{'Выдан' if added else 'Забран'} тест-доступ: {lbl}")
        return

    if action == "tester_clr":
        st = get_admin_settings()
        n = len(st.get("maintenance_testers") or [])
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Да, убрать всех ({n})", callback_data="gadmin:tester_clr_ok")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="gadmin:testers:0")],
        ])
        await _edit_callback_screen(
            callback,
            f"⚠️ <b>Убрать ВСЕХ тестеров ({n})?</b>\n\nВо время техработ запускать игру смогут только вы.",
            kb,
        )
        await callback.answer()
        return

    if action == "tester_clr_ok":
        _save_maintenance_testers([])
        log_admin_action(callback.from_user.id, callback.from_user.username, "testers_clear", "список тестеров очищен")
        text, kb = _render_gadmin_testers(0)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer("Список тестеров очищен!")
        return

    if action == "pl_tester":
        uid = int(parts[2])
        p = get_player_game_stats(uid) or {}
        un = p.get("username") or ""
        lbl = f"@{un}" if un else (p.get("display_name") or f"id:{uid}")
        added, _ = _toggle_maintenance_tester(uid=uid, username=un, label=lbl)
        text, kb = _render_gadmin_player_detail(uid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer(f"{'Выдан' if added else 'Забран'} тест-доступ!")
        return

    if action == "pl_hide":
        from db.game_scores import toggle_hidden_from_leaderboard
        import urllib.request
        uid = int(parts[2])
        p = get_player_game_stats(uid) or {}
        un = p.get("username") or ""
        now_hidden = toggle_hidden_from_leaderboard(uid, un)
        base = (get_public_url() or "").rstrip("/")
        if base.startswith("http") and callback.from_user:
            adm_tok = sign_game_token({
                "uid": callback.from_user.id,
                "un": callback.from_user.username or "",
                "fn": callback.from_user.full_name or "Admin",
            })
            payload = json.dumps({"token": adm_tok, "user_id": uid, "username": un, "hidden": now_hidden}).encode("utf-8")
            def _sync_hide():
                req = urllib.request.Request(
                    f"{base}/api/game/admin/leaderboard/hide",
                    data=payload,
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {adm_tok}"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=4):
                    pass
            try:
                await asyncio.to_thread(_sync_hide)
            except Exception as e:
                logging.debug(f"worker pl_hide sync note: {e}")
        log_admin_action(callback.from_user.id, callback.from_user.username, "pl_hide", f"uid={uid} hidden={now_hidden}")
        text, kb = _render_gadmin_player_detail(uid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer("🙈 Игрок скрыт из топа!" if now_hidden else "👁 Игрок возвращён в топ!")
        return

    if action == "endless":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        text, kb = _render_gadmin_endless(page)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "tog":
        flag = parts[2]
        ov = get_game_overrides()
        st = ov.setdefault("settings", {})
        if flag == "maint":
            st["maintenance"] = not bool(st.get("maintenance", False))
        elif flag == "freeze":
            st["freeze_leaderboard"] = not bool(st.get("freeze_leaderboard", False))
        save_game_overrides(ov)
        log_admin_action(
            callback.from_user.id, callback.from_user.username,
            "maintenance" if flag == "maint" else "freeze",
            f"{flag}: {'on' if (flag == 'maint' and st.get('maintenance') or flag == 'freeze' and st.get('freeze_leaderboard')) else 'off'}",
        )
        text, kb = _render_gadmin_settings()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer("Настройка переключена!")
        return

    if action == "clr":
        ov = get_game_overrides()
        ov.setdefault("settings", {})["announcement"] = ""
        save_game_overrides(ov)
        text, kb = _render_gadmin_settings()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer("Баннер очищен!")
        return

    if action == "stats":
        text, kb = _render_gadmin_stats()
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "raid":
        eid = parts[2] if len(parts) > 2 and parts[2] in RAID_EVENTS else None
        text, kb = _render_gadmin_raid(eid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer()
        return

    if action == "raid_set":
        eid = parts[2] if len(parts) > 2 else ""
        if set_active_event(eid):
            ev_title = (RAID_EVENTS.get(eid) or {}).get("title", eid)
            text, kb = _render_gadmin_raid(eid)
            await _edit_callback_screen(callback, text, kb)
            await callback.answer(f"Актуальный ивент: {ev_title}", show_alert=True)
        else:
            await callback.answer("Неизвестный ивент", show_alert=True)
        return

    if action == "raid_toggle":
        eid = parts[2] if len(parts) > 2 and parts[2] in RAID_EVENTS else get_active_event_id()
        ev = get_raid_event(eid)
        set_event_status(ev["event_id"], "archived" if ev["active"] else "active")
        text, kb = _render_gadmin_raid(eid)
        await _edit_callback_screen(callback, text, kb)
        await callback.answer("Статус ивента переключён!")
        return

    if action == "raid_reset_ok":
        eid = parts[2] if len(parts) > 2 and parts[2] in RAID_EVENTS else get_active_event_id()
        reset_raid_event(eid)
        log_admin_action(callback.from_user.id, callback.from_user.username, "raid_reset", f"event={eid}")
        ev_after = get_raid_event(eid)
        solo_after = get_event_solo_stats(eid)
        text, kb = _render_gadmin_raid(eid)
        await _edit_callback_screen(
            callback,
            f"✅ <b>Ивент сброшен в БД!</b> · 🗄 {admin_panel.db_identity()}\n\n"
            f"Проверка: HP «{html.escape(ev_after['boss_name'])}» сейчас <b>{ev_after['current_hp']:,}/{ev_after['max_hp']:,}</b>, "
            f"участников <b>{solo_after['players']}</b>.\n\n{text}",
            kb,
        )
        await callback.answer("Ивент сброшен в БД!")
        return

    if action == "broadcast":
        dm_cnt = len(get_all_game_player_ids())
        grp_cnt = len(get_all_group_chat_ids())
        blocked_cnt = len(get_dm_blocked_uids())
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"📣 В ЛС ({dm_cnt}) + Попап в игре", callback_data="gadmin:bcast:dm")],
            [InlineKeyboardButton(text=f"💬 В ЛС + Группы ({grp_cnt}) + Попап", callback_data="gadmin:bcast:all")],
            [InlineKeyboardButton(text=f"📢 Только в группы ({grp_cnt}) + Попап", callback_data="gadmin:bcast:grp")],
            [InlineKeyboardButton(text="🎮 Только попап в игре (без сообщений)", callback_data="gadmin:bcast:note")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="gadmin:home")],
        ])
        await _edit_callback_screen(
            callback,
            "📣 <b>Рассылка об обновлении</b>\n\n"
            f"Игроков в БД: <b>{dm_cnt}</b> (без ЛС с ботом: <b>{blocked_cnt}</b>)\n"
            f"Групповых чатов: <b>{grp_cnt}</b>\n\n"
            "💡 Текст рассылки <b>автоматически</b> покажется в окне «Что нового» внутри самой игры — его увидят даже те, у кого закрыта личка!\n"
            "🔒 Сначала будет показан предпросмотр и запрошено подтверждение.",
            kb,
        )
        await callback.answer()
        return

    if action == "bcast":
        bmode = parts[2] if len(parts) > 2 else "all"
        if bmode not in ("dm", "grp", "all", "note"):
            bmode = "all"
        await state.set_state(GameAdminFlow.waiting_for_value)
        await state.update_data(spec=f"broadcast:{bmode}", back="gadmin:home")
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="gadmin:home")]])
        mode_lbl = {
            "dm": "в ЛС + попап в игре",
            "grp": "в группы + попап в игре",
            "all": "в ЛС, группы + попап в игре",
            "note": "только попап в игре, без сообщений",
        }.get(bmode, bmode)
        await callback.message.answer(
            f"📣 <b>Рассылка ({mode_lbl})</b>\n\n"
            "Отправьте текст сообщения об обновлении (можно с HTML-тегами, или <code>отмена</code>):",
            reply_markup=kb,
        )
        await callback.answer()
        return

    if action == "bcast_cancel":
        await state.clear()
        text, kb = _render_gadmin_by_cb("gadmin:home")
        await _edit_callback_screen(callback, "Рассылка отменена.\n\n" + text, kb)
        await callback.answer("Рассылка отменена")
        return

    if action == "bcast_go":
        fdata = await state.get_data()
        raw_text = fdata.get("bcast_text") or ""
        bmode = fdata.get("bcast_mode") or "dm"
        await state.clear()
        if not raw_text:
            await callback.answer("Текст рассылки не найден — начните заново", show_alert=True)
            return

        # Сохраняем текст как патч-ноут в игру, чтобы 100% игроков увидели попап при входе
        ov = get_game_overrides()
        clean_note = re.sub(r"<[^>]+>", "", raw_text).strip()
        ov.setdefault("settings", {})["patch_note_id"] = str(int(time.time()))
        ov["settings"]["patch_note_text"] = clean_note
        save_game_overrides(ov)

        if bmode == "note":
            log_admin_action(callback.from_user.id, callback.from_user.username, "broadcast_note", f"len={len(clean_note)}")
            text, kb = _render_gadmin_by_cb("gadmin:home")
            await _edit_callback_screen(
                callback,
                "🎮 <b>Попап «Что нового» обновлён!</b>\nСообщения никому не отправлялись.\n\n" + text,
                kb,
            )
            await callback.answer("Попап обновлён!")
            return

        # Сначала освобождаем callback (Telegram ограничивает время ответа),
        # прогресс и итог показываем редактированием сообщения.
        await callback.answer("Рассылка запущена!")
        dm_sent, dm_failed, grp_sent, grp_failed, plain_fallback = await _run_broadcast_send(callback.message, raw_text, bmode)
        log_admin_action(
            callback.from_user.id, callback.from_user.username, "broadcast",
            f"mode={bmode} dm_ok={dm_sent} dm_fail={dm_failed} grp_ok={grp_sent} grp_fail={grp_failed}",
        )
        note = " (без HTML-разметки)" if plain_fallback else ""
        text, kb = _render_gadmin_by_cb("gadmin:home")
        await _edit_callback_screen(
            callback,
            f"📣 <b>Рассылка завершена!</b>{note}\n"
            f"• ЛС: доставлено <b>{dm_sent}</b> · не дошло (закрыта ЛС/блок) <b>{dm_failed}</b>\n"
            f"• Группы: отправлено <b>{grp_sent}</b> · ошибок <b>{grp_failed}</b>\n"
            f"• Попап «Что нового» внутри игры: <b>включён для всех!</b>\n\n{text}",
            kb,
        )
        return

    if action == "raid_reset":
        eid = parts[2] if len(parts) > 2 and parts[2] in RAID_EVENTS else get_active_event_id()
        ev = get_raid_event(eid)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⚠️ Да, сбросить HP и участников", callback_data=f"gadmin:raid_reset_ok:{eid}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"gadmin:raid:{eid}")],
        ])
        await _edit_callback_screen(callback, f"⚠️ Сбросить HP босса «{html.escape(ev['boss_name'])}» до максимума и очистить рейд-рейтинг?", kb)
        await callback.answer()
        return


def _render_gadmin_raid(event_id: str | None = None) -> tuple[str, InlineKeyboardMarkup]:
    active_eid = get_active_event_id()
    eid = event_id if (event_id and event_id in RAID_EVENTS) else active_eid
    ev = get_raid_event(eid)
    active_ev = get_raid_event(active_eid)
    lb = get_raid_leaderboard(eid, limit=5)
    solo_st = get_event_solo_stats(eid)
    st_lbl = "🟢 АКТИВЕН" if ev["active"] else "🔴 АРХИВ / ВЫКЛ"
    pct = round((ev["current_hp"] / max(1, ev["max_hp"])) * 100, 1)
    is_current = (eid == active_eid)
    lines = [
        f"⚔️ <b>УПРАВЛЕНИЕ ИВЕНТАМИ</b> · 🗄 {admin_panel.db_identity()}",
        f"🎯 <b>Сейчас актуальный:</b> {html.escape(active_ev['title'])} (<code>{active_eid}</code>)\n",
        f"📌 <b>Выбран:</b> «{html.escape(ev['title'])}» {'✅ (актуален)' if is_current else ''}",
        f"Босс: <b>{html.escape(ev['boss_name'])}</b> · Статус: <b>{st_lbl}</b>",
        f"HP пул: <b>{ev['current_hp']:,} / {ev['max_hp']:,}</b> ({pct}%)",
        f"🗡 Соло-прохождений: <b>{solo_st['completions']}</b> (участников: {solo_st['players']})\n",
        "🏆 <b>Топ-5 по урону в этом ивенте:</b>",
    ]
    rows_kb = []

    # Переключение просмотра ивента + выбор актуального
    view_row = []
    for k, cfg in RAID_EVENTS.items():
        bname = (cfg.get("boss") or {}).get("name") or cfg.get("title") or k
        mark = "📌 " if k == eid else ""
        star = " ⭐" if k == active_eid else ""
        view_row.append(InlineKeyboardButton(text=f"{mark}{bname}{star}", callback_data=f"gadmin:raid:{k}"))
    if view_row:
        rows_kb.append(view_row)

    if not is_current:
        rows_kb.append([InlineKeyboardButton(text=f"🎯 Сделать актуальным: {ev['boss_name']}", callback_data=f"gadmin:raid_set:{eid}")])

    rows_kb.append([InlineKeyboardButton(text=f"🔁 Статус ({'В АРХИВ' if ev['active'] else 'АКТИВИРОВАТЬ'})", callback_data=f"gadmin:raid_toggle:{eid}")])
    rows_kb.append([
        InlineKeyboardButton(text="❤️ Ред. Текущее HP", callback_data=f"gadmin:ed:raid:{eid}:cur_hp"),
        InlineKeyboardButton(text="🛡 Ред. Макс. HP", callback_data=f"gadmin:ed:raid:{eid}:max_hp"),
    ])
    if not lb:
        lines.append("• Пока нет участников")
    else:
        for p in lb:
            lines.append(f"{p['rank']}. {html.escape(p['display_name'])} — <b>{p['best_run_damage']:,}</b> (кентов: {p['kents_killed']})")
            rows_kb.append([InlineKeyboardButton(text=f"✏️ Урон {p['display_name'][:14]} ({p['best_run_damage']})", callback_data=f"gadmin:ed:raiddmg:{eid}:{p['user_id']}")])
    rows_kb.append([InlineKeyboardButton(text=f"🧹 Сбросить «{ev['boss_name']}» в БД", callback_data=f"gadmin:raid_reset:{eid}")])
    rows_kb.append([
        InlineKeyboardButton(text="⚔️ Все ивенты", callback_data="adm:events"),
        InlineKeyboardButton(text="⬅️ Админ-панель", callback_data="gadmin:home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows_kb)


def _render_gadmin_by_cb(cb_str: str) -> tuple[str, InlineKeyboardMarkup]:
    parts = cb_str.split(":")
    act = parts[1] if len(parts) > 1 else "home"
    if act == "raid":
        eid = parts[2] if len(parts) > 2 and parts[2] in RAID_EVENTS else None
        return _render_gadmin_raid(eid)
    if act == "testers":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        return _render_gadmin_testers(page)
    if act == "endless":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        return _render_gadmin_endless(page)
    if act == "bal" and len(parts) > 2 and parts[2] == "hero":
        return _render_gadmin_hero()
    if act == "en":
        return _render_gadmin_enemy(parts[2])
    if act == "mv":
        return _render_gadmin_move(parts[2], int(parts[3]))
    if act == "cd":
        return _render_gadmin_card_detail(parts[2])
    if act == "al":
        return _render_gadmin_ally_detail(parts[2])
    if act == "bal" and len(parts) > 2 and parts[2] == "mult":
        return _render_gadmin_multipliers()
    if act == "pl":
        return _render_gadmin_player_detail(int(parts[2]))
    if act == "plmeta":
        return _render_gadmin_player_meta(int(parts[2]))
    if act == "settings":
        return _render_gadmin_settings()
    return _render_gadmin_home()


async def _run_broadcast_send(status_msg: types.Message, text_raw: str, bmode: str) -> tuple[int, int, int, int, bool]:
    """Отправляет рассылку, редактируя status_msg прогрессом.

    Возвращает (dm_ok, dm_fail, grp_ok, grp_fail, plain_fallback).
    Учитывает TelegramRetryAfter, недоступные ЛС (заносит в чёрный список) и
    сообщения, которые не прошли HTML-валидацию (повторяет без разметки).
    """
    dm_sent, dm_failed, grp_sent, grp_failed = 0, 0, 0, 0
    plain_fallback = False

    async def _send_one(chat_target: int, with_markup: bool = False) -> tuple[bool, bool]:
        """Возвращает (ok, is_dm_unreachable)."""
        nonlocal plain_fallback
        for attempt in range(2):
            kwargs = {"parse_mode": None} if plain_fallback else {}
            if with_markup:
                kwargs["reply_markup"] = build_game_reply_markup()
            try:
                await bot.send_message(chat_target, text_raw, **kwargs)
                return True, False
            except TelegramRetryAfter as e:
                if attempt == 0:
                    await asyncio.sleep(float(getattr(e, "retry_after", 1)) + 0.5)
                    continue
                return False, False
            except TelegramBadRequest as e:
                err_l = str(e).lower()
                if not plain_fallback and "parse entities" in err_l:
                    plain_fallback = True
                    continue
                return False, ("chat not found" in err_l)
            except Exception as e:
                err_l = str(e).lower()
                unreach = any(k in err_l for k in ("can't initiate", "forbidden", "blocked", "deactivated"))
                return False, unreach
        return False, False

    async def _progress(done_txt: str):
        try:
            await status_msg.edit_text(done_txt)
        except Exception:
            pass

    uids = get_all_game_player_ids() if bmode in ("dm", "all") else []
    if uids:
        blocked_set = get_dm_blocked_uids()
        total_dm = len(uids)
        for idx, uid in enumerate(uids, 1):
            ok_s, unreach = await _send_one(uid, with_markup=False)
            if ok_s:
                dm_sent += 1
                blocked_set.discard(uid)
            else:
                dm_failed += 1
                if unreach:
                    blocked_set.add(uid)
            await asyncio.sleep(0.05)
            if idx % 25 == 0:
                await _progress(f"📣 Рассылка… ЛС {idx}/{total_dm} (✅ {dm_sent} · ⚠️ {dm_failed})")
        set_dm_blocked_uids(blocked_set)

    gids = get_all_group_chat_ids() if bmode in ("grp", "all") else []
    if gids:
        total_grp = len(gids)
        for idx, gid in enumerate(gids, 1):
            ok_g, _ = await _send_one(gid, with_markup=True)
            if ok_g:
                grp_sent += 1
            else:
                grp_failed += 1
            await asyncio.sleep(0.05)
            if idx % 10 == 0:
                await _progress(f"📣 Рассылка… группы {idx}/{total_grp} (✅ {grp_sent} · ⚠️ {grp_failed})")

    return dm_sent, dm_failed, grp_sent, grp_failed, plain_fallback


@dp.message(GameAdminFlow.waiting_for_value, F.text)
async def process_game_admin_value(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user):
        await state.clear()
        return
    data = await state.get_data()
    spec = data.get("spec", "")
    back = data.get("back", "gadmin:home")
    raw = (message.text or "").strip()

    if raw.lower() in ("/cancel", "отмена", "❌ отмена"):
        await state.clear()
        set_setting(f"pending_input:{message.from_user.id}", "")
        text, kb = _render_gadmin_by_cb(back)
        await message.reply(f"Отменено.\n\n{text}", reply_markup=kb)
        return

    logging.info(f"⌨️ FSM gadmin input: spec={spec!r} raw={raw[:40]!r} uid={message.from_user.id}")

    if spec == "tester":
        await state.clear()
        token = raw.strip()
        uid_val: int | None = None
        un_val = ""
        lbl_val = ""
        if token.lstrip("-").isdigit():
            uid_val = int(token)
            p = get_player_game_stats(uid_val) or {}
            un_val = p.get("username") or ""
            lbl_val = f"@{un_val}" if un_val else (p.get("display_name") or f"id:{uid_val}")
        else:
            un_val = token.lstrip("@").lower()
            if not un_val or not _USERNAME_RE.match(un_val):
                text, kb = _render_gadmin_testers(0)
                await message.reply(f"⚠️ Укажите корректный <code>@username</code> или числовой Telegram ID.\n\n{text}", reply_markup=kb)
                return
            for p in get_game_leaderboard(limit=500):
                if (p.get("username") or "").lower() == un_val:
                    uid_val = int(p["user_id"])
                    break
            lbl_val = f"@{un_val}"
        if not is_maintenance_tester(uid_val, un_val):
            _toggle_maintenance_tester(uid=uid_val, username=un_val, label=lbl_val)
        text, kb = _render_gadmin_testers(0)
        await message.reply(f"✅ Тест-доступ выдан: <b>{html.escape(lbl_val)}</b>\n\n{text}", reply_markup=kb)
        return

    if spec == "plsearch":
        await state.clear()
        q = raw.strip().lstrip("@").lower()
        all_players = get_game_leaderboard(limit=500)
        matches = []
        for p in all_players:
            if q.isdigit() and str(p["user_id"]) == q:
                matches = [p]
                break
            if q in (p.get("username") or "").lower() or q in (p.get("display_name") or "").lower():
                matches.append(p)
        if len(matches) == 1:
            text, kb = _render_gadmin_player_detail(int(matches[0]["user_id"]))
            await message.reply(text, reply_markup=kb)
            return
        if not matches:
            text, kb = _render_gadmin_players(0)
            await message.reply(f"🔍 По запросу «{html.escape(raw)}» никого не найдено.\n\n{text}", reply_markup=kb)
            return
        builder = InlineKeyboardBuilder()
        lines = [f"🔍 <b>Найдено игроков ({len(matches)}):</b>\n"]
        for p in matches[:12]:
            uname = f"@{html.escape(p['username'])}" if p.get("username") else f"id:{p['user_id']}"
            lines.append(f"• <b>{html.escape(p['display_name'])}</b> ({uname}) — {p['best_score']} очк.")
            builder.row(InlineKeyboardButton(
                text=f"{p['display_name'][:18]} · {p['best_score']} очк.",
                callback_data=f"gadmin:pl:{p['user_id']}",
            ))
        builder.row(InlineKeyboardButton(text="⬅️ К списку игроков", callback_data="gadmin:players:0"))
        await message.reply("\n".join(lines), reply_markup=builder.as_markup())
        return

    if spec == "broadcast" or spec.startswith("broadcast:"):
        if not raw:
            await state.clear()
            text, kb = _render_gadmin_by_cb(back)
            await message.reply(f"Пустой текст.\n\n{text}", reply_markup=kb)
            return
        bmode = spec.split(":", 1)[1] if ":" in spec else "dm"
        if bmode not in ("dm", "grp", "all", "note"):
            bmode = "dm"

        # НЕ отправляем сразу: показываем предпросмотр и ждём подтверждения.
        # FSM остаётся активным — текст и режим лежат в bcast_text / bcast_mode.
        await state.update_data(bcast_text=raw, bcast_mode=bmode)
        mode_lbl = {
            "dm": "в ЛС + попап в игре",
            "grp": "в группы + попап в игре",
            "all": "в ЛС, группы + попап в игре",
            "note": "только попап в игре, без сообщений",
        }.get(bmode, bmode)
        dm_cnt = len(get_all_game_player_ids()) if bmode in ("dm", "all") else 0
        grp_cnt = len(get_all_group_chat_ids()) if bmode in ("grp", "all") else 0
        blocked_cnt = len(get_dm_blocked_uids()) if dm_cnt else 0
        recipients = {
            "dm": f"ЛС: <b>{dm_cnt}</b>",
            "grp": f"группы: <b>{grp_cnt}</b>",
            "all": f"ЛС: <b>{dm_cnt}</b> · группы: <b>{grp_cnt}</b>",
            "note": "сообщения никому не отправляются",
        }.get(bmode, bmode)
        blocked_note = f" (недоступных ЛС: <b>{blocked_cnt}</b>)" if dm_cnt else ""
        preview_plain = html.escape(re.sub(r"<[^>]+>", "", raw))[:600]
        if len(raw) > 600:
            preview_plain += "…"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Отправить ({'попап' if bmode == 'note' else mode_lbl.split(' +')[0]})", callback_data="gadmin:bcast_go")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="gadmin:bcast_cancel")],
        ])
        await message.reply(
            "📣 <b>ПРЕДПРОСМОТР РАССЫЛКИ</b>\n"
            f"Режим: <b>{mode_lbl}</b>\n"
            f"Получатели: {recipients}{blocked_note}\n"
            "🎮 Попап «Что нового» внутри игры будет обновлён для всех игроков.\n\n"
            f"📝 Текст (HTML-теги убраны из превью):\n<i>{preview_plain}</i>\n\n"
            "Отправить?",
            reply_markup=kb,
        )
        return

    try:
        ok, summary = _write_spec_value(spec, raw)
    except ValueError:
        await message.reply("⚠️ Введите корректное число (или /cancel для отмены).")
        return
    except Exception as e:
        # Ошибка БД не должна исчезать в тишину: показываем её админу и пишем в лог.
        logging.exception(f"FSM write failed for spec {spec}: {e}")
        await message.reply(
            f"⚠️ <b>Не удалось сохранить в БД:</b> {html.escape(str(type(e).__name__))}.\n"
            f"🗄 {admin_panel.db_identity()} · Попробуйте ещё раз; если повторится — проверьте подключение к БД.",
        )
        return

    if not ok:
        await message.reply(f"⚠️ {summary}")
        return

    await state.clear()
    set_setting(f"pending_input:{message.from_user.id}", "")
    text, kb = _render_gadmin_by_cb(back)
    await message.reply(f"✅ <b>Сохранено в БД:</b> {summary}\n\n{text}", reply_markup=kb)


async def _process_pending_admin_input(message: types.Message, user: types.User, raw_text: str) -> bool:
    """Догоняет админский ввод значения, если FSM-состояние потеряно (рестарт процесса).

    Спец-сценарий (`ed`) сохраняется в БД при показе промпта; здесь он доигрывается:
    валидация, запись, ответ. Возвращает True, если сообщение было частью сценария.
    """
    key = f"pending_input:{user.id}"
    raw = get_setting(key, "")
    if not raw:
        return False
    try:
        data = json.loads(raw)
        spec = str(data.get("spec") or "")
        back = str(data.get("back") or "gadmin:home")
        ts = int(data.get("ts") or 0)
    except Exception:
        set_setting(key, "")
        return False
    if not spec or (time.time() - ts) > 600:
        set_setting(key, "")
        return False
    set_setting(key, "")

    if raw_text.lower() in ("/cancel", "отмена", "❌ отмена"):
        text, kb = _render_gadmin_by_cb(back)
        await message.reply(f"Отменено.\n\n{text}", reply_markup=kb)
        return True

    try:
        ok, summary = _write_spec_value(spec, raw_text)
    except ValueError:
        await message.reply("⚠️ Введите корректное число (или /cancel для отмены).")
        return True
    except Exception as e:
        logging.exception(f"Pending admin input write failed for spec {spec}: {e}")
        await message.reply(
            f"⚠️ <b>Не удалось сохранить в БД:</b> {html.escape(str(type(e).__name__))}.\n"
            f"🗄 {admin_panel.db_identity()} · Попробуйте ещё раз; если повторится — проверьте подключение к БД.",
        )
        return True

    if not ok:
        await message.reply(f"⚠️ {summary}")
        return True

    text, kb = _render_gadmin_by_cb(back)
    await message.reply(f"✅ <b>Сохранено в БД:</b> {summary}\n\n{text}", reply_markup=kb)
    return True


@dp.message(Command(commands=["debug"]))
async def cmd_debug_tg(message: types.Message):
    if not is_admin(message.from_user):
        return
    profiles = get_all_target_profiles()
    lines = []
    for u, p in sorted(profiles.items()):
        lines.append(f"• @{html.escape(u)}: авто-говно={'ВКЛ 🟢' if p.get('auto_poop') else 'ВЫКЛ 🔴'}, стикеров={len(p.get('stickers', []))}, триггеров={len(p.get('triggers', []))}")

    sender_un = html.escape(message.from_user.username or "без_ника")
    text = (
        f"🛠 <b>Отладка бота:</b>\n"
        f"Чат ID: <code>{message.chat.id}</code> ({html.escape(message.chat.type)})\n"
        f"Отправитель: @{sender_un} (ID: <code>{message.from_user.id}</code>)\n\n"
        f"<b>Цели в базе:</b>\n" + "\n".join(lines)
    )
    sent = await message.reply(text)
    schedule_delete(sent, delay=15)


# --- Фоновая обработка сообщений: Сохранение + Стикеры + Авто-говно ---

@dp.chat_member()
async def on_chat_member_update(event: ChatMemberUpdated):
    if event.chat.type not in ("group", "supergroup"):
        return
    new_member = event.new_chat_member
    if not new_member or not new_member.user:
        return
    if new_member.status in ("left", "kicked"):
        remove_chat_member(event.chat.id, new_member.user.id)
    else:
        track_telegram_user(event.chat, new_member.user)


@dp.message_reaction()
async def on_message_reaction(event: MessageReactionUpdated):
    if event.chat.type in ("group", "supergroup") and event.user:
        track_telegram_user(event.chat, event.user)


@dp.message()
async def handle_incoming_chat_message(message: types.Message):
    user = message.from_user
    if not user:
        return

    text = (message.text or "").strip()

    # Админский ввод в ЛС: доигрываем потерянный сценарий или объясняем тишину.
    if message.chat.type == "private" and text and not text.startswith("/"):
        compact = text.replace(" ", "")
        is_digit_input = compact.isdigit() or bool(re.fullmatch(r"-?\d+([.,]\d+)?", compact))
        if is_digit_input:
            admin = is_admin(user)
            pending = bool(get_setting(f"pending_input:{user.id}", ""))
            logging.info(f"⌨️ digit input uid={user.id} admin={admin} pending={pending} raw={text[:40]!r}")
            if admin:
                if await _process_pending_admin_input(message, user, text):
                    return
                await message.reply(
                    "ℹ️ <b>Активный сценарий ввода не найден.</b>\n"
                    "Бот, вероятно, перезапускался — нажмите кнопку редактирования заново и отправьте значение."
                )
                return

    # Логируем входящее сообщение
    msg_preview = message.text or message.caption or f"[{message.content_type}]"
    logging.info(f"📩 Чат {message.chat.id} ({message.chat.type}) | @{user.username} (id:{user.id}): {msg_preview}")

    # 1. Сохраняем сообщение в базу данных
    save_message(
        chat_id=message.chat.id,
        message_id=message.message_id,
        user_id=user.id,
        username=user.username
    )

    username = (user.username or "").lower()
    prof = get_target_profile(username)
    if not prof:
        return

    text_content = message.text or message.caption or ""

    # 2. Проверка стикеров на частые фразы этого пользователя
    stickers = prof.get("stickers", [])
    triggers = prof.get("triggers", [])

    if triggers and matches_profile_triggers(text_content, triggers):
        if not stickers:
            logging.info(f"⚠️ Триггер совпал для @{username} («{text_content}»), но стикеры у этой цели не загружены!")
        else:
            sticker_item = random.choice(stickers)
            try:
                sent_sticker = await _send_profile_media(
                    chat_id=message.chat.id,
                    item=sticker_item,
                    reply_to_message_id=message.message_id,
                )
                schedule_delete(sent_sticker, delay=25)
                logging.info(f"🎭 Отправлено персональное медиа для @{username} в чате {message.chat.id}")
            except Exception as e2:
                logging.error(f"Не удалось отправить стикер/медиа в чат {message.chat.id}: {e2}")

    # 3. Проверка индивидуального авто-говна для этого пользователя
    if prof.get("auto_poop", False):
        try:
            await bot.set_message_reaction(
                chat_id=message.chat.id,
                message_id=message.message_id,
                reaction=[ReactionTypeEmoji(emoji="💩")],
                is_big=False
            )
            logging.info(f"💩 Персональное авто-говно поставлено на сообщение @{username} в чате {message.chat.id}")
        except Exception as e:
            logging.error(f"Ошибка авто-реакции в чате {message.chat.id}: {e}")


from routes.web_api import (  # noqa: E402
    health_check,
    _is_admin_http_request,
    _safe_int,
    _check_rate_limit,
    _is_maintenance_active,
    _is_leaderboard_frozen,
    logs_endpoint,
    debug_endpoint,
    game_redirect_slash,
    game_index_handler,
    game_config_api,
    game_save_api,
    game_leaderboard_api,
    game_score_api,
    game_deck_api,
    game_raid_state_api,
    game_raid_sync_api,
    game_raid_roulette_api,
    game_raid_hit_api,
    game_raid_feed_api,
    game_avatar_api,
    register_web_routes,
)

_BOT_USERNAME = ""


async def main():
    global _BOT_USERNAME
    init_db()
    bot_info = await bot.get_me()
    _BOT_USERNAME = bot_info.username or ""
    admin = get_admin_data()
    profiles = get_all_target_profiles()

    logging.info(f"Бот запущен: @{bot_info.username} ({bot_info.first_name})")
    logging.info(f"🚀 Инстанс стартовал: {time.strftime('%Y-%m-%d %H:%M:%S')} · drop_pending=False")
    logging.info(f"Владелец: {admin['username'] or admin['id']}")
    logging.info(f"🗄 БД этого инстанса: {admin_panel.db_identity()}")
    logging.info(f"Загружено целей: {len(profiles)} ({', '.join(profiles.keys())})")

    port = int(os.getenv("PORT", 8080))
    host = os.getenv("HOST", "0.0.0.0").strip() or "0.0.0.0"
    app = web.Application()
    register_web_routes(app)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    logging.info(f"Веб-сервер запущен на {host}:{port}")

    # НЕ сбрасываем очередь обновлений: сообщения, пришедшие в окно рестарта
    # (деплой), должны быть доставлены после старта — иначе админский ввод молча теряется.
    await bot.delete_webhook(drop_pending_updates=False)
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="everyone", description="Тегнуть всех (админы группы)"),
                BotCommand(command="game", description="Игра: Таня vs Бывшие"),
                BotCommand(command="top", description="Глобальный рейтинг игры"),
                BotCommand(command="menu", description="Панель управления (владелец)"),
            ],
            scope=BotCommandScopeAllGroupChats(),
        )
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Открыть панель управления"),
                BotCommand(command="targets", description="Список всех целей"),
                BotCommand(command="stickers", description="Управление стикерами"),
                BotCommand(command="game", description="Игра: Таня vs Бывшие"),
                BotCommand(command="top", description="Глобальный рейтинг игры"),
            ],
            scope=BotCommandScopeAllPrivateChats(),
        )
    except Exception as e:
        logging.warning(f"Не удалось зарегистрировать список команд бота: {e}")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
