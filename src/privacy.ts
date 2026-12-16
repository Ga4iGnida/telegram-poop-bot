import type { Env } from "./env";
import { all, first, run } from "./db/client";

/**
 * Bot-owned personal data only. Game tables are exported/deleted by the game
 * Worker privacy endpoints; payment ledger rows are retained for accounting.
 */
export async function exportBotUser(env: Env, userId: number): Promise<Record<string, unknown>> {
  const [messages, notes, tasks, memberships, messagesCount, notesCount, tasksCount, membershipsCount] = await Promise.all([
    all(env, "SELECT chat_id, message_id, text, role, created_at FROM messages WHERE user_id = ? ORDER BY created_at", userId),
    all(env, "SELECT chat_id, note, updated_at FROM ai_people WHERE user_id = ? ORDER BY chat_id", userId),
    all(env, "SELECT id, chat_id, text, run_at, status, created_at FROM scheduled_tasks WHERE created_by = ? ORDER BY id", userId),
    all(env, "SELECT chat_id, username, full_name, updated_at FROM chat_members WHERE user_id = ? ORDER BY chat_id", userId),
    first<{ n: number }>(env, "SELECT COUNT(*) AS n FROM messages WHERE user_id = ?", userId),
    first<{ n: number }>(env, "SELECT COUNT(*) AS n FROM ai_people WHERE user_id = ?", userId),
    first<{ n: number }>(env, "SELECT COUNT(*) AS n FROM scheduled_tasks WHERE created_by = ?", userId),
    first<{ n: number }>(env, "SELECT COUNT(*) AS n FROM chat_members WHERE user_id = ?", userId),
  ]);
  return {
    schema: "poop-bot-user-export-v1",
    generated_at: new Date().toISOString(),
    user_id: userId,
    counts: {
      messages: Number(messagesCount?.n) || 0,
      ai_notes: Number(notesCount?.n) || 0,
      scheduled_tasks: Number(tasksCount?.n) || 0,
      chat_memberships: Number(membershipsCount?.n) || 0,
    },
    messages,
    ai_notes: notes,
    scheduled_tasks: tasks,
    chat_memberships: memberships,
    retained: [
      "payment and refund ledger entries required for accounting and dispute resolution",
      "shared chat summaries are deleted when they cover your messages",
    ],
  };
}

export async function deleteBotUser(env: Env, userId: number): Promise<Record<string, number>> {
  const chats = await all<{ chat_id: number }>(
    env,
    "SELECT DISTINCT chat_id FROM messages WHERE user_id = ? UNION SELECT DISTINCT chat_id FROM ai_people WHERE user_id = ?",
    userId,
    userId,
  );
  const deleted = {
    messages: await run(env, "DELETE FROM messages WHERE user_id = ?", userId),
    ai_notes: await run(env, "DELETE FROM ai_people WHERE user_id = ?", userId),
    scheduled_tasks: await run(env, "DELETE FROM scheduled_tasks WHERE created_by = ?", userId),
    chat_memberships: await run(env, "DELETE FROM chat_members WHERE user_id = ?", userId),
    chat_summaries: 0,
  };
  // The shared summary is derived from the user's messages, so it goes too; the next
  // compaction rebuilds it from the remaining raw history (which is capped per chat).
  for (const row of chats) {
    deleted.chat_summaries += await run(env, "DELETE FROM ai_chat_memory WHERE chat_id = ?", Number(row.chat_id));
  }
  return deleted;
}
