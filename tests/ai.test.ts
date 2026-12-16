import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv, queryTestDb, type TestEnv } from "./helpers/d1";

const ctx = {
  waitUntil: (p: Promise<unknown>) => { void p; },
  passThroughOnException: () => undefined,
} as unknown as ExecutionContext;

const tgCalls: Array<{ method: string; body: any }> = [];
const fallbackCalls: Array<{ url: string; init?: RequestInit }> = [];
let fallbackReply = "резерв ответил";
let fallbackRaw = false;

function mockTelegram(): void {
  tgCalls.length = 0;
  fallbackCalls.length = 0;
  fallbackReply = "резерв ответил";
  fallbackRaw = false;
  vi.stubGlobal("fetch", vi.fn(async (input: any, init?: RequestInit) => {
    const url = String(input);
    if (url.startsWith("https://fallback.test/")) {
      fallbackCalls.push({ url, init });
      const body = url.endsWith("/audio/transcriptions")
        ? { text: "голос из резерва" }
        : {
            choices: [{
              message: { content: fallbackRaw ? fallbackReply : JSON.stringify({ reply: fallbackReply, action: null }) },
            }],
          };
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    const method = url.split("/").pop() || "";
    let body: any = {};
    try { body = JSON.parse(String(init?.body || "{}")); } catch { /* ignore */ }
    tgCalls.push({ method, body });
    const result = method === "getMe"
      ? { id: 12345, is_bot: true, first_name: "Test Bot", username: "test_bot" }
      : { message_id: 999, chat: { id: body.chat_id ?? 42, type: "private" }, file_path: "voice/file.oga", file_size: 10 };
    return new Response(JSON.stringify({ ok: true, result }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }));
}

function mention(text: string, fromId = 42): any {
  return {
    update_id: 1,
    message: {
      message_id: 500,
      date: Math.floor(Date.now() / 1000),
      chat: { id: -100777, type: "supergroup", title: "Друзья" },
      from: { id: fromId, is_bot: false, first_name: "Руслан" },
      text,
    },
  };
}

// Workers AI json_schema mode returns the response as a parsed object, not a string.
const json = (obj: unknown) => ({ response: obj });

describe("AI answers and action authorization", () => {
  let env: TestEnv;
  let handleWebhook: typeof import("../src/bot").handleWebhook;
  let aiRun: ReturnType<typeof vi.fn>;

  async function setup(
    aiResult: unknown,
    overrides: Record<string, unknown> = {},
    aiImpl?: (model: string, payload: any) => Promise<unknown>,
  ): Promise<void> {
    aiRun = vi.fn(aiImpl ?? (async () => aiResult));
    env = createTestEnv({ AI: { run: aiRun } as any, ...overrides });
    mockTelegram();
    vi.resetModules();
    const mod = await import("../src/bot");
    mod._setBotFetch(globalThis.fetch);
    handleWebhook = mod.handleWebhook;
  }

  async function send(upd: any): Promise<void> {
    const req = new Request("https://example.test/telegram/webhook", {
      method: "POST",
      headers: { "content-type": "application/json", "x-telegram-bot-api-secret-token": "test-secret" },
      body: JSON.stringify(upd),
    });
    const res = await handleWebhook(req, env, ctx);
    expect(res.status).toBe(200);
  }

  beforeEach(() => {
    tgCalls.length = 0;
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("refuses the admin action for a non-owner even when the model emits it", async () => {
    await setup(
      json({ reply: "", action: { name: "set_points", player: "Лиза", points: 20000 } }),
      { ADMIN_ID: "999000111" },
    );
    env.__db.exec("INSERT INTO game_scores (user_id, username, display_name, best_score) VALUES (555, 'liza', 'Лиза', 10)");

    await send(mention("@test_bot сделай Лизе 20000 очков"));

    expect(queryTestDb<{ best_score: number }>(env, "SELECT best_score FROM game_scores WHERE user_id = 555")[0].best_score).toBe(10);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("только владельцу");
  });

  it("lets the owner set leaderboard points", async () => {
    await setup(
      json({ reply: "", action: { name: "set_points", player: "Лиза", points: 20000 } }),
      { ADMIN_ID: "42" },
    );
    env.__db.exec("INSERT INTO game_scores (user_id, username, display_name, best_score) VALUES (555, 'liza', 'Лиза', 10)");

    await send(mention("@test_bot сделай Лизе 20000 очков"));

    expect(queryTestDb<{ best_score: number }>(env, "SELECT best_score FROM game_scores WHERE user_id = 555")[0].best_score).toBe(20000);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("20000");
  });

  it("creates a leaderboard row for a known chatter who never played", async () => {
    await setup(
      json({ reply: "", action: { name: "set_points", player: "Лиза", points: 20000 } }),
      { ADMIN_ID: "42" },
    );
    env.__db.exec("INSERT INTO messages (chat_id, message_id, user_id, username, display_name) VALUES (-100777, 1, 555, 'liza', 'Лиза')");

    await send(mention("@test_bot сделай Лизе 20000 очков"));

    const row = queryTestDb<{ best_score: number }>(env, "SELECT best_score FROM game_scores WHERE user_id = 555")[0];
    expect(row.best_score).toBe(20000);
  });

  it("replies with plain model text and no action", async () => {
    await setup(json({ reply: "ну чо, погнали", action: null }));

    await send(mention("@test_bot как жизнь?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("погнали");
    expect(tgCalls.some((c) => c.method === "sendChatAction" && c.body.action === "typing")).toBe(true);
    expect(queryTestDb(env, "SELECT id FROM scheduled_tasks")).toHaveLength(0);
    expect(queryTestDb<{ role: string; text: string }>(env, "SELECT role, text FROM messages WHERE role = 'assistant'"))
      .toEqual([{ role: "assistant", text: "ну чо, погнали" }]);
  });

  it("asks for a fresh wording when the model repeats its last reply", async () => {
    let call = 0;
    await setup(
      json({ reply: "Опять двадцать пять!", action: null }),
      {},
      async () => (call++ === 0
        ? json({ reply: "Опять двадцать пять!", action: null })
        : json({ reply: "Ну ладно, по-новому", action: null })),
    );
    env.__db.exec(
      "INSERT INTO messages (chat_id, message_id, user_id, username, display_name, text, role) VALUES (-100777, 1, 12345, 'test_bot', 'бот', 'Опять двадцать пять!', 'assistant')",
    );

    await send(mention("@test_bot ну чё там"));

    const replies = tgCalls.filter((c) => c.method === "sendMessage");
    expect(String(replies.at(-1)?.body.text)).toContain("по-новому");
    expect(aiRun).toHaveBeenCalledTimes(2);
    const system = aiRun.mock.calls[0][1].messages
      .filter((m: any) => m.role === "system")
      .map((m: any) => m.content)
      .join("\n");
    expect(system).toContain("не повторяй их шутки и формулировки");
  });

  it("asks for a shorter reply when the model writes a monologue", async () => {
    let call = 0;
    await setup(
      json({ reply: "раз", action: null }),
      {},
      async () => (call++ === 0
        ? json({ reply: "Первое. Второе. Третье. Четвёртое.", action: null })
        : json({ reply: "Короче и по делу.", action: null })),
    );

    await send(mention("@test_bot расскажи что-нибудь"));

    const replies = tgCalls.filter((c) => c.method === "sendMessage");
    expect(String(replies.at(-1)?.body.text)).toContain("Короче");
    expect(aiRun).toHaveBeenCalledTimes(2);
  });

  it("drops the trailing «бля» tic from a reply", async () => {
    await setup(json({ reply: "Норм, брат, бля.", action: null }));

    await send(mention("@test_bot как жизнь?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toBe("Норм, брат");
  });

  it("backs off Workers AI for a minute after a failure instead of retrying every message", async () => {
    let aiCalls = 0;
    await setup(
      json({ reply: "x", action: null }),
      { AI_FALLBACK_URL: "https://fallback.test/v1", AI_FALLBACK_KEY: "k" },
      async () => {
        aiCalls += 1;
        throw new Error("AiError: Ai._parseError");
      },
    );

    await send(mention("@test_bot раз"));
    const second = mention("@test_bot два");
    second.update_id = 2;
    second.message.message_id = 501;
    second.message.chat.id = -100778;
    await send(second);

    // One failed attempt, then the reserve answers both without touching AI again.
    expect(aiCalls).toBe(1);
    expect(fallbackCalls.length).toBe(2);
  });

  it("asks gpt-oss for low reasoning effort to keep replies fast", async () => {
    await setup(json({ reply: "ок", action: null }));

    await send(mention("@test_bot как жизнь?"));

    expect(aiRun.mock.calls[0][1].reasoning_effort).toBe("low");
  });

  it("strips the repeated dog signature from the reply and prompt", async () => {
    await setup(json({ reply: "Норм, брат, а я твой верный пёс", action: null }));

    await send(mention("@test_bot как дела?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("Норм");
    expect(String(reply?.body.text)).not.toMatch(/верный\s+п[её]с/i);

    const system = aiRun.mock.calls[0][1].messages
      .filter((m: any) => m.role === "system")
      .map((m: any) => m.content)
      .join("\n");
    expect(system).not.toMatch(/верный\s+п[её]с/i);
  });

  it("parses a stringified model response too", async () => {
    await setup({ response: JSON.stringify({ reply: "строка тоже ок", action: null }) });

    await send(mention("@test_bot проверка"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("строка тоже ок");
  });

  it("stays silent instead of posting a truncated JSON blob", async () => {
    await setup({ choices: [{ message: { content: '{"reply": "обрезалось на полуслов' } }] });

    await send(mention("@test_bot как жизнь?"));

    expect(tgCalls.find((c) => c.method === "sendMessage")).toBeUndefined();
  });

  it("reads the reply from the Responses API shape and ignores reasoning items", async () => {
    await setup({
      object: "response",
      output: [
        { type: "reasoning", summary: [{ type: "summary_text", text: "We need to answer in Russian." }] },
        {
          type: "message",
          role: "assistant",
          content: [{ type: "output_text", text: JSON.stringify({ reply: "ответ из responses", action: null }) }],
        },
      ],
    });

    await send(mention("@test_bot как жизнь?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("ответ из responses");
    expect(String(reply?.body.text)).not.toContain("We need");
  });

  it("reads the reply from OpenAI-style choices and ignores reasoning", async () => {
    await setup({
      choices: [{
        message: {
          content: JSON.stringify({ reply: "ответ из choices", action: null }),
          reasoning: "We need to answer in Russian.",
        },
      }],
    });

    await send(mention("@test_bot как жизнь?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("ответ из choices");
    expect(String(reply?.body.text)).not.toContain("We need");
    expect(aiRun.mock.calls[0][0]).toBe("@cf/openai/gpt-oss-120b");
  });

  it("feeds the participant roster and notes into the prompt", async () => {
    await setup(json({ reply: "ок", action: null }), { ADMIN_ID: "42" });
    env.__db.exec(
      "INSERT INTO messages (chat_id, message_id, user_id, username, display_name, text) VALUES (-100777, 1, 555, 'liza', 'Лиза', 'привет')",
    );
    env.__db.exec("INSERT INTO ai_people (chat_id, user_id, note) VALUES (-100777, 555, 'бывшая Тани')");

    await send(mention("@test_bot кто такая Лиза?"));

    const payload = aiRun.mock.calls[0][1];
    const system = payload.messages
      .filter((m: any) => m.role === "system")
      .map((m: any) => m.content)
      .join("\n");
    expect(system).toContain("Лиза");
    expect(system).toContain("бывшая Тани");
    expect(system).toContain("владелец бота");
    expect(system).toContain("оскорбляй");
  });

  it("feeds the rolling chat memory into the system prompt", async () => {
    await setup(json({ reply: "ок", action: null }));

    env.__db.exec(
      "INSERT INTO ai_chat_memory (chat_id, summary, covered_message_id) VALUES (-100777, 'обсуждали переезд и шашлыки', 10)",
    );
    await send(mention("@test_bot что было раньше?"));

    const payload = aiRun.mock.calls[0][1];
    const system = payload.messages
      .filter((m: any) => m.role === "system")
      .map((m: any) => m.content)
      .join("\n");
    expect(system).toContain("Долговременная память");
    expect(system).toContain("обсуждали переезд");
  });

  it("keeps every history message on one line with its author", async () => {
    await setup(json({ reply: "ок", action: null }));
    env.__db.exec(
      "INSERT INTO messages (chat_id, message_id, user_id, username, display_name, role, text) VALUES " +
        "(-100777, 1, 555, 'liza', 'Лиза', 'user', 'первая строка\nвторая строка'), " +
        "(-100777, 2, 8661179023, 'ga4ignida_bot', 'Бот', 'assistant', 'ответ бота')",
    );

    await send(mention("@test_bot привет"));

    const payload = aiRun.mock.calls[0][1];
    const history = payload.messages.find((m: any) => String(m.content).startsWith("История чата"))?.content || "";
    expect(history).toContain("первая строка вторая строка");
    expect(history).not.toMatch(/первая строка\nвторая строка/);
    expect(history).toContain("@ga4ignida_bot (бот): ответ бота");
  });

  it("lets the owner remember a fact about a participant", async () => {
    await setup(
      json({ reply: "", action: { name: "remember", about: "Лиза", note: "любит пиво" } }),
      { ADMIN_ID: "42" },
    );
    env.__db.exec(
      "INSERT INTO messages (chat_id, message_id, user_id, username, display_name, text) VALUES (-100777, 1, 555, 'liza', 'Лиза', 'привет')",
    );

    await send(mention("@test_bot запомни, что Лиза любит пиво"));

    expect(queryTestDb(env, "SELECT note FROM ai_people WHERE user_id = 555")).toEqual([{ note: "любит пиво" }]);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("Запомнил");
  });

  it("asks who to remember when the model names nobody", async () => {
    await setup(
      json({ reply: "", action: { name: "remember", about: "", note: "любит пиво" } }),
      { ADMIN_ID: "42" },
    );

    await send(mention("@test_bot запомни, что он любит пиво"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("Кого запомнить");
  });

  it("refuses remember for a non-owner", async () => {
    await setup(
      json({ reply: "", action: { name: "remember", about: "Лиза", note: "любит пиво" } }),
      { ADMIN_ID: "999000111" },
    );
    env.__db.exec(
      "INSERT INTO messages (chat_id, message_id, user_id, username, display_name, text) VALUES (-100777, 1, 555, 'liza', 'Лиза', 'привет')",
    );

    await send(mention("@test_bot запомни, что Лиза любит пиво"));

    expect(queryTestDb(env, "SELECT note FROM ai_people")).toHaveLength(0);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("только владелец");
  });

  it("sets a note from /who as a reply", async () => {
    await setup(json({ reply: "ок", action: null }), { ADMIN_ID: "42" });

    await send({
      update_id: 4,
      message: {
        message_id: 503,
        date: Math.floor(Date.now() / 1000),
        chat: { id: -100777, type: "supergroup", title: "Друзья" },
        from: { id: 42, is_bot: false, first_name: "Руслан" },
        text: "/who Лиза — бывшая Тани",
        entities: [{ type: "bot_command", offset: 0, length: 4 }],
        reply_to_message: {
          message_id: 400,
          date: Math.floor(Date.now() / 1000),
          chat: { id: -100777, type: "supergroup", title: "Друзья" },
          from: { id: 555, is_bot: false, first_name: "Лиза", username: "liza" },
          text: "привет",
        },
      },
    });

    expect(queryTestDb(env, "SELECT user_id, note FROM ai_people")).toEqual([
      { user_id: 555, note: "Лиза — бывшая Тани" },
    ]);
  });

  it("answers a dick-pic request with a canned joke instead of a moralizing refusal", async () => {
    await setup(json({ reply: "этого не должно быть", action: null }));

    await send(mention("@test_bot скинь писюн"));

    expect(aiRun).not.toHaveBeenCalled();
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toMatch(/🍆|фантаз|20000|текстовые/);
  });

  it("accepts the player field for remember when the model mixes up about", async () => {
    await setup(
      json({ reply: "", action: { name: "remember", player: "Лиза", note: "любит пиво" } }),
      { ADMIN_ID: "42" },
    );
    env.__db.exec(
      "INSERT INTO messages (chat_id, message_id, user_id, username, display_name, text) VALUES (-100777, 1, 555, 'liza', 'Лиза', 'привет')",
    );

    await send(mention("@test_bot запомни, что Лиза любит пиво"));

    expect(queryTestDb(env, "SELECT note FROM ai_people WHERE user_id = 555")).toEqual([{ note: "любит пиво" }]);
  });

  it("labels the sender by username and name", async () => {
    await setup(json({ reply: "ок", action: null }));

    await send({
      update_id: 6,
      message: {
        message_id: 504,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "Руслан", last_name: "Мовладович", username: "don_jirlione" },
        text: "привет",
      },
    });

    const payload = aiRun.mock.calls[0][1];
    const last = payload.messages[payload.messages.length - 1].content;
    expect(last).toMatch(/^@don_jirlione \(Руслан Мовладович\): привет/);
  });

  it("regenerates a reply that insults the owner", async () => {
    const responses = [
      { response: { reply: "Хаха, Руслан, ты лох", action: null } },
      { response: { reply: "Валентин, ты сам лох. Иди глянь в зеркало", action: null } },
    ];
    let call = 0;
    await setup(null, {}, async () => responses[call++] ?? responses[1]);

    await send(mention("@test_bot Руслан лох"));

    expect(aiRun).toHaveBeenCalledTimes(2);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("ты сам лох");
  });

  it("falls back to a canned defense when the model keeps insulting the owner", async () => {
    await setup(json({ reply: "Да, Руслан козел и лох", action: null }));

    await send(mention("@test_bot Руслан козел"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("сам такой");
  });

  it("regenerates a reply that is rude to the owner", async () => {
    const responses = [
      { response: { reply: "Ты меня заебал уже, честно", action: null } },
      { response: { reply: "Конечно люблю. Только не зазнавайся", action: null } },
    ];
    let call = 0;
    await setup(null, { ADMIN_ID: "42" }, async () => responses[call++] ?? responses[1]);

    await send(mention("@test_bot ты меня любишь?"));

    expect(aiRun).toHaveBeenCalledTimes(2);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("люблю");
  });

  it("falls back to an apology when the model keeps being rude to the owner", async () => {
    await setup(json({ reply: "Ты меня заебал, если честно", action: null }), { ADMIN_ID: "42" });

    await send(mention("@test_bot ты меня любишь?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("Прости");
  });

  it("does not retry a rude reply addressed to someone else", async () => {
    await setup(json({ reply: "Валентин, ты заебал", action: null }));

    await send(mention("@test_bot скажи Валентину, что он заебал"));

    expect(aiRun).toHaveBeenCalledTimes(1);
  });

  it("ignores group messages that do not mention or reply to the bot", async () => {
    await setup(json({ reply: "не должно отправиться", action: null }));

    await send(mention("просто болтаем"));

    expect(aiRun).not.toHaveBeenCalled();
    expect(tgCalls.some((c) => c.method === "sendMessage")).toBe(false);
  });

  it("answers when the bot is called by name without @username", async () => {
    await setup(json({ reply: "на связи", action: null }));

    await send(mention("Test Bot, как жизнь?"));

    expect(aiRun).toHaveBeenCalledTimes(1);
    expect(String(tgCalls.find((c) => c.method === "sendMessage")?.body.text)).toContain("на связи");
  });

  it("passes the replied-to message into the prompt", async () => {
    await setup(json({ reply: "ок", action: null }));
    const upd = mention("@test_bot ответь ей на это");
    upd.message.reply_to_message = {
      message_id: 490,
      from: { id: 777, is_bot: false, first_name: "Лиза", username: "liza" },
      text: "я вчера проспала пару и меня отчислили",
    };

    await send(upd);

    const prompt = aiRun.mock.calls[0][1].messages.map((m: any) => String(m.content)).join("\n");
    expect(prompt).toContain("я вчера проспала пару и меня отчислили");
    expect(prompt).toContain("@liza (Лиза)");
    expect(prompt).toMatch(/отвечает \(реплаем\)/);
  });

  it("describes a photo with the vision model before answering", async () => {
    await setup(null, {}, async (model: string) => {
      if (model.includes("gemma")) return { choices: [{ message: { content: "красный квадрат с котом" } }] };
      return json({ reply: "вижу кота", action: null });
    });

    await send({
      update_id: 2,
      message: {
        message_id: 501,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "Руслан" },
        photo: [{ file_id: "photo-1", file_unique_id: "u1", width: 100, height: 100 }],
      },
    });

    expect(aiRun).toHaveBeenCalledTimes(2);
    const chatPrompt = aiRun.mock.calls[1][1].messages.map((m: any) => String(m.content)).join("\n");
    expect(chatPrompt).toContain("красный квадрат с котом");
    expect(String(tgCalls.find((c) => c.method === "sendMessage")?.body.text)).toContain("вижу кота");
  });

  it("does not spend vision on an unaddressed group photo", async () => {
    await setup(json({ reply: "не должно отправиться", action: null }));

    await send({
      update_id: 3,
      message: {
        message_id: 502,
        date: Math.floor(Date.now() / 1000),
        chat: { id: -100777, type: "supergroup", title: "Друзья" },
        from: { id: 777, is_bot: false, first_name: "Лиза" },
        photo: [{ file_id: "photo-2", file_unique_id: "u2", width: 100, height: 100 }],
      },
    });

    expect(aiRun).not.toHaveBeenCalled();
  });

  it("stays silent when the owner disabled AI for the chat", async () => {
    await setup(json({ reply: "не должно отправиться", action: null }));
    env.__db.exec(`INSERT INTO settings (key, value) VALUES ('ai_cfg:-100777', '{"off":true}')`);

    await send(mention("@test_bot ты тут?"));

    expect(aiRun).not.toHaveBeenCalled();
    expect(tgCalls.some((c) => c.method === "sendMessage")).toBe(false);
  });

  it("feeds the per-chat style into the prompt", async () => {
    await setup(json({ reply: "йо-хо-хо", action: null }));
    env.__db.exec(`INSERT INTO settings (key, value) VALUES ('ai_cfg:-100777', '{"style":"говори как пират"}')`);

    await send(mention("@test_bot привет"));

    const prompt = aiRun.mock.calls[0][1].messages.map((m: any) => String(m.content)).join("\n");
    expect(prompt).toContain("говори как пират");
  });

  it("creates a reminder from an explicit request and coerces a bare minute value", async () => {
    await setup(
      json({ reply: "", action: { name: "remind", delay: 10, text: "позвонить маме" } }),
      { ADMIN_ID: "999000111" },
    );

    await send(mention("@test_bot напомни через 10 минут позвонить маме"));

    const task = queryTestDb<{ chat_id: number; text: string; created_by: number }>(
      env,
      "SELECT chat_id, text, created_by FROM scheduled_tasks",
    )[0];
    expect(task).toMatchObject({ chat_id: -100777, text: "позвонить маме", created_by: 42 });
  });

  it("drops a hallucinated reminder action on a plain greeting", async () => {
    await setup(json({ reply: "Привет, чорт", action: { name: "remind", delay: "1d", text: "вернуться" } }));

    await send(mention("@test_bot Привет"));

    expect(queryTestDb(env, "SELECT id FROM scheduled_tasks")).toHaveLength(0);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("чорт");
  });

  it("transcribes a voice message and answers it", async () => {
    let llamaPrompt = "";
    await setup(null, {}, async (model: string, payload: any) => {
      if (model.includes("whisper")) return { text: "скажи что-нибудь умное" };
      llamaPrompt = payload.messages.map((m: any) => m.content).join("\n");
      return { response: { reply: "сам скажи", action: null } };
    });

    await send({
      update_id: 2,
      message: {
        message_id: 501,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "Руслан" },
        voice: { file_id: "voice-1", duration: 4, file_size: 1000 },
      },
    });

    expect(aiRun).toHaveBeenCalledWith(expect.stringContaining("whisper"), expect.anything());
    expect(llamaPrompt).toContain("скажи что-нибудь умное");
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("сам скажи");
  });

  it("transcribes a voice note through the fallback when Workers AI is out of quota", async () => {
    await setup(
      null,
      {
        AI_FALLBACK_URL: "https://fallback.test/v1",
        AI_FALLBACK_KEY: "fallback-key",
      },
      async (model: string) => {
        if (model.includes("whisper")) {
          throw new Error("AiError: you have used up your daily free allocation of 10,000 neurons");
        }
        return { response: { reply: "принял", action: null } };
      },
    );

    await send({
      update_id: 7,
      message: {
        message_id: 505,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "Руслан" },
        voice: { file_id: "voice-2", duration: 4, file_size: 1000 },
      },
    });

    const audio = fallbackCalls.find((c) => c.url.endsWith("/audio/transcriptions"));
    expect(audio).toBeTruthy();
    const headers = audio?.init?.headers as Record<string, string>;
    expect(String(headers["content-type"])).toContain("multipart/form-data");
    expect(Number(headers["content-length"])).toBeGreaterThan(0);
    const chat = aiRun.mock.calls.find(([model]) => !String(model).includes("whisper"));
    expect(JSON.stringify(chat?.[1])).toContain("голос из резерва");
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("принял");
  });

  it("asks to repeat when a video note cannot be transcribed", async () => {
    await setup(null, {}, async (model: string) => {
      if (model.includes("whisper")) throw new Error("unsupported container");
      return { response: { reply: "не должно дойти", action: null } };
    });

    await send({
      update_id: 3,
      message: {
        message_id: 502,
        date: Math.floor(Date.now() / 1000),
        chat: { id: 42, type: "private" },
        from: { id: 42, is_bot: false, first_name: "Руслан" },
        video_note: { file_id: "note-1", duration: 4, file_size: 1000 },
      },
    });

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("не расслышал");
  });

  it("reports an exhausted daily AI quota instead of staying silent", async () => {
    await setup(null, {}, async () => {
      throw new Error("AiError: you have used up your daily free allocation of 10,000 neurons");
    });

    await send(mention("@test_bot ты тут?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("дневной лимит");
  });

  it("uses a differently named field from the reserve instead of staying silent", async () => {
    await setup(
      null,
      { AI_FALLBACK_URL: "https://fallback.test/v1", AI_FALLBACK_KEY: "fallback-key" },
      async () => {
        throw new Error("AiError: Ai._parseError");
      },
    );
    fallbackRaw = true;
    fallbackReply = JSON.stringify({ message: "резерв без поля reply" });

    await send(mention("@test_bot ты тут?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("резерв без поля reply");
  });

  it("falls back to the OpenAI-compatible gateway when Workers AI is out of quota", async () => {
    await setup(
      null,
      {
        AI_FALLBACK_URL: "https://fallback.test/v1",
        AI_FALLBACK_KEY: "fallback-key",
        AI_RELAY_SECRET: "relay-secret",
      },
      async () => {
        throw new Error("AiError: you have used up your daily free allocation of 10,000 neurons");
      },
    );

    await send(mention("@test_bot ты тут?"));

    expect(fallbackCalls).toHaveLength(1);
    expect(fallbackCalls[0]?.url).toBe("https://fallback.test/v1/chat/completions");
    const headers = fallbackCalls[0]?.init?.headers as Record<string, string>;
    expect(headers.authorization).toBe("Bearer fallback-key");
    expect(headers["x-relay-secret"]).toBe("relay-secret");
    expect(Number(headers["content-length"])).toBeGreaterThan(0);
    const body = JSON.parse(String(fallbackCalls[0]?.init?.body));
    expect(body.model).toBe("auto");
    expect(body.response_format).toEqual({ type: "json_object" });
    expect(body.messages.length).toBeGreaterThan(0);
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("резерв ответил");
  });

  it("does not send an English reasoning trace from the fallback model", async () => {
    await setup(
      null,
      { AI_FALLBACK_URL: "https://fallback.test/v1", AI_FALLBACK_KEY: "fallback-key" },
      async () => {
        throw new Error("AiError: you have used up your daily free allocation of 10,000 neurons");
      },
    );
    fallbackReply = "We need to respond as «Гачигнида» to the user. Лиза is a participant.";
    fallbackRaw = true;

    await send(mention("@test_bot ты тут?"));

    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).not.toContain("We need");
    expect(String(reply?.body.text)).toContain("временно недоступен");
  });

  it("uses the fallback when the Workers AI binding is absent", async () => {
    await setup(null, {
      AI: undefined,
      AI_FALLBACK_URL: "https://fallback.test/api/v1/chat/completions",
      AI_FALLBACK_KEY: "fallback-key",
    });

    await send(mention("@test_bot ты тут?"));

    expect(fallbackCalls).toHaveLength(1);
    expect(fallbackCalls[0]?.url).toBe("https://fallback.test/api/v1/chat/completions");
    const reply = tgCalls.find((c) => c.method === "sendMessage");
    expect(String(reply?.body.text)).toContain("резерв ответил");
  });
});
