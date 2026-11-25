import asyncio
import html
import json
import logging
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
    BOSSES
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
    get_game_leaderboard_meta,
    get_player_game_stats,
    PRESET_LIZA,
    PRESET_TANYA
)

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_FILE = Path(__file__).parent / "admin.json"

DEFAULT_ADMIN_ID = 388293704
DEFAULT_ADMIN_USERNAME = "don_jirlione"

if not TOKEN:
    raise ValueError("BOT_TOKEN не задан! Проверьте файл .env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

LOG_BUFFER = collections.deque(maxlen=200)

class WebLogHandler(logging.Handler):
    def emit(self, record):
        try:
            LOG_BUFFER.append(self.format(record))
        except Exception:
            pass

_web_log_handler = WebLogHandler()
_web_log_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.getLogger().addHandler(_web_log_handler)

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

_PENDING_MEDIA_BY_USER: dict[int, dict] = {}
_NON_MEMBER_CACHE: dict[int, set[int]] = {}
_EVERYONE_COOLDOWN: dict[int, float] = {}

SYSTEM_USER_IDS = {777000, 1087968824, 136817688}
EVERYONE_COOLDOWN_SEC = 10
EVERYONE_CHUNK_SIZE = 5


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


# --- Проверка фраз-триггеров ---

def matches_profile_triggers(text: str, triggers: list[str]) -> bool:
    if not text or not triggers:
        return False

    lower_text = text.lower().strip()

    for trig in triggers:
        t = trig.strip()
        if not t:
            continue

        # 1. Эмодзи
        if any(char in t for char in ["😹", "🥲", "🥺", "🥹", "🙏", "😐", "😭"]):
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

        # 4. Смех: "хаха", "ахах"
        if t_lower in ["хаха", "ахах"] and re.search(r"\b(ха|ах){2,}\b", lower_text):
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

        asyncio.create_task(_delete_task())


async def reply_with_autodelete(message: types.Message, text: str, reply_markup=None, delay: int = 5) -> types.Message:
    sent = await message.reply(text, reply_markup=reply_markup)
    schedule_delete(sent, delay=delay)
    return sent


# --- Проверка прав владельца ---

def get_admin_data() -> dict:
    admin_env_id = os.getenv("ADMIN_ID", "").strip()
    admin_env_user = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@").lower()

    data = {
        "id": int(admin_env_id) if admin_env_id.isdigit() else DEFAULT_ADMIN_ID,
        "username": admin_env_user or DEFAULT_ADMIN_USERNAME,
        "first_name": "Руслан"
    }

    # 1. Проверяем БД PostgreSQL / SQLite
    try:
        db_admin = get_db_admin_data()
        if db_admin:
            if db_admin.get("id"):
                data["id"] = int(db_admin["id"])
            if db_admin.get("username"):
                data["username"] = str(db_admin["username"]).lower()
            if db_admin.get("first_name"):
                data["first_name"] = db_admin["first_name"]
    except Exception as e:
        logging.debug(f"Ошибка чтения админа из БД: {e}")

    # 2. Проверяем локальный admin.json
    if ADMIN_FILE.exists():
        try:
            with open(ADMIN_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    if saved.get("id"):
                        data["id"] = int(saved["id"])
                    if saved.get("username"):
                        data["username"] = str(saved["username"]).lower()
                    if saved.get("first_name"):
                        data["first_name"] = saved.get("first_name")
        except Exception as e:
            logging.error(f"Ошибка чтения admin.json: {e}")

    return data


def save_admin_data(user: types.User):
    data = {
        "id": user.id,
        "username": user.username.lower() if user.username else None,
        "first_name": user.first_name
    }
    try:
        save_db_admin_data(data)
    except Exception as e:
        logging.error(f"Ошибка сохранения админа в БД: {e}")

    try:
        with open(ADMIN_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logging.info(f"Назначен владелец: {user.first_name} (ID: {user.id}, @{user.username})")
    except Exception as e:
        logging.error(f"Ошибка сохранения admin.json: {e}")


def is_admin(user: types.User | None) -> bool:
    if not user:
        return False
    # Руслан Мовладович всегда имеет доступ
    if user.id == DEFAULT_ADMIN_ID:
        return True
    if user.username and user.username.lower() == DEFAULT_ADMIN_USERNAME:
        return True

    admin = get_admin_data()
    if admin.get("id") and user.id == admin["id"]:
        return True
    if admin.get("username") and user.username and user.username.lower() == admin["username"]:
        if not admin.get("id"):
            save_admin_data(user)
        return True
    return False


# --- Клавиатуры ---

def get_main_reply_keyboard() -> ReplyKeyboardMarkup:
    """Расширенная панель нижних кнопок для быстрого управления"""
    builder = ReplyKeyboardBuilder()
    builder.button(text="🎮 Игра")
    builder.button(text="🏆 Рейтинг")
    builder.button(text="👱‍♀️ Лиза")
    builder.button(text="👩 Таня")
    builder.button(text="🎯 Мои цели")
    builder.button(text="➕ Добавить цель")
    builder.button(text="⚡ Авто-говно")
    builder.button(text="🖼 Стикеры")
    builder.button(text="💩 Забомбить N")
    builder.button(text="🧹 Снять реакции")
    builder.button(text="ℹ️ Помощь")
    builder.adjust(2, 2, 2, 2, 2, 1)
    return builder.as_markup(resize_keyboard=True)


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

@dp.message(CommandStart(), any_state)
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    admin = get_admin_data()
    # Если владельца ещё нет — первый написавший /start становится админом!
    if not admin["id"] and not admin["username"]:
        save_admin_data(message.from_user)
        admin = get_admin_data()

    if is_admin(message.from_user):
        text = (
            "💩 <b>Бот-реактор активен и на связи!</b>\n\n"
            "🎯 <b>Ваши цели:</b>\n"
            "• 👱‍♀️ <b>Лиза:</b> <code>@gromovae1v</code>\n"
            "• 👩 <b>Таня:</b> <code>@durman_zxz</code>\n"
            "• А также любые другие пользователи (через кнопку «➕ Добавить цель»)\n\n"
            "⚡ <b>Возможности бота:</b>\n"
            "1. <b>Авто-говно:</b> ставить 💩 на каждое новое сообщение человека\n"
            "2. <b>Забомбить N:</b> поставить 💩 на последние 5–100 сообщений\n"
            "3. <b>Персональные стикеры:</b> бот скидывает стикер человека в ответ на его коронные фразы\n"
            "4. В групповых чатах ответы бота удаляются через 5–10 секунд для скрытности\n\n"
            "👇 <b>Используйте кнопки меню внизу экрана для управления:</b>"
        )
        await message.reply(
            text,
            reply_markup=get_all_profiles_inline_keyboard()
        )
        if message.chat.type == "private":
            await message.answer("👇 Панель управления целями готова:", reply_markup=get_main_reply_keyboard())
    else:
        sent = await message.reply("👋 Привет! Я бот-реактор 💩. Управлять ботом может только владелец.")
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
                    non_members.add(uid)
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
        f"👤 <b>Карточка цели: @{username}</b>\n\n"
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
        clean = parts[0].strip().lstrip("@").lower()
        if clean:
            create_target_profile(clean)
            await message.reply(
                f"✅ Цель <b>@{clean}</b> успешно добавлена!\nОткрываю карточку управления:",
                reply_markup=get_profile_card_keyboard(clean)
            )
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

    clean = raw.lstrip("@").lower()
    if clean:
        create_target_profile(clean)
        await state.clear()
        await message.reply(
            f"✅ Цель <b>@{clean}</b> успешно создана!\nВот её карточка управления:",
            reply_markup=get_profile_card_keyboard(clean)
        )
    else:
        await message.reply("Некорректный юзернейм. Попробуйте еще раз.")


# --- Команды быстрой привязки Тани и Лизы ---
@dp.message(Command(commands=["set_tanya"]))
async def cmd_set_tanya(message: types.Message):
    if not is_admin(message.from_user):
        return
    parts = (message.text or "").split()[1:]
    target = "durman_zxz"
    if parts:
        target = parts[0].strip().lstrip("@").lower()

    create_target_profile(target, triggers=PRESET_TANYA)
    await message.reply(
        f"✅ Таня (<b>@{target}</b>) успешно добавлена с готовым пресетом её фраз!\n"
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
        target = parts[0].strip().lstrip("@").lower()

    create_target_profile(target, triggers=PRESET_LIZA)
    await message.reply(
        f"✅ Лиза (<b>@{target}</b>) успешно добавлена с готовым пресетом её фраз!\n"
        "Открываю её карточку управления:",
        reply_markup=get_profile_card_keyboard(target)
    )


# --- Callback'и управления карточкой цели ---

@dp.callback_query(F.data.startswith("prof_view:"))
async def cb_view_profile(callback: CallbackQuery):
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
        f"👤 <b>Карточка цели: @{username}</b>\n\n"
        f"⚡ <b>Авто-говно:</b> {auto_status}\n"
        f"🖼 <b>Персональных стикеров:</b> {stk_count} шт.\n"
        f"📝 <b>Фраз-триггеров:</b> {trg_count} шт.\n\n"
        "Выберите действие для этой цели:"
    )

    try:
        await callback.message.edit_text(text, reply_markup=get_profile_card_keyboard(username))
    except Exception:
        await callback.message.answer(text, reply_markup=get_profile_card_keyboard(username))
    await callback.answer()


@dp.callback_query(F.data == "btn_show_all_profiles")
async def cb_show_all(callback: CallbackQuery):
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
    await callback.answer()


@dp.callback_query(F.data == "btn_add_target")
async def cb_add_target_btn(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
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

    await callback.answer(f"Авто-говно для @{username}: {verb}")
    await cb_view_profile(callback)


@dp.callback_query(F.data.startswith("prof_delete:"))
async def cb_delete_profile(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        return

    username = callback.data.split(":")[1]
    delete_target_profile(username)
    await callback.answer(f"@{username} удалён из целей!")
    await cb_show_all(callback)


@dp.callback_query(F.data.startswith("prof_poop_n:"))
async def cb_prompt_poop_n(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    text = f"💩 <b>Сколько сообщений @{username} забомбить реакцией 💩?</b>"
    await callback.message.edit_text(text, reply_markup=get_count_select_keyboard("poop", username))
    await callback.answer()


@dp.callback_query(F.data.startswith("prof_unpoop_n:"))
async def cb_prompt_unpoop_n(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    text = f"🧹 <b>С какого количества сообщений @{username} снять реакции?</b>"
    await callback.message.edit_text(text, reply_markup=get_count_select_keyboard("unpoop", username))
    await callback.answer()


# --- Управление стикерами цели ---

@dp.callback_query(F.data.startswith("prof_stickers:"))
async def cb_profile_stickers(callback: CallbackQuery):
    if not is_admin(callback.from_user):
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

    text = (
        f"🖼 <b>Стикеры для @{username}:</b>\n\n"
        f"Загружено стикеров: <b>{len(stickers)} шт.</b>\n\n"
        "👉 <b>Как добавить новый стикер:</b>\n"
        f"Просто отправьте любой стикер или фото боту в этот чат, и нажмите «Привязать к @{username}»!"
    )
    try:
        await callback.message.edit_text(text, reply_markup=builder.as_markup())
    except Exception:
        await callback.message.answer(text, reply_markup=builder.as_markup())

    if stickers and callback.message.chat.type == "private":
        try:
            await bot.send_sticker(chat_id=callback.message.chat.id, sticker=stickers[-1])
        except Exception:
            pass
    await callback.answer()


@dp.callback_query(F.data.startswith("stk_clear:"))
async def cb_clear_stickers(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        return
    username = callback.data.split(":")[1]
    clear_profile_stickers(username)
    await callback.answer("Стикеры очищены!")
    await cb_profile_stickers(callback)


# --- Управление триггерами цели ---

@dp.callback_query(F.data.startswith("prof_triggers:"))
async def cb_profile_triggers(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        return

    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    triggers = prof.get("triggers", []) if prof else []

    sample = ", ".join([f"«{t}»" for t in triggers[:8]])
    if len(triggers) > 8:
        sample += f" ...и ещё {len(triggers) - 8} шт."

    text = (
        f"📝 <b>Фразы-триггеры для @{username}:</b>\n\n"
        f"Всего триггеров: <b>{len(triggers)} шт.</b>\n"
        f"Примеры: {sample if triggers else 'нет фраз'}\n\n"
        "Выберите действие:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_triggers_menu_keyboard(username))
    except Exception:
        await callback.message.answer(text, reply_markup=get_triggers_menu_keyboard(username))
    await callback.answer()


@dp.callback_query(F.data.startswith("trg_clear:"))
async def cb_clear_triggers(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        return
    username = callback.data.split(":")[1]
    set_profile_triggers(username, [])
    await callback.answer("Фразы-триггеры очищены!")
    await cb_profile_triggers(callback)


@dp.callback_query(F.data.startswith("trg_preset_liza:"))
async def cb_preset_liza(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    set_profile_triggers(username, PRESET_LIZA)
    await callback.answer("Установлен пресет Лизы!")
    await cb_profile_triggers(callback)


@dp.callback_query(F.data.startswith("trg_preset_tanya:"))
async def cb_preset_tanya(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    set_profile_triggers(username, PRESET_TANYA)
    await callback.answer("Установлен пресет Тани!")
    await cb_profile_triggers(callback)


@dp.callback_query(F.data.startswith("trg_add:"))
async def cb_prompt_add_trigger(callback: CallbackQuery, state: FSMContext):
    username = callback.data.split(":")[1]
    await state.set_state(UserFlow.waiting_for_trigger_phrase)
    await state.update_data(target=username)

    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data=f"prof_triggers:{username}")
    await callback.message.answer(
        f"✍️ Напишите фразу или слово для <b>@{username}</b> (можно через запятую несколько):",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.message(UserFlow.waiting_for_trigger_phrase)
async def process_trigger_input(message: types.Message, state: FSMContext):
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
        f"✅ Фразы успешно добавлены для <b>@{username}</b>! (Всего: {len(current)} шт.)",
        reply_markup=get_profile_card_keyboard(username)
    )


# --- Загрузка стикера / фото / видео-стикера и привязка к ЛЮБОМУ юзеру ---

@dp.message(F.sticker | F.photo | F.document | F.animation | F.video_note | F.video, any_state)
async def handle_incoming_sticker_or_media(message: types.Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    if message.chat.type != "private":
        return

    if not is_admin(user):
        await message.reply("⚠️ Доступ только для владельца бота.")
        return

    file_id = None
    media_name = "стикер"
    if message.sticker:
        file_id = message.sticker.file_id
        media_name = "стикер"
    elif message.photo:
        file_id = message.photo[-1].file_id
        media_name = "фото"
    elif message.animation:
        file_id = message.animation.file_id
        media_name = "анимацию"
    elif message.video_note:
        file_id = message.video_note.file_id
        media_name = "кругляшок"
    elif message.video:
        file_id = message.video.file_id
        media_name = "видео"
    elif message.document:
        file_id = message.document.file_id
        media_name = "документ"

    if not file_id:
        return

    _PENDING_MEDIA_BY_USER[user.id] = {
        "file_id": file_id,
        "media_name": media_name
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
        await message.reply(f"Ошибка при обработке стикера: {e}")


@dp.callback_query(F.data.startswith("bind_stk:"))
async def cb_bind_sticker(callback: CallbackQuery):
    parts = callback.data.split(":")
    username = parts[1]
    pending = _PENDING_MEDIA_BY_USER.get(callback.from_user.id)

    if not pending:
        await callback.answer("⚠️ Медиа устарело. Отправьте стикер заново!", show_alert=True)
        return

    file_id = pending["file_id"]
    media_name = pending.get("media_name", "стикер")

    add_profile_sticker(username, file_id)
    _PENDING_MEDIA_BY_USER.pop(callback.from_user.id, None)

    prof = get_target_profile(username)
    total = len(prof.get("stickers", [])) if prof else 1

    await callback.message.edit_text(
        f"✅ <b>{media_name.capitalize()} успешно привязан к @{username}!</b>\n\n"
        f"📊 Всего стикеров у @{username}: <b>{total} шт.</b>\n"
        "Теперь бот будет отправлять его при срабатывании фраз-триггеров этого человека.",
        reply_markup=None
    )
    try:
        if media_name == "стикер":
            await bot.send_sticker(chat_id=callback.message.chat.id, sticker=file_id)
        elif media_name == "фото":
            await bot.send_photo(chat_id=callback.message.chat.id, photo=file_id)
        elif media_name == "анимацию":
            await bot.send_animation(chat_id=callback.message.chat.id, animation=file_id)
        else:
            await bot.send_document(chat_id=callback.message.chat.id, document=file_id)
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
        username = target_user.username.lower() if target_user.username else str(target_user.id)
        create_target_profile(username)

        parts = (message.text or "").split()
        count = 100
        if len(parts) > 1 and parts[1].isdigit():
            count = max(1, min(int(parts[1]), 100))

        await execute_reaction_action(message, message.chat.id, username, count, is_poop=True)
        return

    parts = (message.text or "").split()[1:]
    if parts:
        target = None
        count = 100
        for p in parts:
            if p.isdigit():
                count = max(1, min(int(p), 100))
            elif p.startswith("@") or p.isalnum() or "_" in p:
                target = p.lstrip("@").lower()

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
        username = target_user.username.lower() if target_user.username else str(target_user.id)

        parts = (message.text or "").split()
        count = 100
        if len(parts) > 1 and parts[1].isdigit():
            count = max(1, min(int(parts[1]), 100))

        await execute_reaction_action(message, message.chat.id, username, count, is_poop=False)
        return

    parts = (message.text or "").split()[1:]
    if parts:
        target = None
        count = 100
        for p in parts:
            if p.isdigit():
                count = max(1, min(int(p), 100))
            elif p.startswith("@") or p.isalnum() or "_" in p:
                target = p.lstrip("@").lower()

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
        target = parts[0].strip().lstrip("@").lower()
    elif message.reply_to_message and message.reply_to_message.from_user:
        target = (message.reply_to_message.from_user.username or "").lower()

    if not target:
        await message.reply("Использование: <code>/autopoop @username</code> (или ответом на сообщение)")
        return

    new_val = toggle_profile_auto_poop(target)
    status_text = "🟢 ВКЛЮЧЕНО (на каждое сообщение)" if new_val else "🔴 ВЫКЛЮЧЕНО"
    sent = await message.reply(f"⚡ Авто-говно для <b>@{target}</b>: {status_text}")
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
    parts = callback.data.split(":")
    action = parts[1]
    target = parts[2]

    await state.set_state(UserFlow.waiting_for_custom_count)
    await state.update_data(action=action, target=target, chat_id=callback.message.chat.id)

    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data=f"prof_view:{target}")
    sent = await callback.message.answer(
        f"✍️ Напишите число сообщений для @{target} (от 1 до 100):",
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


async def execute_reaction_action(message: types.Message, chat_id: int, target: str, count: int, is_poop: bool):
    if message.chat.type == "private":
        target_chat_id = get_last_chat_for_user(username=target)
        if not target_chat_id:
            sent = await message.reply(f"ℹ️ В базе пока нет сообщений от <b>@{target}</b>.")
            schedule_delete(sent, delay=5)
            return
        chat_id = target_chat_id

    msg_ids = get_user_messages(chat_id, username=target, limit=count)
    if not msg_ids:
        sent = await message.reply(f"ℹ️ В базе чата не найдено сообщений от <b>@{target}</b>.")
        schedule_delete(sent, delay=5)
        return

    verb = "Ставлю 💩" if is_poop else "Снимаю реакции"
    status_msg = await message.reply(f"⏳ {verb} на {len(msg_ids)} сообщений от @{target}...")
    success = await apply_reactions(chat_id, msg_ids, add_poop=is_poop)

    done_verb = "поставлены на" if is_poop else "удалены с"
    await status_msg.edit_text(
        f"✅ Реакции 💩 успешно {done_verb} <b>{success}</b> из {len(msg_ids)} сообщений от <b>@{target}</b>!"
    )
    schedule_delete(status_msg, delay=5)


@dp.callback_query(F.data == "btn_cancel")
async def cb_cancel_all(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    _PENDING_MEDIA_BY_USER.pop(callback.from_user.id, None)
    await callback.answer("Отменено")
    try:
        await callback.message.delete()
    except Exception:
        pass


@dp.message(F.text.in_({"ℹ️ Помощь", "Помощь", "help"}), any_state)
async def cmd_help(message: types.Message, state: FSMContext):
    await state.clear()
    sent = await message.reply(
        "📖 <b>Центр помощи:</b>\n\n"
        "1. <b>Кнопки быстрого доступа внизу:</b>\n"
        "   • «👱‍♀️ Лиза» — карточка Лизы (@gromovae1v)\n"
        "   • «👩 Таня» — карточка Тани (@durman_zxz)\n"
        "   • «🎯 Мои цели» — список всех целей\n"
        "   • «➕ Добавить цель» — добавить любого пользователя\n"
        "   • «⚡ Авто-говно» — быстрое вкл/выкл авто-реакций\n"
        "   • «🖼 Стикеры» — управление стикерами целей\n"
        "   • «💩 Забомбить N» / «🧹 Снять реакции» — массовые действия\n\n"
        "2. <b>Загрузка стикеров:</b>\n"
        "   Просто отправьте боту любой стикер, фото или анимацию в личные сообщения — он спросит, к кому их привязать!\n\n"
        "3. <b>Команды в группах:</b>\n"
        "   • <code>/everyone</code> [текст] — тегнуть всех участников (для админов группы)\n"
        "   • <code>/game</code> и <code>/top</code> — мини-игра «Таня vs Бывшие» и рейтинг\n"
        "   • Сообщения админ-меню бота исчезают через 5–10 секунд!",
        reply_markup=get_main_reply_keyboard()
    )
    schedule_delete(sent, delay=10)


@dp.message(Command(commands=["menu"]))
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


def build_user_game_url(user: types.User, chat_id: int | None = None, message_id: int | None = None, inline_message_id: str | None = None) -> str:
    payload = {
        "uid": user.id,
        "un": user.username or "",
        "fn": user.full_name or user.first_name or "Игрок",
        "cid": chat_id,
        "mid": message_id,
        "imid": inline_message_id,
    }
    token = sign_game_token(payload)
    return f"{get_public_url()}/game/?token={token}"


def build_game_reply_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎮 Играть: Таня vs Бывшие", callback_game=CallbackGame())],
        [InlineKeyboardButton(text="🏆 Глобальный рейтинг", callback_data="game_leaderboard")],
    ])


def _build_leaderboard_refresh_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="game_leaderboard_refresh")]
    ])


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
        lines.append(
            f"{m} <b>{name}</b> — <b>{r['best_score']}</b> очк. ({stage_label}, побед: {r['wins_count']}{turns_txt}){you}"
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
        row_lines.append(f"{m} {short_name} — {r['best_score']}{crown}{mark}")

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


@dp.message(F.text.in_({"🎮 Игра", "Игра"}), any_state)
@dp.message(Command(commands=["game"]), any_state)
async def cmd_game(message: types.Message, state: FSMContext):
    await state.clear()
    short_name = get_game_short_name()
    kb = build_game_reply_markup()
    try:
        await bot.send_game(
            chat_id=message.chat.id,
            game_short_name=short_name,
            reply_markup=kb
        )
    except TelegramBadRequest as e:
        logging.warning(f"send_game fallback (short_name={short_name}): {e.message}")
        direct_url = build_user_game_url(message.from_user, chat_id=message.chat.id)
        fallback_rows = []
        if message.chat.type == "private":
            fallback_rows.append([InlineKeyboardButton(text="🎮 Открыть игру (WebApp)", web_app=WebAppInfo(url=direct_url))])
        else:
            fallback_rows.append([InlineKeyboardButton(text="🎮 Открыть игру (HTML5)", url=direct_url)])
        fallback_rows.append([InlineKeyboardButton(text="🏆 Глобальный рейтинг", callback_data="game_leaderboard")])
        await message.reply(
            "🃏 <b>Таня vs Бывшие (90-е Edition)</b>\n\n"
            "Чтобы игра открывалась через встроенную карточку Telegram (<code>sendGame</code>) для всех участников группы:\n"
            "1. Откройте @BotFather → <code>/newgame</code>\n"
            "2. Выберите этого бота и задайте short name: <code>" + short_name + "</code>\n\n"
            "👇 А пока можно зайти и протестить напрямую по кнопке:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=fallback_rows)
        )


@dp.callback_query(F.game_short_name)
async def cb_launch_html5_game(callback: CallbackQuery):
    url = build_user_game_url(
        user=callback.from_user,
        chat_id=callback.message.chat.id if callback.message else None,
        message_id=callback.message.message_id if callback.message else None,
        inline_message_id=callback.inline_message_id
    )
    await callback.answer(url=url)


@dp.inline_query()
async def inline_game_query(inline_query: InlineQuery):
    short_name = get_game_short_name()
    uid = inline_query.from_user.id if inline_query.from_user else None
    rows = get_game_leaderboard(limit=15)
    meta = get_game_leaderboard_meta(uid)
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
        reply_markup=build_game_reply_markup(),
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


@dp.message(F.text.in_({"🏆 Рейтинг", "Рейтинг"}), any_state)
@dp.message(Command(commands=["top", "rating"]), any_state)
async def cmd_game_leaderboard(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id if message.from_user else None
    rows = get_game_leaderboard(limit=15)
    meta = get_game_leaderboard_meta(uid)
    text = format_leaderboard_text(rows, requester_id=uid, meta=meta)
    await message.reply(text, reply_markup=_build_leaderboard_refresh_markup())


@dp.callback_query(F.data == "game_leaderboard")
async def cb_game_leaderboard(callback: CallbackQuery):
    uid = callback.from_user.id
    rows = get_game_leaderboard(limit=15)
    meta = get_game_leaderboard_meta(uid)
    if callback.message:
        text = format_leaderboard_text(rows, requester_id=uid, meta=meta)
        await callback.message.answer(text, reply_markup=_build_leaderboard_refresh_markup())
        await callback.answer()
    else:
        alert_text = format_leaderboard_alert(rows, requester_id=uid, meta=meta)
        await callback.answer(alert_text, show_alert=True)


@dp.callback_query(F.data == "game_leaderboard_refresh")
async def cb_game_leaderboard_refresh(callback: CallbackQuery):
    uid = callback.from_user.id
    rows = get_game_leaderboard(limit=15)
    meta = get_game_leaderboard_meta(uid)
    text = format_leaderboard_text(rows, requester_id=uid, meta=meta)
    kb = _build_leaderboard_refresh_markup()
    try:
        if callback.message:
            await callback.message.edit_text(text, reply_markup=kb)
        elif callback.inline_message_id:
            await bot.edit_message_text(
                inline_message_id=callback.inline_message_id,
                text=text,
                reply_markup=kb,
            )
        await callback.answer("🔄 Рейтинг обновлён!")
    except TelegramBadRequest as e:
        if "message is not modified" in str(e.message).lower():
            await callback.answer("✅ Рейтинг уже актуален!")
        else:
            logging.debug(f"game_leaderboard_refresh note: {e.message}")
            await callback.answer()


@dp.message(Command(commands=["debug"]))
async def cmd_debug_tg(message: types.Message):
    if not is_admin(message.from_user):
        return
    profiles = get_all_target_profiles()
    lines = []
    for u, p in sorted(profiles.items()):
        lines.append(f"• @{u}: авто-говно={'ВКЛ 🟢' if p.get('auto_poop') else 'ВЫКЛ 🔴'}, стикеров={len(p.get('stickers', []))}, триггеров={len(p.get('triggers', []))}")

    text = (
        f"🛠 <b>Отладка бота:</b>\n"
        f"Чат ID: <code>{message.chat.id}</code> ({message.chat.type})\n"
        f"Отправитель: @{message.from_user.username} (ID: <code>{message.from_user.id}</code>)\n\n"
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
            sticker_id = random.choice(stickers)
            try:
                sent_sticker = await message.reply_sticker(sticker=sticker_id)
                schedule_delete(sent_sticker, delay=25)
                logging.info(f"🎭 Отправлен персональный стикер для @{username} в чате {message.chat.id}")
            except Exception as e:
                try:
                    sent_sticker = await message.reply_photo(photo=sticker_id)
                    schedule_delete(sent_sticker, delay=25)
                    logging.info(f"🎭 Отправлено персональное фото для @{username} в чате {message.chat.id}")
                except Exception:
                    try:
                        sent_sticker = await message.reply_document(document=sticker_id)
                        schedule_delete(sent_sticker, delay=25)
                        logging.info(f"🎭 Отправлен персональный документ для @{username} в чате {message.chat.id}")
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


async def health_check(request):
    return web.Response(text="Bot is running!")


async def logs_endpoint(request):
    try:
        lines = list(LOG_BUFFER)
        text = "\n".join(lines) if lines else "No logs yet."
        return web.Response(text=text, content_type="text/plain", charset="utf-8")
    except Exception as e:
        return web.Response(text=f"Error reading logs: {e}", status=500)


async def debug_endpoint(request):
    admin = get_admin_data()
    profiles = get_all_target_profiles()
    recent = []
    if is_postgres():
        try:
            with get_pg_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT chat_id, message_id, user_id, username, created_at
                        FROM messages
                        ORDER BY created_at DESC
                        LIMIT 20;
                    """)
                    for row in cur.fetchall():
                        recent.append({
                            "chat_id": row[0],
                            "message_id": row[1],
                            "user_id": row[2],
                            "username": row[3],
                            "created_at": str(row[4])
                        })
        except Exception as e:
            recent = [f"DB error: {e}"]
    else:
        recent = ["SQLite mode"]

    return web.json_response({
        "admin": admin,
        "profiles": profiles,
        "recent_messages": recent
    })


async def game_redirect_slash(request):
    qs = f"?{request.query_string}" if request.query_string else ""
    raise web.HTTPFound(f"/game/{qs}")


async def game_index_handler(request):
    index_path = STATIC_GAME_DIR / "index.html"
    if not index_path.exists():
        return web.Response(text="Game UI not built yet", status=404)
    return web.FileResponse(index_path)


async def game_config_api(request):
    token = request.query.get("token", "")
    user_payload = verify_game_token(token)
    player_stats = None
    uid = None
    if user_payload and user_payload.get("uid"):
        uid = int(user_payload["uid"])
        player_stats = get_player_game_stats(uid)

    lb_meta = get_game_leaderboard_meta(uid)
    return web.json_response({
        "ok": True,
        "player": {
            "user_id": user_payload.get("uid") if user_payload else 0,
            "username": user_payload.get("un", "") if user_payload else "",
            "display_name": user_payload.get("fn", "Гость") if user_payload else "Гость",
            "authorized": bool(user_payload),
            "stats": player_stats,
        },
        "game": get_client_game_config(),
        "leaderboard": get_game_leaderboard(limit=50),
        "total_players": lb_meta["total_players"],
        "player_rank": lb_meta["player_rank"]
    })


async def game_leaderboard_api(request):
    lb_meta = get_game_leaderboard_meta(None)
    return web.json_response({
        "ok": True,
        "leaderboard": get_game_leaderboard(limit=50),
        "total_players": lb_meta["total_players"],
        "player_rank": None
    })


async def game_score_api(request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    token = str(body.get("token", ""))
    user_payload = verify_game_token(token)
    if not user_payload or not user_payload.get("uid"):
        return web.json_response({"ok": False, "error": "Invalid or expired game token"}, status=403)

    uid = int(user_payload["uid"])
    username = str(user_payload.get("un", ""))
    display_name = str(user_payload.get("fn", "Игрок"))
    score = max(0, min(999999, int(body.get("score", 0))))
    stage = max(0, min(8, int(body.get("stage", 0))))
    won = bool(body.get("won", False))
    turns = max(1, min(9999, int(body.get("turns", 1))))
    damage = max(0, min(999999, int(body.get("damage", 0))))

    stats = submit_game_run(
        user_id=uid,
        username=username,
        display_name=display_name,
        score=score,
        stage=stage,
        won=won,
        turns=turns,
        damage=damage,
    )

    # Синхронизация со встроенным рейтингом Telegram HTML5 Game (если игра запущена через sendGame)
    cid = user_payload.get("cid")
    mid = user_payload.get("mid")
    imid = user_payload.get("imid")
    tg_synced = False
    if score > 0 and ((cid and mid) or imid):
        try:
            await bot.set_game_score(
                user_id=uid,
                score=max(score, int(stats.get("best_score", score))),
                force=True,
                disable_edit_message=False,
                chat_id=int(cid) if cid else None,
                message_id=int(mid) if mid else None,
                inline_message_id=str(imid) if imid else None,
            )
            tg_synced = True
        except TelegramBadRequest as e:
            if "SCORE_NOT_MODIFIED" not in str(e.message):
                logging.debug(f"set_game_score note: {e.message}")
        except Exception as e:
            logging.debug(f"set_game_score error: {e}")

    lb_meta = get_game_leaderboard_meta(uid)
    return web.json_response({
        "ok": True,
        "stats": stats,
        "tg_synced": tg_synced,
        "leaderboard": get_game_leaderboard(limit=50),
        "total_players": lb_meta["total_players"],
        "player_rank": lb_meta["player_rank"]
    })


async def main():
    init_db()
    bot_info = await bot.get_me()
    admin = get_admin_data()
    profiles = get_all_target_profiles()

    logging.info(f"Бот запущен: @{bot_info.username} ({bot_info.first_name})")
    logging.info(f"Владелец: {admin['username'] or admin['id']}")
    logging.info(f"Загружено целей: {len(profiles)} ({', '.join(profiles.keys())})")

    port = int(os.getenv("PORT", 8080))
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)
    app.router.add_get("/logs", logs_endpoint)
    app.router.add_get("/debug", debug_endpoint)

    STATIC_GAME_DIR.mkdir(parents=True, exist_ok=True)
    app.router.add_get("/game", game_redirect_slash)
    app.router.add_get("/game/", game_index_handler)
    app.router.add_get("/api/game/config", game_config_api)
    app.router.add_get("/api/game/leaderboard", game_leaderboard_api)
    app.router.add_post("/api/game/score", game_score_api)
    app.router.add_static("/game/", path=str(STATIC_GAME_DIR), show_index=False)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info(f"Веб-сервер запущен на порту {port}")

    await bot.delete_webhook(drop_pending_updates=True)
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
