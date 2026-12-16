import type { Env } from "../env";
import { all, nowSec, run } from "./client";

export interface ScheduledTask {
  id: number;
  chat_id: number;
  thread_id: number | null;
  text: string;
  run_at: number;
  created_by: number;
  attempts: number;
}

export const MAX_PENDING_PER_CHAT = 20;

export async function createScheduledTask(
  env: Env,
  task: { chatId: number | string; threadId?: number | null; text: string; runAt: number; createdBy: number },
): Promise<boolean> {
  // Single statement: the cap check and the insert cannot race.
  const inserted = await run(
    env,
    `INSERT INTO scheduled_tasks (chat_id, thread_id, text, run_at, created_by, created_at)
     SELECT ?, ?, ?, ?, ?, ?
     WHERE (SELECT COUNT(*) FROM scheduled_tasks WHERE chat_id = ? AND status = 'pending') < ?`,
    task.chatId,
    task.threadId ?? null,
    task.text.slice(0, 3500),
    task.runAt,
    task.createdBy,
    nowSec(),
    task.chatId,
    MAX_PENDING_PER_CHAT,
  );
  return inserted > 0;
}

export async function dueScheduledTasks(env: Env, now: number, limit = 20): Promise<ScheduledTask[]> {
  return all<ScheduledTask>(
    env,
    "SELECT id, chat_id, thread_id, text, run_at, created_by, attempts FROM scheduled_tasks " +
      "WHERE status = 'pending' AND run_at <= ? ORDER BY run_at LIMIT ?",
    now,
    limit,
  );
}

export async function markScheduledTaskSent(env: Env, id: number): Promise<void> {
  await run(env, "UPDATE scheduled_tasks SET status = 'sent', attempts = attempts + 1 WHERE id = ?", id);
}

export async function markScheduledTaskAttempt(env: Env, id: number, failed: boolean): Promise<void> {
  await run(
    env,
    "UPDATE scheduled_tasks SET attempts = attempts + 1, status = ? WHERE id = ?",
    failed ? "failed" : "pending",
    id,
  );
}

export async function listScheduledTasks(env: Env, createdBy: number, limit = 20): Promise<ScheduledTask[]> {
  return all<ScheduledTask>(
    env,
    "SELECT id, chat_id, thread_id, text, run_at, created_by, attempts FROM scheduled_tasks " +
      "WHERE created_by = ? AND status = 'pending' ORDER BY run_at LIMIT ?",
    createdBy,
    limit,
  );
}

export async function deleteScheduledTask(env: Env, id: number, createdBy: number): Promise<boolean> {
  return (await run(env, "DELETE FROM scheduled_tasks WHERE id = ? AND created_by = ? AND status = 'pending'", id, createdBy)) > 0;
}

export async function pruneScheduledTasks(env: Env, olderThanSec: number): Promise<void> {
  await run(env, "DELETE FROM scheduled_tasks WHERE status != 'pending' AND created_at < ?", olderThanSec);
}
