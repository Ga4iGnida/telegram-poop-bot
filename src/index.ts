import type { Env } from "./env";
import { json, redirect, text } from "./lib/http";
import { handleWebhook } from "./bot";
import { runScheduledTasks } from "./cron";
import { compactDueChats } from "./ai/memory";

function gameUrl(env: Env): string {
  return (env.GAME_URL || "").trim().replace(/\/+$/, "");
}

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
    ctx.waitUntil(runScheduledTasks(env));
    ctx.waitUntil(compactDueChats(env));
  },
};
