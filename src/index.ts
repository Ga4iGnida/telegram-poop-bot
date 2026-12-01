import type { Env } from "./env";
import { apiError, json, redirect, text } from "./lib/http";
import { handleGameApi } from "./api/game";
import { handleRaidApi } from "./api/raid";
import { handleMetaApi } from "./api/meta";
import { handleWebhook } from "./bot";

export default {
  async fetch(req: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const url = new URL(req.url);
    try {
      if (url.pathname === "/telegram/webhook") return await handleWebhook(req, env, ctx);
      if (url.pathname === "/health" || url.pathname === "/") {
        if (url.pathname === "/") return redirect(`/game/${url.search}`);
        return text("Bot is running!");
      }
      if (url.pathname === "/game") return redirect(`/game/${url.search}`);
      if (url.pathname.startsWith("/api/")) {
        const res = (await handleGameApi(req, env, ctx)) || (await handleRaidApi(req, env)) || (await handleMetaApi(req, env));
        return res || apiError(404, "not_found");
      }
      return await env.ASSETS.fetch(req);
    } catch (err) {
      console.error("unhandled", err);
      return json({ ok: false, error: "internal" }, { status: 500 });
    }
  },
};
