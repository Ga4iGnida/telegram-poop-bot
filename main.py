import asyncio
import json
import logging
import os
import re
import random
from pathlib import Path
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, types, F
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.types import (
    ReactionTypeEmoji,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    CallbackQuery
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiohttp import web

from database import (
    init_db,
    save_message,
    get_user_messages,
    get_last_chat_for_user,
    get_recent_chat_users,
    get_setting,
    set_setting,
    get_user_stickers,
    add_user_sticker,
    clear_user_stickers
)

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
TARGETS_FILE = Path(__file__).parent / "targets.json"
ADMIN_FILE = Path(__file__).parent / "admin.json"

if not TOKEN:
    raise ValueError("BOT_TOKEN не задан! Проверьте файл .env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


# --- FSM Состояния ---

class PoopFlow(StatesGroup):
    waiting_for_user = State()
    waiting_for_custom_count = State()
    waiting_for_tanya_username = State()
    waiting_for_liza_username = State()


# --- Триггерные фразы Лизы («Лиза Красный 45») ---

LIZA_KEY_PHRASES = [
    "я бессердечная черствая тварь",
    "бессердечная черствая тварь",
    "черствая тварь",
    "добро пожаловать в нашу фэмили",
    "в нашу фэмили",
    "в фэмили",
    "а минусы будут",
    "хорошо начальник",
    "любимый начальник",
    "на красном",
    "на работе",
    "не хочу",
    "слава богу",
]

LIZA_WORDS = {
    "начальник", "вообще", "пасиба", "сиб", "нада", "окак", "пиздец", "заебись"
}

LIZA_EMOJIS = ["😹", "🥲", "🥺", "🥹", "🙏", "😐"]


def matches_liza_triggers(text: str) -> bool:
    if not text:
        return False
    t = text.lower().strip()

    # 1. Коронные фразы
    for p in LIZA_KEY_PHRASES:
        if p in t:
            return True

    # 2. Одиночное цыканье: "ц", "цц", "ццц"
    if re.fullmatch(r"[цЦ]+[!\.\?]*", text.strip()):
        return True

    # 3. Строчный смех Лизы: хаха / ахах
    if re.search(r"\b(ха|ах){2,}\b", t):
        return True

    # 4. Отдельные слова-паразиты и сокращения
    words = set(re.findall(r"\b[а-яёa-z]+\b", t))
    if words & LIZA_WORDS:
        return True

    # 5. Эмодзи Лизы
    for e in LIZA_EMOJIS:
        if e in text:
            return True

    return False


# --- Триггерные фразы Тани («Татьяна Немирович 147») ---

TANYA_KEY_PHRASES = [
    "иди в пень",
    "идите в пень",
    "да знаю я",
    "в бийске",
    "в бийск",
    "в нск",
    "на точке",
    "колбы",
    "не хочу",
    "слава богу",
]

TANYA_WORDS = {
    "факт", "ваще", "ток", "кст", "кнш", "збс", "хз", "руся", "илья", "ребят", "окак", "пиздец", "заебись"
}

TANYA_EMOJIS = ["😭"]


def matches_tanya_triggers(text: str) -> bool:
    if not text:
        return False
    t = text.lower().strip()

    # 1. Коронные фразы
    for p in TANYA_KEY_PHRASES:
        if p in t:
            return True

    # 2. Громкий смех капсом: ХАХА / АХАХ / ХАХАХА
    if re.search(r"\b(ХА|АХ){2,}\b", text):
        return True

    # 3. Слова и сокращения Тани
    words = set(re.findall(r"\b[а-яёa-z]+\b", t))
    if words & TANYA_WORDS:
        return True

    # 4. Эмодзи
    for e in TANYA_EMOJIS:
        if e in text:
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


# --- Управление списком сохранённых целей ---

def load_targets() -> set[str]:
    targets = set()
    env_target = os.getenv("TARGET_USERNAME", "").strip()
    if env_target:
        for t in env_target.split(","):
            cleaned = t.strip().lstrip("@").lower()
            if cleaned:
                targets.add(cleaned)

    if TARGETS_FILE.exists():
        try:
            with open(TARGETS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    for item in data:
                        cleaned = str(item).strip().lstrip("@").lower()
                        if cleaned:
                            targets.add(cleaned)
        except Exception as e:
            logging.error(f"Ошибка чтения targets.json: {e}")
    return targets


def save_targets(targets: set[str]):
    try:
        with open(TARGETS_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(list(targets)), f, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.error(f"Ошибка сохранения targets.json: {e}")


TARGETS = load_targets()


# --- Проверка прав владельца ---

def get_admin_data() -> dict:
    admin_env_id = os.getenv("ADMIN_ID", "").strip()
    admin_env_user = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@").lower()

    data = {
        "id": int(admin_env_id) if admin_env_id.isdigit() else None,
        "username": admin_env_user or None,
        "first_name": None
    }

    if ADMIN_FILE.exists():
        try:
            with open(ADMIN_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    if not data["id"] and saved.get("id"):
                        data["id"] = int(saved["id"])
                    if not data["username"] and saved.get("username"):
                        data["username"] = str(saved["username"]).lower()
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
        with open(ADMIN_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logging.info(f"Назначен владелец: {user.first_name} (ID: {user.id}, @{user.username})")
    except Exception as e:
        logging.error(f"Ошибка сохранения admin.json: {e}")


def is_admin(user: types.User | None) -> bool:
    if not user:
        return False
    admin = get_admin_data()
    if not admin["id"] and not admin["username"]:
        return False
    if admin["id"] and user.id == admin["id"]:
        return True
    if admin["username"] and user.username and user.username.lower() == admin["username"]:
        return True
    return False


def is_auto_poop_on() -> bool:
    return get_setting("auto_poop", "false").lower() == "true"


def get_liza_username() -> str:
    return get_setting("liza_username", "gromovae1v").strip().lstrip("@").lower()


def get_tanya_username() -> str:
    return get_setting("tanya_username", "").strip().lstrip("@").lower()


def is_liza(user: types.User | None) -> bool:
    if not user:
        return False
    u = (user.username or "").lower()
    return u == get_liza_username()


def is_tanya(user: types.User | None) -> bool:
    if not user:
        return False
    u = (user.username or "").lower()
    tanya_u = get_tanya_username()
    return bool(tanya_u and u == tanya_u)


# --- Клавиатуры ---

def get_main_reply_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    auto_btn_text = "🟢 Авто-💩: ВКЛ" if is_auto_poop_on() else "🔴 Авто-💩: ВЫКЛ"

    builder.button(text="💩 Поставить говно")
    builder.button(text="🧹 Снять говно")
    builder.button(text=auto_btn_text)
    builder.button(text="🖼 Стикеры")
    builder.button(text="👥 Сохранённые цели")
    builder.button(text="ℹ️ Помощь")
    builder.adjust(2, 2, 2)
    return builder.as_markup(resize_keyboard=True)


def get_user_select_keyboard(chat_id: int, action: str = "poop") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    all_users = set(TARGETS)
    recent = get_recent_chat_users(chat_id, limit=6)
    for r in recent:
        all_users.add(r)

    if all_users:
        for u in sorted(list(all_users)):
            builder.button(
                text=f"👤 @{u}",
                callback_data=f"sel_user:{action}:{u}"
            )
        builder.adjust(2)

    builder.row(
        InlineKeyboardButton(text="✍️ Ввести юзернейм вручную", callback_data=f"manual_user:{action}")
    )
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel")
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
        InlineKeyboardButton(text="⬅️ Назад", callback_data=f"back_to_users:{action}"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel")
    )
    return builder.as_markup()


def get_sticker_assignment_keyboard(file_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    liza_name = f"Лиза (@{get_liza_username()})"
    tanya_u = get_tanya_username()
    tanya_name = f"Таня (@{tanya_u})" if tanya_u else "Таня (юзернейм не задан)"

    builder.row(InlineKeyboardButton(text=f"👱‍♀️ {liza_name}", callback_data=f"assign_stk:liza:{file_id}"))
    builder.row(InlineKeyboardButton(text=f"👩 {tanya_name}", callback_data=f"assign_stk:tanya:{file_id}"))
    builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel"))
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
                await bot.set_message_reaction(chat_id=chat_id, message_id=msg_id, reaction=reaction)
                success_count += 1
            except Exception:
                pass
        except Exception as e:
            logging.debug(f"Пропуск реакции на msg {msg_id}: {e}")
            await asyncio.sleep(0.05)

    return success_count


# --- Обработчики команд и текстовых кнопок ---

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    user = message.from_user
    if not user:
        return

    admin = get_admin_data()

    if message.chat.type == "private" and not admin["id"] and not admin["username"]:
        save_admin_data(user)
        await message.reply(
            f"👑 <b>Поздравляю, {user.first_name}!</b>\n\n"
            f"Вы зарегистрированы как <b>владелец бота</b>.\n\n"
            "Раздельные стикеры для Лизы и Тани активны! Чтобы загрузить стикер — просто отправьте его боту в личку.",
            reply_markup=get_main_reply_keyboard()
        )
        return

    if is_admin(user):
        auto_status = "🟢 ВКЛЮЧЕНЫ" if is_auto_poop_on() else "🔴 ВЫКЛЮЧЕНЫ"
        liza_count = len(get_user_stickers("liza"))
        tanya_count = len(get_user_stickers("tanya"))
        sent = await message.reply(
            f"👑 <b>Панель управления реактором 💩</b>\n\n"
            f"⚡ Постоянные авто-реакции: <b>{auto_status}</b>\n"
            f"👱‍♀️ Стикеры Лизы: <b>{liza_count}</b> шт.\n"
            f"👩 Стикеры Тани: <b>{tanya_count}</b> шт.\n\n"
            "Выберите действие с помощью кнопок:",
            reply_markup=get_main_reply_keyboard() if message.chat.type == "private" else None
        )
        schedule_delete(sent, delay=5)
    else:
        sent = await message.reply("👋 Привет! Я бот-реактор 💩. Управлять ботом может только владелец.")
        schedule_delete(sent, delay=5)


# --- Загрузка и привязка стикеров (Кому: Лизе или Тане) ---

@dp.message(F.sticker)
async def handle_incoming_sticker(message: types.Message):
    user = message.from_user
    if not is_admin(user) or message.chat.type != "private":
        return

    file_id = message.sticker.file_id
    await message.reply(
        "🎯 <b>Для кого этот стикер?</b>\n"
        "Выберите, на чьи коронные фразы бот должен его отправлять:",
        reply_markup=get_sticker_assignment_keyboard(file_id)
    )


@dp.callback_query(F.data.startswith("assign_stk:"))
async def cb_assign_sticker(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    parts = callback.data.split(":")
    persona = parts[1]  # "liza" или "tanya"
    file_id = ":".join(parts[2:])

    add_user_sticker(persona, file_id)
    total = len(get_user_stickers(persona))
    name = "Лизе 👱‍♀️" if persona == "liza" else "Тане 👩"

    await callback.message.edit_text(
        f"✅ <b>Стикер успешно сохранён для {name}!</b>\n\n"
        f"📊 Всего стикеров у {name}: <b>{total} шт.</b>\n"
        "Бот будет отправлять их на её фирменные фразы и слова.",
        reply_markup=None
    )
    await callback.answer("Сохранено!")


@dp.message(F.text == "🖼 Стикеры")
@dp.message(Command(commands=["stickers"]))
async def cmd_stickers(message: types.Message):
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    liza_u = get_liza_username()
    tanya_u = get_tanya_username() or "не задан"

    liza_stickers = get_user_stickers("liza")
    tanya_stickers = get_user_stickers("tanya")

    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🗑 Очистить стикеры Лизы", callback_data="clear_stk:liza"),
        InlineKeyboardButton(text="🗑 Очистить стикеры Тани", callback_data="clear_stk:tanya")
    )
    builder.row(
        InlineKeyboardButton(text="⚙️ Задать @username Тани", callback_data="btn_set_tanya")
    )

    text = (
        "🖼 <b>Управление персональными стикерами:</b>\n\n"
        f"👱‍♀️ <b>Лиза</b> (@{liza_u}): <b>{len(liza_stickers)}</b> стикеров\n"
        f"👩 <b>Таня</b> (@{tanya_u}): <b>{len(tanya_stickers)}</b> стикеров\n\n"
        "👉 Чтобы добавить новый стикер — <b>просто отправьте его боту в этот чат</b>, и он спросит, для кого этот стикер.\n\n"
        "• <code>/set_tanya @username</code> — привязать юзернейм Тани\n"
        "• <code>/set_liza @username</code> — привязать юзернейм Лизы"
    )

    if message.chat.type == "private":
        await message.reply(text, reply_markup=builder.as_markup())
    else:
        sent = await message.reply(text, reply_markup=builder.as_markup())
        schedule_delete(sent, delay=15)


@dp.callback_query(F.data.startswith("clear_stk:"))
async def cb_clear_stickers(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    persona = callback.data.split(":")[1]
    clear_user_stickers(persona)
    name = "Лизы" if persona == "liza" else "Тани"
    await callback.answer(f"Стикеры {name} очищены!")
    await callback.message.edit_text(f"🗑 Стикеры {name} полностью удалены. Отправьте новые в личку боту.")


# --- Настройка юзернеймов Лизы и Тани ---

@dp.callback_query(F.data == "btn_set_tanya")
async def cb_prompt_set_tanya(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        return
    await state.set_state(PoopFlow.waiting_for_tanya_username)
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="btn_cancel")
    await callback.message.answer(
        "✍️ <b>Отправьте юзернейм Тани</b> (например: <code>@tanya_username</code>):",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.message(PoopFlow.waiting_for_tanya_username)
async def process_tanya_username_input(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user):
        await state.clear()
        return

    raw = (message.text or "").strip()
    if raw.startswith("/") or raw == "❌ Отмена":
        await state.clear()
        await message.reply("Отменено.")
        return

    clean = raw.lstrip("@").lower()
    if clean:
        set_setting("tanya_username", clean)
        TARGETS.add(clean)
        save_targets(TARGETS)
        await state.clear()
        await message.reply(f"✅ Юзернейм Тани успешно установлен: <b>@{clean}</b>!\nТеперь бот будет распознавать её сообщения.")
    else:
        await message.reply("Некорректный юзернейм. Попробуйте еще раз.")


@dp.message(Command(commands=["set_tanya"]))
async def cmd_set_tanya(message: types.Message):
    if not is_admin(message.from_user):
        return

    parts = (message.text or "").split()[1:]
    if not parts:
        await message.reply("Использование: <code>/set_tanya @username</code>")
        return

    clean = parts[0].strip().lstrip("@").lower()
    set_setting("tanya_username", clean)
    TARGETS.add(clean)
    save_targets(TARGETS)
    await message.reply(f"✅ Юзернейм Тани установлен: <b>@{clean}</b>!")


@dp.message(Command(commands=["set_liza"]))
async def cmd_set_liza(message: types.Message):
    if not is_admin(message.from_user):
        return

    parts = (message.text or "").split()[1:]
    if not parts:
        await message.reply("Использование: <code>/set_liza @username</code>")
        return

    clean = parts[0].strip().lstrip("@").lower()
    set_setting("liza_username", clean)
    TARGETS.add(clean)
    save_targets(TARGETS)
    await message.reply(f"✅ Юзернейм Лизы установлен: <b>@{clean}</b>!")


# --- Переключатель постоянных какашек ---

@dp.message(F.text.contains("Авто-💩"))
@dp.message(Command(commands=["autopoop"]))
async def toggle_auto_poop_cmd(message: types.Message):
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    parts = (message.text or "").split()
    if len(parts) > 1:
        arg = parts[1].lower()
        if arg in ["on", "1", "вкл", "true"]:
            set_setting("auto_poop", "true")
        elif arg in ["off", "0", "выкл", "false"]:
            set_setting("auto_poop", "false")
    else:
        current = is_auto_poop_on()
        new_val = "false" if current else "true"
        set_setting("auto_poop", new_val)

    is_on = is_auto_poop_on()
    status_text = "🟢 <b>ВКЛЮЧЕНЫ!</b> Теперь бот будет автоматически ставить 💩 на каждое новое сообщение цели." if is_on else "🔴 <b>ВЫКЛЮЧЕНЫ.</b> Бот ставит реакции только по вашей команде."

    if message.chat.type == "private":
        await message.reply(
            f"⚡ Постоянные авто-реакции: {status_text}",
            reply_markup=get_main_reply_keyboard()
        )
    else:
        sent = await message.reply(f"⚡ Постоянные авто-реакции: {status_text}")
        schedule_delete(sent, delay=5)


@dp.message(F.text == "💩 Поставить говно")
@dp.message(Command(commands=["poop", "menu"]))
async def cmd_poop_start(message: types.Message):
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    if message.reply_to_message and message.reply_to_message.from_user:
        target_user = message.reply_to_message.from_user
        username = target_user.username.lower() if target_user.username else str(target_user.id)
        TARGETS.add(username)
        save_targets(TARGETS)

        parts = (message.text or "").split()
        if len(parts) > 1 and parts[1].isdigit():
            count = max(1, min(int(parts[1]), 100))
            await execute_reaction_action(
                message=message,
                chat_id=message.chat.id,
                target=username,
                count=count,
                is_poop=True
            )
            return

        sent = await message.reply(
            f"🎯 Выбран пользователь: <b>@{username}</b>\n"
            "На скольких последних сообщениях поставить 💩?",
            reply_markup=get_count_select_keyboard("poop", username)
        )
        schedule_delete(sent, delay=15)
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
            TARGETS.add(target)
            save_targets(TARGETS)
            await execute_reaction_action(
                message=message,
                chat_id=message.chat.id,
                target=target,
                count=count,
                is_poop=True
            )
            return

    sent = await message.reply(
        "💩 <b>Кому поставить реакцию 💩?</b>\n"
        "Выберите из списка или введите юзернейм:",
        reply_markup=get_user_select_keyboard(message.chat.id, action="poop")
    )
    schedule_delete(sent, delay=15)


@dp.message(F.text == "🧹 Снять говно")
@dp.message(Command(commands=["unpoop"]))
async def cmd_unpoop_start(message: types.Message):
    if not is_admin(message.from_user):
        await reply_with_autodelete(message, "⛔ Доступ только для владельца бота.", delay=5)
        return

    if message.reply_to_message and message.reply_to_message.from_user:
        target_user = message.reply_to_message.from_user
        username = target_user.username.lower() if target_user.username else str(target_user.id)

        parts = (message.text or "").split()
        if len(parts) > 1 and parts[1].isdigit():
            count = max(1, min(int(parts[1]), 100))
            await execute_reaction_action(
                message=message,
                chat_id=message.chat.id,
                target=username,
                count=count,
                is_poop=False
            )
            return

        sent = await message.reply(
            f"🧹 Выбран пользователь: <b>@{username}</b>\n"
            "С какого количества сообщений снять реакции?",
            reply_markup=get_count_select_keyboard("unpoop", username)
        )
        schedule_delete(sent, delay=15)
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
            await execute_reaction_action(
                message=message,
                chat_id=message.chat.id,
                target=target,
                count=count,
                is_poop=False
            )
            return

    sent = await message.reply(
        "🧹 <b>У кого снять реакции 💩?</b>\n"
        "Выберите пользователя:",
        reply_markup=get_user_select_keyboard(message.chat.id, action="unpoop")
    )
    schedule_delete(sent, delay=15)


@dp.message(F.text == "👥 Сохранённые цели")
async def cmd_show_targets(message: types.Message):
    if not is_admin(message.from_user):
        return

    if not TARGETS:
        await reply_with_autodelete(message, "Список сохранённых целей пока пуст.", delay=5)
        return

    builder = InlineKeyboardBuilder()
    for t in sorted(TARGETS):
        builder.button(text=f"💩 @{t}", callback_data=f"sel_user:poop:{t}")
        builder.button(text=f"❌ Удалить", callback_data=f"del_target:{t}")
    builder.adjust(2)

    sent = await message.reply(
        "👥 <b>Сохранённые пользователи:</b>\n"
        "Нажмите на имя, чтобы выбрать количество сообщений для реакции:",
        reply_markup=builder.as_markup()
    )
    schedule_delete(sent, delay=15)


@dp.message(F.text == "ℹ️ Помощь")
async def cmd_help(message: types.Message):
    auto_status = "🟢 ВКЛ" if is_auto_poop_on() else "🔴 ВЫКЛ"
    liza_u = get_liza_username()
    tanya_u = get_tanya_username() or "не задан"
    liza_c = len(get_user_stickers("liza"))
    tanya_c = len(get_user_stickers("tanya"))

    sent = await message.reply(
        "📖 <b>Инструкция по управлению ботом:</b>\n\n"
        f"⚡ <b>Авто-режим 💩:</b> {auto_status}\n\n"
        "🎭 <b>Персональные стикеры:</b>\n"
        f"• 👱‍♀️ Лиза (@{liza_u}): {liza_c} стикеров\n"
        f"• 👩 Таня (@{tanya_u}): {tanya_c} стикеров\n"
        "👉 Отправьте любой стикер боту в личку, и он предложит привязать его к Лизе или Тане!\n\n"
        "🎯 <b>Разовая бомбардировка 💩:</b>\n"
        "• Кнопка «💩 Поставить говно» или ответ <code>/poop 20</code>\n\n"
        "• <code>/set_tanya @username</code> — задать юзернейм Тани\n"
        "• <code>/set_liza @username</code> — задать юзернейм Лизы"
    )
    schedule_delete(sent, delay=10)


# --- Callback Query Обработчики кнопок ---

@dp.callback_query(F.data == "btn_cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer("Отменено")
    try:
        await callback.message.delete()
    except Exception:
        pass


@dp.callback_query(F.data.startswith("back_to_users:"))
async def cb_back_to_users(callback: CallbackQuery):
    action = callback.data.split(":")[1]
    await callback.message.edit_text(
        "Выберите пользователя из списка:",
        reply_markup=get_user_select_keyboard(callback.message.chat.id, action=action)
    )
    schedule_delete(callback.message, delay=15)
    await callback.answer()


@dp.callback_query(F.data.startswith("sel_user:"))
async def cb_select_user(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1]
    target = parts[2]

    action_name = "поставить 💩" if action == "poop" else "снять реакции"
    await callback.message.edit_text(
        f"🎯 Выбран пользователь: <b>@{target}</b>\n\n"
        f"На скольких последних сообщениях {action_name}?",
        reply_markup=get_count_select_keyboard(action, target)
    )
    schedule_delete(callback.message, delay=15)
    await callback.answer()


@dp.callback_query(F.data.startswith("manual_user:"))
async def cb_manual_user(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    action = callback.data.split(":")[1]
    await state.set_state(PoopFlow.waiting_for_user)
    await state.update_data(action=action)

    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="btn_cancel")
    sent = await callback.message.answer(
        "✍️ <b>Отправьте юзернейм пользователя</b> (например: <code>@username</code>):",
        reply_markup=builder.as_markup()
    )
    schedule_delete(sent, delay=15)
    await callback.answer()


@dp.message(PoopFlow.waiting_for_user)
async def process_manual_user(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user):
        await state.clear()
        return

    raw = (message.text or "").strip()
    if raw.startswith("/") or raw == "❌ Отмена":
        await state.clear()
        sent = await message.reply("Отменено.")
        schedule_delete(sent, delay=5)
        return

    clean = raw.lstrip("@").lower()
    if clean:
        TARGETS.add(clean)
        save_targets(TARGETS)

        data = await state.get_data()
        action = data.get("action", "poop")
        await state.clear()

        action_name = "поставить 💩" if action == "poop" else "снять реакции"
        sent = await message.reply(
            f"🎯 Выбран пользователь: <b>@{clean}</b>\n\n"
            f"На скольких сообщениях {action_name}?",
            reply_markup=get_count_select_keyboard(action, clean)
        )
        schedule_delete(sent, delay=15)
    else:
        sent = await message.reply("Некорректный юзернейм. Попробуйте еще раз.")
        schedule_delete(sent, delay=5)


@dp.callback_query(F.data.startswith("custom_count:"))
async def cb_custom_count(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1]
    target = parts[2]

    await state.set_state(PoopFlow.waiting_for_custom_count)
    await state.update_data(action=action, target=target, chat_id=callback.message.chat.id)

    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="btn_cancel")
    sent = await callback.message.answer(
        f"✍️ Напишите число сообщений для @{target} (от 1 до 100):",
        reply_markup=builder.as_markup()
    )
    schedule_delete(sent, delay=15)
    await callback.answer()


@dp.message(PoopFlow.waiting_for_custom_count)
async def process_custom_count(message: types.Message, state: FSMContext):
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

    await execute_reaction_action(
        message=message,
        chat_id=chat_id,
        target=target,
        count=count,
        is_poop=(action == "poop")
    )


@dp.callback_query(F.data.startswith("exec:"))
async def cb_execute(callback: CallbackQuery):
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
            await callback.answer("В базе пока нет истории сообщений этого пользователя!", show_alert=True)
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


@dp.callback_query(F.data.startswith("del_target:"))
async def cb_del_saved_target(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    target = callback.data.split(":")[1]
    if target in TARGETS:
        TARGETS.remove(target)
        save_targets(TARGETS)

    await callback.answer(f"@{target} удалён!")
    try:
        await callback.message.delete()
    except Exception:
        pass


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


# --- Фоновая обработка сообщений: Сохранение + Стикеры Лизы/Тани + Авто-💩 ---

@dp.message()
async def handle_incoming_chat_message(message: types.Message):
    user = message.from_user
    if not user:
        return

    # 1. Сохраняем в базу данных
    save_message(
        chat_id=message.chat.id,
        message_id=message.message_id,
        user_id=user.id,
        username=user.username
    )

    text_content = message.text or message.caption or ""

    # 2. Проверка Лизы -> отправка стикера Лизы
    if is_liza(user) and matches_liza_triggers(text_content):
        liza_stickers = get_user_stickers("liza")
        if liza_stickers:
            sticker_id = random.choice(liza_stickers)
            try:
                sent_sticker = await message.reply_sticker(sticker=sticker_id)
                schedule_delete(sent_sticker, delay=10)
                logging.info(f"🎭 Отправлен стикер Лизы в чат {message.chat.id} на фразу '{text_content[:30]}...'")
            except Exception as e:
                logging.debug(f"Не удалось отправить стикер Лизы: {e}")

    # 3. Проверка Тани -> отправка стикера Тани
    elif is_tanya(user) and matches_tanya_triggers(text_content):
        tanya_stickers = get_user_stickers("tanya")
        if tanya_stickers:
            sticker_id = random.choice(tanya_stickers)
            try:
                sent_sticker = await message.reply_sticker(sticker=sticker_id)
                schedule_delete(sent_sticker, delay=10)
                logging.info(f"🎭 Отправлен стикер Тани в чат {message.chat.id} на фразу '{text_content[:30]}...'")
            except Exception as e:
                logging.debug(f"Не удалось отправить стикер Тани: {e}")

    # 4. Если включен режим постоянных авто-какашек
    if is_auto_poop_on():
        username = (user.username or "").lower()
        user_id_str = str(user.id)

        if username in TARGETS or user_id_str in TARGETS:
            try:
                await bot.set_message_reaction(
                    chat_id=message.chat.id,
                    message_id=message.message_id,
                    reaction=[ReactionTypeEmoji(emoji="💩")],
                    is_big=False
                )
                logging.info(f"💩 Авто-реакция на сообщение от @{username} в чате {message.chat.id}")
            except Exception as e:
                logging.debug(f"Ошибка авто-реакции: {e}")


async def health_check(request):
    return web.Response(text="Bot is running!")


async def main():
    init_db()
    bot_info = await bot.get_me()
    admin = get_admin_data()
    logging.info(f"Бот запущен: @{bot_info.username} ({bot_info.first_name})")
    logging.info(f"Владелец: {admin['username'] or admin['id']}")
    logging.info(f"Лиза: @{get_liza_username()} ({len(get_user_stickers('liza'))} стикеров)")
    logging.info(f"Таня: @{get_tanya_username() or 'НЕ ЗАДАН'} ({len(get_user_stickers('tanya'))} стикеров)")

    port = int(os.getenv("PORT", 8080))
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info(f"Веб-сервер запущен на порту {port}")

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
