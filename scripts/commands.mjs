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

const DEFAULT_COMMANDS = [
  { command: "help", description: "Помощь и список команд" },
  { command: "game", description: "Открыть игру «Таня vs Бывшие»" },
  { command: "top", description: "Глобальный рейтинг" },
  { command: "remind", description: "Напоминание: /remind 10m текст" },
  { command: "sum", description: "Сводка последних сообщений" },
  { command: "everyone", description: "Тегнуть всех (админы группы)" },
  { command: "mydata", description: "Экспорт моих данных" },
];

const PRIVATE_COMMANDS = [
  ...DEFAULT_COMMANDS,
  { command: "ai", description: "Включить/выключить ИИ в чате (владелец)" },
  { command: "settings", description: "ИИ и память кнопками (владелец)" },
  { command: "memory", description: "Что бот помнит о чате (владелец)" },
];

const GROUP_COMMANDS = [
  { command: "help", description: "Помощь и список команд" },
  { command: "game", description: "Открыть игру «Таня vs Бывшие»" },
  { command: "top", description: "Глобальный рейтинг" },
  { command: "remind", description: "Напоминание: /remind 10m текст" },
  { command: "sum", description: "Сводка последних сообщений" },
  { command: "everyone", description: "Тегнуть всех (админы группы)" },
];

try {
  if (!TOKEN) throw new Error("BOT_TOKEN is required (set it in .dev.vars or the environment)");
  await call("setMyCommands", { commands: DEFAULT_COMMANDS });
  await call("setMyCommands", { scope: { type: "all_private_chats" }, commands: PRIVATE_COMMANDS });
  await call("setMyCommands", { scope: { type: "all_group_chats" }, commands: GROUP_COMMANDS });
  const commands = await call("getMyCommands");
  console.log("commands set:", commands.map((c) => `/${c.command}`).join(" "));
} catch (err) {
  console.error(String(err?.message || err));
  process.exit(1);
}
