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

/** Chats with enough unsummarized messages to run one compaction batch. */
export async function getBacklogChatIds(
  env: Env,
  keepRecent = 500,
  minMessages = 10,
  limit = 3,
): Promise<number[]> {
  const threshold = Math.max(1, Math.trunc(keepRecent)) + Math.max(1, Math.trunc(minMessages));
  const rows = await all<{ chat_id: number }>(
    env,
    `SELECT m.chat_id
     FROM messages m
     LEFT JOIN ai_chat_memory mem ON mem.chat_id = m.chat_id
     WHERE m.text IS NOT NULL AND m.text != ''
       AND m.message_id > COALESCE(mem.covered_message_id, 0)
     GROUP BY m.chat_id
     HAVING COUNT(*) >= ?
     ORDER BY MAX(m.message_id) DESC
     LIMIT ?`,
    threshold,
    Math.max(1, Math.min(10, Math.trunc(limit))),
  );
  return rows.map((row) => Number(row.chat_id));
}
