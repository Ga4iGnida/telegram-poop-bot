import { Bot, Context, InlineKeyboard, InputFile } from "grammy";
import type { Env } from "../env";
import { escapeHtml, safeInt } from "../lib/http";
import { clip } from "../lib/text";
import { redactSecrets, tgApi } from "../lib/telegram";
import { alertAdmin } from "../lib/alert";
import { signGameToken, timingSafeEqual } from "../lib/token";
import { getJsonSetting, isAdmin, setJsonSetting } from "../db/settings";
import {
  addProfileSticker, clearProfileStickers, createTargetProfile, deleteTargetProfile,
  getAllTargetProfiles, getChatMemberCandidates,
  getLastChatForUser, getRecentChatContext, getTargetProfile, getUserMessages, markDmReachable,
  normalizeUsername, PRESET_LIZA, PRESET_TANYA, removeChatMember, saveMessage,
  setProfileTriggers, toggleProfileAutoPoop, upsertChatMember, type TargetProfile,
} from "../db/targets";
import { getGameAggregateStats, getGameLeaderboard, getGameLeaderboardMeta, getEndlessLeaderboard } from "../db/scores";
import { getRaidEvent, getRaidLeaderboard } from "../db/raid";
import { clearFlow, getFlow, setFlow } from "./flow";
import {
  countSelectInline, endlessLeaderboardText, gamesKeyboard, leaderboardInline, leaderboardText,
  profileCardInline, profilesInline, raidLeaderboardText, reactionsKeyboard, rootKeyboard, triggersInline,
} from "./format";
import { applyReactions, matchesProfileTriggers, scheduleDelete, sendProfileMedia } from "./reactions";
import { handleAdminCallback, handleAdminInput, renderAdminHomeText } from "./admin";
import { wait } from "../lib/wait";
import { nowSec } from "../db/client";
import { MAX_PENDING_PER_CHAT, createScheduledTask, deleteScheduledTask, listScheduledTasks } from "../db/tasks";
import { formatDelay, parseDelay } from "../lib/time";
import { findChatPerson, getChatPeople, getPersonNotes, setPersonNote } from "../db/people";
import { answerWithAi } from "../ai/brain";
import { compactChatMemory, digestMessages } from "../ai/memory";
import { readAiLatency, recordAiLatency } from "../ai/stats";
import { deleteChatMemory, getChatMemory } from "../db/memory";
import { transcribeTelegramAudio } from "../ai/transcribe";
import { describeTelegramPhoto } from "../ai/vision";
import { registerPaymentHandlers } from "./payments";
import { deleteBotUser, exportBotUser } from "../privacy";
import { NAV_TEXTS } from "./nav";
import { chatLang, normalizeLang, t } from "./i18n";
export type BotCtx = Context & { env: Env; runtimeCtx: ExecutionContext };



const bots = new Map<string, Bot<BotCtx>>();
let botFetchOverride: typeof fetch | null = null;
const everyoneCooldown = new Map<number, number>();
const sumCooldown = new Map<number, number>();
// Per-D1-instance cache: a single global one leaked profiles between environments.
let targetCacheGen = 0;
const targetCache = new WeakMap<object, { at: number; gen: number; map: Record<string, TargetProfile> }>();

/** Test hook: lets Node tests inject a fetch implementation (grammY resolves node-fetch under Node). */
export function _setBotFetch(fetchImpl: typeof fetch | null): void {
  botFetchOverride = fetchImpl;
  bots.clear();
}

export function invalidateTargetCache(): void {
  targetCacheGen += 1;
}

async function targetsCached(env: Env): Promise<Record<string, TargetProfile>> {
  const key = env.DB as unknown as object;
  const hit = targetCache.get(key);
  if (hit && hit.gen === targetCacheGen && Date.now() - hit.at < 60_000) return hit.map;
  const map = await getAllTargetProfiles(env);
  targetCache.set(key, { at: Date.now(), gen: targetCacheGen, map });
  return map;
}

/** True when `text` contains `word` as a standalone word. \b is ASCII-only, so check letters by hand. */
function mentionsWord(text: string, word: string): boolean {
  const haystack = text.toLowerCase();
  const needle = word.toLowerCase().trim();
  if (!needle) return false;
  const isLetter = (c: string | undefined) => !!c && /\p{L}/u.test(c);
  for (let i = haystack.indexOf(needle); i >= 0; i = haystack.indexOf(needle, i + 1)) {
    if (!isLetter(haystack[i - 1]) && !isLetter(haystack[i + needle.length])) return true;
  }
  return false;
}

/** Names friends actually use for the bot, beyond its Telegram display name: all cases of «Гачигнида». */
export const BOT_ALIASES = ["Гачигнида", "Гачигниды", "Гачигниде", "Гачигниду", "Гачигнидой"];

/** Whether a message text addresses the bot by alias, display name or @username. */
export function addressedByText(text: string, me: { first_name: string; username?: string }): boolean {
  return (
    BOT_ALIASES.some((alias) => mentionsWord(text, alias)) ||
    mentionsWord(text, me.first_name) ||
    (!!me.username && new RegExp(`@${me.username}\\b`, "i").test(text))
  );
}

/** Placeholder for a replied-to message that has no text, so the model still knows what it was. */
function mediaLabel(msg: { sticker?: unknown; photo?: unknown[]; animation?: unknown; video?: unknown; video_note?: unknown; voice?: unknown; document?: unknown }): string {
  if (msg.sticker) return "[стикер]";
  if (msg.photo?.length) return "[фото]";
  if (msg.animation) return "[гиф]";
  if (msg.video) return "[видео]";
  if (msg.video_note) return "[кружок]";
  if (msg.voice) return "[голосовое]";
  if (msg.document) return "[файл]";
  return "";
}

/** Keeps the "typing…" indicator alive while the model works (Telegram clears it after ~5s). */
async function withTyping<T>(ctx: BotCtx, work: Promise<T>): Promise<T> {
  let stopped = false;
  const loop = (async () => {
    while (!stopped) {
      await ctx.api.sendChatAction(ctx.chat!.id, "typing").catch(() => undefined);
      await wait(4000);
    }
  })();
  try {
    return await work;
  } finally {
    stopped = true;
    void loop;
  }
}

function publicUrl(env: Env): string {
  return (env.GAME_URL || "").trim().replace(/\/+$/, "") || "https://telegram-poop-game.klaksivex.workers.dev";
}

function assetUrl(env: Env, path: string): string {
  return `${publicUrl(env)}${path.startsWith("/") ? path : `/${path}`}`;
}

function ratingUrl(env: Env): string {
  return botStartUrl(env, "top");
}

function botStartUrl(env: Env, payload: string): string {
  const username = (env.BOT_USERNAME || "Ga4iGnida_bot").replace(/^@/, "");
  return `https://t.me/${username}?start=${encodeURIComponent(payload)}`;
}

async function buildGameUrl(env: Env, user: { id: number; username?: string; first_name: string }, extra: Record<string, unknown> = {}): Promise<string> {
  const token = await signGameToken(
    { uid: user.id, un: user.username || "", fn: user.first_name || "Игрок", ...extra },
    env.BOT_TOKEN,
  );
  return `${publicUrl(env)}/game/?token=${encodeURIComponent(token)}`;
}

async function requireAdmin(ctx: BotCtx): Promise<boolean> {
  if (await isAdmin(ctx.env, ctx.from?.id)) return true;
  const lang = await chatLang(ctx.env, ctx.chat?.id ?? ctx.from?.id ?? 0);
  await ctx.reply(t(lang, "owner_only")).catch(() => undefined);
  return false;
}

async function editOrSend(ctx: BotCtx, text: string, kb?: InlineKeyboard): Promise<void> {
  if (ctx.callbackQuery?.message) {
    await ctx.editMessageText(text, { reply_markup: kb }).catch(async () => {
      await ctx.reply(text, { reply_markup: kb });
    });
  } else {
    await ctx.reply(text, { reply_markup: kb });
  }
}

async function sendGameCard(ctx: BotCtx): Promise<void> {
  const env = ctx.env;
  const lang = await chatLang(env, ctx.chat?.id ?? ctx.from?.id ?? 0);
  const isPrivate = ctx.chat?.type === "private" && !!ctx.from;
  const browserUrl = isPrivate
    ? await buildGameUrl(env, ctx.from!, { cid: ctx.chat?.id, mid: ctx.message?.message_id })
    : "";
  if (isPrivate && browserUrl) {
    // Private chats launch as a true Telegram Mini App so tg.openInvoice()
    // opens Telegram Stars checkout natively inside the game without exiting.
    const appKb = new InlineKeyboard()
      .webApp(t(lang, "game_play"), browserUrl).row()
      .url(t(lang, "game_rating"), ratingUrl(env))
      .url(t(lang, "game_browser"), browserUrl);
    try {
      await ctx.replyWithPhoto(assetUrl(env, "/game/assets/bot_cover_v3.jpg"), {
        caption: t(lang, "game_fallback"),
        reply_markup: appKb,
      });
      return;
    } catch {
      await ctx.reply(t(lang, "game_fallback"), { reply_markup: appKb });
      return;
    }
  }
  const kb = new InlineKeyboard()
    .game(t(lang, "game_play")).row()
    .url(t(lang, "game_rating"), ratingUrl(env)).row();
  kb.text(t(lang, "game_browser"), "open_browser");
  try {
    await ctx.replyWithGame(env.GAME_SHORT_NAME || "tanya_vs_ex", { reply_markup: kb });
  } catch {
    const fallbackKb = new InlineKeyboard()
      .url(t(lang, "game_play"), botStartUrl(env, "game")).row()
      .url(t(lang, "game_rating"), ratingUrl(env)).row()
      .text(t(lang, "game_browser"), "open_browser");
    await ctx.reply(t(lang, "game_fallback"), {
      reply_markup: fallbackKb,
    });
  }
}

async function showLeaderboard(ctx: BotCtx, tab = "global", withArt = false): Promise<void> {
  const env = ctx.env;
  const [rows, endless, meta, raid] = await Promise.all([
    getGameLeaderboard(env, 50),
    getEndlessLeaderboard(env, 50),
    getGameLeaderboardMeta(env, ctx.from?.id || null),
    getRaidEvent(env),
  ]);
  const raidRows = tab === "raid" ? await getRaidLeaderboard(env, raid.event_id, 50) : [];
  const text = tab === "endless"
    ? endlessLeaderboardText(endless, ctx.from?.id || null)
    : tab === "raid"
      ? raidLeaderboardText(raidRows, ctx.from?.id || null, raid)
      : leaderboardText(rows, ctx.from?.id || null, meta.total_players);
  if (withArt) {
    await ctx.replyWithPhoto(assetUrl(env, "/game/assets/top_krutyshek_v2.jpg"), {
      caption: "🏆 <b>Топ крутышек</b>",
    }).catch(() => undefined);
  }
  // Never publish the message author's signed game token in a group: anyone
  // clicking it would enter as the author. A bot deep link identifies the clicker.
  const playUrl = ctx.chat?.type === "private" && ctx.from
    ? await buildGameUrl(env, ctx.from, { cid: ctx.chat?.id, mid: ctx.message?.message_id })
    : botStartUrl(env, "game");
  await editOrSend(ctx, text, leaderboardInline(tab, playUrl));
}

async function showProfiles(ctx: BotCtx): Promise<void> {
  const profiles = await getAllTargetProfiles(ctx.env);
  await editOrSend(ctx, "🎯 <b>Все цели</b>\n\nВыбери цель для настройки:", profilesInline(profiles as any));
}

async function showProfile(ctx: BotCtx, username: string): Promise<void> {
  const prof = await getTargetProfile(ctx.env, username);
  if (!prof) {
    await ctx.answerCallbackQuery({ text: "Цель не найдена", show_alert: true }).catch(() => undefined);
    return;
  }
  const text = `👤 <b>Карточка цели: @${escapeHtml(prof.username)}</b>\n\n` +
    `⚡ <b>Авто-говно:</b> ${prof.auto_poop ? "🟢 ВКЛЮЧЕНО" : "🔴 ВЫКЛЮЧЕНО"}\n` +
    `🖼 <b>Персональных стикеров:</b> ${prof.stickers.length} шт.\n` +
    `📝 <b>Фраз-триггеров:</b> ${prof.triggers.length} шт.\n\nВыберите действие:`;
  await editOrSend(ctx, text, profileCardInline(prof.username, prof.auto_poop));
}

async function showStickers(ctx: BotCtx, username: string): Promise<void> {
  const prof = await getTargetProfile(ctx.env, username);
  const text = `🖼 <b>Стикеры цели @${escapeHtml(username)}</b>\n\nЗагружено: <b>${prof?.stickers.length || 0}</b> шт.\n\n` +
    "Отправь боту в личку стикер/фото/видео и привяжи его к цели, либо очисти список.";
  await editOrSend(ctx, text, new InlineKeyboard().text("🗑 Очистить стикеры", `stk_clear:${username}`).row().text("⬅️ Назад", `prof_view:${username}`));
}

async function showTriggers(ctx: BotCtx, username: string): Promise<void> {
  const prof = await getTargetProfile(ctx.env, username);
  const list = (prof?.triggers || []).slice(0, 25).map((t) => `• ${escapeHtml(t)}`).join("\n");
  const text = `📝 <b>Фразы-триггеры @${escapeHtml(username)}</b>\n\n` +
    `Всего: <b>${prof?.triggers.length || 0}</b>\n${list ? `\n${list}` : "\nПока пусто."}`;
  await editOrSend(ctx, text, triggersInline(username));
}

async function executeReactionAction(ctx: BotCtx, chatId: number, target: TargetProfile, targetUserId: number | null, count: number, isPoop: boolean): Promise<void> {
  const display = targetUserId ? escapeHtml(target.username || String(targetUserId)) : `@${escapeHtml(target.username)}`;
  let workChat = chatId;
  if (ctx.chat?.type === "private") {
    const last = await getLastChatForUser(ctx.env, targetUserId ? null : target.username, targetUserId);
    if (!last) {
      const sent = await ctx.reply(`ℹ️ В базе пока нет сообщений от <b>${display}</b>.`);
      if (ctx.chat?.type !== "private") scheduleDelete(ctx.env, ctx.runtimeCtx, sent.chat.id, sent.message_id, 5000);
      return;
    }
    workChat = last;
  }
  const ids = await getUserMessages(ctx.env, workChat, targetUserId ? null : target.username, targetUserId, count);
  if (!ids.length) {
    const sent = await ctx.reply(`ℹ️ В базе чата не найдено сообщений от <b>${display}</b>.`);
    if (ctx.chat?.type !== "private") scheduleDelete(ctx.env, ctx.runtimeCtx, sent.chat.id, sent.message_id, 5000);
    return;
  }
  const status = await ctx.reply(`⏳ ${isPoop ? "Ставлю 💩" : "Снимаю реакции"} на ${ids.length} сообщений от ${display}...`);
  const ok = await applyReactions(ctx.env, workChat, ids, isPoop);
  await ctx.api.editMessageText(status.chat.id, status.message_id, `✅ Готово: <b>${ok}</b> из ${ids.length} сообщений от <b>${display}</b>.`).catch(() => undefined);
  if (ctx.chat?.type !== "private") scheduleDelete(ctx.env, ctx.runtimeCtx, status.chat.id, status.message_id, 5000);
}

async function promptPoopCount(ctx: BotCtx, action: string, target: string): Promise<void> {
  await editOrSend(ctx, `${action === "poop" ? "💩 Забомбить" : "🧹 Снять реакции"} <b>@${escapeHtml(target)}</b>\n\nСколько последних сообщений обработать?`, countSelectInline(action, target));
}

async function startTargetFlow(ctx: BotCtx): Promise<void> {
  await setFlow(ctx.env, ctx.from!.id, "new_target");
  await ctx.reply("➕ <b>Новая цель</b>\n\nОтправь @username или username без @.\n/cancel — отмена.");
}

async function addTargetFromText(ctx: BotCtx, raw: string, preset?: string[]): Promise<void> {
  const username = normalizeUsername(raw);
  if (!username) {
    await ctx.reply("❌ Не понял username. Отправь @username или /cancel.");
    return;
  }
  const existing = await getTargetProfile(ctx.env, username);
  if (!existing) await createTargetProfile(ctx.env, username, false, [], preset || []);
  else if (preset) await setProfileTriggers(ctx.env, username, preset);
  invalidateTargetCache();
  const prof = await getTargetProfile(ctx.env, username);
  await ctx.reply(`✅ Цель <b>@${escapeHtml(username)}</b> сохранена. Стикеров: ${prof?.stickers.length || 0}, триггеров: ${prof?.triggers.length || 0}.`);
}

async function handleEveryone(ctx: BotCtx): Promise<void> {
  const env = ctx.env;
  if (!ctx.chat || (ctx.chat.type !== "group" && ctx.chat.type !== "supergroup")) {
    await ctx.reply("ℹ️ /everyone работает только в группах.");
    return;
  }
  if (!ctx.from) return;
  const me = await ctx.api.getChatMember(ctx.chat.id, ctx.from!.id).catch(() => null);
  const isGroupAdmin = me && (me.status === "creator" || me.status === "administrator");
  if (!isGroupAdmin && !(await isAdmin(env, ctx.from!.id))) {
    await ctx.reply("⛔ Только администраторы группы могут тегнуть всех.").catch(() => undefined);
    return;
  }
  const now = Date.now();
  if ((everyoneCooldown.get(ctx.chat.id) || 0) > now) {
    await ctx.reply("⏳ Подожди немного перед следующим /everyone.").catch(() => undefined);
    return;
  }
  everyoneCooldown.set(ctx.chat.id, now + 10_000);

  const [members, admins] = await Promise.all([
    getChatMemberCandidates(env, ctx.chat.id),
    ctx.api.getChatAdministrators(ctx.chat.id).catch(() => []),
  ]);
  const byId = new Map<number, { id: number; username?: string; name: string; bot?: boolean }>();
  for (const m of Object.values(members)) byId.set(m.user_id, { id: m.user_id, username: m.username, name: m.full_name || m.username || String(m.user_id), bot: m.is_bot });
  for (const a of admins) {
    if (!a.user.is_bot) byId.set(a.user.id, { id: a.user.id, username: a.user.username, name: a.user.first_name || a.user.username || String(a.user.id) });
  }
  const text = (ctx.message?.text || "").replace(/^\/everyone(@\w+)?\s*/i, "").trim();
  const people = [...byId.values()].filter((p) => !p.bot && p.id !== ctx.from!.id).slice(0, 100);
  if (!people.length) {
    await ctx.reply("ℹ️ Не нашёл участников для упоминания.");
    return;
  }
  const chunks: string[] = [];
  for (let i = 0; i < people.length; i += 5) {
    chunks.push(people.slice(i, i + 5).map((p) => p.username ? `@${p.username}` : `<a href="tg://user?id=${p.id}">${escapeHtml(p.name)}</a>`).join(", "));
  }
  const prefix = text ? `${escapeHtml(text)}\n\n` : "📣 <b>Внимание всем!</b>\n\n";
  const status = await ctx.reply(`📣 Тегаю ${people.length} участников...`);
  for (let i = 0; i < chunks.length; i++) {
    const body = `${i === 0 ? prefix : ""}${chunks[i]}`;
    await tgApi(env, "sendMessage", { chat_id: ctx.chat.id, text: body, parse_mode: "HTML", link_preview_options: { is_disabled: true } }).catch(() => undefined);
    if (i < chunks.length - 1) await wait(350);
  }
  await ctx.api.editMessageText(status.chat.id, status.message_id, `✅ Готово: ${people.length} участников.`).catch(() => undefined);
  scheduleDelete(env, ctx.runtimeCtx, status.chat.id, status.message_id, 10_000);
}

function configure(bot: Bot<BotCtx>): void {
  async function handleCoreFlow(ctx: BotCtx): Promise<boolean> {
    const flow = await getFlow(ctx.env, ctx.from!.id);
    if (!flow) return false;
    const text = (ctx.message?.text || "").trim();
    if (!text || text.startsWith("/") || NAV_TEXTS.has(text)) return false;
    if (flow.state === "new_target") {
      await addTargetFromText(ctx, text);
      await clearFlow(ctx.env, ctx.from!.id);
      return true;
    }
    if (flow.state === "trigger") {
      const target = String(flow.data.target || "");
      const prof = await getTargetProfile(ctx.env, target);
      if (!prof) { await clearFlow(ctx.env, ctx.from!.id); return true; }
      const additions = text.split(",").map((s) => s.trim()).filter(Boolean).slice(0, 100);
      const merged = [...new Set([...prof.triggers, ...additions])];
      await setProfileTriggers(ctx.env, target, merged);
      invalidateTargetCache();
      await ctx.reply(`✅ Добавлено фраз: ${additions.length}. Всего у @${escapeHtml(target)}: ${merged.length}.`);
      await clearFlow(ctx.env, ctx.from!.id);
      return true;
    }
    if (flow.state === "custom_count") {
      const n = Number(text);
      if (!Number.isInteger(n) || n < 1 || n > 100) {
        await ctx.reply("❌ Нужно целое число от 1 до 100.");
        return true;
      }
      const target = String(flow.data.target || "");
      const prof = await getTargetProfile(ctx.env, target);
      if (prof) await executeReactionAction(ctx, ctx.chat!.id, prof, null, n, flow.data.action === "poop");
      await clearFlow(ctx.env, ctx.from!.id);
      return true;
    }
    if (flow.state === "ai_style") {
      const chatId = Number(flow.data.chatId) || ctx.chat!.id;
      const key = `ai_cfg:${chatId}`;
      const cfg = await getJsonSetting<{ off?: boolean; style?: string }>(ctx.env, key, {});
      await setJsonSetting(ctx.env, key, { ...cfg, style: text.slice(0, 300) });
      await ctx.reply(t(await chatLang(ctx.env, chatId), "style_saved"));
      await clearFlow(ctx.env, ctx.from!.id);
      return true;
    }
    return false;
  }

  bot.api.config.use(async (prev, method, payload, signal) => {
    if (["sendMessage", "editMessageText", "sendPhoto", "sendDocument", "sendVideo", "sendAnimation"].includes(method)) {
      (payload as any).parse_mode ??= "HTML";
    }
    return prev(method, payload, signal);
  });

  bot.use(async (ctx, next) => {
    const raw = ctx.update as any;
    if (raw.__env) (ctx as any).env = raw.__env;
    if (raw.__ctx) (ctx as any).runtimeCtx = raw.__ctx;
    await next();
  });

  bot.use(async (ctx, next) => {
    if (ctx.message?.text && ctx.from && !ctx.message.text.startsWith("/") && (await isAdmin(ctx.env, ctx.from.id))) {
      const consumed = (await handleCoreFlow(ctx).catch((e) => { console.error("core flow", e); return false; }))
        || (await handleAdminInput(ctx).catch((e) => { console.error("admin input", e); return false; }));
      if (consumed) return;
    }
    await next();
  });

  registerPaymentHandlers(bot);

  bot.command(["start", "menu"], async (ctx) => {
    await clearFlow(ctx.env, ctx.from!.id);
    if (ctx.chat.type === "private") await markDmReachable(ctx.env, ctx.from!.id);
    const rawStartPayload = (ctx.message?.text || "").trim().split(/\s+/)[1] || "";
    const startPayload = rawStartPayload.toLowerCase();
    if (startPayload.startsWith("ref_") && rawStartPayload.length > 4) {
      const refCode = rawStartPayload.slice(4).toUpperCase().replace(/[^A-Z0-9_-]/g, "").slice(0, 24);
      if (refCode) {
        await ctx.reply(
          `🎁 <b>Приглашение от друга!</b>\nЗайди в игру → <b>Магазин → 🎁 Промо</b> и введи код <code>${escapeHtml(refCode)}</code>, чтобы получить стартовый бонус 🪙!`,
        ).catch(() => undefined);
      }
      await sendGameCard(ctx);
      return;
    }
    if (startPayload === "game") {
      await sendGameCard(ctx);
      return;
    }
    if (startPayload === "top" || startPayload === "rating") {
      await showLeaderboard(ctx, "global", true);
      return;
    }
    if (await isAdmin(ctx.env, ctx.from!.id)) {
      const [profiles, agg] = await Promise.all([getAllTargetProfiles(ctx.env), getGameAggregateStats(ctx.env)]);
      const text = await renderAdminHomeText(ctx.env, Object.keys(profiles).length, Object.values(profiles).filter((p) => p.auto_poop).length, agg, await chatLang(ctx.env, ctx.chat.id));
      try {
        await ctx.replyWithPhoto(assetUrl(ctx.env, "/game/assets/bot_cover_v3.jpg"), { caption: text, reply_markup: rootKeyboard() });
      } catch {
        await ctx.reply(text, { reply_markup: rootKeyboard() });
      }
      return;
    }
    await sendGameCard(ctx);
  });

  bot.command("help", async (ctx) => {
    const text = t(await chatLang(ctx.env, ctx.chat.id), "help");
    await ctx.reply(text, { reply_markup: (await isAdmin(ctx.env, ctx.from!.id)) ? rootKeyboard() : undefined });
  });

  bot.command("mydata", async (ctx) => {
    const lang = await chatLang(ctx.env, ctx.chat.id);
    // The export contains this user's messages from every chat: never post it in a group.
    if (ctx.chat.type !== "private") {
      await ctx.reply(t(lang, "mydata_private_only"));
      return;
    }
    const userId = ctx.from!.id;
    const data = await exportBotUser(ctx.env, userId);
    const bytes = new TextEncoder().encode(JSON.stringify(data, null, 2));
    await ctx.replyWithDocument(new InputFile(bytes, `poop-data-${userId}.json`), {
      caption: t(lang, "mydata_caption"),
    });
  });

  bot.command("deletedata", async (ctx) => {
    const lang = await chatLang(ctx.env, ctx.chat.id);
    if ((ctx.message?.text || "").split(/\s+/)[1]?.toLowerCase() !== "confirm") {
      return void await ctx.reply(t(lang, "deletedata_warning"));
    }
    const result = await deleteBotUser(ctx.env, ctx.from!.id);
    await ctx.reply(t(lang, "deletedata_result", {
      messages: result.messages,
      ai_notes: result.ai_notes,
      scheduled_tasks: result.scheduled_tasks,
      chat_memberships: result.chat_memberships,
      chat_summaries: result.chat_summaries,
    }));
  });

  bot.command("remind", async (ctx) => {
    const raw = (ctx.message?.text || "").replace(/^\/remind(@\w+)?/i, "").trim();
    const [arg, ...restTokens] = raw.split(/\s+/);
    const chatId = ctx.chat!.id;
    const uid = ctx.from!.id;
    const lang = await chatLang(ctx.env, chatId);

    if (!arg) {
      await ctx.reply(t(lang, "remind_usage"));
      return;
    }

    if (arg.toLowerCase() === "list") {
      const tasks = await listScheduledTasks(ctx.env, uid);
      if (!tasks.length) {
        await ctx.reply(t(lang, "remind_empty"));
        return;
      }
      const now = nowSec();
      const lines = tasks.map((tk) => {
        const where = tk.chat_id === chatId ? "" : ` → <code>${tk.chat_id}</code>`;
        return t(lang, "remind_line", {
          id: tk.id,
          when: formatDelay(Math.max(1, tk.run_at - now)),
          where,
          text: escapeHtml(clip(tk.text, 60)),
        });
      });
      await ctx.reply(t(lang, "remind_list", { lines: lines.join("\n") }));
      return;
    }

    if (arg.toLowerCase() === "del") {
      const id = Number(restTokens[0] || 0);
      const ok = Number.isInteger(id) && id > 0 && (await deleteScheduledTask(ctx.env, id, uid));
      await ctx.reply(ok ? t(lang, "remind_deleted", { id }) : t(lang, "remind_not_found"));
      return;
    }

    const delay = parseDelay(arg);
    if (!delay || delay < 60 || delay > 30 * 86400) {
      await ctx.reply(t(lang, "remind_usage"));
      return;
    }

    let to: number | string = chatId;
    let text = raw.slice(arg.length).trim();
    // Owner-only escape hatch: /remind 1h @channel|-100123 text
    // Only negative ids (groups/channels) count: "/remind 1h 12345 рублей" is a reminder text.
    const explicit = text.match(/^(@[A-Za-z0-9_]{4,}|-\d{5,})\s+([\s\S]+)$/);
    if (explicit) {
      if (!(await isAdmin(ctx.env, uid))) {
        await ctx.reply(t(lang, "remind_owner_only"));
        return;
      }
      to = explicit[1].startsWith("@") ? explicit[1] : Number(explicit[1]);
      text = explicit[2].trim();
    }
    if (!text) {
      await ctx.reply(t(lang, "remind_usage"));
      return;
    }

    const created = await createScheduledTask(ctx.env, {
      chatId: to,
      threadId: to === chatId ? (ctx.message?.message_thread_id ?? null) : null,
      text,
      runAt: nowSec() + delay,
      createdBy: uid,
    });
    if (!created) {
      await ctx.reply(t(lang, "remind_limit", { n: MAX_PENDING_PER_CHAT }));
      return;
    }
    await ctx.reply(t(lang, "remind_saved", { when: formatDelay(delay), where: to === chatId ? "" : ` в <code>${to}</code>` }));
  });

  bot.command("who", async (ctx) => {
    if (!(await isAdmin(ctx.env, ctx.from!.id))) {
      await ctx.reply(t(await chatLang(ctx.env, ctx.chat.id), "who_owner_only"));
      return;
    }
    const chatId = ctx.chat!.id;
    const lang = await chatLang(ctx.env, chatId);
    const raw = (ctx.message?.text || "").replace(/^\/who(@\w+)?/i, "").trim();

    if (!raw) {
      const [people, notes] = await Promise.all([getChatPeople(ctx.env, chatId, 20), getPersonNotes(ctx.env, chatId)]);
      if (!people.length) {
        await ctx.reply(t(lang, "who_empty"));
        return;
      }
      const lines = people.map((p) => {
        const name = escapeHtml(p.display_name || p.username || String(p.user_id));
        const handle = p.username ? ` (@${escapeHtml(p.username)})` : "";
        const note = notes.get(Number(p.user_id));
        return `- ${name}${handle}${note ? `: ${escapeHtml(note)}` : ""}`;
      });
      await ctx.reply(t(lang, "who_title", { lines: lines.join("\n") }));
      return;
    }

    const replied = ctx.message?.reply_to_message?.from;
    if (replied && !replied.is_bot) {
      await setPersonNote(ctx.env, chatId, replied.id, raw);
      const name = [replied.first_name, replied.last_name].filter(Boolean).join(" ") || "него";
      await ctx.reply(`🧠 Запомнил про ${escapeHtml(name)}.`);
      return;
    }

    const parsed = raw.match(/^(@\w+|\d+)\s+([\s\S]+)$/);
    if (!parsed) {
      await ctx.reply("Формат: <code>/who @user заметка</code> или реплай на сообщение + <code>/who заметка</code>.");
      return;
    }
    const person = await findChatPerson(ctx.env, chatId, parsed[1] || "");
    if (!person) {
      await ctx.reply("❌ Не нашёл такого в этом чате.");
      return;
    }
    await setPersonNote(ctx.env, chatId, Number(person.user_id), parsed[2] || "");
    await ctx.reply(`🧠 Запомнил про ${escapeHtml(person.display_name || person.username || "него")}.`);
  });

  bot.command("memory", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const lang = await chatLang(ctx.env, ctx.chat.id);
    if ((ctx.message?.text || "").split(/\s+/)[1]?.toLowerCase() === "clear") {
      const removed = await deleteChatMemory(ctx.env, ctx.chat.id);
      await ctx.reply(t(lang, removed ? "memory_cleared_history" : "memory_empty_reply"));
      return;
    }
    const mem = await getChatMemory(ctx.env, ctx.chat.id);
    if (!mem) {
      await ctx.reply(t(lang, "memory_empty_reply"));
      return;
    }
    await ctx.reply(
      `${t(lang, "memory_title_upto", { id: mem.coveredMessageId })}\n\n${escapeHtml(mem.summary.slice(0, 3500))}`,
    );
  });

  bot.command("sum", async (ctx) => {
    const chatId = ctx.chat.id;
    const lang = await chatLang(ctx.env, chatId);
    const now = Date.now();
    if ((sumCooldown.get(chatId) ?? 0) > now) {
      await ctx.reply(t(lang, "sum_wait"));
      return;
    }
    const n = safeInt((ctx.message?.text || "").split(/\s+/)[1], 20, 500, 100);
    // Same budget as a normal answer: a smaller one silently dropped older messages.
    const rows = await getRecentChatContext(ctx.env, chatId, n, 48000);
    if (rows.length < 5) {
      await ctx.reply(t(lang, "sum_too_few"));
      return;
    }
    sumCooldown.set(chatId, now + 60_000);
    const digest = await withTyping(ctx, digestMessages(ctx.env, rows));
    if (!digest) {
      await ctx.reply(t(lang, "sum_failed"));
      return;
    }
    // Telegram caps a message at 4096 chars: split the escaped digest instead of
    // letting the tail disappear. Entities contain no spaces, so a space cut is safe.
    const full = `${t(lang, "sum_title", { n: rows.length })}\n\n${escapeHtml(digest)}`;
    const chunks: string[] = [];
    let rest = full;
    while (rest.length > 3800) {
      const cut = rest.lastIndexOf(" ", 3800);
      const at = cut > 0 ? cut : 3800;
      chunks.push(rest.slice(0, at));
      rest = rest.slice(at).trimStart();
    }
    chunks.push(rest);
    for (let i = 0; i < chunks.length; i += 1) {
      await ctx.reply(chunks[i]!);
      if (i < chunks.length - 1) await wait(350);
    }
  });

  async function updateAiConfig(ctx: BotCtx, patch: Record<string, unknown>): Promise<void> {
    const key = `ai_cfg:${ctx.chat!.id}`;
    const cfg = await getJsonSetting<Record<string, unknown>>(ctx.env, key, {});
    await setJsonSetting(ctx.env, key, { ...cfg, ...patch });
  }

  bot.command("ai", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const lang = await chatLang(ctx.env, ctx.chat.id);
    const arg = (ctx.message?.text || "").split(/\s+/)[1]?.toLowerCase();
    if (arg !== "on" && arg !== "off") {
      const cfg = await getJsonSetting<{ off?: boolean; style?: string }>(ctx.env, `ai_cfg:${ctx.chat.id}`, {});
      await ctx.reply(
        `${t(lang, "ai_status", { state: t(lang, cfg.off ? "ai_off" : "ai_on") })}\n` +
        `${t(lang, "style_line", { style: cfg.style ? escapeHtml(cfg.style) : t(lang, "style_default") })}\n\n` +
        t(lang, "ai_hint"),
      );
      return;
    }
    await updateAiConfig(ctx, { off: arg === "off" });
    await ctx.reply(t(lang, arg === "off" ? "ai_off_reply" : "ai_on_reply"));
  });

  bot.command("style", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const lang = await chatLang(ctx.env, ctx.chat.id);
    const raw = (ctx.message?.text || "").replace(/^\/style(@\w+)?/i, "").trim();
    const style = raw === "-" ? "" : raw.slice(0, 300);
    await updateAiConfig(ctx, { style });
    await ctx.reply(t(lang, style ? "style_saved" : "style_reset"));
  });

  /** Current AI/memory settings for the chat, rendered as text plus buttons. */
  async function renderSettings(ctx: BotCtx, edit = false): Promise<void> {
    const chatId = ctx.chat!.id;
    const cfg = await getJsonSetting<{ off?: boolean; style?: string; lang?: string }>(ctx.env, `ai_cfg:${chatId}`, {});
    const lang = normalizeLang(cfg.lang);
    const mem = await getChatMemory(ctx.env, chatId);
    const text =
      `${t(lang, "settings_title")}\n\n` +
      `${t(lang, "ai_line", { state: t(lang, cfg.off ? "ai_off" : "ai_on") })}\n` +
      `${t(lang, "style_line", { style: cfg.style ? escapeHtml(cfg.style) : t(lang, "style_default") })}\n` +
      `${t(lang, "memory_line", { memory: mem ? t(lang, "memory_summary", { id: mem.coveredMessageId }) : t(lang, "memory_empty") })}`;
    const kb = new InlineKeyboard()
      .text(t(lang, cfg.off ? "toggle_ai_on" : "toggle_ai_off"), cfg.off ? "set:ai:on" : "set:ai:off")
      .row()
      .text(t(lang, "change_style"), "set:style")
      .row()
      .text(t(lang, "show_memory"), "set:mem:show")
      .text(t(lang, "clear_memory"), "set:mem:clear")
      .row()
      .text(t(lang, "switch_lang"), lang === "ru" ? "set:lang:en" : "set:lang:ru");
    if (edit) await editOrSend(ctx, text, kb);
    else await ctx.reply(text, { reply_markup: kb });
  }

  async function handleSettingsCallback(ctx: BotCtx, data: string): Promise<void> {
    const chatId = ctx.chat!.id;
    const key = `ai_cfg:${chatId}`;
    const lang = await chatLang(ctx.env, chatId);
    if (data === "set:ai:on" || data === "set:ai:off") {
      const cfg = await getJsonSetting<{ off?: boolean; style?: string }>(ctx.env, key, {});
      await setJsonSetting(ctx.env, key, { ...cfg, off: data === "set:ai:off" });
      await ctx.answerCallbackQuery({ text: t(lang, data === "set:ai:off" ? "ai_disabled_toast" : "ai_enabled_toast") }).catch(() => undefined);
      await renderSettings(ctx, true);
      return;
    }
    if (data === "set:lang:en" || data === "set:lang:ru") {
      const cfg = await getJsonSetting<{ off?: boolean; style?: string; lang?: string }>(ctx.env, key, {});
      await setJsonSetting(ctx.env, key, { ...cfg, lang: data === "set:lang:en" ? "en" : "ru" });
      await ctx.answerCallbackQuery().catch(() => undefined);
      await renderSettings(ctx, true);
      return;
    }
    if (data === "set:style") {
      await setFlow(ctx.env, ctx.from!.id, "ai_style", { chatId });
      await ctx.answerCallbackQuery().catch(() => undefined);
      await ctx.reply(t(lang, "style_prompt"));
      return;
    }
    if (data === "set:mem:show") {
      const mem = await getChatMemory(ctx.env, chatId);
      await ctx.answerCallbackQuery().catch(() => undefined);
      await editOrSend(
        ctx,
        mem ? `${t(lang, "memory_title")}\n\n${escapeHtml(mem.summary.slice(0, 3500))}` : t(lang, "memory_empty_reply"),
        new InlineKeyboard().text(t(lang, "back"), "set:home"),
      );
      return;
    }
    if (data === "set:mem:clear") {
      await ctx.answerCallbackQuery().catch(() => undefined);
      await editOrSend(
        ctx,
        t(lang, "clear_confirm"),
        new InlineKeyboard().text(t(lang, "yes_clear"), "set:mem:clear_ok").text(t(lang, "cancel"), "set:home"),
      );
      return;
    }
    if (data === "set:mem:clear_ok") {
      const removed = await deleteChatMemory(ctx.env, chatId);
      await ctx.answerCallbackQuery({ text: t(lang, removed ? "memory_cleared" : "memory_was_empty") }).catch(() => undefined);
      await renderSettings(ctx, true);
      return;
    }
    await ctx.answerCallbackQuery().catch(() => undefined);
    await renderSettings(ctx, true);
  }

  bot.command("settings", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await renderSettings(ctx);
  });

  bot.command("stats", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const lang = await chatLang(ctx.env, ctx.chat.id);
    const days = await readAiLatency(ctx.env, 7);
    if (!days.length) {
      await ctx.reply(t(lang, "stats_empty"));
      return;
    }
    const lines = days.map((d) => {
      const avg = d.n ? Math.round(d.ms / d.n) : 0;
      const line = t(lang, "stats_line", { day: d.day, n: d.n, avg, max: d.max });
      return d.fail ? line + t(lang, "stats_fail_suffix", { fail: d.fail }) : line;
    });
    await ctx.reply(`${t(lang, "stats_title")}\n\n${lines.join("\n")}`);
  });

  bot.hears(["ℹ️ Помощь", "Помощь", "help"], async (ctx) => {
    await ctx.reply(t(await chatLang(ctx.env, ctx.chat.id), "help_short"));
  });

  bot.command("everyone", handleEveryone);

  bot.command(["game"], async (ctx) => {
    await sendGameCard(ctx);
  });
  bot.hears(["🎮 Запустить игру", "🎮 Игра", "Игра"], async (ctx) => {
    await sendGameCard(ctx);
  });

  async function topHandler(ctx: BotCtx) {
    await showLeaderboard(ctx, "global", true);
  }
  bot.command(["top", "rating"], topHandler);
  bot.hears(["🏆 Глобальный рейтинг", "🏆 Рейтинг", "Рейтинг"], topHandler);

  bot.command(["targets", "list"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await showProfiles(ctx);
  });
  bot.hears(["🎯 Мои цели"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await showProfiles(ctx);
  });

  bot.command("stickers", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const profiles = await getAllTargetProfiles(ctx.env);
    const total = Object.values(profiles).reduce((s, p) => s + p.stickers.length, 0);
    await ctx.reply(`🖼 <b>Стикеры</b>\n\nЦелей: ${Object.keys(profiles).length}, стикеров: ${total}.`, { reply_markup: profilesInline(profiles as any) });
  });
  bot.hears(["🖼 Стикеры"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const profiles = await getAllTargetProfiles(ctx.env);
    await ctx.reply("🖼 <b>Стикеры</b>\n\nВыбери цель:", { reply_markup: profilesInline(profiles as any) });
  });

  bot.command(["add", "target"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const arg = (ctx.message?.text || "").split(/\s+/).slice(1).join(" ").trim();
    if (arg) await addTargetFromText(ctx, arg);
    else await startTargetFlow(ctx);
  });
  bot.hears(["➕ Добавить цель"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await startTargetFlow(ctx);
  });

  bot.command("set_tanya", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const arg = (ctx.message?.text || "").split(/\s+/)[1] || "durman_zxz";
    await addTargetFromText(ctx, arg, PRESET_TANYA);
  });
  bot.command("set_liza", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const arg = (ctx.message?.text || "").split(/\s+/)[1] || "gromovae1v";
    await addTargetFromText(ctx, arg, PRESET_LIZA);
  });
  bot.hears(["👱‍♀️ Лиза", "Лиза"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await addTargetFromText(ctx, "gromovae1v", PRESET_LIZA);
  });
  bot.hears(["👩 Таня", "Таня"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await addTargetFromText(ctx, "durman_zxz", PRESET_TANYA);
  });

  bot.command("autopoop", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const target = normalizeUsername((ctx.message?.text || "").split(/\s+/)[1] || "");
    if (!target) { await ctx.reply("Использование: /autopoop @username"); return; }
    const on = await toggleProfileAutoPoop(ctx.env, target);
    invalidateTargetCache();
    await ctx.reply(`⚡ Авто-говно для @${escapeHtml(target)}: ${on ? "🟢 ВКЛ" : "🔴 ВЫКЛ"}`);
  });
  bot.hears(["⚡ Авто-говно"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const profiles = await getAllTargetProfiles(ctx.env);
    const kb = new InlineKeyboard();
    for (const [u, p] of Object.entries(profiles).sort(([a], [b]) => a.localeCompare(b))) {
      kb.text(`${p.auto_poop ? "🟢" : "🔴"} @${u}`, `quick_toggle_auto:${u}`).row();
    }
    await ctx.reply("⚡ <b>Авто-говно</b>\n\nНажми на цель, чтобы переключить:", { reply_markup: kb });
  });

  bot.command("poop", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await poopCommand(ctx, true);
  });
  bot.hears(["💩 Забомбить N", "💩 Поставить говно", "Забомбить N"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await poopCommand(ctx, true);
  });
  bot.command("unpoop", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await poopCommand(ctx, false);
  });
  bot.hears(["🧹 Снять реакции", "🧹 Снять говно", "Снять реакции"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await poopCommand(ctx, false);
  });

  async function poopCommand(ctx: BotCtx, isPoop: boolean): Promise<void> {
    const replyUser = ctx.message?.reply_to_message?.from;
    if (replyUser) {
      const target = await ensureTarget(ctx, replyUser.username || String(replyUser.id));
      if (!target) return;
      await executeReactionAction(ctx, ctx.chat!.id, target, replyUser.username ? null : replyUser.id, 100, isPoop);
      return;
    }
    const parts = (ctx.message?.text || "").split(/\s+/).slice(1);
    let targetName = "";
    let count = 100;
    for (const p of parts) {
      if (/^\d+$/.test(p)) count = Math.max(1, Math.min(100, Number(p)));
      else if (normalizeUsername(p)) targetName = normalizeUsername(p);
    }
    if (targetName) {
      const target = await ensureTarget(ctx, targetName);
      if (target) await executeReactionAction(ctx, ctx.chat!.id, target, null, count, isPoop);
      return;
    }
    const profiles = await getAllTargetProfiles(ctx.env);
    await ctx.reply(`<b>${isPoop ? "💩 Кого забомбить?" : "🧹 У кого снять реакции?"}</b>`, { reply_markup: profilesInline(profiles as any) });
  }

  async function ensureTarget(ctx: BotCtx, username: string): Promise<TargetProfile | null> {
    const un = normalizeUsername(username);
    if (!un) return null;
    let prof = await getTargetProfile(ctx.env, un);
    if (!prof) { prof = await createTargetProfile(ctx.env, un); invalidateTargetCache(); }
    return prof;
  }

  bot.hears(["⬅️ Выбор режима"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await clearFlow(ctx.env, ctx.from!.id);
    await ctx.reply("🎛 Главное меню", { reply_markup: rootKeyboard() });
  });
  bot.hears(["💩 Реакции"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await ctx.reply("💩 <b>Реакции и стикеры</b>\n\nВыбери раздел на клавиатуре ниже.", { reply_markup: reactionsKeyboard() });
  });
  bot.hears(["🎮 Игры"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    await ctx.reply("🎮 <b>Игры и админ-панель</b>", { reply_markup: gamesKeyboard() });
  });
  bot.hears(["🛠 Админ-панель игры", "⚙️ Баланс (ХП/Урон)", "📊 Сводка игроков", "🧹 Сбросить рейтинг"], async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const txt = ctx.message?.text || "";
    const route = txt.includes("Баланс") ? "gadmin:balance"
      : txt.includes("Сводка") ? "gadmin:stats"
      : txt.includes("Сбросить") ? "gadmin:reset_scores"
      : "gadmin:home";
    await handleAdminCallback(ctx, route);
  });

  bot.command("debug", async (ctx) => {
    if (!(await requireAdmin(ctx))) return;
    const profiles = await getAllTargetProfiles(ctx.env);
    await ctx.reply(`🐞 chat_id: <code>${ctx.chat.id}</code>\nТип: ${ctx.chat.type}\nЦелей: ${Object.keys(profiles).length}`);
  });

  bot.command("cancel", async (ctx) => {
    await clearFlow(ctx.env, ctx.from!.id);
    await ctx.reply("❌ Отменено.");
  });

  bot.on("callback_query:data", async (ctx) => {
    const data = ctx.callbackQuery.data;
    if (data === "open_browser") {
      const user = ctx.from!;
      try {
        const url = await buildGameUrl(ctx.env, user);
        await ctx.api.sendMessage(
          user.id,
          "🌐 <b>Открыть в браузере</b>\n\nСсылка персональная, привязана к твоему аккаунту:",
          { reply_markup: new InlineKeyboard().url("🌐 Открыть игру", url) },
        );
      } catch {
        await ctx.answerCallbackQuery({ text: "Сначала нажми /start в личке бота", show_alert: true }).catch(() => undefined);
        return;
      }
      await ctx.answerCallbackQuery({ text: "Ссылка отправлена" }).catch(() => undefined);
      return;
    }
    if (data.startsWith("gadmin:")) {
      if (!(await isAdmin(ctx.env, ctx.from!.id))) { await ctx.answerCallbackQuery({ text: "⛔ Доступ запрещён", show_alert: true }); return; }
      await handleAdminCallback(ctx, data);
      await ctx.answerCallbackQuery().catch(() => undefined);
      return;
    }
    if (data.startsWith("set:")) {
      if (!(await isAdmin(ctx.env, ctx.from!.id))) { await ctx.answerCallbackQuery({ text: "⛔ Доступ запрещён", show_alert: true }); return; }
      await handleSettingsCallback(ctx, data);
      return;
    }
    if (!data.startsWith("game_leaderboard") && !(await isAdmin(ctx.env, ctx.from!.id))) {
      await ctx.answerCallbackQuery({ text: "⛔ Доступ запрещён", show_alert: true });
      return;
    }
    try {
      if (data === "btn_show_all_profiles") await showProfiles(ctx);
      else if (data === "btn_add_target") await startTargetFlow(ctx);
      else if (data.startsWith("prof_view:")) await showProfile(ctx, data.split(":")[1] || "");
      else if (data.startsWith("prof_toggle_auto:")) {
        const un = data.split(":")[1] || "";
        const on = await toggleProfileAutoPoop(ctx.env, un);
        invalidateTargetCache();
        await ctx.answerCallbackQuery({ text: on ? "Авто-говно включено" : "Авто-говно выключено" });
        await showProfile(ctx, un);
        return;
      } else if (data.startsWith("prof_delete:")) {
        const un = data.split(":")[1] || "";
        await editOrSend(ctx, `❌ Удалить цель <b>@${escapeHtml(un)}</b>?`, new InlineKeyboard().text("Да, удалить", `prof_delete_ok:${un}`).text("Отмена", `prof_view:${un}`));
      } else if (data.startsWith("prof_delete_ok:")) {
        const un = data.split(":")[1] || "";
        await deleteTargetProfile(ctx.env, un);
        invalidateTargetCache();
        await showProfiles(ctx);
      } else if (data.startsWith("prof_poop_n:")) await promptPoopCount(ctx, "poop", data.split(":")[1] || "");
      else if (data.startsWith("prof_unpoop_n:")) await promptPoopCount(ctx, "unpoop", data.split(":")[1] || "");
      else if (data.startsWith("prof_stickers:")) await showStickers(ctx, data.split(":")[1] || "");
      else if (data.startsWith("stk_clear:")) {
        const un = data.split(":")[1] || "";
        await clearProfileStickers(ctx.env, un);
        invalidateTargetCache();
        await showStickers(ctx, un);
      } else if (data.startsWith("bind_stk:")) {
        const un = data.split(":")[1] || "";
        const flow = await getFlow(ctx.env, ctx.from!.id);
        if (flow?.state === "media" && flow.data.item) {
          await addProfileSticker(ctx.env, un, String(flow.data.item));
          invalidateTargetCache();
          await clearFlow(ctx.env, ctx.from!.id);
          await ctx.reply(`✅ Медиа привязано к @${escapeHtml(un)}.`);
          await showProfile(ctx, un);
        } else {
          await ctx.answerCallbackQuery({ text: "Медиа уже неактуально", show_alert: true });
        }
      } else if (data.startsWith("prof_triggers:")) await showTriggers(ctx, data.split(":")[1] || "");
      else if (data.startsWith("trg_clear:")) {
        const un = data.split(":")[1] || "";
        await setProfileTriggers(ctx.env, un, []);
        invalidateTargetCache();
        await showTriggers(ctx, un);
      } else if (data.startsWith("trg_preset_liza:")) {
        const un = data.split(":")[1] || "";
        await setProfileTriggers(ctx.env, un, PRESET_LIZA);
        invalidateTargetCache();
        await showTriggers(ctx, un);
      } else if (data.startsWith("trg_preset_tanya:")) {
        const un = data.split(":")[1] || "";
        await setProfileTriggers(ctx.env, un, PRESET_TANYA);
        invalidateTargetCache();
        await showTriggers(ctx, un);
      } else if (data.startsWith("trg_add:")) {
        const un = data.split(":")[1] || "";
        await setFlow(ctx.env, ctx.from!.id, "trigger", { target: un });
        await ctx.reply(`📝 Отправь фразы для @${escapeHtml(un)} через запятую.\n/cancel — отмена.`);
      } else if (data.startsWith("custom_count:")) {
        const [, action, target] = data.split(":");
        await setFlow(ctx.env, ctx.from!.id, "custom_count", { action, target });
        await ctx.reply(`✍️ Введи число от 1 до 100 для @${escapeHtml(target || "")}.`);
      } else if (data.startsWith("quick_toggle_auto:")) {
        const un = data.split(":")[1] || "";
        const on = await toggleProfileAutoPoop(ctx.env, un);
        invalidateTargetCache();
        await ctx.answerCallbackQuery({ text: on ? "🟢 ВКЛ" : "🔴 ВЫКЛ" });
        return;
      } else if (data.startsWith("exec:")) {
        const [, action, target, countRaw] = data.split(":");
        const prof = await getTargetProfile(ctx.env, target || "");
        if (prof) await executeReactionAction(ctx, ctx.chat!.id, prof, null, safeInt(countRaw, 1, 100, 1), action === "poop");
      } else if (data.startsWith("game_leaderboard_tab:")) {
        await showLeaderboard(ctx, data.split(":")[1] || "global");
      } else if (data.startsWith("game_leaderboard_refresh")) {
        const tab = data.split(":")[1] || "global";
        await showLeaderboard(ctx, tab);
      } else if (data === "game_leaderboard") {
        await showLeaderboard(ctx, "global", true);
      } else if (data === "btn_cancel") {
        await clearFlow(ctx.env, ctx.from!.id);
        await ctx.reply("❌ Отменено.");
      } else if (data === "adm") {
        await handleAdminCallback(ctx, "gadmin:home");
      } else if (data.startsWith("menu_mode:")) {
        const mode = data.slice("menu_mode:".length);
        await clearFlow(ctx.env, ctx.from!.id);
        if (mode === "root") await ctx.reply("🎛 Главное меню", { reply_markup: rootKeyboard() });
        else if (mode === "reactions") await ctx.reply("💩 <b>Реакции и стикеры</b>\n\nВыбери раздел на клавиатуре ниже.", { reply_markup: reactionsKeyboard() });
        else if (mode === "games") await ctx.reply("🎮 <b>Игры и админ-панель</b>", { reply_markup: gamesKeyboard() });
        else await ctx.answerCallbackQuery({ text: "Неизвестный режим", show_alert: true });
      } else {
        await ctx.answerCallbackQuery({ text: "Кнопка устарела" }).catch(() => undefined);
      }
      await ctx.answerCallbackQuery().catch(() => undefined);
    } catch (e) {
      console.error("callback", data, redactSecrets(e));
      await ctx.answerCallbackQuery({ text: "Ошибка, попробуй ещё раз", show_alert: true }).catch(() => undefined);
    }
  });

  async function maybeAnswerWithAi(ctx: BotCtx, textOverride?: string): Promise<boolean> {
    const msg = ctx.message!;
    const text = (textOverride ?? msg.text ?? msg.caption ?? "").trim();
    if (!text) return false;
    const me = ctx.me;
    const isPrivate = msg.chat.type === "private";
    // Friends call the bot by name, not only with @username.
    const mentioned = addressedByText(text, me);
    const repliedToBot = msg.reply_to_message?.from?.id === me.id;
    if (!isPrivate && !mentioned && !repliedToBot) return false;
    const clean = me.username ? text.replace(new RegExp(`@${me.username}\\b`, "gi"), "").trim() : text;
    if (!clean) return false;
    const from = msg.from!;
    const replied = msg.reply_to_message;
    const repliedFrom = replied?.from;
    const replyName = !repliedFrom
      ? "кто-то"
      : repliedFrom.id === me.id
        ? "Бот"
        : (() => {
            const handle = repliedFrom.username ? `@${repliedFrom.username}` : "";
            const name = [repliedFrom.first_name, repliedFrom.last_name].filter(Boolean).join(" ");
            return handle && name ? `${handle} (${name})` : handle || name || "кто-то";
          })();
    const replyTo = replied
      ? {
          messageId: replied.message_id,
          name: replyName,
          text: replied.text ?? replied.caption ?? mediaLabel(replied),
        }
      : undefined;
    const aiStartedAt = Date.now();
    const reply = await withTyping(ctx, answerWithAi(ctx.env, {
      chatId: msg.chat.id,
      userId: from.id,
      displayName:
        [from.first_name, from.last_name].filter(Boolean).join(" ") ||
        (from.username ? `@${from.username}` : "кто-то"),
      username: from.username || null,
      text: clean,
      isOwner: await isAdmin(ctx.env, from.id).catch(() => false),
      messageId: msg.message_id,
      replyTo,
    }));
    ctx.runtimeCtx.waitUntil(recordAiLatency(ctx.env, Date.now() - aiStartedAt, reply !== null));
    if (reply) {
      const sent = await ctx
        .reply(escapeHtml(reply), { reply_to_message_id: msg.message_id, link_preview_options: { is_disabled: true } })
        .catch((err) => {
          console.error("ai reply", err);
          return null;
        });
      if (sent) {
        await saveMessage(
          ctx.env,
          msg.chat.id,
          sent.message_id,
          me.id,
          me.username || "",
          reply,
          "Бот",
          "assistant",
        ).catch((err) => console.error("save bot reply", err));
        ctx.runtimeCtx.waitUntil(compactChatMemory(ctx.env, msg.chat.id));
      }
    }
    return true;
  }

  bot.on("message", async (ctx) => {
    const msg = ctx.message;
    const user = msg.from;
    if (!user || user.is_bot) return;

    let logged = msg.text || msg.caption || "";
    const audio = msg.voice ?? msg.video_note;
    if (audio && !logged) {
      const addressed = msg.chat.type === "private" || msg.reply_to_message?.from?.id === ctx.me.id;
      if (addressed) {
        const transcript = await transcribeTelegramAudio(ctx.env, audio.file_id, audio.file_size);
        if (!transcript) {
          await ctx
            .reply("не расслышал, повтори", { reply_to_message_id: msg.message_id })
            .catch(() => undefined);
          return;
        }
        logged = `[${msg.voice ? "голосовое" : "кружок"}] ${transcript}`;
      }
    }
    const photo = msg.photo?.[msg.photo.length - 1];
    if (photo) {
      // Same rule as the answer itself: private, reply to the bot, or called by name/@.
      const addressed =
        msg.chat.type === "private" ||
        msg.reply_to_message?.from?.id === ctx.me.id ||
        (!!logged && addressedByText(logged, ctx.me));
      if (addressed) {
        const description = await describeTelegramPhoto(ctx.env, photo.file_id);
        if (description) logged = `[фото] ${description}${logged ? `\n${logged}` : ""}`;
      }
    }

    // Chat history for LLM memory later; commands and empty updates are skipped.
    // Best-effort: a full or failing D1 must not silence the bot (it did once).
    if (logged && !msg.text?.startsWith("/")) {
      await saveMessage(
        ctx.env,
        msg.chat.id,
        msg.message_id,
        user.id,
        user.username || "",
        logged,
        [user.first_name, user.last_name].filter(Boolean).join(" "),
      ).catch((err) => console.error("save message", err));
    }
    if (await maybeAnswerWithAi(ctx, logged)) return;
    if (msg.chat.type === "private" && (msg.sticker || msg.photo || msg.document || msg.animation || msg.video || msg.video_note)) {
      if (!(await isAdmin(ctx.env, user.id))) return;
      let item = "";
      if (msg.sticker) item = `sticker:${msg.sticker.file_id}`;
      else if (msg.photo?.length) item = `photo:${msg.photo[msg.photo.length - 1].file_id}`;
      else if (msg.animation) item = `animation:${msg.animation.file_id}`;
      else if (msg.video) item = `video:${msg.video.file_id}`;
      else if (msg.video_note) item = `video_note:${msg.video_note.file_id}`;
      else if (msg.document) item = `document:${msg.document.file_id}`;
      if (!item) return;
      await setFlow(ctx.env, user.id, "media", { item });
      const profiles = await getAllTargetProfiles(ctx.env);
      const kb = new InlineKeyboard();
      for (const u of Object.keys(profiles).sort()) kb.text(`@${u}`, `bind_stk:${u}`).row();
      await ctx.reply("🖼 К какой цели привязать это медиа?", { reply_markup: kb });
      return;
    }
    if (msg.chat.type === "private" && msg.text && !msg.text.startsWith("/") && (await isAdmin(ctx.env, user.id))) {
      const handled = (await handleCoreFlow(ctx).catch(() => false)) || (await handleAdminInput(ctx).catch(() => false));
      if (handled) return;
    }
    if (msg.chat.type === "private") await markDmReachable(ctx.env, user.id).catch(() => undefined);
    const username = normalizeUsername(user.username);
    if (!username) return;
    const profiles = await targetsCached(ctx.env);
    const prof = profiles[username];
    if (!prof) return;
    const textContent = msg.text || msg.caption || "";
    if (prof.triggers.length && matchesProfileTriggers(textContent, prof.triggers) && prof.stickers.length) {
      const item = prof.stickers[Math.floor(Math.random() * prof.stickers.length)];
      try {
        const sentId = await sendProfileMedia(ctx.env, msg.chat.id, item, msg.message_id);
        if (sentId && msg.chat.type !== "private") scheduleDelete(ctx.env, ctx.runtimeCtx, msg.chat.id, sentId, 25_000);
      } catch (e) {
        console.error("profile media", e);
      }
    }
    if (prof.auto_poop) {
      await ctx.api.setMessageReaction(msg.chat.id, msg.message_id, [{ type: "emoji", emoji: "💩" }], { is_big: false }).catch(() => undefined);
    }
  });

  bot.on("chat_member", async (ctx) => {
    const upd = ctx.chatMember;
    const member = upd.new_chat_member;
    const user = member.user;
    if (user.is_bot) return;
    if (["member", "administrator", "creator", "restricted"].includes(member.status)) {
      await upsertChatMember(ctx.env, upd.chat.id, user.id, user.username || "", [user.first_name, user.last_name].filter(Boolean).join(" "), false);
    } else if (member.status === "left" || member.status === "kicked") {
      await removeChatMember(ctx.env, upd.chat.id, user.id);
    }
  });

  bot.on("inline_query", async (ctx) => {
    const q = ctx.inlineQuery.query.trim().toLowerCase();
    const wantsTop = q.includes("рейтинг") || q.includes("топ");
    const results: any[] = [];
    if (!wantsTop) {
      const kb = new InlineKeyboard()
        .game("🎮 Играть").row()
        .url("🏆 Рейтинг", ratingUrl(ctx.env)).row();
      if ((ctx.inlineQuery as any).chat_type === "private") {
        const browserUrl = await buildGameUrl(ctx.env, ctx.inlineQuery.from, { imid: ctx.inlineQuery.id });
        kb.url("🌐 Открыть в браузере", browserUrl);
      } else {
        kb.text("🌐 Открыть в браузере", "open_browser");
      }
      results.push({
        type: "game",
        id: "game",
        game_short_name: ctx.env.GAME_SHORT_NAME || "tanya_vs_ex",
        title: "🎮 Таня vs Бывшие",
        description: "Открыть игру",
        reply_markup: kb,
      });
    }
    if (wantsTop || !q) {
      const [rows, meta] = await Promise.all([
        getGameLeaderboard(ctx.env, 10),
        getGameLeaderboardMeta(ctx.env, null),
      ]);
      results.push({
        type: "article",
        id: "top",
        title: "🏆 Рейтинг: Таня vs Бывшие",
        description: "Топ игроков и рейдов",
        input_message_content: {
          message_text: leaderboardText(rows, null, meta.total_players),
          parse_mode: "HTML",
        },
      });
    }
    await ctx.answerInlineQuery(results, { cache_time: 5, is_personal: true });
  });

  bot.on("callback_query", async (ctx) => {
    if (ctx.callbackQuery.game_short_name) {
      const url = await buildGameUrl(ctx.env, ctx.callbackQuery.from, { imid: ctx.callbackQuery.inline_message_id });
      await ctx.answerCallbackQuery({ url }).catch(() => undefined);
    }
  });
}

export function getBot(env: Env): Bot<BotCtx> {
  let bot = bots.get(env.BOT_TOKEN);
  if (!bot) {
    bot = new Bot<BotCtx>(env.BOT_TOKEN, botFetchOverride ? ({ client: { fetch: botFetchOverride } } as any) : undefined);
    configure(bot);
    bot.catch((err) => {
      console.error("bot error", redactSecrets(err.error));
      // Re-throw so handleWebhook can return 500 and Telegram retries the
      // update instead of treating a failed durable write as delivered.
      throw err.error;
    });
    bots.set(env.BOT_TOKEN, bot);
  }
  return bot;
}

/** Commands are quick (DB + Telegram call), so they skip the queue round-trip. */
function isCommandUpdate(update: any): boolean {
  const m = update?.message;
  if (typeof m?.text !== "string" || !m.text.startsWith("/")) return false;
  const entities: Array<{ type: string; offset: number }> | undefined = m.entities;
  return !entities || entities.some((e) => e.type === "bot_command" && e.offset === 0);
}

export async function handleWebhook(req: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
  if (req.method !== "POST") return new Response("method not allowed", { status: 405 });
  const secret = env.WEBHOOK_SECRET || "";
  if (!secret) return new Response("webhook secret not configured", { status: 500 });
  if (!timingSafeEqual(req.headers.get("x-telegram-bot-api-secret-token") ?? "", secret)) {
    return new Response("forbidden", { status: 403 });
  }
  // Telegram updates are small; the endpoint is public, so cap the body before parsing it.
  if (Number(req.headers.get("content-length") || 0) > 1_000_000) {
    return new Response("payload too large", { status: 413 });
  }
  let update: any;
  try {
    update = await req.json();
  } catch {
    return new Response("bad request", { status: 400 });
  }
  // Queue messages: answer Telegram immediately so a slow AI call cannot trigger
  // a retry (which would handle the same update twice). Commands are fast, so
  // they are answered inline instead of paying the queue round-trip. Inline
  // fallback keeps tests and local dev working without a queue binding.
  if (env.UPDATE_QUEUE && JSON.stringify(update).length <= 100_000 && !isCommandUpdate(update)) {
    // Chat messages take one extra hop through the per-chat debounce buffer,
    // which merges a quick burst into a single update.
    const chatId = Number(update?.message?.chat?.id);
    if (env.CHAT_BATCHER && Number.isFinite(chatId)) {
      try {
        const stub = env.CHAT_BATCHER.get(env.CHAT_BATCHER.idFromName(String(chatId)));
        const res = await stub.fetch("https://batcher/enqueue", { method: "POST", body: JSON.stringify(update) });
        if (res.ok) return new Response("ok");
        console.error("batcher failed", res.status);
      } catch (err) {
        console.error("batcher failed, queueing directly", redactSecrets(err));
      }
    }
    try {
      await env.UPDATE_QUEUE.send(update);
      return new Response("ok");
    } catch (err) {
      console.error("queue send failed, handling inline", redactSecrets(err));
    }
  }
  try {
    await processUpdate(update, env, ctx);
  } catch (err) {
    console.error("webhook update failed", redactSecrets(err));
    return new Response("error", { status: 500 });
  }
  return new Response("ok");
}

/** Claims an update id once; D1 failures let the update through rather than dropping it. */
async function claimUpdate(env: Env, updateId: number | undefined): Promise<boolean> {
  if (updateId === undefined) return true;
  try {
    const res = await env.DB.prepare("INSERT OR IGNORE INTO processed_updates (update_id, created_at) VALUES (?, ?)")
      .bind(updateId, nowSec())
      .run();
    return (res.meta?.changes ?? 1) > 0;
  } catch (err) {
    console.error("claim update failed", redactSecrets(err));
    return true;
  }
}

async function releaseUpdate(env: Env, updateId: number | undefined): Promise<void> {
  if (updateId === undefined) return;
  await env.DB.prepare("DELETE FROM processed_updates WHERE update_id = ?").bind(updateId).run().catch(() => undefined);
}

/** Handles one Telegram update exactly once (as far as D1 allows). Shared by webhook and queue. */
export async function processUpdate(update: any, env: Env, ctx: ExecutionContext): Promise<void> {
  const updateId = typeof update?.update_id === "number" ? update.update_id : undefined;
  if (!(await claimUpdate(env, updateId))) {
    console.log("duplicate update skipped", updateId);
    return;
  }
  try {
    const bot = getBot(env);
    await bot.init();
    (update as any).__env = env;
    (update as any).__ctx = ctx;
    await bot.handleUpdate(update, { env, runtimeCtx: ctx } as any);
  } catch (err) {
    // A failed update may be retried by Telegram or the queue: let it through again.
    await releaseUpdate(env, updateId);
    await alertAdmin(env, `Вебхук ${updateId ?? "?"} упал: ${String(err).slice(0, 400)}`);
    throw err;
  }
}




