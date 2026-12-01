import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv, type TestEnv } from "./helpers/d1";
import { createTargetProfile, toggleProfileAutoPoop } from "../src/db/targets";

let handleWebhook: typeof import("../src/bot").handleWebhook;

const ctx = {
  waitUntil: (p: Promise<unknown>) => { void p; },
  passThroughOnException: () => undefined,
} as unknown as ExecutionContext;

const tgCalls: Array<{ method: string; body: any }> = [];

function mockTelegram(): void {
  tgCalls.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (input: any, init?: RequestInit) => {
    const url = String(input);
    const method = url.split("/").pop() || "";
    let body: any = {};
    try { body = JSON.parse(String(init?.body || "{}")); } catch { /* ignore */ }
    tgCalls.push({ method, body });
    const result = method === "getMe"
      ? { id: 12345, is_bot: true, first_name: "Test Bot", username: "test_bot", can_join_groups: true, can_read_all_group_messages: false, supports_inline_queries: true }
      : { message_id: 999, username: "test_bot", file_path: "x", file_size: 10 };
    return new Response(JSON.stringify({ ok: true, result }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }));
}

function update(text: string, from: any = { id: 42, is_bot: false, first_name: "Test", username: "user" }, chat: any = { id: 42, type: "private" }): any {
  const entities = text.startsWith("/")
    ? [{ type: "bot_command", offset: 0, length: text.split(/\s/)[0].length }]
    : undefined;
  return {
    update_id: 1,
    message: { message_id: 1, date: Math.floor(Date.now() / 1000), chat, from, text, ...(entities ? { entities } : {}) },
  };
}

async function send(env: TestEnv, upd: any): Promise<void> {
  const req = new Request("https://example.test/telegram/webhook", {
    method: "POST",
    headers: { "content-type": "application/json", "x-telegram-bot-api-secret-token": "test-secret" },
    body: JSON.stringify(upd),
  });
  const res = await handleWebhook(req, env, ctx);
  expect(res.status).toBe(200);
}

describe("bot webhook", () => {
  let env: TestEnv;
  beforeEach(async () => {
    env = createTestEnv({ ADMIN_ID: "" });
    vi.resetModules();
    mockTelegram();
    const mod = await import("../src/bot");
    mod._setBotFetch(globalThis.fetch);
    handleWebhook = mod.handleWebhook;
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("answers /start in private with a game card", async () => {
    await send(env, update("/start"));
    const methods = tgCalls.map((c) => c.method);
    expect(methods).toContain("sendPhoto");
    const photo = tgCalls.find((c) => c.method === "sendPhoto");
    expect(String(photo?.body.photo)).toMatch(/\/game\/assets\/bot_cover_v3\.jpg$/);
    const buttons = (photo?.body?.reply_markup?.inline_keyboard || []).flat();
    expect(buttons).toHaveLength(2);
    expect(buttons[0]?.url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
    expect(buttons[1]?.url).toBe("https://t.me/test_bot?start=top");
  });

  it("opens the leaderboard from a start deep link", async () => {
    await send(env, update("/start top"));
    const msg = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(msg?.body.text)).toContain("Рейтинг");
    expect(tgCalls.some((c) => c.method === "sendPhoto")).toBe(true);
  });

  it("opens a personal game card from an inline deep link", async () => {
    await send(env, update("/start game"));
    const photo = tgCalls.find((c) => c.method === "sendPhoto");
    const buttons = (photo?.body?.reply_markup?.inline_keyboard || []).flat();
    expect(buttons[0]?.url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
    expect(buttons[1]?.url).toBe("https://t.me/test_bot?start=top");
  });

  it("uses GAME_URL for the game link", async () => {
    await send(env, update("/start"));
    const buttons = tgCalls
      .filter((c) => c.method === "sendPhoto")
      .flatMap((c) => c.body?.reply_markup?.inline_keyboard || [])
      .flat();
    const url = buttons.find((b: any) => typeof b?.url === "string")?.url;
    expect(url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
  });

  it("sends the leaderboard art and a play button", async () => {
    await send(env, update("/top"));
    expect(tgCalls.some((c) => c.method === "sendPhoto" && String(c.body.photo).includes("top_krutyshek"))).toBe(true);
    const msg = tgCalls.find((c) => c.method === "sendMessage" && c.body?.reply_markup);
    const buttons = (msg?.body?.reply_markup?.inline_keyboard || []).flat();
    const url = buttons.find((b: any) => typeof b?.url === "string")?.url;
    expect(url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
  });

  it("shares a photo game card inline", async () => {
    await send(env, {
      update_id: 3,
      inline_query: {
        id: "iq",
        from: { id: 42, is_bot: false, first_name: "Test", username: "user" },
        query: "",
        offset: "",
      },
    });
    const answer = tgCalls.find((c) => c.method === "answerInlineQuery");
    const first = answer?.body?.results?.[0];
    expect(first?.type).toBe("photo");
    expect(String(first?.photo_url)).toMatch(/\/game\/assets\/bot_cover_v3\.jpg$/);
    const buttons = (first?.reply_markup?.inline_keyboard || []).flat();
    expect(buttons).toHaveLength(2);
    expect(buttons[0]?.url).toBe("https://t.me/test_bot?start=game");
    expect(buttons[1]?.url).toBe("https://t.me/test_bot?start=top");
    expect(answer?.body?.results?.[1]?.type).toBe("article");
    expect(String(answer?.body?.results?.[1]?.input_message_content?.message_text)).toContain("Рейтинг");
    expect(answer?.body?.results?.[1]?.input_message_content?.parse_mode).toBe("HTML");
    expect(answer?.body?.results?.[1]?.reply_markup?.inline_keyboard?.[0]?.[0]?.url).toBe("https://t.me/test_bot?start=game");
  });

  it("returns the leaderboard inline when asked for it", async () => {
    await send(env, {
      update_id: 4,
      inline_query: {
        id: "iq2",
        from: { id: 42, is_bot: false, first_name: "Test", username: "user" },
        query: "топ",
        offset: "",
      },
    });
    const answer = tgCalls.find((c) => c.method === "answerInlineQuery");
    expect(answer?.body?.results?.[0]?.type).toBe("article");
    expect(String(answer?.body?.results?.[0]?.input_message_content?.message_text)).toContain("Рейтинг");
  });

  it("handles menu_mode callbacks", async () => {
    env = createTestEnv({ ADMIN_ID: "42" });
    mockTelegram();
    await send(env, {
      update_id: 2,
      callback_query: {
        id: "cb",
        from: { id: 42, is_bot: false, first_name: "Admin" },
        chat_instance: "test",
        data: "menu_mode:root",
        message: { message_id: 1, date: Math.floor(Date.now() / 1000), chat: { id: 42, type: "private" } },
      },
    });
    expect(tgCalls.some((c) => c.method === "sendMessage" && c.body?.reply_markup?.keyboard)).toBe(true);
    expect(tgCalls.some((c) => c.method === "sendMessage" && String(c.body.text).includes("устарела"))).toBe(false);
  });

  it("shows the admin panel to the owner", async () => {
    env = createTestEnv({ ADMIN_ID: "42" });
    mockTelegram();
    await send(env, update("/start"));
    const photo = tgCalls.find((c) => c.method === "sendPhoto");
    expect(String(photo?.body.caption)).toContain("Главное меню");
  });

  it("reacts to a target message and fires triggers", async () => {
    await createTargetProfile(env, "user", false, ["sticker:abc"], ["привет"]);
    await send(env, update("привет", undefined, { id: -100, type: "supergroup" }));
    const methods = tgCalls.map((c) => c.method);
    expect(methods).toContain("sendSticker");
    expect(tgCalls.find((c) => c.method === "sendSticker")?.body.sticker).toBe("abc");
  });

  it("sets an auto-poop reaction for a target", async () => {
    await createTargetProfile(env, "user");
    await toggleProfileAutoPoop(env, "user");
    await send(env, update("обычное сообщение", undefined, { id: -100, type: "supergroup" }));
    const reaction = tgCalls.find((c) => c.method === "setMessageReaction");
    expect(reaction?.body.reaction).toEqual([{ type: "emoji", emoji: "💩" }]);
  });

  it("adds a target through the admin flow", async () => {
    env = createTestEnv({ ADMIN_ID: "42" });
    mockTelegram();
    await send(env, update("➕ Добавить цель"));
    await send(env, update("@new_target"));
    // The flow's confirmation is sent via sendMessage; the target itself is in D1.
    const { getTargetProfile } = await import("../src/db/targets");
    const prof = await getTargetProfile(env, "new_target");
    expect(prof?.username).toBe("new_target");
  });
});

