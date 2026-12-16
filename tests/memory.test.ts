import { afterEach, describe, expect, it, vi } from "vitest";
import { compactChatMemory, compactDueChats } from "../src/ai/memory";
import { createTestEnv, queryTestDb, type TestEnv } from "./helpers/d1";
import { saveMessage } from "../src/db/targets";

describe("AI chat memory compaction", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("summarizes old messages and keeps the recent tail out of the summary", async () => {
    const env: TestEnv = createTestEnv({
      AI_FALLBACK_URL: "https://fallback.test/v1",
      AI_FALLBACK_KEY: "fallback-key",
    });
    for (let i = 1; i <= 600; i += 1) {
      await saveMessage(env, 42, i, 7, "user", `сообщение ${i}`, "User");
    }
    const calls: Array<{ url: string; body: any }> = [];
    vi.stubGlobal("fetch", vi.fn(async (input: any, init?: RequestInit) => {
      calls.push({ url: String(input), body: JSON.parse(String(init?.body || "{}")) });
      return new Response(JSON.stringify({
        choices: [{ message: { content: "Память: участники обсуждали сообщения 1–100." } }],
      }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }));

    await compactChatMemory(env, 42);

    expect(calls).toHaveLength(1);
    expect(calls[0].url).toContain("/v1/chat/completions");
    expect(String(calls[0].body.messages[1].content)).toContain("сообщение 1");
    expect(String(calls[0].body.messages[1].content)).not.toContain("сообщение 400");
    expect(queryTestDb(env, "SELECT summary FROM ai_chat_memory WHERE chat_id = 42")[0]).toMatchObject({
      summary: "Память: участники обсуждали сообщения 1–100.",
    });
    expect(queryTestDb<{ covered_message_id: number }>(
      env,
      "SELECT covered_message_id FROM ai_chat_memory WHERE chat_id = 42",
    )[0]!.covered_message_id).toBeGreaterThan(0);
  });

  it("summarizes with Workers AI when the binding exists", async () => {
    const aiRun = vi.fn(async () => ({ response: "Память: чат про пары." }));
    const env: TestEnv = createTestEnv({ AI: { run: aiRun } as any });
    for (let i = 1; i <= 600; i += 1) {
      await saveMessage(env, 42, i, 7, "user", `сообщение ${i}`, "User");
    }
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    await compactChatMemory(env, 42);

    expect(aiRun).toHaveBeenCalledTimes(1);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(queryTestDb(env, "SELECT summary FROM ai_chat_memory WHERE chat_id = 42")[0]).toMatchObject({
      summary: "Память: чат про пары.",
    });
  });

  it("finds a backlog chat for the cron without a full table scan", async () => {
    const aiRun = vi.fn(async () => ({ response: "Память: крон." }));
    const env: TestEnv = createTestEnv({ AI: { run: aiRun } as any });
    for (let i = 1; i <= 600; i += 1) {
      await saveMessage(env, 42, i, 7, "user", `сообщение ${i}`, "User");
    }
    env.__db.exec("INSERT INTO chat_members (chat_id, user_id, username) VALUES (42, 7, 'user')");

    await compactDueChats(env);

    expect(queryTestDb(env, "SELECT summary FROM ai_chat_memory WHERE chat_id = 42")[0]).toMatchObject({
      summary: "Память: крон.",
    });
  });

  it("does not compact when there are only recent messages", async () => {
    const env = createTestEnv({
      AI_FALLBACK_URL: "https://fallback.test/v1",
      AI_FALLBACK_KEY: "fallback-key",
    });
    for (let i = 1; i <= 50; i += 1) {
      await saveMessage(env, 42, i, 7, "user", `сообщение ${i}`, "User");
    }
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    await compactChatMemory(env, 42);

    expect(fetchMock).not.toHaveBeenCalled();
    expect(queryTestDb(env, "SELECT chat_id FROM ai_chat_memory")).toHaveLength(0);
  });
});
