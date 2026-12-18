import { describe, expect, it } from "vitest";
import { createTestEnv, queryTestDb } from "./helpers/d1";
import {
  adminMetaAction,
  adminUpdateMeta,
  getMetaAggregateStats,
  getOrCreateMetaProfile,
  grantEventRewards,
} from "../src/db/meta";

describe("meta profile", () => {
  it("creates a default profile", async () => {
    const env = createTestEnv();
    const p = await getOrCreateMetaProfile(env, 501);
    expect(p.user_id).toBe(501);
    expect(p.level).toBe(1);
    expect(p.xp).toBe(0);
    expect(p.xp_next).toBe(1000);
    expect(p.tugriki).toBe(0);
    expect(p.unlocked_heroes).toEqual(["tanya"]);
    expect(p.active_hero).toBe("tanya");
    expect(p.active_allies).toEqual(["liza", "rita"]);
    expect(p.selected_cosmetics.frames).toBe("frame_default");
    expect(p.owned_cosmetics).toContain("frame_default");
    expect(p.stats).toEqual({});
  });
});

describe("heroes and cosmetics", () => {
  it("grants event rewards idempotently", async () => {
    const env = createTestEnv();
    const added = await grantEventRewards(env, 505, "sonya_syphilis", 1);
    expect(added.length).toBe(6);
    expect(await grantEventRewards(env, 505, "sonya_syphilis", 1)).toEqual([]);
    // Shared Top-3 items were already granted by Sonya; only the Vlad title is new.
    expect(await grantEventRewards(env, 505, "vlad_husband", 3)).toEqual(["title_vlad_top3"]);
  });
});

describe("admin", () => {
  it("updates fields and runs bulk actions", async () => {
    const env = createTestEnv();
    let prof = await adminUpdateMeta(env, 518, "tugriki", 777);
    expect(prof.tugriki).toBe(777);
    prof = await adminUpdateMeta(env, 518, "level", 999);
    expect(prof.level).toBe(60);
    prof = await adminUpdateMeta(env, 518, "unknown", 1);
    expect(prof.tugriki).toBe(777);

    expect(await adminMetaAction(env, 518, "all_heroes")).toContain("Открыты");
    prof = await getOrCreateMetaProfile(env, 518);
    expect(prof.unlocked_heroes.length).toBe(6);
    expect(prof.story_cleared_tanya).toBe(true);

    expect(await adminMetaAction(env, 518, "cards_10")).toContain("Ур. 10");
    expect(queryTestDb<{ c: number }>(env, "SELECT COUNT(*) AS c FROM player_cards WHERE user_id=? AND level=10", 518)[0].c).toBeGreaterThan(50);

    expect(await adminMetaAction(env, 518, "all_cosmetics")).toContain("косметика");
    expect(await adminMetaAction(env, 518, "???")).toBe("Неизвестное действие");
  });

  it("aggregates meta stats", async () => {
    const env = createTestEnv();
    await getOrCreateMetaProfile(env, 519);
    env.__db.prepare("UPDATE player_meta SET tugriki = 50 WHERE user_id = 519").run();
    const agg = await getMetaAggregateStats(env);
    expect(agg.meta_players).toBe(1);
    expect(agg.total_tugriki).toBe(50);
    expect(agg.max_level).toBe(1);
  });
});
