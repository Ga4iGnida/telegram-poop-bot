import type { Env } from "../env";
import { getJsonSetting } from "../db/settings";

export type Lang = "ru" | "en";

export const LANGS: Lang[] = ["ru", "en"];

export function normalizeLang(value: unknown): Lang {
  return value === "en" ? "en" : "ru";
}

/** UI language of the chat, stored next to the other AI settings. */
export async function chatLang(env: Env, chatId: number): Promise<Lang> {
  const cfg = await getJsonSetting<{ lang?: string }>(env, `ai_cfg:${chatId}`, {}).catch((): { lang?: string } => ({}));
  return normalizeLang(cfg.lang);
}

const RU = {
  help:
    "ℹ️ <b>Помощь</b>\n\n" +
    "🎮 /game — открыть игру «Таня vs Бывшие»\n" +
    "🏆 /top — глобальный рейтинг\n" +
    "⏰ /remind 10m текст — напоминание\n" +
    "🧠 /who — кто есть кто (владелец)\n" +
    "🤖 /ai on|off — включить/выключить ИИ в чате (владелец)\n" +
    "⚙️ /settings — ИИ и память кнопками (владелец)\n" +
    "📊 /stats — задержка ИИ за неделю (владелец)\n" +
    "🎭 /style текст — характер ответов ИИ (владелец)\n" +
    "🧠 /memory — что бот помнит о чате (владелец)\n" +
    "📝 /sum [N] — сводка последних N сообщений\n" +
    "💩 Реакции и стикеры — в личке у владельца\n" +
    "📣 /everyone — тегнуть всех (админы группы)",
  help_short: "ℹ️ <b>Помощь</b>\n\n🎮 /game — игра\n🏆 /top — рейтинг\n📣 /everyone — тегнуть всех",
  settings_title: "⚙️ <b>Настройки чата</b>",
  ai_line: "🤖 ИИ: <b>{state}</b>",
  ai_on: "включён",
  ai_off: "выключен",
  style_line: "🎭 Характер: {style}",
  style_default: "стандартный",
  memory_line: "🧠 Память: {memory}",
  memory_empty: "пусто",
  memory_summary: "сводка до сообщения {id}",
  toggle_ai_on: "🤖 Включить ИИ",
  toggle_ai_off: "🤖 Выключить ИИ",
  change_style: "🎭 Сменить характер",
  show_memory: "🧠 Показать память",
  clear_memory: "🧹 Очистить",
  switch_lang: "🌐 English",
  style_prompt: "🎭 Пришли новый характер ответов одним сообщением (до 300 символов). /cancel — отмена.",
  style_saved: "🎭 Характер ответов обновлён.",
  memory_title: "🧠 <b>Память чата</b>",
  memory_empty_reply: "🧠 Память этого чата пуста.",
  clear_confirm: "🧹 Удалить сводку памяти этого чата?",
  yes_clear: "Да, очистить",
  cancel: "Отмена",
  back: "⬅️ Назад",
  memory_cleared: "Сводка удалена",
  memory_was_empty: "Память и так пуста",
  ai_enabled_toast: "ИИ включён",
  ai_disabled_toast: "ИИ выключен",
  stats_title: "📊 <b>ИИ за 7 дней</b> (UTC)",
  stats_empty: "📊 Пока нет данных по ИИ.",
  stats_line: "{day}: {n} отв., средн {avg} мс, макс {max} мс",
  stats_fail_suffix: ", сбоев {fail}",
  owner_only: "⛔ Доступ только для владельца бота.",
  memory_cleared_history: "🧹 Сводка памяти удалена, новая соберётся из оставшейся истории.",
  memory_title_upto: "🧠 <b>Память чата</b> (сжато до сообщения {id}):",
  sum_wait: "⏳ Сводка уже была недавно, подожди минуту.",
  sum_too_few: "📭 Мало сообщений для сводки.",
  sum_title: "📝 <b>Сводка последних {n} сообщений</b>",
  sum_failed: "❌ Не получилось собрать сводку, попробуй позже.",
  ai_status: "🤖 ИИ в этом чате: <b>{state}</b>",
  ai_hint: "Команды: <code>/ai on|off</code>, <code>/style текст</code> (<code>/style -</code> — сбросить).",
  ai_on_reply: "🤖 ИИ в этом чате включён.",
  ai_off_reply: "🤖 ИИ в этом чате выключен.",
  style_reset: "🎭 Характер ответов сброшен.",
  remind_usage:
    "⏰ <b>Напоминания</b>\n\n" +
    "<code>/remind 10m текст</code> — через 10 минут\n" +
    "<code>/remind 2h30m текст</code> — через 2ч 30м\n" +
    "<code>/remind 1d текст</code> — через день\n" +
    "Для владельца: <code>/remind 1h @channel текст</code> — постинг в другой чат\n\n" +
    "<code>/remind list</code> — список\n" +
    "<code>/remind del 5</code> — удалить",
  remind_empty: "📭 Активных напоминаний нет.",
  remind_list: "⏰ <b>Напоминания</b>\n\n{lines}\n\nУдалить: <code>/remind del id</code>",
  remind_line: "#{id} через {when}{where}: {text}",
  remind_deleted: "🗑 Напоминание #{id} удалено.",
  remind_not_found: "❌ Не нашёл такое напоминание.",
  remind_owner_only: "🚫 Планировать в другой чат может только владелец.",
  remind_limit: "❌ Слишком много активных напоминаний в этом чате (лимит {n}).",
  remind_saved: "⏰ Запомнил: через {when}{where}.",
  who_owner_only: "🚫 Только владельцу.",
  who_empty: "Пока никого не знаю — пусть кто-нибудь напишет.",
  who_title: "🧠 <b>Кто есть кто</b>\n\n{lines}\n\n<code>/who @user заметка</code> — записать\nРеплай на сообщение + <code>/who заметка</code> — записать автору",
  mydata_private_only: "📦 Экспорт придёт только в личку: напиши /mydata в личном чате с ботом.",
  mydata_caption: "Экспорт данных бота. Игровые данные экспортируются отдельно в мини-приложении.",
  deletedata_warning:
    "Удаление данных бота: сообщения, заметки ИИ, напоминания и участия в чатах.\n" +
    "Платёжные записи сохраняются для бухгалтерии и споров.\n\n" +
    "Для подтверждения: /deletedata confirm",
  deletedata_result:
    "Удалено: сообщений {messages}, заметок {ai_notes}, " +
    "напоминаний {scheduled_tasks}, участий {chat_memberships}, " +
    "сводок чатов {chat_summaries}.\nИгровые данные удаляются отдельно в мини-приложении.",
  game_play: "🎮 Играть",
  game_rating: "🏆 Рейтинг",
  game_browser: "🌐 Открыть в браузере",
  game_fallback: "🎮 <b>Таня vs Бывшие</b>\n\nЖми «Играть», чтобы открыть игру:",
  admin_home_title: "🎛 <b>Главное меню управления ботом</b>",
  admin_home_reactions: "💩 <b>Реакции:</b> целей {targets} (авто-💩: {auto})",
  admin_home_game: "🎮 <b>Игра:</b> {state} · игроков {players} · побед {wins}",
  admin_maintenance: "🔴 ТЕХРАБОТЫ",
  admin_online: "🟢 онлайн",
  admin_choose: "👇 Выбери раздел:",
  admin_btn_stats: "📊 Статистика",
  admin_btn_players: "👥 Игроки",
  admin_btn_cases_all: "🎁 Кейсы всем",
  admin_btn_raid: "👑 Рейд",
  admin_btn_settings: "⚙️ Настройки",
  admin_btn_balance: "⚖️ Баланс",
  admin_btn_announce: "📣 Анонс",
  admin_btn_reset_scores: "🧹 Сбросить рейтинг",
  admin_btn_wipe: "💣 Вайп прогресса",
  admin_btn_back_modes: "⬅️ Выбор режима",
};

export type StringKey = keyof typeof RU;

const EN: Record<StringKey, string> = {
  help:
    "ℹ️ <b>Help</b>\n\n" +
    "🎮 /game — open «Tanya vs Exes»\n" +
    "🏆 /top — global leaderboard\n" +
    "⏰ /remind 10m text — a reminder\n" +
    "🧠 /who — who is who (owner)\n" +
    "🤖 /ai on|off — enable/disable AI in this chat (owner)\n" +
    "⚙️ /settings — AI and memory with buttons (owner)\n" +
    "📊 /stats — AI latency for the week (owner)\n" +
    "🎭 /style text — AI reply style (owner)\n" +
    "🧠 /memory — what the bot remembers about this chat (owner)\n" +
    "📝 /sum [N] — digest of the last N messages\n" +
    "💩 Reactions and stickers — in the owner's DM\n" +
    "📣 /everyone — tag everyone (group admins)",
  help_short: "ℹ️ <b>Help</b>\n\n🎮 /game — play\n🏆 /top — leaderboard\n📣 /everyone — tag everyone",
  settings_title: "⚙️ <b>Chat settings</b>",
  ai_line: "🤖 AI: <b>{state}</b>",
  ai_on: "enabled",
  ai_off: "disabled",
  style_line: "🎭 Style: {style}",
  style_default: "default",
  memory_line: "🧠 Memory: {memory}",
  memory_empty: "empty",
  memory_summary: "summary up to message {id}",
  toggle_ai_on: "🤖 Enable AI",
  toggle_ai_off: "🤖 Disable AI",
  change_style: "🎭 Change style",
  show_memory: "🧠 Show memory",
  clear_memory: "🧹 Clear",
  switch_lang: "🌐 Русский",
  style_prompt: "🎭 Send the new reply style as one message (up to 300 characters). /cancel to abort.",
  style_saved: "🎭 Reply style updated.",
  memory_title: "🧠 <b>Chat memory</b>",
  memory_empty_reply: "🧠 This chat has no memory yet.",
  clear_confirm: "🧹 Delete this chat's memory summary?",
  yes_clear: "Yes, clear",
  cancel: "Cancel",
  back: "⬅️ Back",
  memory_cleared: "Summary deleted",
  memory_was_empty: "Memory was already empty",
  ai_enabled_toast: "AI enabled",
  ai_disabled_toast: "AI disabled",
  stats_title: "📊 <b>AI, last 7 days</b> (UTC)",
  stats_empty: "📊 No AI data yet.",
  stats_line: "{day}: {n} replies, avg {avg} ms, max {max} ms",
  stats_fail_suffix: ", failures {fail}",
  owner_only: "⛔ Bot owner only.",
  memory_cleared_history: "🧹 Memory summary deleted; a new one will build from the remaining history.",
  memory_title_upto: "🧠 <b>Chat memory</b> (compacted up to message {id}):",
  sum_wait: "⏳ A digest was made recently, wait a minute.",
  sum_too_few: "📭 Not enough messages to digest.",
  sum_title: "📝 <b>Digest of the last {n} messages</b>",
  sum_failed: "❌ Could not build the digest, try again later.",
  ai_status: "🤖 AI in this chat: <b>{state}</b>",
  ai_hint: "Commands: <code>/ai on|off</code>, <code>/style text</code> (<code>/style -</code> to reset).",
  ai_on_reply: "🤖 AI is enabled in this chat.",
  ai_off_reply: "🤖 AI is disabled in this chat.",
  style_reset: "🎭 Reply style reset.",
  remind_usage:
    "⏰ <b>Reminders</b>\n\n" +
    "<code>/remind 10m text</code> — in 10 minutes\n" +
    "<code>/remind 2h30m text</code> — in 2h 30m\n" +
    "<code>/remind 1d text</code> — in a day\n" +
    "Owner only: <code>/remind 1h @channel text</code> — post to another chat\n\n" +
    "<code>/remind list</code> — list\n" +
    "<code>/remind del 5</code> — delete",
  remind_empty: "📭 No active reminders.",
  remind_list: "⏰ <b>Reminders</b>\n\n{lines}\n\nDelete: <code>/remind del id</code>",
  remind_line: "#{id} in {when}{where}: {text}",
  remind_deleted: "🗑 Reminder #{id} deleted.",
  remind_not_found: "❌ No such reminder.",
  remind_owner_only: "🚫 Only the owner can schedule into another chat.",
  remind_limit: "❌ Too many active reminders in this chat (limit {n}).",
  remind_saved: "⏰ Got it: in {when}{where}.",
  who_owner_only: "🚫 Owner only.",
  who_empty: "I don't know anyone yet — let someone write first.",
  who_title: "🧠 <b>Who is who</b>\n\n{lines}\n\n<code>/who @user note</code> — save\nReply to a message + <code>/who note</code> — save for its author",
  mydata_private_only: "📦 The export is sent to your DM only: run /mydata in a private chat with the bot.",
  mydata_caption: "Bot data export. Game data is exported separately in the Mini App.",
  deletedata_warning:
    "Deleting bot data: messages, AI notes, reminders and chat memberships.\n" +
    "Payment records are kept for accounting and disputes.\n\n" +
    "To confirm: /deletedata confirm",
  deletedata_result:
    "Deleted: messages {messages}, notes {ai_notes}, " +
    "reminders {scheduled_tasks}, memberships {chat_memberships}, " +
    "chat summaries {chat_summaries}.\nGame data is deleted separately in the Mini App.",
  game_play: "🎮 Play",
  game_rating: "🏆 Leaderboard",
  game_browser: "🌐 Open in browser",
  game_fallback: "🎮 <b>Tanya vs Exes</b>\n\nTap «Play» to open the game:",
  admin_home_title: "🎛 <b>Bot control panel</b>",
  admin_home_reactions: "💩 <b>Reactions:</b> targets {targets} (auto-💩: {auto})",
  admin_home_game: "🎮 <b>Game:</b> {state} · players {players} · wins {wins}",
  admin_maintenance: "🔴 MAINTENANCE",
  admin_online: "🟢 online",
  admin_choose: "👇 Pick a section:",
  admin_btn_stats: "📊 Stats",
  admin_btn_players: "👥 Players",
  admin_btn_cases_all: "🎁 Cases for all",
  admin_btn_raid: "👑 Raid",
  admin_btn_settings: "⚙️ Settings",
  admin_btn_balance: "⚖️ Balance",
  admin_btn_announce: "📣 Announce",
  admin_btn_reset_scores: "🧹 Reset leaderboard",
  admin_btn_wipe: "💣 Wipe progress",
  admin_btn_back_modes: "⬅️ Mode select",
};

const STRINGS: Record<Lang, Record<StringKey, string>> = { ru: RU, en: EN };

/** Looks a UI string up in the chat language; missing keys fall back to Russian. */
export function t(lang: Lang, key: StringKey, vars?: Record<string, string | number>): string {
  const template = STRINGS[lang][key] ?? RU[key];
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) => (name in vars ? String(vars[name]) : match));
}
