import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv, queryTestDb, type TestEnv } from "./helpers/d1";

const ctx = {
  waitUntil: (p: Promise<unknown>) => { void p; },
  passThroughOnException: () => undefined,
} as unknown as ExecutionContext;

let handleWebhook: typeof import("../src/bot").handleWebhook;
let retryPaymentEvents: typeof import("../src/db/payment_events").retryPaymentEvents;
let retryRefundEvents: typeof import("../src/db/payment_events").retryRefundEvents;
let gameCalls: Array<{ path: string; body: any; headers: Headers }> = [];
let tgCalls: Array<{ method: string; body: any }> = [];
let gameStatus = 200;
let gameRefundStatus = 200;
let tgRefundFails = false;

function mockNetwork(): void {
  gameCalls = [];
  tgCalls = [];
  vi.stubGlobal("fetch", vi.fn(async (input: any, init?: RequestInit) => {
    const url = String(input);
    if (url.includes("api.telegram.org")) {
      const method = url.split("/").pop() || "";
      let body: any = {};
      try { body = JSON.parse(String(init?.body || "{}")); } catch { /* ignore */ }
      tgCalls.push({ method, body });
      if (method === "refundStarPayment" && tgRefundFails) {
        return new Response(JSON.stringify({ ok: false, description: "timeout" }), { status: 500 });
      }
      const result = method === "getMe" ? { id: 1, is_bot: true, first_name: "Bot", username: "test_bot" } : true;
      return new Response(JSON.stringify({ ok: true, result }), { status: 200 });
    }
    const path = new URL(url).pathname;
    let body: any = {};
    try { body = JSON.parse(String(init?.body || "{}")); } catch { /* ignore */ }
    gameCalls.push({ path, body, headers: new Headers(init?.headers) });
    const status = path === "/api/game/payments/refund" ? gameRefundStatus : gameStatus;
    const data = status >= 400
      ? { ok: false, error: "game_down" }
      : path === "/api/game/payments/internal/order"
        ? { ok: true, order: { id: "order-1", user_id: 42, charge_id: "charge-1", status: "delivered" } }
        : { ok: true };
    return new Response(JSON.stringify(data), {
      status,
      headers: { "content-type": "application/json" },
    });
  }));
}

function webhook(env: TestEnv, update: any): Promise<Response> {
  return handleWebhook(new Request("https://example.test/telegram/webhook", {
    method: "POST",
    headers: { "content-type": "application/json", "x-telegram-bot-api-secret-token": "test-secret" },
    body: JSON.stringify(update),
  }), env, ctx);
}

function paymentUpdate(updateId = 100): any {
  return {
    update_id: updateId,
    message: {
      message_id: 1,
      date: Math.floor(Date.now() / 1000),
      chat: { id: 42, type: "private" },
      from: { id: 42, is_bot: false, first_name: "User", username: "user" },
      successful_payment: {
        invoice_payload: "order-1",
        currency: "XTR",
        total_amount: 30,
        telegram_payment_charge_id: "charge-1",
        provider_payment_charge_id: "provider-1",
      },
    },
  };
}

describe("Telegram Stars bot integration", () => {
  let env: TestEnv;
  beforeEach(async () => {
    env = createTestEnv({ ADMIN_ID: "42", PAYMENTS_WEBHOOK_SECRET: "pay-secret" });
    gameStatus = 200;
    gameRefundStatus = 200;
    tgRefundFails = false;
    vi.resetModules();
    mockNetwork();
    const bot = await import("../src/bot");
    bot._setBotFetch(globalThis.fetch);
    handleWebhook = bot.handleWebhook;
    retryPaymentEvents = (await import("../src/db/payment_events")).retryPaymentEvents;
    retryRefundEvents = (await import("../src/db/payment_events")).retryRefundEvents;
  });
  afterEach(() => vi.unstubAllGlobals());

  it("answers pre_checkout_query from the game order", async () => {
    const res = await webhook(env, {
      update_id: 1,
      pre_checkout_query: {
        id: "pc-1",
        from: { id: 42, is_bot: false, first_name: "User" },
        currency: "XTR",
        total_amount: 30,
        invoice_payload: "order-1",
      },
    });
    expect(res.status).toBe(200);
    expect(gameCalls[0]?.path).toBe("/api/game/payments/precheckout");
    expect(gameCalls[0]?.body.order_id).toBe("order-1");
    expect(gameCalls[0]?.headers.get("x-payments-signature")).toBeTruthy();
    const answer = tgCalls.find((c) => c.method === "answerPreCheckoutQuery");
    expect(answer?.body.ok).toBe(true);
  });

  it("rejects pre_checkout when the game order is invalid", async () => {
    gameStatus = 409;
    await webhook(env, {
      update_id: 2,
      pre_checkout_query: {
        id: "pc-2",
        from: { id: 42, is_bot: false, first_name: "User" },
        currency: "XTR",
        total_amount: 30,
        invoice_payload: "order-1",
      },
    });
    const answer = tgCalls.find((c) => c.method === "answerPreCheckoutQuery");
    expect(answer?.body.ok).toBe(false);
  });

  it("records successful_payment durably and confirms it once", async () => {
    await webhook(env, paymentUpdate(100));
    expect(gameCalls.filter((c) => c.path === "/api/game/payments/confirm")).toHaveLength(1);
    expect(gameCalls[0]?.headers.get("x-payments-signature")).toBeTruthy();
    const saved = queryTestDb<{ status: string }>(env, "SELECT status FROM bot_payment_events WHERE id = 'sp:charge-1'")[0];
    expect(saved?.status).toBe("done");

    await webhook(env, paymentUpdate(101));
    expect(gameCalls.filter((c) => c.path === "/api/game/payments/confirm")).toHaveLength(1);
  });

  it("keeps a paid event pending when the game Worker is down", async () => {
    gameStatus = 500;
    await webhook(env, paymentUpdate(102));
    let saved = queryTestDb<{ status: string; attempts: number }>(env, "SELECT status, attempts FROM bot_payment_events WHERE id = 'sp:charge-1'")[0];
    expect(saved?.status).toBe("pending");
    expect(saved?.attempts).toBe(1);

    gameStatus = 200;
    // The cron retries with a 5-minute backoff so an outage does not rewrite rows every minute.
    env.__db.prepare("UPDATE bot_payment_events SET updated_at = datetime('now', '-10 minutes')").run();
    const result = await retryPaymentEvents(env);
    expect(result.processed).toBe(1);
    saved = queryTestDb<{ status: string; attempts: number }>(env, "SELECT status, attempts FROM bot_payment_events WHERE id = 'sp:charge-1'")[0];
    expect(saved?.status).toBe("done");
  });

  it("refunds through Telegram and revokes the game entitlement", async () => {
    gameStatus = 500;
    await webhook(env, paymentUpdate(103));
    gameStatus = 200;
    const res = await webhook(env, {
      update_id: 104,
      message: {
        message_id: 1,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "User", username: "user" },
        text: "/refund order-1",
        entities: [{ type: "bot_command", offset: 0, length: 7 }],
      },
    });
    expect(res.status).toBe(200);
    expect(gameCalls.some((c) => c.path === "/api/game/payments/internal/order")).toBe(true);
    expect(tgCalls.find((c) => c.method === "refundStarPayment")?.body.telegram_payment_charge_id).toBe("charge-1");
    expect(gameCalls.some((c) => c.path === "/api/game/payments/refund")).toBe(true);
  });

  it("recovers a Telegram refund when the game entitlement call fails", async () => {
    gameStatus = 500;
    await webhook(env, paymentUpdate(105));
    gameStatus = 200;
    gameRefundStatus = 500;
    const refund = {
      update_id: 106,
      message: {
        message_id: 1,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "User", username: "user" },
        text: "/refund order-1",
        entities: [{ type: "bot_command", offset: 0, length: 7 }],
      },
    };
    await webhook(env, refund);
    expect(queryTestDb<{ status: string }>(env, "SELECT status FROM bot_payment_events WHERE id = 'refund:order-1:charge-1'")[0]?.status).toBe("revocation_pending");

    gameRefundStatus = 200;
    env.__db.prepare("UPDATE bot_payment_events SET updated_at = datetime('now', '-10 minutes')").run();
    const result = await retryRefundEvents(env);
    expect(result.completed).toBe(1);
    expect(queryTestDb<{ status: string }>(env, "SELECT status FROM bot_payment_events WHERE id = 'refund:order-1:charge-1'")[0]?.status).toBe("completed");
    expect(tgCalls.filter((c) => c.method === "refundStarPayment")).toHaveLength(1);
  });

  it("marks an ambiguous Telegram refund for reconciliation instead of retrying blindly", async () => {
    gameStatus = 500;
    await webhook(env, paymentUpdate(107));
    gameStatus = 200;
    tgRefundFails = true;
    await webhook(env, {
      update_id: 108,
      message: {
        message_id: 1,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "User", username: "user" },
        text: "/refund order-1",
        entities: [{ type: "bot_command", offset: 0, length: 7 }],
      },
    });
    expect(queryTestDb<{ status: string }>(env, "SELECT status FROM bot_payment_events WHERE id = 'refund:order-1:charge-1'")[0]?.status).toBe("reconciliation_required");
    expect((await retryRefundEvents(env)).completed).toBe(0);
    expect(tgCalls.filter((c) => c.method === "refundStarPayment")).toHaveLength(1);
  });
});
