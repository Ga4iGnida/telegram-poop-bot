import type { InlineKeyboard } from "grammy";
import type { BotCtx } from "./index";

// Shared helpers for the admin panel modules.
export async function edit(ctx: BotCtx, text: string, kb?: InlineKeyboard): Promise<void> {
  if (ctx.callbackQuery?.message) {
    await ctx.editMessageText(text, { reply_markup: kb }).catch(async () => { await ctx.reply(text, { reply_markup: kb }); });
  } else {
    await ctx.reply(text, { reply_markup: kb });
  }
}
