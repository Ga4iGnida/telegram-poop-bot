import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv, queryTestDb, type TestEnv } from "./helpers/d1";
import { parseDelay } from "../src/lib/time";
import { createScheduledTask } from "../src/db/tasks";
import { runScheduledTasks } from "../src/cron";
import { nowSec } from "../src/db/client";

const ctx = {
  waitUntil: (p: Promise<unknown>) => { void p; },
  passThroughOnException: () => undefined,
} as unknown as ExecutionContext;

const tgCalls: Array<{ method: string; body: any }> = [];
let sendOk = true;

function mockTelegram(): void {
  tgCalls.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (input: any, init?: RequestInit) => {
    const method = String(input).split("/").pop() || "";
    let body: any = {};
    try { body = JSON.parse(String(init?.body || "{}")); } catch { /* ignore */ }
    tgCalls.push({ method, body });
    if (!sendOk && method === "sendMessage") {
      return new Response(JSON.stringify({ ok: false, error_code: 400, description: "chat not found" }), {
        status: 400,
        headers: { "content-type": "application/json" },
      });
    }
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
      message_id: 1,
      date: Math.floor(Date.now() / 1000),
      chat: { id: 42, type: "private" },
      from: { id: 42, is_bot: false, first_name: "Test", username: "user" },
      text,
      ...(entities ? { entities } : {}),
    },
  };
}

describe("parseDelay", () => {
  it("parses latin and cyrillic units", () => {
    expect(parseDelay("10m")).toBe(600);
    expect(parseDelay("2h30m")).toBe(9000);
    expect(parseDelay("1d")).toBe(86400);
    expect(parseDelay("1ч")).toBe(3600);
    expect(parseDelay("30с")).toBe(30);
  });

  it("rejects strings without a complete unit", () => {
    expect(parseDelay("10")).toBeNull();
    expect(parseDelay("abc")).toBeNull();
    expect(parseDelay("10m junk")).toBeNull();
    expect(parseDelay("")).toBeNull();
  });
});

describe("scheduled tasks cron", () => {
  let env: TestEnv;

  beforeEach(() => {
    env = createTestEnv();
    sendOk = true;
    mockTelegram();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends due tasks and marks them sent", async () => {
    await createScheduledTask(env, { chatId: 42, text: "выпить таблетку", runAt: nowSec() - 5, createdBy: 42 });

    const res = await runScheduledTasks(env);

    expect(res.sent).toBe(1);
    const msg = tgCalls.find((c) => c.method === "sendMessage");
    expect(msg?.body.chat_id).toBe(42);
    expect(String(msg?.body.text)).toContain("выпить таблетку");
    expect(queryTestDb(env, "SELECT status FROM scheduled_tasks")[0]).toEqual({ status: "sent" });
  });

  it("ignores tasks that are not due yet", async () => {
    await createScheduledTask(env, { chatId: 42, text: "позже", runAt: nowSec() + 3600, createdBy: 42 });

    const res = await runScheduledTasks(env);

    expect(res.sent).toBe(0);
    expect(tgCalls.some((c) => c.method === "sendMessage")).toBe(false);
    expect(queryTestDb(env, "SELECT status FROM scheduled_tasks")[0]).toEqual({ status: "pending" });
  });

  it("keeps a task pending after one failed attempt", async () => {
    sendOk = false;
    await createScheduledTask(env, { chatId: 42, text: "в битый чат", runAt: nowSec() - 5, createdBy: 42 });

    const res = await runScheduledTasks(env);

    expect(res.failed).toBe(0);
    expect(queryTestDb(env, "SELECT status, attempts FROM scheduled_tasks")[0]).toEqual({ status: "pending", attempts: 1 });
  });
});

describe("/remind command", () => {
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
    sendOk = true;
    mockTelegram();
    vi.resetModules();
    const mod = await import("../src/bot");
    mod._setBotFetch(globalThis.fetch);
    handleWebhook = mod.handleWebhook;
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates a reminder for the current chat", async () => {
    const before = nowSec();
    await send("/remind 10m выпить таблетку");

    const row = queryTestDb<{ chat_id: number; text: string; run_at: number; created_by: number }>(
      env,
      "SELECT chat_id, text, run_at, created_by FROM scheduled_tasks",
    )[0];
    expect(row.chat_id).toBe(42);
    expect(row.text).toBe("выпить таблетку");
    expect(row.created_by).toBe(42);
    expect(row.run_at).toBeGreaterThanOrEqual(before + 600);
    expect(row.run_at).toBeLessThanOrEqual(before + 602);
  });

  it("deletes a task by id", async () => {
    await createScheduledTask(env, { chatId: 42, text: "удалить меня", runAt: nowSec() + 600, createdBy: 42 });
    const id = queryTestDb<{ id: number }>(env, "SELECT id FROM scheduled_tasks")[0].id;

    await send(`/remind del ${id}`);

    expect(queryTestDb(env, "SELECT id FROM scheduled_tasks")).toHaveLength(0);
  });

  it("refuses sub-minute delays", async () => {
    await send("/remind 30s слишком рано");
    expect(queryTestDb(env, "SELECT id FROM scheduled_tasks")).toHaveLength(0);
  });
});
