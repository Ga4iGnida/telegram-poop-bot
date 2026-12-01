import type { Env } from "../env";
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
