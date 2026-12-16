import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv } from "./helpers/d1";
import { alertAdmin } from "../src/lib/alert";

const calls: Array<{ url: string; body: any }> = [];

function mockTelegram(): void {
  calls.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (input: any, init?: RequestInit) => {
    calls.push({ url: String(input), body: JSON.parse(String(init?.body || "{}")) });
    return new Response(JSON.stringify({ ok: true, result: {} }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }));
}

describe("alertAdmin", () => {
  beforeEach(() => {
    mockTelegram();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("messages the owner once and throttles the next alert", async () => {
    const env = createTestEnv({ ADMIN_ID: "42" });

    await alertAdmin(env, "boom");
    await alertAdmin(env, "boom again");

    const sent = calls.filter((c) => c.url.endsWith("/sendMessage"));
    expect(sent).toHaveLength(1);
    expect(String(sent[0]!.body.text)).toContain("boom");
    expect(Number(sent[0]!.body.chat_id)).toBe(42);
  });

  it("does nothing without an owner id", async () => {
    const env = createTestEnv({ ADMIN_ID: "" });

    await alertAdmin(env, "boom");

    expect(calls).toHaveLength(0);
  });
});
