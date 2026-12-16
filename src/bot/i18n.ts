export type Lang = "ru" | "en";

export const LANGS: Lang[] = ["ru", "en"];

export function normalizeLang(value: unknown): Lang {
  return value === "en" ? "en" : "ru";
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
};

const STRINGS: Record<Lang, Record<StringKey, string>> = { ru: RU, en: EN };

/** Looks a UI string up in the chat language; missing keys fall back to Russian. */
export function t(lang: Lang, key: StringKey, vars?: Record<string, string | number>): string {
  const template = STRINGS[lang][key] ?? RU[key];
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) => (name in vars ? String(vars[name]) : match));
}
