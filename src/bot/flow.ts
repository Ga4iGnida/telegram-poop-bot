import type { Env } from "../env";
import { run } from "../db/client";
import { getJsonSetting, setJsonSetting, deleteSetting } from "../db/settings";

export interface Flow {
  state: string;
  data: Record<string, any>;
  ts: number;
}

const TTL_SEC = 3600;

export async function getFlow(env: Env, userId: number): Promise<Flow | null> {
  const f = await getJsonSetting<Flow | null>(env, `flow:${userId}`, null);
  if (!f || !f.state) return null;
  if (Math.floor(Date.now() / 1000) - Number(f.ts || 0) > TTL_SEC) {
    await deleteSetting(env, `flow:${userId}`);
    return null;
  }
  return f;
}

export async function setFlow(env: Env, userId: number, state: string, data: Record<string, any> = {}): Promise<void> {
  await setJsonSetting(env, `flow:${userId}`, { state, data, ts: Math.floor(Date.now() / 1000) });
}

export async function clearFlow(env: Env, userId: number): Promise<void> {
  await deleteSetting(env, `flow:${userId}`);
}

/** Drops abandoned flows; getFlow only cleans them when the same user comes back. */
export async function pruneExpiredFlows(env: Env, now: number): Promise<void> {
  await run(
    env,
    `DELETE FROM settings
     WHERE key LIKE 'flow:%'
       AND COALESCE(CAST(json_extract(CASE WHEN json_valid(value) THEN value ELSE '{}' END, '$.ts') AS INTEGER), 0) < ?`,
    now - TTL_SEC,
  );
}
