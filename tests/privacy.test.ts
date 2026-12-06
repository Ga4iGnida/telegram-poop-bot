import { describe, expect, it } from "vitest";
import { createTestEnv, queryTestDb } from "./helpers/d1";
import { deleteBotUser, exportBotUser } from "../src/privacy";

describe("bot privacy export/delete", () => {
  it("exports only the requesting user's bot data", async () => {
    const env = createTestEnv();
    env.__db.prepare("INSERT INTO messages (chat_id, message_id, user_id, username, text, role) VALUES (?, ?, ?, ?, ?, ?)").run(10, 1, 42, "u", "hello", "user");
    env.__db.prepare("INSERT INTO messages (chat_id, message_id, user_id, username, text, role) VALUES (?, ?, ?, ?, ?, ?)").run(10, 2, 43, "v", "other", "user");
    env.__db.prepare("INSERT INTO ai_people (chat_id, user_id, note) VALUES (?, ?, ?)").run(10, 42, "note");
    env.__db.prepare("INSERT INTO scheduled_tasks (chat_id, text, run_at, created_by, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)").run(10, "task", 1, 42, 1);
    env.__db.prepare("INSERT INTO chat_members (chat_id, user_id, username) VALUES (?, ?, ?)").run(10, 42, "u");

    const data = await exportBotUser(env, 42) as any;
    expect(data.counts).toMatchObject({ messages: 1, ai_notes: 1, scheduled_tasks: 1, chat_memberships: 1 });
    expect(data.messages).toHaveLength(1);
    expect(data.messages[0].text).toBe("hello");
  });

  it("deletes the user's messages, notes, tasks, memberships and affected chat memory", async () => {
    const env = createTestEnv();
    env.__db.prepare("INSERT INTO messages (chat_id, message_id, user_id, username, text, role) VALUES (?, ?, ?, ?, ?, ?)").run(10, 1, 42, "u", "hello", "user");
    env.__db.prepare("INSERT INTO messages (chat_id, message_id, user_id, username, text, role) VALUES (?, ?, ?, ?, ?, ?)").run(10, 2, 43, "v", "other", "user");
    env.__db.prepare("INSERT INTO ai_people (chat_id, user_id, note) VALUES (?, ?, ?)").run(10, 42, "note");
    env.__db.prepare("INSERT INTO ai_chat_memory (chat_id, summary, covered_message_id) VALUES (?, ?, ?)").run(10, "summary", 2);
    env.__db.prepare("INSERT INTO scheduled_tasks (chat_id, text, run_at, created_by, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)").run(10, "task", 1, 42, 1);
    env.__db.prepare("INSERT INTO chat_members (chat_id, user_id, username) VALUES (?, ?, ?)").run(10, 42, "u");

    const result = await deleteBotUser(env, 42);
    expect(result).toMatchObject({ messages: 1, ai_notes: 1, scheduled_tasks: 1, chat_memberships: 1, chat_summaries: 1 });
    expect(queryTestDb(env, "SELECT * FROM messages WHERE user_id = 42")).toHaveLength(0);
    expect(queryTestDb(env, "SELECT * FROM messages WHERE user_id = 43")).toHaveLength(1);
    expect(queryTestDb(env, "SELECT * FROM ai_chat_memory WHERE chat_id = 10")).toHaveLength(0);
  });
});
