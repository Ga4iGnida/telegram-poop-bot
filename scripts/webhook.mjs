#!/usr/bin/env node
import { readFileSync, existsSync } from "node:fs";

function loadDevVars() {
  if (!existsSync(".dev.vars")) return;
  // .dev.vars may start with a UTF-8 BOM; without stripping it the first key is missed.
  const raw = readFileSync(".dev.vars", "utf8").replace(/^\uFEFF/, "");
  for (const line of raw.split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m && !(m[1] in process.env)) process.env[m[1]] = m[2].replace(/^["']|["']$/g, "");
  }
}
loadDevVars();

const TOKEN = (process.env.BOT_TOKEN || "").trim();
const PUBLIC_URL = (process.env.PUBLIC_URL || "").trim().replace(/\/+$/, "");
const SECRET = (process.env.WEBHOOK_SECRET || "").trim();
const API = `https://api.telegram.org/bot${TOKEN}`;

async function call(method, payload = {}) {
  const res = await fetch(`${API}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!body.ok) throw new Error(`${method}: ${body.error_code || res.status} ${body.description || ""}`);
  return body.result;
}

function requireEnv() {
  if (!TOKEN) throw new Error("BOT_TOKEN is required (set it in .dev.vars or the environment)");
  if (!PUBLIC_URL) throw new Error("PUBLIC_URL is required (https://<worker>.workers.dev)");
  if (!SECRET) throw new Error("WEBHOOK_SECRET is required (any long random string)");
}

async function setWebhook() {
  requireEnv();
  const result = await call("setWebhook", {
    url: `${PUBLIC_URL}/telegram/webhook`,
    secret_token: SECRET,
    drop_pending_updates: false,
    allowed_updates: ["message", "callback_query", "inline_query", "chat_member", "message_reaction", "my_chat_member", "pre_checkout_query"],
  });
  console.log("webhook set:", result ? "ok" : result);

  await call("setMyCommands", {
    scope: { type: "all_private_chats" },
    commands: [
      { command: "start", description: "Открыть панель управления" },
      { command: "targets", description: "Список всех целей" },
      { command: "stickers", description: "Управление стикерами" },
      { command: "game", description: "Игра: Таня vs Бывшие" },
      { command: "top", description: "Глобальный рейтинг" },
      { command: "paysupport", description: "Поддержка по оплате Stars" },
    ],
  });
  await call("setMyCommands", {
    scope: { type: "all_group_chats" },
    commands: [
      { command: "everyone", description: "Тегнуть всех (админы группы)" },
      { command: "game", description: "Игра: Таня vs Бывшие" },
      { command: "top", description: "Глобальный рейтинг" },
      { command: "paysupport", description: "Поддержка по оплате Stars" },
      { command: "menu", description: "Панель управления (владелец)" },
    ],
  });
  console.log("commands set: ok");
}

const cmd = process.argv[2] || "info";
try {
  if (cmd === "set") await setWebhook();
  else if (cmd === "delete") {
    requireEnv();
    console.log("webhook deleted:", await call("deleteWebhook", { drop_pending_updates: false }));
  } else if (cmd === "info") {
    if (!TOKEN) throw new Error("BOT_TOKEN is required");
    const info = await call("getWebhookInfo");
    console.log(JSON.stringify({ ...info, url: info.url ? info.url.replace(TOKEN, "<token>") : "" }, null, 2));
  } else {
    console.error("usage: node scripts/webhook.mjs <set|delete|info>");
    process.exit(1);
  }
} catch (err) {
  console.error(String(err?.message || err));
  process.exit(1);
}
