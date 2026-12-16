import type { Env } from "./env";
import { json, redirect, text } from "./lib/http";
import { handleWebhook, processUpdate } from "./bot";
import { ChatBatcher } from "./objects/chat_batcher";
import { runScheduledTasks } from "./cron";
import { compactDueChats } from "./ai/memory";

function gameUrl(env: Env): string {
  return (env.GAME_URL || "").trim().replace(/\/+$/, "");
}

export { ChatBatcher };

export default {
  async fetch(req: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const url = new URL(req.url);
    try {
      if (url.pathname === "/telegram/webhook") return await handleWebhook(req, env, ctx);
      if (url.pathname === "/health") return text("Bot is running!");
      if (url.pathname === "/" || url.pathname === "/game" || url.pathname.startsWith("/game/")) {
        const base = gameUrl(env);
        if (!base) return text("GAME_URL is not configured", { status: 500 });
        const path = url.pathname === "/" || url.pathname === "/game" ? "/game/" : url.pathname;
        return redirect(`${base}${path}${url.search}`);
      }
      return text("not found", { status: 404 });
    } catch (err) {
      console.error("unhandled", err);
      return json({ ok: false, error: "internal" }, { status: 500 });
    }
  },

  async scheduled(controller: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    const scheduledSec = controller.scheduledTime ? Math.floor(controller.scheduledTime / 1000) : undefined;
    ctx.waitUntil(runScheduledTasks(env, scheduledSec));
    // Live compaction already runs after every AI reply; the cron is only a
    // safety net, so an hourly pass keeps D1 free-tier reads low.
    if (!scheduledSec || scheduledSec % 3600 === 0) ctx.waitUntil(compactDueChats(env));
  },

  /** Consumes webhook updates off the queue; sequential so Telegram's per-chat order holds. */
  async queue(batch: MessageBatch<any>, env: Env, ctx: ExecutionContext): Promise<void> {
    for (const message of batch.messages) {
      try {
        await processUpdate(message.body, env, ctx);
        message.ack();
      } catch (err) {
        console.error("queued update failed", err);
        message.retry();
      }
    }
  },
};
