import { InlineKeyboard } from "grammy";
import type { Env } from "../env";
import { signGameToken } from "../lib/token";
import { chatLang, t } from "./i18n";
import type { BotCtx } from "./index";

// Game links, the Mini App card and the shared URL builders.

export function publicUrl(env: Env): string {
  return (env.GAME_URL || "").trim().replace(/\/+$/, "") || "https://telegram-poop-game.klaksivex.workers.dev";
}

export function assetUrl(env: Env, path: string): string {
  return `${publicUrl(env)}${path.startsWith("/") ? path : `/${path}`}`;
}

export function ratingUrl(env: Env): string {
  return botStartUrl(env, "top");
}

export function botStartUrl(env: Env, payload: string): string {
  const username = (env.BOT_USERNAME || "Ga4iGnida_bot").replace(/^@/, "");
  return `https://t.me/${username}?start=${encodeURIComponent(payload)}`;
}

export async function buildGameUrl(env: Env, user: { id: number; username?: string; first_name: string }, extra: Record<string, unknown> = {}): Promise<string> {
  const token = await signGameToken(
    { uid: user.id, un: user.username || "", fn: user.first_name || "Игрок", ...extra },
    env.BOT_TOKEN,
  );
  return `${publicUrl(env)}/game/?token=${encodeURIComponent(token)}`;
}



export async function sendGameCard(ctx: BotCtx): Promise<void> {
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
