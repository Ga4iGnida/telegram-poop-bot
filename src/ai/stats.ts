import type { Env } from "../env";
import { getJsonSetting, setJsonSetting } from "../db/settings";

export interface AiLatencyDay {
  /** Successful answers. */
  n: number;
  /** Total ms of successful answers. */
  ms: number;
  /** Slowest answer of the day. */
  max: number;
  /** Answers that produced nothing (rate limit, model error, quota). */
  fail: number;
}

const KEEP_DAYS = 30;
const EMPTY: AiLatencyDay = { n: 0, ms: 0, max: 0, fail: 0 };

/** Day bucket in UTC, e.g. 2026-12-16. */
function dayKey(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

/** Folds one AI answer into today's aggregate. Best effort: stats never break a reply. */
export async function recordAiLatency(env: Env, ms: number, ok: boolean): Promise<void> {
  const key = `ai_lat:${dayKey(Date.now())}`;
  const day = await getJsonSetting<AiLatencyDay>(env, key, EMPTY).catch(() => null);
  if (!day) return;
  const took = Math.max(0, Math.round(ms));
  const next: AiLatencyDay = ok
    ? { n: day.n + 1, ms: day.ms + took, max: Math.max(day.max, took), fail: day.fail }
    : { ...day, fail: day.fail + 1 };
  await setJsonSetting(env, key, next).catch(() => undefined);
}

/** Days with any data in the window, newest first. */
export async function readAiLatency(env: Env, days = 7): Promise<Array<{ day: string } & AiLatencyDay>> {
  const out: Array<{ day: string } & AiLatencyDay> = [];
  for (let i = 0; i < days; i += 1) {
    const day = dayKey(Date.now() - i * 86_400_000);
    const value = await getJsonSetting<AiLatencyDay>(env, `ai_lat:${day}`, EMPTY).catch(() => null);
    if (value && (value.n || value.fail)) out.push({ day, ...value });
  }
  return out;
}

/** Drops aggregates older than the retention window; runs from the hourly cron. */
export async function pruneAiLatency(env: Env, now: number): Promise<void> {
  const cutoff = dayKey((now - KEEP_DAYS * 86_400) * 1000);
  await env.DB.prepare("DELETE FROM settings WHERE key LIKE 'ai_lat:%' AND key < ?")
    .bind(`ai_lat:${cutoff}`)
    .run();
}
