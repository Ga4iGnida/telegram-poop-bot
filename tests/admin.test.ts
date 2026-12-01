import { beforeEach, describe, expect, it } from "vitest";
import { createTestEnv, type TestEnv } from "./helpers/d1";
import { handleAdminCallback, handleAdminInput } from "../src/bot/admin";
import { getOrCreateMetaProfile } from "../src/db/meta";
import { getGameOverrides, saveGameOverrides } from "../src/db/settings";
import { getRaidEvent } from "../src/db/raid";
import { setFlow } from "../src/bot/flow";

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

describe("admin menu", () => {
  let env: TestEnv;
  beforeEach(() => {
    env = createTestEnv({ ADMIN_ID: "42" });
  });

  it("adds tugriki instead of replacing the balance", async () => {
    await getOrCreateMetaProfile(env, 42);
    const { ctx } = makeCtx(env);
    await handleAdminCallback(ctx, "gadmin:metaadd:42:100");
    const profile = await getOrCreateMetaProfile(env, 42);
    expect(profile.tugriki).toBe(100);
    await handleAdminCallback(ctx, "gadmin:metaadd:42:-40");
    expect((await getOrCreateMetaProfile(env, 42)).tugriki).toBe(60);
  });

  it("edits a balance override through the input flow", async () => {
    const cb = makeCtx(env);
    await handleAdminCallback(cb.ctx, "gadmin:ed:balance:hero.max_hp");
    const input = makeCtx(env, "9999");
    expect(await handleAdminInput(input.ctx)).toBe(true);
    const ov = await getGameOverrides(env);
    expect(ov.hero.max_hp).toBe(9999);
  });

  it("accepts raw JSON overrides and keeps settings", async () => {
    await saveGameOverrides(env, { settings: { maintenance: true } });
    const cb = makeCtx(env);
    await handleAdminCallback(cb.ctx, "gadmin:ed:balance:json");
    const input = makeCtx(env, JSON.stringify({ hero: { max_hp: 7777 }, multipliers: { score: 2 } }));
    expect(await handleAdminInput(input.ctx)).toBe(true);
    const ov = await getGameOverrides(env);
    expect(ov.hero.max_hp).toBe(7777);
    expect(ov.multipliers.score).toBe(2);
    expect(ov.settings.maintenance).toBe(true);
  });

  it("resets overrides without losing settings", async () => {
    await saveGameOverrides(env, { hero: { max_hp: 9999 }, settings: { maintenance: true } });
    const { ctx } = makeCtx(env);
    await handleAdminCallback(ctx, "gadmin:balance_reset");
    const ov = await getGameOverrides(env);
    expect(ov.hero).toBeUndefined();
    expect(ov.settings.maintenance).toBe(true);
  });

  it("reports a missing player instead of silently doing nothing", async () => {
    await setFlow(env, 42, "gadmin_value", { spec: "pl:999999:best_score" });
    const input = makeCtx(env, "100");
    expect(await handleAdminInput(input.ctx)).toBe(true);
    expect(input.replies.join("\n")).toContain("не найден");
  });

  it("opens the player meta editor and applies a field", async () => {
    await getOrCreateMetaProfile(env, 42);
    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:plmeta:42");
    expect(panel.edits.join("\n")).toContain("Мета игрока");
    await handleAdminCallback(panel.ctx, "gadmin:ed:plmeta:42:tugriki");
    const input = makeCtx(env, "123");
    expect(await handleAdminInput(input.ctx)).toBe(true);
    expect((await getOrCreateMetaProfile(env, 42)).tugriki).toBe(123);
  });

  it("shows patch notes in settings", async () => {
    await saveGameOverrides(env, { settings: { patch_note_text: "новый патч" } });
    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:settings");
    expect(panel.edits.join("\n")).toContain("Патч-ноут");
    expect(panel.edits.join("\n")).toContain("новый патч");
  });

  it("shows standard and current values in balance", async () => {
    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:balance");
    expect(panel.edits.join("\n")).toContain("Стандарт → сейчас");
    const edit = makeCtx(env);
    await handleAdminCallback(edit.ctx, "gadmin:ed:balance:hero.max_hp");
    expect(edit.replies.join("\n")).toContain("Стандарт");
    expect(edit.replies.join("\n")).toContain("Сейчас");
  });

  it("archives the active raid event", async () => {
    const { ctx } = makeCtx(env);
    await handleAdminCallback(ctx, "gadmin:raid_archive");
    await handleAdminCallback(ctx, "gadmin:raid_archive_ok:sonya_syphilis");
    const ev = await getRaidEvent(env, "sonya_syphilis");
    expect(ev.status).toBe("archived");
  });
});
