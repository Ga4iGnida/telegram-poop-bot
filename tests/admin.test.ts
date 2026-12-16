import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestEnv, queryTestDb, type TestEnv } from "./helpers/d1";
import { handleAdminCallback, handleAdminInput } from "../src/bot/admin";
import { getOrCreateMetaProfile } from "../src/db/meta";
import { getGameOverrides, saveGameOverrides } from "../src/db/settings";
import { getActiveEventId, getRaidEvent } from "../src/db/raid";
import { setFlow } from "../src/bot/flow";
import { recordPaymentEvent } from "../src/db/payment_events";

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
  afterEach(() => {
    vi.unstubAllGlobals();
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

  it("rejects a non-numeric score instead of zeroing it", async () => {
    env.__db.exec("INSERT INTO game_scores (user_id, username, display_name, best_score) VALUES (42, 'admin', 'Admin', 500)");
    await setFlow(env, 42, "gadmin_value", { spec: "pl:42:best_score" });
    const input = makeCtx(env, "abc");
    expect(await handleAdminInput(input.ctx)).toBe(true);
    expect(input.replies.join("\n")).toContain("Нужно число");
    expect(queryTestDb<{ best_score: number }>(env, "SELECT best_score FROM game_scores WHERE user_id = 42")[0]!.best_score).toBe(500);
  });

  it("ignores an unknown raid event id", async () => {
    const before = await getActiveEventId(env);
    const { ctx } = makeCtx(env);
    await handleAdminCallback(ctx, "gadmin:raid_set:totally_fake");
    expect(await getActiveEventId(env)).toBe(before);
  });

  it("lists payment events and retries delivery from the screen", async () => {
    env = createTestEnv({ ADMIN_ID: "42", PAYMENTS_WEBHOOK_SECRET: "pay-secret" });
    await recordPaymentEvent(env, {
      id: "sp:test-charge",
      updateId: "1",
      kind: "successful_payment",
      payload: { order_id: "o1", charge_id: "c1", total_amount: 30, currency: "XTR" },
    });
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "content-type": "application/json" },
    })));

    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:payments");
    expect(panel.edits.join("\n")).toContain("sp:test-charge");

    await handleAdminCallback(panel.ctx, "gadmin:payretry:1");
    expect(queryTestDb<{ status: string }>(env, "SELECT status FROM bot_payment_events")[0]!.status).toBe("done");
  });

  it("grants a stars package from the game catalog and writes the journal", async () => {
    await getOrCreateMetaProfile(env, 42);
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({
      ok: true,
      products: [{ sku: "tugriki_1500", title: "1 500 Тугриков", stars: 30, tugriki: 1500 }],
    }), { status: 200, headers: { "content-type": "application/json" } })));

    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:stars:42");
    expect(panel.edits.join("\n")).toContain("1 500 Тугриков");

    await handleAdminCallback(panel.ctx, "gadmin:stargrant:42:tugriki_1500");
    expect(panel.edits.at(-1)).toContain("без оплаты");

    await handleAdminCallback(panel.ctx, "gadmin:stargrant_ok:42:tugriki_1500");
    const granted = await getOrCreateMetaProfile(env, 42);
    expect(granted.tugriki).toBe(1500);
    expect(queryTestDb<{ tugriki_paid: number }>(env, "SELECT tugriki_paid FROM player_meta WHERE user_id = 42")[0]!.tugriki_paid).toBe(1500);
    expect(queryTestDb<{ action: string }>(env, "SELECT action FROM admin_log")[0]!.action).toBe("stars_grant");
  });

  it("shows the admin journal", async () => {
    env.__db.exec("INSERT INTO admin_log (admin_id, admin_username, action, detail) VALUES (42, 'admin', 'stars_grant', '42 tugriki_1500')");
    const panel = makeCtx(env);
    await handleAdminCallback(panel.ctx, "gadmin:logs");
    expect(panel.edits.join("\n")).toContain("stars_grant");
  });
});
