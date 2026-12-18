import { createHash, createHmac } from "node:crypto";
import { describe, expect, it } from "vitest";
import { signGameToken, verifyGameToken } from "../src/lib/token";
import { redactSecrets } from "../src/lib/telegram";
import { clip } from "../src/lib/text";
import { buildGameConfig } from "../src/game/config";

const BOT_TOKEN = "123456:TEST_TOKEN";

const hasLoneSurrogate = (s: string) =>
  [...s].some((ch) => ch.length === 1 && ch.charCodeAt(0) >= 0xd800 && ch.charCodeAt(0) <= 0xdfff);

describe("redactSecrets", () => {
  it("keeps the bot token out of logged errors", () => {
    const err = new Error("request to https://api.telegram.org/bot123456:AAHfoo_bar-baz0123456789012345678/getMe failed");
    expect(redactSecrets(err)).toBe("Error: request to https://api.telegram.org/bot<redacted>/getMe failed");
    expect(redactSecrets("plain text stays")).toBe("plain text stays");
  });
});

describe("clip", () => {  it("never splits an emoji into a lone surrogate", () => {
    // The real leaderboard name that broke the players screen.
    const name = "𝕾𝖋_𝕾𝖔𝖗𝖈𝖎𝖊𝖗𝖊";
    expect(hasLoneSurrogate(name.slice(0, 20))).toBe(true);
    expect(hasLoneSurrogate(clip(name, 20))).toBe(false);
    expect(clip("🩰", 20)).toBe("🩰");
    expect(clip("Кристиша🤍", 20)).toBe("Кристиша🤍");
    expect(clip("abcdef", 3)).toBe("abc");
  });
});

describe("game token", () => {
  it("round-trips payload", async () => {
    const token = await signGameToken({ uid: 42, un: "user", fn: "User" }, BOT_TOKEN);
    const payload = await verifyGameToken(token, BOT_TOKEN);
    expect(payload?.uid).toBe(42);
    expect(payload?.un).toBe("user");
  });

  it("rejects tampering and wrong key", async () => {
    const token = await signGameToken({ uid: 42 }, BOT_TOKEN);
    const replacement = token.endsWith("0") ? "1" : "0";
    expect(await verifyGameToken(token.slice(0, -1) + replacement, BOT_TOKEN)).toBeNull();
    expect(await verifyGameToken(token, "another:token")).toBeNull();
  });

  it("matches the legacy Python signature", async () => {
    // Python: hmac(sha256("tanya-exes-90s:" + BOT_TOKEN), b64).hexdigest()[:32]
    const token = await signGameToken({ uid: 7, un: "x", fn: "X" }, BOT_TOKEN);
    const [b64, sig] = token.split(".");
    const key = createHash("sha256").update(`tanya-exes-90s:${BOT_TOKEN}`).digest();
    const expected = createHmac("sha256", key).update(b64).digest("hex").slice(0, 32);
    expect(sig).toBe(expected);
  });
});

describe("game config", () => {
  it("ships the full static payload and injects the active raid", () => {
    const cfg = buildGameConfig({}, "sonya_syphilis");
    expect(cfg.hero.id).toBe("tanya");
    expect(Object.keys(cfg.cards).length).toBeGreaterThan(50);
    expect(cfg.raid_event?.id).toBe("sonya_syphilis");
    expect(cfg.meta_config.skill_tree).toBeTruthy();
  });

  it("applies admin overrides", () => {
    const cfg = buildGameConfig({ hero: { max_hp: 9999 }, multipliers: { score: 2 } }, "sonya_syphilis");
    expect(cfg.hero.max_hp).toBe(9999);
    expect(cfg.multipliers.score).toBe(2);
  });
});
