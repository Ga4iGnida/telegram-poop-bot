import type { Env } from "../env";
import type { AnyObj, PlayerMeta } from "../types";
import { baseGameConfig } from "../game/config";
import { all, batch, first, jparse, run, stmt } from "./client";

// Meta constants live in config.json (meta_config) except the few pure Python
// constants (story reward table, ally XP curve, mode coefficients, hardmode AP rules).
const META: AnyObj = baseGameConfig().meta_config;
const HARDMODE: AnyObj = (baseGameConfig() as AnyObj).hardmode || {};

const MAX_PROFILE_LEVEL = Number(META.max_level ?? 60);
const HERO_ROSTER: AnyObj[] = (META.hero_roster as AnyObj[]) || [];
const SKILL_TREE: Record<string, AnyObj> = (META.skill_tree as Record<string, AnyObj>) || {};
const ASCENDANCIES: Record<string, AnyObj> = (META.ascendancies as Record<string, AnyObj>) || {};
const COSMETICS: Record<string, AnyObj[]> = (META.cosmetics as Record<string, AnyObj[]>) || {};
const CARDS: Record<string, AnyObj> = (baseGameConfig().cards as Record<string, AnyObj>) || {};

const AP_CAP = Number(HARDMODE?.ap?.cap ?? 12);
const MAX_HARDMODE_TIER = Number(HARDMODE?.max_tier ?? 10);

// game_data/skills_tree.py
const MODE_COEFFICIENTS: Record<string, number> = {
  story: 1.0,
  endless: 0.75,
  event_active: 3.0,
  event_archive: 1.5,
};

// game_data/story.py:745 — not exported into config.json.
const STORY_TUGRIKI_BY_STAGE: Record<number, number> = {
  1: 45, 2: 52, 3: 60, 4: 72, 5: 85, 6: 98, 7: 115, 8: 135, 9: 155, 10: 180, 11: 205, 12: 235,
};

// game_data/heroes.py — not exported into config.json.

const DEFAULT_COSMETICS: Record<string, string> = {
  frames: "frame_default",
  titles: "title_default",
  card_backs: "back_default",
  vfx: "vfx_default",
};
const DEFAULT_OWNED_COSMETICS = Object.values(DEFAULT_COSMETICS);
const DEFAULT_COSMETIC_IDS = new Set(DEFAULT_OWNED_COSMETICS);

const ALLIES: Record<string, AnyObj> = (baseGameConfig().allies as Record<string, AnyObj>) || {};

function int(value: unknown, fallback = 0): number {
  const n = Number(value);
  return Number.isFinite(n) ? Math.trunc(n) : fallback;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function round4(value: number): number {
  return Math.round(value * 10000) / 10000;
}

function jval<T>(raw: unknown, fallback: T): T {
  if (raw && typeof raw === "object") return raw as T;
  return jparse<T>(raw, fallback);
}

function xpToNextLevel(level: number): number {
  if (level >= MAX_PROFILE_LEVEL) return 0;
  const lv = Math.max(1, int(level));
  const raw = 600.0 + 300.0 * lv + 90.0 * Math.pow(lv, 1.68);
  return Math.max(500, Math.round(raw / 50.0) * 50);
}

function skillResetCost(resetCount: number): number {
  const cnt = Math.max(0, int(resetCount));
  if (cnt === 0) return 0;
  return 100 * Math.pow(2, Math.min(cnt - 1, 30));
}

export async function getOrCreateMetaProfile(env: Env, userId: number): Promise<PlayerMeta> {
  const uid = int(userId);
  const select = "SELECT xp, level, tugriki, unlocked_heroes, story_cleared_tanya, active_hero, active_allies, selected_cosmetics, owned_cosmetics, stats, ascendancy_points_bonus FROM player_meta WHERE user_id = ?";
  let row = await first<Record<string, unknown>>(env, select, uid);
  if (!row) {
    await run(env, "INSERT OR IGNORE INTO player_meta (user_id) VALUES (?)", uid);
    row = await first<Record<string, unknown>>(env, select, uid);
  }
  const lv = Math.max(1, int(row?.level ?? 1, 1));
  const xp = Math.max(0, int(row?.xp));
  return {
    user_id: uid,
    xp,
    xp_next: xpToNextLevel(lv),
    level: lv,
    tugriki: Math.max(0, int(row?.tugriki)),
    unlocked_heroes: jval<string[]>(row?.unlocked_heroes, ["tanya"]),
    story_cleared_tanya: Boolean(row?.story_cleared_tanya),
    active_hero: String(row?.active_hero || "tanya"),
    active_allies: jval<string[]>(row?.active_allies, ["liza", "rita"]),
    selected_cosmetics: { ...DEFAULT_COSMETICS, ...jval<Record<string, string>>(row?.selected_cosmetics, {}) },
    owned_cosmetics: jval<string[]>(row?.owned_cosmetics, [...DEFAULT_OWNED_COSMETICS]),
    stats: jval<AnyObj>(row?.stats, {}),
    ascendancy_points_bonus: Math.max(0, int(row?.ascendancy_points_bonus)),
  };
}

interface MetaFields {
  xp: number;
  level: number;
  tugriki?: number;
  tugrikiDelta?: number;
  unlockedHeroes: string[];
  storyCleared: boolean;
  selectedCosmetics: AnyObj;
  ownedCosmetics: string[];
  stats: AnyObj;
  apBonus: number;
}

async function saveMetaFields(env: Env, uid: number, f: MetaFields): Promise<void> {
  const add = f.tugrikiDelta !== undefined;
  const tugSql = add ? "MAX(0, tugriki + ?)" : "?";
  const tugVal = add ? f.tugrikiDelta : (f.tugriki ?? 0);
  await run(
    env,
    `UPDATE player_meta SET xp=?, level=?, tugriki=${tugSql}, unlocked_heroes=?, story_cleared_tanya=?,
     selected_cosmetics=?, owned_cosmetics=?, stats=?, ascendancy_points_bonus=?, updated_at=CURRENT_TIMESTAMP
     WHERE user_id=?`,
    f.xp,
    f.level,
    tugVal,
    JSON.stringify(f.unlockedHeroes),
    f.storyCleared ? 1 : 0,
    JSON.stringify(f.selectedCosmetics),
    JSON.stringify(f.ownedCosmetics),
    JSON.stringify(f.stats),
    f.apBonus,
    uid,
  );
}

async function ensureMetaRow(env: Env, uid: number): Promise<void> {
  await run(env, "INSERT OR IGNORE INTO player_meta (user_id) VALUES (?)", uid);
}

// ---------------------------------------------------------------------------
// Talents / Ascendancy
// ---------------------------------------------------------------------------

interface AscEntry {
  id: string;
  nodes: string[];
}

type AscMap = Record<string, AscEntry>;

function normalizeAscMap(raw: unknown): AscMap {
  const data = jval<AnyObj>(raw, {});
  if (!data || typeof data !== "object" || Array.isArray(data)) return {};
  const out: AscMap = {};
  for (const [hid, ent] of Object.entries(data)) {
    if (!ent || typeof ent !== "object" || Array.isArray(ent)) continue;
    const e = ent as AnyObj;
    const id = String(e.id || "");
    const nodes = Array.isArray(e.nodes) ? (e.nodes as unknown[]).map(String) : [];
    if (id || nodes.length) out[String(hid)] = { id, nodes };
  }
  return out;
}

function ascEntryCost(entry: AscEntry | undefined): number {
  const asc = ASCENDANCIES[String(entry?.id || "")];
  if (!asc) return 0;
  const costMap = new Map<string, number>(((asc.nodes as AnyObj[]) || []).map((n) => [String(n.id), int(n.cost)]));
  return (entry?.nodes || []).reduce((sum, nid) => sum + (costMap.get(nid) ?? 0), 0);
}

function computeTalentStats(unlockedNodes: string[], ascId: string, ascNodes: string[]): AnyObj {
  const totals: AnyObj = {};
  const bump = (stats: AnyObj | undefined) => {
    for (const [k, v] of Object.entries(stats || {})) {
      totals[k] = round4(Number(totals[k] ?? 0) + Number(v));
    }
  };
  for (const nid of unlockedNodes) bump(SKILL_TREE[nid]?.stats as AnyObj | undefined);
  const asc = ASCENDANCIES[ascId];
  if (asc) {
    const byId = new Map<string, AnyObj>(((asc.nodes as AnyObj[]) || []).map((n) => [String(n.id), n]));
    for (const nid of ascNodes) bump(byId.get(nid)?.stats as AnyObj | undefined);
  }
  return totals;
}

async function readTalentsRow(env: Env, uid: number): Promise<Record<string, unknown> | null> {
  return first<Record<string, unknown>>(
    env,
    "SELECT unlocked_nodes, ascendancy_id, ascendancy_nodes, reset_count, ascendancy_map FROM player_talents WHERE user_id = ?",
    uid,
  );
}

interface TalentState {
  unlocked: string[];
  ascId: string;
  ascNodes: string[];
  resets: number;
  ascMap: AscMap;
  migrated: boolean;
}

async function loadTalents(env: Env, uid: number, activeHero: string, create: boolean): Promise<TalentState> {
  let row = await readTalentsRow(env, uid);
  if (!row && create) {
    await run(env, "INSERT OR IGNORE INTO player_talents (user_id) VALUES (?)", uid);
    row = await readTalentsRow(env, uid);
  }
  const unlocked = row ? jval<string[]>(row.unlocked_nodes, ["origin"]) : ["origin"];
  if (!unlocked.includes("origin")) unlocked.unshift("origin");
  const ascId = String(row?.ascendancy_id || "");
  const ascNodes = row ? jval<string[]>(row.ascendancy_nodes, []).map(String) : [];
  const resets = Math.max(0, int(row?.reset_count));
  let ascMap = normalizeAscMap(row?.ascendancy_map);
  let migrated = false;
  // Legacy rows: one global ascension -> migrate under the active hero (once per row).
  if (!Object.keys(ascMap).length && ASCENDANCIES[ascId]) {
    ascMap = { [activeHero || "tanya"]: { id: ascId, nodes: ascNodes.map(String) } };
    migrated = true;
  }
  return { unlocked, ascId, ascNodes, resets, ascMap, migrated };
}

export async function getTalentsState(env: Env, userId: number): Promise<AnyObj> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  const activeHero = prof.active_hero || "tanya";
  const st = await loadTalents(env, uid, activeHero, true);
  if (st.migrated) {
    await run(
      env,
      "UPDATE player_talents SET ascendancy_map=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?",
      JSON.stringify(st.ascMap),
      uid,
    );
  }
  const activeEntry = st.ascMap[activeHero] || { id: "", nodes: [] };

  const spBonus = Math.max(0, int(prof.stats.skill_points_bonus));
  const spTotal = Math.max(0, prof.level - 1) + spBonus;
  const spSpent = Math.max(0, st.unlocked.filter((n) => n !== "origin").length);
  // Legacy milestones (Act I/II, level 35) + hardmode AP line; total cap 12, nobody's AP burns.
  const legacyAp = Math.min(8, prof.ascendancy_points_bonus + (prof.level >= 35 ? 2 : 0));
  const hardmodeAp = Math.max(0, int(prof.stats.hardmode_ap));
  const apTotal = Math.min(AP_CAP, legacyAp + hardmodeAp);
  const apSpent = ascEntryCost(st.ascMap[activeHero]);

  return {
    unlocked_nodes: st.unlocked,
    ascendancy_id: activeEntry.id,
    ascendancy_nodes: [...activeEntry.nodes],
    ascendancy_map: st.ascMap,
    reset_count: st.resets,
    reset_cost: skillResetCost(st.resets),
    skill_points_total: spTotal,
    skill_points_spent: spSpent,
    skill_points_avail: Math.max(0, spTotal - spSpent),
    ascendancy_points_total: apTotal,
    ascendancy_points_spent: apSpent,
    ascendancy_points_avail: Math.max(0, apTotal - apSpent),
    computed_stats: computeTalentStats(st.unlocked, activeEntry.id, activeEntry.nodes),
  };
}

// ---------------------------------------------------------------------------
// Heroes / cosmetics
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Run rewards
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Admin
// ---------------------------------------------------------------------------

export async function adminUpdateMeta(
  env: Env,
  userId: number,
  field: string,
  value: number,
): Promise<AnyObj> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  let xp = prof.xp;
  let lv = prof.level;
  let tug = prof.tugriki;
  let apBonus = prof.ascendancy_points_bonus;
  const stats: AnyObj = { ...prof.stats };
  const val = int(value);
  switch (field) {
    case "tugriki":
      tug = clamp(val, 0, 9999999);
      break;
    case "level":
      lv = clamp(val, 1, MAX_PROFILE_LEVEL);
      break;
    case "xp":
      xp = clamp(val, 0, 9999999);
      break;
    case "skill_points_bonus":
      stats.skill_points_bonus = clamp(val, 0, 999);
      break;
    case "ascendancy_points_bonus":
      apBonus = clamp(val, 0, 99);
      break;
    case "free_standard_cases":
      stats.free_standard_cases = clamp(val, 0, 999);
      break;
    default:
      return prof;
  }
  await saveMetaFields(env, uid, {
    xp,
    level: lv,
    tugriki: tug,
    unlockedHeroes: prof.unlocked_heroes,
    storyCleared: prof.story_cleared_tanya,
    selectedCosmetics: prof.selected_cosmetics,
    ownedCosmetics: prof.owned_cosmetics,
    stats,
    apBonus,
  });
  return getOrCreateMetaProfile(env, uid);
}

function allCosmeticIds(): string[] {
  const ids: string[] = [];
  for (const pool of Object.values(COSMETICS)) {
    for (const item of pool) {
      const id = String(item.id || "");
      if (id && !ids.includes(id)) ids.push(id);
    }
  }
  return ids;
}

// JSON1 keeps the read-modify-write atomic. Load saves are small, no extra row read.
function casesStatsExpr(): string {
  return "CASE WHEN json_valid(stats) THEN stats ELSE '{}' END";
}

export async function adminAddCases(env: Env, userId: number, delta: number): Promise<number> {
  const uid = int(userId);
  await ensureMetaRow(env, uid);
  const add = Math.max(-999, Math.min(999, int(delta)));
  if (add === 0) return int((await getOrCreateMetaProfile(env, uid)).stats.free_standard_cases);
  const raw = casesStatsExpr();
  await run(
    env,
    `UPDATE player_meta SET stats = json_set(${raw}, '$.free_standard_cases',
       MAX(0, MIN(999, COALESCE(CAST(json_extract(${raw}, '$.free_standard_cases') AS INTEGER), 0) + ?))),
       updated_at=CURRENT_TIMESTAMP
     WHERE user_id=?`,
    add,
    uid,
  );
  return int((await getOrCreateMetaProfile(env, uid)).stats.free_standard_cases);
}

/** Grants to every existing player_meta profile. Returns changed row count. */
export async function adminGiveCasesToAll(env: Env, amount: number): Promise<number> {
  const add = Math.max(1, Math.min(100, int(amount)));
  const raw = casesStatsExpr();
  return run(
    env,
    `UPDATE player_meta SET stats = json_set(${raw}, '$.free_standard_cases',
       MAX(0, MIN(999, COALESCE(CAST(json_extract(${raw}, '$.free_standard_cases') AS INTEGER), 0) + ?))),
       updated_at=CURRENT_TIMESTAMP
     WHERE user_id > 0`,
    add,
  );
}

/** Premium (stars-bought) tugriki. The shared D1 has the column; an old local snapshot may not. */
export async function getPremiumTugriki(env: Env, userId: number): Promise<number> {
  try {
    const row = await first<{ n: number }>(env, "SELECT COALESCE(tugriki_paid, 0) AS n FROM player_meta WHERE user_id = ?", int(userId));
    return int(row?.n);
  } catch {
    return 0;
  }
}

/** Credits premium (stars-bought) tugriki; the earned balance grows too, so tugriki >= tugriki_paid holds. */
export async function adminGrantPaidTugriki(env: Env, userId: number, amount: number): Promise<number> {
  const uid = int(userId);
  await ensureMetaRow(env, uid);
  const add = Math.max(0, Math.min(999999, int(amount)));
  if (add > 0) {
    const sql = (withPaid: boolean) =>
      `UPDATE player_meta SET tugriki = tugriki + ?,${withPaid ? " tugriki_paid = COALESCE(tugriki_paid, 0) + ?," : ""} updated_at = CURRENT_TIMESTAMP WHERE user_id = ?`;
    try {
      await run(env, sql(true), add, add, uid);
    } catch {
      await run(env, sql(false), add, uid);
    }
  }
  return getPremiumTugriki(env, uid);
}

export async function adminSetStoryCleared(env: Env, userId: number, cleared: boolean): Promise<AnyObj> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  await saveMetaFields(env, uid, {
    xp: prof.xp,
    level: prof.level,
    tugriki: prof.tugriki,
    unlockedHeroes: prof.unlocked_heroes,
    storyCleared: Boolean(cleared),
    selectedCosmetics: prof.selected_cosmetics,
    ownedCosmetics: prof.owned_cosmetics,
    stats: prof.stats,
    apBonus: prof.ascendancy_points_bonus,
  });
  return getOrCreateMetaProfile(env, uid);
}

export async function adminSetProgressField(
  env: Env,
  userId: number,
  field: string,
  value: number,
): Promise<AnyObj> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  const stats: AnyObj = { ...prof.stats };
  const val = int(value);
  switch (field) {
    case "act2_cleared":
      stats.act2_cleared = val ? 1 : 0;
      break;
    case "hardmode_best_tier": {
      const tier = clamp(val, 0, MAX_HARDMODE_TIER);
      stats.hardmode_best_tier = tier;
      // Admin unlock: every tier up to the selected one is visible/cleared in the picker.
      stats.hardmode_cleared = Array.from({ length: tier + 1 }, (_, i) => i);
      stats.act2_cleared = 1;
      break;
    }
    case "hardmode_ap":
      stats.hardmode_ap = clamp(val, 0, AP_CAP);
      break;
    case "max_endless_wave":
      stats.max_endless_wave = clamp(val, 0, 9999);
      break;
    case "sonya_runs":
      stats.sonya_runs = clamp(val, 0, 999999);
      break;
    case "vlad_solo_wins":
      stats.vlad_solo_wins = clamp(val, 0, 999999);
      break;
    default:
      return prof;
  }
  await saveMetaFields(env, uid, {
    xp: prof.xp,
    level: prof.level,
    tugriki: prof.tugriki,
    unlockedHeroes: prof.unlocked_heroes,
    storyCleared: prof.story_cleared_tanya,
    selectedCosmetics: prof.selected_cosmetics,
    ownedCosmetics: prof.owned_cosmetics,
    stats,
    apBonus: prof.ascendancy_points_bonus,
  });
  return getOrCreateMetaProfile(env, uid);
}

export async function adminSetCosmeticOwned(
  env: Env,
  userId: number,
  cosmeticId: string,
  owned: boolean,
): Promise<AnyObj> {
  const uid = int(userId);
  const cid = String(cosmeticId || "");
  const slot = cosmeticSlot(cid);
  if (!slot) return { ok: false, error: "Неизвестная косметика" };
  if (!owned && DEFAULT_COSMETIC_IDS.has(cid)) {
    return { ok: false, error: "Базовый предмет нельзя закрыть" };
  }
  const prof = await getOrCreateMetaProfile(env, uid);
  const list = new Set(prof.owned_cosmetics.map(String));
  if (owned) list.add(cid);
  else list.delete(cid);
  const selected = { ...prof.selected_cosmetics };
  if (!owned && selected[slot] === cid) selected[slot] = DEFAULT_COSMETICS[slot] || "";
  await saveMetaFields(env, uid, {
    xp: prof.xp,
    level: prof.level,
    tugriki: prof.tugriki,
    unlockedHeroes: prof.unlocked_heroes,
    storyCleared: prof.story_cleared_tanya,
    selectedCosmetics: selected,
    ownedCosmetics: [...list],
    stats: prof.stats,
    apBonus: prof.ascendancy_points_bonus,
  });
  return { ok: true, profile: await getOrCreateMetaProfile(env, uid) };
}

export async function adminSetCosmeticsMode(
  env: Env,
  userId: number,
  mode: "all" | "defaults",
): Promise<AnyObj> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  const owned = mode === "all" ? allCosmeticIds() : [...DEFAULT_OWNED_COSMETICS];
  const selected = mode === "defaults" ? { ...DEFAULT_COSMETICS } : { ...prof.selected_cosmetics };
  await saveMetaFields(env, uid, {
    xp: prof.xp,
    level: prof.level,
    tugriki: prof.tugriki,
    unlockedHeroes: prof.unlocked_heroes,
    storyCleared: prof.story_cleared_tanya,
    selectedCosmetics: selected,
    ownedCosmetics: owned,
    stats: prof.stats,
    apBonus: prof.ascendancy_points_bonus,
  });
  return getOrCreateMetaProfile(env, uid);
}

/** Admin shortcut used by the player content panel; does not touch cards or scores. */
export async function adminUnlockAllContent(env: Env, userId: number): Promise<AnyObj> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  const stats: AnyObj = {
    ...prof.stats,
    act2_cleared: 1,
    hardmode_best_tier: MAX_HARDMODE_TIER,
    hardmode_cleared: Array.from({ length: MAX_HARDMODE_TIER + 1 }, (_, i) => i),
  };
  await saveMetaFields(env, uid, {
    xp: prof.xp,
    level: prof.level,
    tugriki: prof.tugriki,
    unlockedHeroes: HERO_ROSTER.map((h) => String(h.id)),
    storyCleared: true,
    selectedCosmetics: prof.selected_cosmetics,
    ownedCosmetics: allCosmeticIds(),
    stats,
    apBonus: prof.ascendancy_points_bonus,
  });
  return getOrCreateMetaProfile(env, uid);
}

export async function adminMetaAction(env: Env, userId: number, action: string): Promise<string> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  if (action === "all_heroes") {
    const allHeroes = HERO_ROSTER.map((h) => String(h.id));
    await saveMetaFields(env, uid, {
      xp: prof.xp,
      level: prof.level,
      tugriki: prof.tugriki,
      unlockedHeroes: allHeroes,
      storyCleared: true,
      selectedCosmetics: prof.selected_cosmetics,
      ownedCosmetics: prof.owned_cosmetics,
      stats: prof.stats,
      apBonus: prof.ascendancy_points_bonus,
    });
    return "Открыты все 6 ГГ (+доступ в Сюжет)";
  }
  if (action === "reset_tree") {
    await getTalentsState(env, uid);
    await run(
      env,
      `UPDATE player_talents SET unlocked_nodes='["origin"]', ascendancy_id='', ascendancy_nodes='[]',
       ascendancy_map='{}', reset_count=0, updated_at=CURRENT_TIMESTAMP WHERE user_id=?`,
      uid,
    );
    return "Дерево и Восхождение сброшены (счётчик сбросов = 0)";
  }
  if (action === "cards_1" || action === "cards_10") {
    const targetLv = action === "cards_10" ? 10 : 1;
    const statements = Object.keys(CARDS).map((cid) =>
      stmt(env, "INSERT OR REPLACE INTO player_cards (user_id, card_id, level) VALUES (?, ?, ?)", uid, cid, targetLv),
    );
    await batch(env, statements);
    return `Все карты выданы на Ур. ${targetLv}`;
  }
  if (action === "all_cosmetics") {
    const owned = [...prof.owned_cosmetics];
    for (const pool of Object.values(COSMETICS)) {
      for (const item of pool) {
        const cid = String(item.id || "");
        if (cid && !owned.includes(cid)) owned.push(cid);
      }
    }
    await saveMetaFields(env, uid, {
      xp: prof.xp,
      level: prof.level,
      tugriki: prof.tugriki,
      unlockedHeroes: prof.unlocked_heroes,
      storyCleared: prof.story_cleared_tanya,
      selectedCosmetics: prof.selected_cosmetics,
      ownedCosmetics: owned,
      stats: prof.stats,
      apBonus: prof.ascendancy_points_bonus,
    });
    return `Выдана вся косметика (${owned.length} шт.)`;
  }
  if (["ev_vlad_top3", "ev_vlad_top1", "ev_sonya_top3", "ev_sonya_top1"].includes(action)) {
    const evId = action.includes("vlad") ? "vlad_husband" : "sonya_syphilis";
    const rank = action.endsWith("top1") ? 1 : 3;
    const added = await grantEventRewards(env, uid, evId, rank);
    return `Выданы награды ${evId} (Топ-${rank}): +${added.length} предметов`;
  }
  return "Неизвестное действие";
}

export async function grantEventRewards(
  env: Env,
  userId: number,
  eventId: string,
  rank = 3,
): Promise<string[]> {
  const uid = int(userId);
  const prof = await getOrCreateMetaProfile(env, uid);
  const owned = [...prof.owned_cosmetics];
  let pool: string[];
  if (eventId === "vlad_husband") {
    pool = ["title_vlad_top3", "frame_top3_vhs", "back_top_gold"];
    if (rank === 1) pool.push("frame_vlad_top1", "title_vlad_top1");
  } else {
    pool = ["frame_top3_vhs", "title_top3_raid", "back_top_gold"];
    if (rank === 1) pool.push("frame_top1_crown", "title_top1_raid", "vfx_top_prism");
  }
  const added = pool.filter((cid) => !owned.includes(cid));
  if (added.length) {
    // shortcut: idempotency relies on this read-modify-write; concurrent grants of the
    // same event can theoretically both pass the filter and duplicate the array.
    owned.push(...added);
    await saveMetaFields(env, uid, {
      xp: prof.xp,
      level: prof.level,
      tugriki: prof.tugriki,
      unlockedHeroes: prof.unlocked_heroes,
      storyCleared: prof.story_cleared_tanya,
      selectedCosmetics: prof.selected_cosmetics,
      ownedCosmetics: owned,
      stats: prof.stats,
      apBonus: prof.ascendancy_points_bonus,
    });
  }
  return added;
}

// ---------------------------------------------------------------------------
// Public profile / progress / aggregate
// ---------------------------------------------------------------------------

function cosmeticSlot(cosmeticId: string): string | null {
  for (const [slot, pool] of Object.entries(COSMETICS)) {
    if (pool.some((item) => String(item.id) === cosmeticId)) return slot;
  }
  return null;
}

export async function getMetaAggregateStats(env: Env): Promise<AnyObj> {
  const row = await first<Record<string, unknown>>(
    env,
    "SELECT COUNT(*) AS c, COALESCE(SUM(tugriki), 0) AS t, COALESCE(MAX(level), 1) AS m FROM player_meta",
  );
  return {
    // Keep both aliases: older admin text used `total`, newer uses `meta_players`.
    total: int(row?.c),
    meta_players: int(row?.c),
    total_tugriki: int(row?.t),
    max_level: int(row?.m, 1),
  };
}

// ---------------------------------------------------------------------------
// Allies / loadout
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Achievements
// ---------------------------------------------------------------------------
