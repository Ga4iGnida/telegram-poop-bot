import type { Env } from "../env";
import { all, first, run } from "./client";
import type { ChatMessageRow } from "./targets";

export interface ChatMemory {
  summary: string;
  coveredMessageId: number;
}

export interface CompactionBatch {
  messages: ChatMessageRow[];
  lastMessageId: number;
}

export async function getChatMemory(env: Env, chatId: number): Promise<ChatMemory | null> {
  const row = await first<{ summary: string; covered_message_id: number }>(
    env,
    "SELECT summary, covered_message_id FROM ai_chat_memory WHERE chat_id = ?",
    chatId,
  );
  if (!row?.summary?.trim()) return null;
  return { summary: row.summary.trim(), coveredMessageId: Number(row.covered_message_id) || 0 };
}

export async function deleteChatMemory(env: Env, chatId: number): Promise<number> {
  return run(env, "DELETE FROM ai_chat_memory WHERE chat_id = ?", chatId);
}

export async function saveChatMemory(
  env: Env,
  chatId: number,
  summary: string,
  coveredMessageId: number,
): Promise<void> {
  const clean = summary.trim().slice(0, 6000);
  if (!clean) return;
  await run(
    env,
    `INSERT INTO ai_chat_memory (chat_id, summary, covered_message_id, updated_at)
     VALUES (?, ?, ?, CURRENT_TIMESTAMP)
     ON CONFLICT(chat_id) DO UPDATE SET
       summary = excluded.summary,
       covered_message_id = excluded.covered_message_id,
       updated_at = CURRENT_TIMESTAMP
     WHERE excluded.covered_message_id > ai_chat_memory.covered_message_id`,
    chatId,
    clean,
    coveredMessageId,
  );
}

/**
 * Messages old enough to compact, while keeping the newest `keepRecent` messages
 * untouched for the live context window.
 */
export async function getCompactionBatch(
  env: Env,
  chatId: number,
  coveredMessageId: number,
  keepRecent = 500,
  maxMessages = 40,
  charBudget = 4000,
  minMessages = 10,
): Promise<CompactionBatch | null> {
  const keep = Math.max(1, Math.min(1000, Math.trunc(keepRecent)));
  const limit = Math.max(1, Math.min(400, Math.trunc(maxMessages)));
  const cutoff = await first<{ message_id: number }>(
    env,
    `SELECT message_id FROM messages
     WHERE chat_id = ? AND message_id > ? AND text IS NOT NULL AND text != ''
     ORDER BY message_id DESC LIMIT 1 OFFSET ?`,
    chatId,
    coveredMessageId,
    keep,
  );
  if (!cutoff) return null;

  const rows = await all<ChatMessageRow>(
    env,
    `SELECT message_id, user_id, username, display_name, text, role, created_at
     FROM messages
     WHERE chat_id = ? AND message_id > ? AND message_id <= ?
       AND text IS NOT NULL AND text != ''
     ORDER BY message_id ASC LIMIT ?`,
    chatId,
    coveredMessageId,
    Number(cutoff.message_id),
    limit,
  );
  if (rows.length < Math.max(1, Math.trunc(minMessages))) return null;

  let total = 0;
  const kept: ChatMessageRow[] = [];
  for (const row of rows) {
    const len = (row.text?.length ?? 0) + 48;
    if (kept.length && total + len > charBudget) break;
    total += len;
    kept.push(row);
  }
  if (!kept.length) return null;
  return { messages: kept, lastMessageId: kept[kept.length - 1]!.message_id };
}

/**
 * Chats with enough unsummarized messages to run one compaction batch.
 * Bounded on purpose: a full scan of `messages` here once burned the whole
 * D1 free-tier daily row-read limit, so each candidate chat reads at most
 * `threshold` index rows and the candidate list comes from small tables.
 */
export async function getBacklogChatIds(
  env: Env,
  keepRecent = 500,
  minMessages = 10,
  limit = 3,
): Promise<number[]> {
  const threshold = Math.max(1, Math.trunc(keepRecent)) + Math.max(1, Math.trunc(minMessages));
  const max = Math.max(1, Math.min(10, Math.trunc(limit)));
  const chats = await all<{ chat_id: number }>(
    env,
    `SELECT DISTINCT chat_id FROM chat_members
     UNION SELECT chat_id FROM ai_chat_memory`,
  );
  const out: number[] = [];
  for (const row of chats) {
    const chatId = Number(row.chat_id);
    if (!chatId) continue;
    const mem = await first<{ covered_message_id: number }>(
      env,
      "SELECT covered_message_id FROM ai_chat_memory WHERE chat_id = ?",
      chatId,
    );
    const backlog = await first<{ n: number }>(
      env,
      `SELECT COUNT(*) AS n FROM (
         SELECT 1 FROM messages
         WHERE chat_id = ? AND message_id > ? AND text IS NOT NULL AND text != ''
         LIMIT ?
       )`,
      chatId,
      Number(mem?.covered_message_id ?? 0),
      threshold,
    );
    if (Number(backlog?.n ?? 0) < threshold) continue;
    out.push(chatId);
    if (out.length >= max) break;
  }
  return out;
}
