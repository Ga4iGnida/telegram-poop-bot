import { InlineKeyboard } from "grammy";
import { escapeHtml } from "../lib/http";
import { getEndlessLeaderboard, getGameLeaderboard, getGameLeaderboardMeta } from "../db/scores";
import { getRaidEvent, getRaidLeaderboard } from "../db/raid";
import { getAllTargetProfiles, getTargetProfile } from "../db/targets";
import {
  endlessLeaderboardText, leaderboardInline, leaderboardText, profileCardInline, profilesInline,
  raidLeaderboardText, triggersInline,
} from "./format";
import { assetUrl, botStartUrl, buildGameUrl } from "./game-links";
import type { BotCtx } from "./index";

// Screen views shared by commands and callbacks.

export async function editOrSend(ctx: BotCtx, text: string, kb?: InlineKeyboard): Promise<void> {
  if (ctx.callbackQuery?.message) {
    await ctx.editMessageText(text, { reply_markup: kb }).catch(async () => {
      await ctx.reply(text, { reply_markup: kb });
    });
  } else {
    await ctx.reply(text, { reply_markup: kb });
  }
}

export async function showLeaderboard(ctx: BotCtx, tab = "global", withArt = false): Promise<void> {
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

export async function showProfiles(ctx: BotCtx): Promise<void> {
  const profiles = await getAllTargetProfiles(ctx.env);
  await editOrSend(ctx, "🎯 <b>Все цели</b>\n\nВыбери цель для настройки:", profilesInline(profiles as any));
}

export async function showProfile(ctx: BotCtx, username: string): Promise<void> {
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

export async function showStickers(ctx: BotCtx, username: string): Promise<void> {
  const prof = await getTargetProfile(ctx.env, username);
  const text = `🖼 <b>Стикеры цели @${escapeHtml(username)}</b>\n\nЗагружено: <b>${prof?.stickers.length || 0}</b> шт.\n\n` +
    "Отправь боту в личку стикер/фото/видео и привяжи его к цели, либо очисти список.";
  await editOrSend(ctx, text, new InlineKeyboard().text("🗑 Очистить стикеры", `stk_clear:${username}`).row().text("⬅️ Назад", `prof_view:${username}`));
}

export async function showTriggers(ctx: BotCtx, username: string): Promise<void> {
  const prof = await getTargetProfile(ctx.env, username);
  const list = (prof?.triggers || []).slice(0, 25).map((t) => `• ${escapeHtml(t)}`).join("\n");
  const text = `📝 <b>Фразы-триггеры @${escapeHtml(username)}</b>\n\n` +
    `Всего: <b>${prof?.triggers.length || 0}</b>\n${list ? `\n${list}` : "\nПока пусто."}`;
  await editOrSend(ctx, text, triggersInline(username));
}
