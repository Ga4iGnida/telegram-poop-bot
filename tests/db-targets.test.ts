import { afterEach, describe, expect, it, vi } from "vitest";
import { createTestEnv } from "./helpers/d1";
import { getDmBlockedUids, markDmReachable, setDmBlockedUids } from "../src/db/targets";

describe("markDmReachable", () => {
  afterEach(() => vi.useRealTimers());

  it("clears a blocked uid at most once per recheck window", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-17T00:00:00Z"));
    const env = createTestEnv();
    const uid = 4242;
    await setDmBlockedUids(env, new Set([uid]));

    await markDmReachable(env, uid);
    expect((await getDmBlockedUids(env)).has(uid)).toBe(false);

    await setDmBlockedUids(env, new Set([uid]));
    await markDmReachable(env, uid); // throttled: no D1 read, stays blocked
    expect((await getDmBlockedUids(env)).has(uid)).toBe(true);

    vi.setSystemTime(new Date("2026-12-17T00:11:00Z"));
    await markDmReachable(env, uid);
    expect((await getDmBlockedUids(env)).has(uid)).toBe(false);
  });
});
