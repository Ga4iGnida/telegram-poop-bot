import { beforeEach, describe, expect, it } from "vitest";
import { createTestEnv, type TestEnv } from "./helpers/d1";
import { handleAdminCallback, handleAdminInput } from "../src/bot/admin";
import { getOrCreateMetaProfile } from "../src/db/meta";
import { baseGameConfig } from "../src/game/config";

function makeCtx(env: TestEnv, text?: string) {
  const replies: string[] = [];
  const edits: string[] = [];
  const ctx: any = {
    env,
    from: { id: Number(env.ADMIN_ID), is_bot: false, first_name: "Admin" },
    chat: { id: Number(env.ADMIN_ID), type: "private" },
    callbackQuery: { message: { message_id: 1 } },
    message: text === undefined ? undefined : { text },
    reply: async (value: string) => {
      replies.push(String(value));
      return { message_id: 1, chat: { id: 1 }, date: 0, text: String(value) };
    },
    editMessageText: async (value: string) => {
      edits.push(String(value));
      return true;
    },
    answerCallbackQuery: async () => true,
  };
  return { ctx, replies, edits };
}

function nonDefaultFrame(): string {
  const frames = (baseGameConfig() as any).meta_config?.cosmetics?.frames || [];
  const item = frames.find((x: any) => String(x.id) !== "frame_default" && !x.event_top);
  return String(item?.id || "frame_biysk");
}

describe("admin content tools", () => {
  let env: TestEnv;
  beforeEach(() => {
    env = createTestEnv({ ADMIN_ID: "42" });
  });

  it("finds a player by Telegram ID from the players screen", async () => {
    await getOrCreateMetaProfile(env, 43);
    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:find_player");
    const input = makeCtx(env, "43");
    expect(await handleAdminInput(input.ctx)).toBe(true);
    expect(input.edits.join("\n")).toContain("Игрок 43");
  });

  it("gives cases to every existing profile", async () => {
    await getOrCreateMetaProfile(env, 42);
    await getOrCreateMetaProfile(env, 43);
    const { ctx } = makeCtx(env);
    await handleAdminCallback(ctx, "gadmin:cases_all:5");
    await handleAdminCallback(ctx, "gadmin:cases_all_ok:5");
    expect((await getOrCreateMetaProfile(env, 42)).stats.free_standard_cases).toBe(5);
    expect((await getOrCreateMetaProfile(env, 43)).stats.free_standard_cases).toBe(5);
  });

  it("accepts a custom case amount from the input flow", async () => {
    await getOrCreateMetaProfile(env, 42);
    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:ed:cases_all");
    const input = makeCtx(env, "12");
    expect(await handleAdminInput(input.ctx)).toBe(true);
    expect(input.edits.join("\n")).toContain("12");
    const confirm = makeCtx(env);
    await handleAdminCallback(confirm.ctx, "gadmin:cases_all_ok:12");
    expect((await getOrCreateMetaProfile(env, 42)).stats.free_standard_cases).toBe(12);
  });

  it("toggles a cosmetic for one player and protects defaults", async () => {
    await getOrCreateMetaProfile(env, 42);
    const cid = nonDefaultFrame();
    const { ctx, replies } = makeCtx(env);
    await handleAdminCallback(ctx, `gadmin:cost:42:${cid}`);
    expect((await getOrCreateMetaProfile(env, 42)).owned_cosmetics).toContain(cid);
    await handleAdminCallback(ctx, `gadmin:cost:42:${cid}`);
    expect((await getOrCreateMetaProfile(env, 42)).owned_cosmetics).not.toContain(cid);
    await handleAdminCallback(ctx, "gadmin:cost:42:frame_default");
    expect((await getOrCreateMetaProfile(env, 42)).owned_cosmetics).toContain("frame_default");
    expect(replies.join("\n")).toContain("Базовый");
  });

  it("sets all cosmetics and resets to the base set", async () => {
    await getOrCreateMetaProfile(env, 42);
    const { ctx } = makeCtx(env);
    await handleAdminCallback(ctx, "gadmin:cosall_ok:42:all");
    expect((await getOrCreateMetaProfile(env, 42)).owned_cosmetics.length).toBeGreaterThan(4);
    await handleAdminCallback(ctx, "gadmin:cosall_ok:42:defaults");
    expect((await getOrCreateMetaProfile(env, 42)).owned_cosmetics.sort()).toEqual(
      ["back_default", "frame_default", "title_default", "vfx_default"],
    );
  });

  it("opens Act I/II and hardmode progression", async () => {
    await getOrCreateMetaProfile(env, 42);
    const { ctx } = makeCtx(env);
    await handleAdminCallback(ctx, "gadmin:progt:42:act1");
    expect((await getOrCreateMetaProfile(env, 42)).story_cleared_tanya).toBe(true);
    await handleAdminCallback(ctx, "gadmin:progt:42:act2");
    expect((await getOrCreateMetaProfile(env, 42)).stats.act2_cleared).toBe(1);
    await handleAdminCallback(ctx, "gadmin:proge:42:hardmode_tier");
    const maxTier = Number(((baseGameConfig() as any).hardmode || {}).max_tier ?? 10);
    const input = makeCtx(env, String(maxTier));
    expect(await handleAdminInput(input.ctx)).toBe(true);
    const profile = await getOrCreateMetaProfile(env, 42);
    expect(profile.stats.hardmode_best_tier).toBe(maxTier);
    expect(profile.stats.hardmode_cleared).toContain(maxTier);
  });

  it("has a readable content panel and an all-content shortcut", async () => {
    await getOrCreateMetaProfile(env, 42);
    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:prog:42");
    expect(panel.edits.join("\n")).toContain("Акт I");
    expect(panel.edits.join("\n")).toContain("Ивенты");
    const confirm = makeCtx(env);
    await handleAdminCallback(confirm.ctx, "gadmin:progall:42");
    await handleAdminCallback(confirm.ctx, "gadmin:progall_ok:42");
    const profile = await getOrCreateMetaProfile(env, 42);
    expect(profile.story_cleared_tanya).toBe(true);
    expect(profile.unlocked_heroes.length).toBe(6);
    expect(profile.stats.hardmode_best_tier).toBe(Number(((baseGameConfig() as any).hardmode || {}).max_tier ?? 10));
    expect(profile.owned_cosmetics.length).toBeGreaterThan(10);
  });
});
