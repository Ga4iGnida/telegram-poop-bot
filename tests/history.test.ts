import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv, queryTestDb, type TestEnv } from "./helpers/d1";
import { getRecentChatContext, getRecentMessages, getRecentMessagesPerUser, saveMessage } from "../src/db/targets";

const ctx = {
  waitUntil: (p: Promise<unknown>) => { void p; },
  passThroughOnException: () => undefined,
} as unknown as ExecutionContext;

const tgCalls: Array<{ method: string; body: any }> = [];

function mockTelegram(): void {
  tgCalls.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (input: any, init?: RequestInit) => {
    const method = String(input).split("/").pop() || "";
    let body: any = {};
    try { body = JSON.parse(String(init?.body || "{}")); } catch { /* ignore */ }
    tgCalls.push({ method, body });
    const result = method === "getMe"
      ? { id: 12345, is_bot: true, first_name: "Test Bot", username: "test_bot" }
      : { message_id: 999, chat: { id: body.chat_id ?? 42, type: "private" } };
    return new Response(JSON.stringify({ ok: true, result }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }));
}

function update(text: string): any {
  const entities = text.startsWith("/")
    ? [{ type: "bot_command", offset: 0, length: text.split(/\s/)[0].length }]
    : undefined;
  return {
    update_id: 1,
    message: {
      message_id: 100,
      date: Math.floor(Date.now() / 1000),
      chat: { id: -100777, type: "supergroup", title: "Друзья" },
      // No username on purpose: the old logger skipped such users.
      from: { id: 777, is_bot: false, first_name: "Валентин" },
      text,
      ...(entities ? { entities } : {}),
    },
  };
}

describe("chat history", () => {
  let env: TestEnv;
  let handleWebhook: typeof import("../src/bot").handleWebhook;

  async function send(text: string): Promise<void> {
    const req = new Request("https://example.test/telegram/webhook", {
      method: "POST",
      headers: { "content-type": "application/json", "x-telegram-bot-api-secret-token": "test-secret" },
      body: JSON.stringify(update(text)),
    });
    const res = await handleWebhook(req, env, ctx);
    expect(res.status).toBe(200);
  }

  beforeEach(async () => {
    env = createTestEnv();
    mockTelegram();
    vi.resetModules();
    const mod = await import("../src/bot");
    mod._setBotFetch(globalThis.fetch);
    handleWebhook = mod.handleWebhook;
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("logs a group message with text and display name", async () => {
    await send("всем привет");

    const row = queryTestDb<{ chat_id: number; user_id: number; text: string; display_name: string }>(
      env,
      "SELECT chat_id, user_id, text, display_name FROM messages",
    )[0];
    expect(row).toMatchObject({ chat_id: -100777, user_id: 777, text: "всем привет", display_name: "Валентин" });
  });

  it("does not log commands", async () => {
    await send("/start");
    expect(queryTestDb(env, "SELECT message_id FROM messages")).toHaveLength(0);
  });
});

describe("history retention", () => {
  it("keeps at most HISTORY_PER_CHAT messages per chat", async () => {
    const env = createTestEnv();
    for (let i = 1; i <= 2048; i += 1) {
      await saveMessage(env, 42, i, 7, "user", `msg ${i}`, "User");
    }

    expect(queryTestDb(env, "SELECT COUNT(*) AS n FROM messages")[0]).toEqual({ n: 2000 });
    expect(queryTestDb(env, "SELECT MIN(message_id) AS m FROM messages")[0]).toEqual({ m: 49 });
  });

  it("returns the last N messages per author in chronological order", async () => {
    const env = createTestEnv();
    for (let i = 1; i <= 60; i += 1) await saveMessage(env, 42, i, 7, "a", `a${i}`, "A");
    for (let i = 1001; i <= 1005; i += 1) await saveMessage(env, 42, i, 8, "b", `b${i}`, "B");

    const rows = await getRecentMessagesPerUser(env, 42, 50, 12000);

    expect(rows).toHaveLength(55);
    expect(rows[0].message_id).toBe(11);
    expect(rows[rows.length - 1].message_id).toBe(1005);
  });

  it("returns recent messages oldest-first and skips empty text", async () => {
    const env = createTestEnv();
    await saveMessage(env, 42, 1, 7, "user", "первое", "User");
    await saveMessage(env, 42, 2, 8, "other", "", "Other");
    await saveMessage(env, 42, 3, 7, "user", "второе", "User");

    const rows = await getRecentMessages(env, 42, 10);
    expect(rows.map((r) => r.text)).toEqual(["первое", "второе"]);
  });

  it("builds one chronological context across users and bot replies", async () => {
    const env = createTestEnv();
    await saveMessage(env, 42, 1, 7, "a", "от A", "A");
    await saveMessage(env, 42, 2, 8, "b", "от B", "B");
    await saveMessage(env, 42, 3, 999, "bot", "ответ бота", "Бот", "assistant");
    await saveMessage(env, 42, 4, 7, "a", "ещё A", "A");

    const rows = await getRecentChatContext(env, 42, 10, 12000);

    expect(rows.map((r) => r.text)).toEqual(["от A", "от B", "ответ бота", "ещё A"]);
    expect(rows[2].role).toBe("assistant");
  });
});
