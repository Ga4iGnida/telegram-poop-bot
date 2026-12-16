import { describe, expect, it } from "vitest";
import { createTestEnv } from "./helpers/d1";
import { pruneAiLatency, readAiLatency, recordAiLatency } from "../src/ai/stats";

describe("AI latency stats", () => {
  it("aggregates answers per day", async () => {
    const env = createTestEnv();

    await recordAiLatency(env, 1200, true);
    await recordAiLatency(env, 800, true);
    await recordAiLatency(env, 5000, false);

    const [today] = await readAiLatency(env, 1);
    expect(today?.n).toBe(2);
    expect(today?.ms).toBe(2000);
    expect(today?.max).toBe(1200);
    expect(today?.fail).toBe(1);
  });

  it("prunes aggregates older than the retention window", async () => {
    const env = createTestEnv();
    await recordAiLatency(env, 100, true);

    await pruneAiLatency(env, Math.floor(Date.now() / 1000) + 31 * 86_400);

    expect(await readAiLatency(env, 7)).toEqual([]);
  });
});
