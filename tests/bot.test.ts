import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv, type TestEnv } from "./helpers/d1";
import { createTargetProfile, toggleProfileAutoPoop, upsertChatMember } from "../src/db/targets";
import { leaderboardText } from "../src/bot/format";
import { addressedByText } from "../src/bot";
import { recordAiLatency } from "../src/ai/stats";

let handleWebhook: typeof import("../src/bot").handleWebhook;
let processUpdate: typeof import("../src/bot").processUpdate;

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
      : method === "getChatAdministrators"
        ? []
        : { message_id: 999, chat: { id: body.chat_id ?? 42, type: "private" }, username: "test_bot", file_path: "x", file_size: 10 };
    return new Response(JSON.stringify({ ok: true, result }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }));
}

let updateSeq = 0;

function update(text: string, from: any = { id: 42, is_bot: false, first_name: "Test", username: "user" }, chat: any = { id: 42, type: "private" }): any {
  const entities = text.startsWith("/")
    ? [{ type: "bot_command", offset: 0, length: text.split(/\s/)[0].length }]
    : undefined;
  updateSeq += 1;
  return {
    update_id: updateSeq,
    message: { message_id: 1, date: Math.floor(Date.now() / 1000), chat, from, text, ...(entities ? { entities } : {}) },
  };
}

function callbackUpdate(data: string, from: any = { id: 42, is_bot: false, first_name: "Test", username: "user" }): any {
  updateSeq += 1;
  return {
    update_id: updateSeq,
    callback_query: {
      id: `cb-${updateSeq}`,
      from,
      chat_instance: "test",
      data,
      message: { message_id: 2, date: Math.floor(Date.now() / 1000), chat: { id: 42, type: "private" } },
    },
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
    processUpdate = mod.processUpdate;
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("addresses the bot by its nickname in any grammatical case", () => {
    const me = { first_name: "Ботя-Лизара", username: "Ga4iGnida_bot" };
    for (const word of ["Гачигнида", "Гачигниды", "Гачигниде", "Гачигниду", "Гачигнидой"]) {
      expect(addressedByText(`${word}, ты тут?`, me), word).toBe(true);
    }
    expect(addressedByText("@Ga4iGnida_bot привет", me)).toBe(true);
    expect(addressedByText("Ботя-Лизара, привет", me)).toBe(true);
    // «Лиза» is also a game character, so it must not call the bot.
    expect(addressedByText("Лиза пришла", me)).toBe(false);
    expect(addressedByText("просто болтаем", me)).toBe(false);
  });

  it("refuses to post the personal data export in a group", async () => {
    await send(env, update(
      "/mydata",
      { id: 42, is_bot: false, first_name: "Test", username: "user" },
      { id: -100777, type: "supergroup", title: "Друзья" },
    ));

    expect(tgCalls.some((c) => c.method === "sendDocument")).toBe(false);
    expect(String(tgCalls.find((c) => c.method === "sendMessage")?.body.text)).toContain("личку");
  });

  it("treats a numeric reminder text as text, not as a chat id", async () => {
    await send(env, update("/remind 1h 12345 рублей на дорогу"));

    const row = env.__db.prepare("SELECT chat_id, text FROM scheduled_tasks").get() as { chat_id: number; text: string };
    expect(row.chat_id).toBe(42);
    expect(row.text).toBe("12345 рублей на дорогу");
  });

  it("clears the chat memory from /memory clear", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });
    adminEnv.__db
      .prepare("INSERT INTO ai_chat_memory (chat_id, summary, covered_message_id) VALUES (42, ?, 100)")
      .run("старая сводка");

    await send(adminEnv, update("/memory clear"));

    expect(adminEnv.__db.prepare("SELECT COUNT(*) AS n FROM ai_chat_memory").get()).toEqual({ n: 0 });
  });

  it("shows the chat memory to the owner", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });
    adminEnv.__db
      .prepare("INSERT INTO ai_chat_memory (chat_id, summary, covered_message_id) VALUES (42, ?, 100)")
      .run("Лиза проспала пару, Таня её подъебнула");

    await send(adminEnv, update("/memory"));

    expect(String(tgCalls.find((c) => c.method === "sendMessage")?.body.text)).toContain("Лиза проспала пару");
  });

  it("summarizes the recent chat from /sum", async () => {
    const aiEnv = createTestEnv({
      AI: { run: async () => ({ choices: [{ message: { content: "Обсуждали учёбу и шутили про пары." } }] }) } as any,
    });
    const insert = aiEnv.__db.prepare(
      "INSERT INTO messages (chat_id, message_id, user_id, username, text, role) VALUES (42, ?, 7, 'user', ?, 'user')",
    );
    for (let i = 1; i <= 12; i += 1) insert.run(i, `сообщение ${i}`);

    await send(aiEnv, update("/sum"));

    expect(String(tgCalls.find((c) => c.method === "sendMessage")?.body.text)).toContain("Обсуждали учёбу");
  });

  it("hands updates to the queue instead of answering inline", async () => {
    const sent: any[] = [];
    const queueEnv = createTestEnv({
      UPDATE_QUEUE: { send: async (body: any) => { sent.push(body); } } as any,
    });
    const upd = update("привет");

    await send(queueEnv, upd);

    expect(sent).toHaveLength(1);
    expect(sent[0].update_id).toBe(upd.update_id);
    expect(tgCalls.some((c) => c.method === "sendMessage")).toBe(false);
  });

  it("answers commands inline without the queue", async () => {
    const sent: any[] = [];
    const queueEnv = createTestEnv({
      UPDATE_QUEUE: { send: async (body: any) => { sent.push(body); } } as any,
    });

    await send(queueEnv, update("/help"));

    expect(sent).toHaveLength(0);
    expect(tgCalls.some((c) => c.method === "sendMessage")).toBe(true);
  });

  it("buffers chat messages in the per-chat batcher", async () => {
    const buffered: any[] = [];
    const batcherEnv = createTestEnv({
      UPDATE_QUEUE: { send: async () => undefined } as any,
      CHAT_BATCHER: {
        idFromName: (name: string) => name,
        get: () => ({
          fetch: async (_url: string, init: any) => {
            buffered.push(JSON.parse(init.body));
            return new Response("ok");
          },
        }),
      } as any,
    });
    const upd = update("привет");

    await send(batcherEnv, upd);

    expect(buffered).toHaveLength(1);
    expect(buffered[0].update_id).toBe(upd.update_id);
    expect(tgCalls.some((c) => c.method === "sendMessage")).toBe(false);
  });

  it("handles a redelivered update only once", async () => {
    const upd = update("/help");

    await processUpdate(upd, env, ctx);
    const answered = tgCalls.filter((c) => c.method === "sendMessage").length;
    await processUpdate(upd, env, ctx);

    expect(answered).toBeGreaterThan(0);
    expect(tgCalls.filter((c) => c.method === "sendMessage")).toHaveLength(answered);
  });

  it("acks queued updates after processing them", async () => {
    const mod = await import("../src/index");
    const acked: number[] = [];
    const upd = update("/help");
    const batch = {
      messages: [{ body: upd, ack: () => acked.push(upd.update_id), retry: () => undefined }],
    } as any;

    await (mod.default as any).queue(batch, env, ctx);

    expect(acked).toEqual([upd.update_id]);
  });

  it("opens the settings keyboard from /settings", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, update("/settings"));

    const buttons = (tgCalls.find((c) => c.method === "sendMessage")?.body?.reply_markup?.inline_keyboard || []).flat();
    expect(buttons.map((b: any) => b.callback_data)).toContain("set:ai:off");
  });

  it("toggles AI from the settings button", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, callbackUpdate("set:ai:off"));

    const row = adminEnv.__db.prepare("SELECT value FROM settings WHERE key = ?").get("ai_cfg:42") as { value: string };
    expect(JSON.parse(row.value).off).toBe(true);
  });

  it("saves the AI style sent after the settings button", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, callbackUpdate("set:style"));
    await send(adminEnv, update("отвечай дерзко и коротко"));

    const row = adminEnv.__db.prepare("SELECT value FROM settings WHERE key = ?").get("ai_cfg:42") as { value: string };
    expect(JSON.parse(row.value).style).toBe("отвечай дерзко и коротко");
  });

  it("shows AI latency stats to the owner", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });
    await recordAiLatency(adminEnv, 1500, true);

    await send(adminEnv, update("/stats"));

    expect(String(tgCalls.find((c) => c.method === "sendMessage")?.body.text)).toContain("1 отв.");
  });

  it("switches the chat language from the settings button", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, callbackUpdate("set:lang:en"));

    const row = adminEnv.__db.prepare("SELECT value FROM settings WHERE key = ?").get("ai_cfg:42") as { value: string };
    expect(JSON.parse(row.value).lang).toBe("en");
    const edited = tgCalls.filter((c) => c.method === "editMessageText").pop();
    expect(String(edited?.body?.text)).toContain("Chat settings");

    await send(adminEnv, update("/help"));
    expect(String(tgCalls.filter((c) => c.method === "sendMessage").pop()?.body.text)).toContain("Help");
  });

  it("answers owner commands in English after switching the language", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, callbackUpdate("set:lang:en"));
    await send(adminEnv, update("/memory"));

    expect(String(tgCalls.filter((c) => c.method === "sendMessage").pop()?.body.text)).toContain("This chat has no memory yet");
  });

  it("warns about data deletion in English after switching the language", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, callbackUpdate("set:lang:en"));
    await send(adminEnv, update("/deletedata"));

    expect(String(tgCalls.filter((c) => c.method === "sendMessage").pop()?.body.text)).toContain("Deleting bot data");
  });

  it("turns AI off for the chat from /ai", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, update("/ai off"));

    const row = adminEnv.__db.prepare("SELECT value FROM settings WHERE key = ?").get("ai_cfg:42") as { value: string };
    expect(JSON.parse(row.value)).toMatchObject({ off: true });
  });

  it("stores a per-chat style from /style", async () => {
    const adminEnv = createTestEnv({ ADMIN_ID: "42" });

    await send(adminEnv, update("/style говори как пират"));

    const row = adminEnv.__db.prepare("SELECT value FROM settings WHERE key = ?").get("ai_cfg:42") as { value: string };
    expect(JSON.parse(row.value)).toMatchObject({ style: "говори как пират" });
  });

  it("keeps the plain message path within a D1 query budget", async () => {
    await send(env, update("просто текст"));

    expect(env.__queries()).toBeLessThanOrEqual(8);
  });

  it("answers /start in private with a Mini App game card", async () => {
    await send(env, update("/start"));
    // Private chats get the WebApp card (Stars checkout opens inside the Mini App),
    // not sendGame: groups still use the native game card.
    const photo = tgCalls.find((c) => c.method === "sendPhoto");
    expect(String(photo?.body.photo)).toContain("bot_cover_v3");
    const buttons = (photo?.body?.reply_markup?.inline_keyboard || []).flat();
    expect(buttons).toHaveLength(3);
    expect(buttons[0]?.web_app?.url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
    expect(buttons[1]?.url).toBe("https://t.me/test_bot?start=top");
    expect(buttons[2]?.url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
  });

  it("opens the leaderboard from a start deep link", async () => {
    await send(env, update("/start top"));
    const msg = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(msg?.body.text)).toContain("Рейтинг");
    expect(tgCalls.some((c) => c.method === "sendPhoto")).toBe(true);
  });

  it("opens a personal game card from a start deep link", async () => {
    await send(env, update("/start game"));
    const photo = tgCalls.find((c) => c.method === "sendPhoto");
    const buttons = (photo?.body?.reply_markup?.inline_keyboard || []).flat();
    expect(buttons[0]?.web_app).toBeDefined();
    expect(buttons[1]?.url).toBe("https://t.me/test_bot?start=top");
  });

  it("mints a game token for the user who presses Play", async () => {
    await send(env, {
      update_id: 5,
      callback_query: {
        id: "cb-game",
        from: { id: 42, is_bot: false, first_name: "Test", username: "user" },
        chat_instance: "test",
        game_short_name: "tanya_vs_ex",
        inline_message_id: "inline-msg",
      },
    });
    const answer = tgCalls.find((c) => c.method === "answerCallbackQuery");
    expect(String(answer?.body?.url)).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
  });

  it("sends a personal browser link to the user who presses it", async () => {
    await send(env, {
      update_id: 6,
      callback_query: {
        id: "cb-browser",
        from: { id: 42, is_bot: false, first_name: "Test", username: "user" },
        chat_instance: "test",
        data: "open_browser",
        message: { message_id: 2, date: Math.floor(Date.now() / 1000), chat: { id: -100123, type: "supergroup" } },
      },
    });
    const dm = tgCalls.find((c) => c.method === "sendMessage" && Number(c.body.chat_id) === 42);
    const url = dm?.body?.reply_markup?.inline_keyboard?.[0]?.[0]?.url;
    expect(String(url)).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
    expect(tgCalls.some((c) => c.method === "answerCallbackQuery" && String(c.body.text).includes("Ссылка"))).toBe(true);
    expect(tgCalls.some((c) => c.method === "sendMessage" && String(c.body.text).includes("Доступ запрещён"))).toBe(false);
  });

  it("sends the leaderboard art and a play button", async () => {
    await send(env, update("/top"));
    expect(tgCalls.some((c) => c.method === "sendPhoto" && String(c.body.photo).includes("top_krutyshek"))).toBe(true);
    const msg = tgCalls.find((c) => c.method === "sendMessage" && c.body?.reply_markup);
    const buttons = (msg?.body?.reply_markup?.inline_keyboard || []).flat();
    const url = buttons.find((b: any) => typeof b?.url === "string")?.url;
    expect(url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
  });

  it("uses a clicker-safe bot link in a group leaderboard", async () => {
    await send(env, update(
      "/top",
      { id: 42, is_bot: false, first_name: "Author", username: "author" },
      { id: -100123, type: "supergroup", title: "Test group" },
    ));
    const msg = tgCalls.find((c) => c.method === "sendMessage" && c.body?.reply_markup);
    const buttons = (msg?.body?.reply_markup?.inline_keyboard || []).flat();
    const urls = buttons.map((b: any) => b?.url).filter(Boolean);
    expect(urls).toContain("https://t.me/test_bot?start=game");
    expect(urls.join(" ")).not.toContain("token=");
  });

  it("renders Act I and Act II totals with per-act difficulty", () => {
    const text = leaderboardText([{
      rank: 1,
      user_id: 1,
      display_name: "One",
      best_score: 52221,
      leaderboard_score: 72580,
      act1_best_score: 42000,
      act1_best_difficulty: 0,
      act2_best_score: 30580,
      act2_best_difficulty: 1,
      max_stage: 12,
      wins_count: 2,
      best_turns: 122,
    }], null, 1);
    expect(text).toContain("72 580");
    expect(text).toContain("Акт I: 42 000 (Обычный)");
    expect(text).toContain("Акт II: 30 580 (+1)");
  });

  it("shares a game card inline", async () => {
    await send(env, {
      update_id: 3,
      inline_query: {
        id: "iq",
        from: { id: 42, is_bot: false, first_name: "Test", username: "user" },
        query: "",
        offset: "",
        chat_type: "private",
      },
    });
    const answer = tgCalls.find((c) => c.method === "answerInlineQuery");
    const first = answer?.body?.results?.[0];
    expect(first?.type).toBe("game");
    expect(first?.game_short_name).toBe("tanya_vs_ex");
    const buttons = (first?.reply_markup?.inline_keyboard || []).flat();
    expect(buttons).toHaveLength(3);
    expect(buttons[0]?.callback_game).toBeDefined();
    expect(buttons[1]?.url).toBe("https://t.me/test_bot?start=top");
    expect(buttons[2]?.url).toMatch(/^https:\/\/game\.test\/game\/\?token=/);
    expect(answer?.body?.results?.[1]?.type).toBe("article");
    expect(String(answer?.body?.results?.[1]?.input_message_content?.message_text)).toContain("Рейтинг");
    expect(answer?.body?.results?.[1]?.input_message_content?.parse_mode).toBe("HTML");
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

  it("does not tag game players who are not in the group", async () => {
    env = createTestEnv({ ADMIN_ID: "42" });
    mockTelegram();
    await upsertChatMember(env, -100123, 43, "groupmate", "Group Mate", false);
    // A global game player who is not a member of this group (no submitGameRun in the bot anymore).
    env.__db.prepare(
      "INSERT INTO game_scores (user_id, username, display_name, best_score, max_stage, wins_count, best_turns, total_runs, total_damage) VALUES (44, 'global_player', 'Global Player', 100, 1, 0, 1, 1, 0)",
    ).run();
    await send(env, update("/everyone привет", { id: 42, is_bot: false, first_name: "Admin" }, { id: -100123, type: "supergroup", title: "Group" }));
    const messages = tgCalls
      .filter((c) => c.method === "sendMessage" && Number(c.body.chat_id) === -100123)
      .map((c) => String(c.body.text))
      .join("\n");
    expect(messages).toContain("@groupmate");
    expect(messages).not.toContain("@global_player");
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

