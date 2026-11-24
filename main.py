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
    get_all_target_profiles,
    get_target_profile,
    create_target_profile,
    delete_target_profile,
    toggle_profile_auto_poop,
    add_profile_sticker,
    clear_profile_stickers,
    set_profile_triggers,
    PRESET_LIZA,
    PRESET_TANYA
)

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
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

class UserFlow(StatesGroup):
    waiting_for_new_target = State()
    waiting_for_custom_count = State()
    waiting_for_trigger_phrase = State()


# --- Универсальная проверка триггеров пользователя ---

def matches_profile_triggers(text: str, triggers: list[str]) -> bool:
    if not text or not triggers:
        return False
    lower_text = text.lower().strip()

    for trig in triggers:
        t = trig.strip()
        if not t:
            continue

        # 1. Если триггер капсом (например, "ХАХА") — проверяем с учётом регистра
        if t.isupper() and len(t) > 1:
            if t in text:
                return True
            continue

        t_lower = t.lower()

        # 2. Одиночное цыканье: "ц"
        if t_lower == "ц" and re.fullmatch(r"[цЦ]+[!\.\?]*", text.strip()):
            return True

        # 3. Смех: "хаха"
        if t_lower in ["хаха", "ахах"] and re.search(r"\b(ха|ах){2,}\b", lower_text):
            return True

        # 4. Проверка фразы или слова
        if " " in t_lower:
            if t_lower in lower_text:
                return True
        else:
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


# --- Клавиатуры ---

def get_main_reply_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.button(text="🎯 Мои цели")
    builder.button(text="➕ Добавить цель")
    builder.button(text="💩 Забомбить N")
    builder.button(text="🧹 Снять реакции")
    builder.button(text="ℹ️ Помощь")
    builder.adjust(2, 2, 1)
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
                await bot.set_message_reaction(chat_id=chat_id, message_id=msg_id, reaction=reaction)
                success_count += 1
            except Exception:
                pass
        except Exception as e:
            logging.debug(f"Пропуск реакции на msg {msg_id}: {e}")
            await asyncio.sleep(0.05)

    return success_count


# --- Главные команды и кнопки ---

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
            "Внизу экрана доступна обновлённая панель кнопок!",
            reply_markup=get_main_reply_keyboard()
        )
        return

    if is_admin(user):
        profiles = get_all_target_profiles()
        await message.reply(
            f"👑 <b>Центр управления целями 💩</b>\n\n"
            f"Всего активных целей: <b>{len(profiles)}</b>\n\n"
            "Нажмите на любого человека ниже, чтобы настроить для него авто-говно, стикеры или фразы:",
            reply_markup=get_all_profiles_inline_keyboard()
        )
        if message.chat.type == "private":
            await message.answer("👇 Обновлённое меню кнопок активно внизу экрана:", reply_markup=get_main_reply_keyboard())
    else:
        sent = await message.reply("👋 Привет! Я бот-реактор 💩. Управлять ботом может только владелец.")
        schedule_delete(sent, delay=5)


# Список всех целей (поддерживает и новую кнопку, и старые названия кнопок)
@dp.message(F.text.in_({"🎯 Мои цели", "👥 Сохранённые цели", "👥 Список целей", "🎯 Список целей", "🖼 Стикеры", "🖼 Стикеры Лизы"}))
@dp.message(Command(commands=["targets", "list", "stickers"]))
async def cmd_show_all_targets(message: types.Message):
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


# Добавление новой цели
@dp.message(F.text.in_({"➕ Добавить цель", "➕ Добавить человека"}))
@dp.message(Command(commands=["add", "target"]))
async def cmd_add_target_prompt(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user):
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


@dp.message(UserFlow.waiting_for_new_target)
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


# Команды быстрой привязки Тани и Лизы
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
    if message.chat.type == "private":
        await message.answer("👇 Панель обновлена:", reply_markup=get_main_reply_keyboard())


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
        "Открываю карточку управления:",
        reply_markup=get_profile_card_keyboard(target)
    )


# --- Управление карточкой профиля через Callback ---

@dp.callback_query(F.data.startswith("prof_view:"))
async def cb_view_profile(callback: CallbackQuery):
    if not is_admin(callback.from_user):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    if not prof:
        prof = create_target_profile(username)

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
async def cb_poop_n_menu(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    await callback.message.edit_text(
        f"💩 На скольких последних сообщениях <b>@{username}</b> поставить 💩?",
        reply_markup=get_count_select_keyboard("poop", username)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("prof_unpoop_n:"))
async def cb_unpoop_n_menu(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    await callback.message.edit_text(
        f"🧹 С какого количества сообщений <b>@{username}</b> снять реакции?",
        reply_markup=get_count_select_keyboard("unpoop", username)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("prof_stickers:"))
async def cb_profile_stickers(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    stickers = prof.get("stickers", []) if prof else []

    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🗑 Очистить все стикеры", callback_data=f"clear_stk:{username}")
    )
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад в профиль", callback_data=f"prof_view:{username}")
    )

    text = (
        f"🖼 <b>Стикеры для @{username}:</b>\n\n"
        f"Загружено стикеров: <b>{len(stickers)} шт.</b>\n\n"
        f"👉 <b>Как добавить новый стикер:</b>\n"
        f"Просто отправьте любой стикер боту в этот чат, и нажмите «Привязать к @{username}»!"
    )
    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    if stickers and callback.message.chat.type == "private":
        await bot.send_sticker(chat_id=callback.message.chat.id, sticker=stickers[0])
    await callback.answer()


@dp.callback_query(F.data.startswith("clear_stk:"))
async def cb_clear_stickers_action(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    clear_profile_stickers(username)
    await callback.answer(f"Стикеры @{username} очищены!")
    await cb_profile_stickers(callback)


@dp.callback_query(F.data.startswith("prof_triggers:"))
async def cb_profile_triggers(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    prof = get_target_profile(username)
    triggers = prof.get("triggers", []) if prof else []

    trg_list_text = ", ".join(f"«{t}»" for t in triggers[:15]) if triggers else "пока список пуст"
    if len(triggers) > 15:
        trg_list_text += f" ...и ещё {len(triggers)-15} шт."

    text = (
        f"📝 <b>Фразы-триггеры для @{username}:</b>\n\n"
        f"Текущие слова/фразы: {trg_list_text}\n\n"
        "Когда этот человек напишет любое из этих слов, бот скинет его стикер!\n"
        "Вы можете применить готовый пресет (Лизы или Тани) или добавить свои слова:"
    )
    await callback.message.edit_text(text, reply_markup=get_triggers_menu_keyboard(username))
    await callback.answer()


@dp.callback_query(F.data.startswith("trg_preset_liza:"))
async def cb_set_preset_liza(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    set_profile_triggers(username, PRESET_LIZA)
    await callback.answer("Установлен пресет Лизы!")
    await cb_profile_triggers(callback)


@dp.callback_query(F.data.startswith("trg_preset_tanya:"))
async def cb_set_preset_tanya(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    set_profile_triggers(username, PRESET_TANYA)
    await callback.answer("Установлен пресет Тани!")
    await cb_profile_triggers(callback)


@dp.callback_query(F.data.startswith("trg_clear:"))
async def cb_clear_triggers(callback: CallbackQuery):
    username = callback.data.split(":")[1]
    set_profile_triggers(username, [])
    await callback.answer("Фразы очищены!")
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


# --- Загрузка стикера и привязка к ЛЮБОМУ юзеру ---

@dp.message(F.sticker)
async def handle_incoming_sticker(message: types.Message):
    user = message.from_user
    if not is_admin(user) or message.chat.type != "private":
        return

    file_id = message.sticker.file_id
    profiles = get_all_target_profiles()

    builder = InlineKeyboardBuilder()
    for u in sorted(profiles.keys()):
        builder.button(text=f"👤 @{u}", callback_data=f"bind_stk:{u}:{file_id}")
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel"))

    await message.reply(
        "🎯 <b>Для кого этот стикер?</b>\n"
        "Выберите человека из списка ваших целей:",
        reply_markup=builder.as_markup()
    )


@dp.callback_query(F.data.startswith("bind_stk:"))
async def cb_bind_sticker(callback: CallbackQuery):
    parts = callback.data.split(":")
    username = parts[1]
    file_id = ":".join(parts[2:])

    add_profile_sticker(username, file_id)
    prof = get_target_profile(username)
    total = len(prof.get("stickers", [])) if prof else 1

    await callback.message.edit_text(
        f"✅ <b>Стикер успешно привязан к @{username}!</b>\n\n"
        f"📊 Всего стикеров у @{username}: <b>{total} шт.</b>\n"
        "Бот будет отправлять его при срабатывании фраз-триггеров этого человека.",
        reply_markup=None
    )
    await callback.answer("Стикер сохранён!")


# --- Быстрые команды разовой бомбардировки ---

@dp.message(F.text.in_({"💩 Забомбить N", "💩 Поставить говно", "💩 Забомбить 100"}))
@dp.message(Command(commands=["poop"]))
async def cmd_poop_shortcut(message: types.Message):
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


@dp.message(F.text.in_({"🧹 Снять реакции", "🧹 Снять говно", "🧹 Очистить 100"}))
@dp.message(Command(commands=["unpoop"]))
async def cmd_unpoop_shortcut(message: types.Message):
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
    await callback.answer("Отменено")
    try:
        await callback.message.delete()
    except Exception:
        pass


@dp.message(F.text == "ℹ️ Помощь")
async def cmd_help(message: types.Message):
    sent = await message.reply(
        "📖 <b>Центр помощи:</b>\n\n"
        "1. <b>Кнопка «🎯 Мои цели»:</b>\n"
        "   Открывает список всех людей. Нажав на любого, вы попадаете в его персональную карточку:\n"
        "   • Включить/выключить авто-говно именно для него\n"
        "   • Забомбить N сообщений именно ему\n"
        "   • Посмотреть и очистить его стикеры\n"
        "   • Настроить его фразы-триггеры (или применить пресет Лизы/Тани)\n\n"
        "2. <b>Загрузка стикеров:</b>\n"
        "   Просто отправьте боту любой стикер в личку — он спросит, к какому человеку его привязать.\n\n"
        "3. <b>Быстрые команды:</b>\n"
        "   • <code>/poop @username 20</code>\n"
        "   • <code>/autopoop @username</code> — переключить авто-говно для человека\n"
        "   • <code>/set_tanya @username</code>\n"
        "   • <code>/set_liza @username</code>\n"
        "   • В группах сообщения бота удаляются через 5–10 секунд!",
        reply_markup=get_main_reply_keyboard()
    )
    schedule_delete(sent, delay=10)


# --- Фоновая обработка сообщений: Сохранение + Стикеры + Авто-говно ---

@dp.message()
async def handle_incoming_chat_message(message: types.Message):
    user = message.from_user
    if not user:
        return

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

    if stickers and triggers and matches_profile_triggers(text_content, triggers):
        sticker_id = random.choice(stickers)
        try:
            sent_sticker = await message.reply_sticker(sticker=sticker_id)
            schedule_delete(sent_sticker, delay=10)
            logging.info(f"🎭 Отправлен персональный стикер для @{username} в чате {message.chat.id}")
        except Exception as e:
            logging.debug(f"Не удалось отправить стикер: {e}")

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
            logging.debug(f"Ошибка авто-реакции: {e}")


async def health_check(request):
    return web.Response(text="Bot is running!")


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
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info(f"Веб-сервер запущен на порту {port}")

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
