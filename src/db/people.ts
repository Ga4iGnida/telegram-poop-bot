import type { Env } from "../env";
import { all, first, run } from "./client";

export interface ChatPerson {
  user_id: number;
  display_name: string | null;
  username: string | null;
}

function norm(value: unknown): string {
  return String(value ?? "").trim().replace(/^@+/, "").toLowerCase();
}

/** Recently active authors of this chat, newest first, with their latest name. */
export async function getChatPeople(env: Env, chatId: number, limit = 20): Promise<ChatPerson[]> {
  const lim = Math.max(1, Math.min(50, Math.trunc(limit)));
  return all<ChatPerson>(
    env,
    "SELECT m.user_id, m.display_name, m.username, m.message_id AS last_id " +
      "FROM messages m JOIN (" +
      "  SELECT user_id, MAX(message_id) AS last_id FROM messages " +
      "  WHERE chat_id = ? AND user_id IS NOT NULL AND role = 'user' GROUP BY user_id" +
      ") t ON t.user_id = m.user_id AND t.last_id = m.message_id " +
      "WHERE m.chat_id = ? ORDER BY m.message_id DESC LIMIT ?",
    chatId,
    chatId,
    lim,
  );
}

export async function getPersonNotes(env: Env, chatId: number): Promise<Map<number, string>> {
  const rows = await all<{ user_id: number; note: string }>(
    env,
    "SELECT user_id, note FROM ai_people WHERE chat_id = ?",
    chatId,
  );
  return new Map(rows.map((r) => [Number(r.user_id), String(r.note)]));
}

export async function setPersonNote(env: Env, chatId: number, userId: number, note: string): Promise<void> {
  const clean = note.trim().slice(0, 500);
  if (!clean) return;
  await run(
    env,
    "INSERT INTO ai_people (chat_id, user_id, note, updated_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP) " +
      "ON CONFLICT(chat_id, user_id) DO UPDATE SET note = excluded.note, updated_at = CURRENT_TIMESTAMP",
    chatId,
    userId,
    clean,
  );
}

export async function getPersonNote(env: Env, chatId: number, userId: number): Promise<string | null> {
  const row = await first<{ note: string }>(
    env,
    "SELECT note FROM ai_people WHERE chat_id = ? AND user_id = ?",
    chatId,
    userId,
  );
  return row?.note ?? null;
}

/** Resolves "Лиза", "@liza" or a numeric id to a recent author of this chat. */
export async function findChatPerson(env: Env, chatId: number, query: string): Promise<ChatPerson | null> {
  const q = norm(query).slice(0, 64);
  if (!q) return null;
  const people = await getChatPeople(env, chatId, 50);
  const asId = Number(q);
  if (Number.isInteger(asId) && asId > 0) {
    const byId = people.find((p) => Number(p.user_id) === asId);
    if (byId) return byId;
  }
  return (
    people.find((p) => norm(p.username) === q || norm(p.display_name) === q) ??
    people.find((p) => norm(p.username).includes(q) || norm(p.display_name).includes(q)) ??
    null
  );
}
