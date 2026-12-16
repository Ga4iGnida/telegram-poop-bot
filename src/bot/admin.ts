import { InlineKeyboard } from "grammy";
import type { BotCtx } from "./index";
import type { Env } from "../env";
import { all, first, jparse, run } from "../db/client";
import { escapeHtml, safeInt } from "../lib/http";
import { getGameOverrides, logAdminAction, recentAdminLog, saveGameOverrides } from "../db/settings";
import {
  adminDeleteGamePlayer, adminResetSinglePlayerKeepName, adminUpdatePlayerScore,
  getGameAggregateStats, getGameLeaderboard, getPlayerGameStats, resetAllGameScoresKeepNames,
  resetAllPlayerProgressKeepNames,
} from "../db/scores";
import { getActiveEventId, getRaidEvent, resetRaidEvent, setActiveEvent, setEventStatus, updateRaidEvent } from "../db/raid";
import {
  adminAddCases, adminGiveCasesToAll, adminGrantPaidTugriki, adminMetaAction, adminSetCosmeticOwned, adminSetCosmeticsMode,
  adminSetProgressField, adminSetStoryCleared, adminUnlockAllContent, adminUpdateMeta, getMetaAggregateStats,
  getOrCreateMetaProfile, getPremiumTugriki,
} from "../db/meta";
import { baseGameConfig } from "../game/config";
import { clearFlow, getFlow, setFlow } from "./flow";
import { NAV_TEXTS } from "./nav";
import { chatLang, t, type Lang, type StringKey } from "./i18n";
import { clip } from "../lib/text";
import { paymentEventBySeq, processPaymentEvent, recentPaymentEvents } from "../db/payment_events";

export async function renderAdminHomeText(env: Env, targets: number, autoTargets: number, agg: Record<string, any>, lang: Lang = "ru"): Promise<string> {
  const ov = await getGameOverrides(env);
  const settings = ov.settings || {};
  return `${t(lang, "admin_home_title")}\n\n` +
    `${t(lang, "admin_home_reactions", { targets, auto: autoTargets })}\n` +
    `${t(lang, "admin_home_game", {
      state: t(lang, settings.maintenance ? "admin_maintenance" : "admin_online"),
      players: agg.total_players || 0,
      wins: agg.total_wins || 0,
    })}\n\n` +
    t(lang, "admin_choose");
}

function adminHomeKb(lang: Lang = "ru"): InlineKeyboard {
  return new InlineKeyboard()
    .text(t(lang, "admin_btn_stats"), "gadmin:stats")
    .text(t(lang, "admin_btn_players"), "gadmin:players").row()
    .text(t(lang, "admin_btn_cases_all"), "gadmin:cases_all")
    .text(t(lang, "admin_btn_raid"), "gadmin:raid").row()
    .text(t(lang, "admin_btn_settings"), "gadmin:settings")
    .text(t(lang, "admin_btn_balance"), "gadmin:balance").row()
    .text(t(lang, "admin_btn_payments"), "gadmin:payments")
    .text(t(lang, "admin_btn_promos"), "gadmin:promos").row()
    .text(t(lang, "admin_btn_announce"), "gadmin:announce")
    .text(t(lang, "admin_btn_reset_scores"), "gadmin:reset_scores").row()
    .text(t(lang, "admin_btn_wipe"), "gadmin:wipe").row()
    .text(t(lang, "admin_btn_logs"), "gadmin:logs").row()
    .text(t(lang, "admin_btn_back_modes"), "menu_mode:root");
}

async function edit(ctx: BotCtx, text: string, kb?: InlineKeyboard): Promise<void> {
  if (ctx.callbackQuery?.message) {
    await ctx.editMessageText(text, { reply_markup: kb }).catch(async () => { await ctx.reply(text, { reply_markup: kb }); });
  } else {
    await ctx.reply(text, { reply_markup: kb });
  }
}

const COSMETIC_SLOTS = [
  { key: "frames", labelKey: "adm_slot_frames", icon: "🖼" },
  { key: "titles", labelKey: "adm_slot_titles", icon: "🏷" },
  { key: "card_backs", labelKey: "adm_slot_card_backs", icon: "🃏" },
  { key: "vfx", labelKey: "adm_slot_vfx", icon: "✨" },
] as const satisfies ReadonlyArray<{ key: string; labelKey: StringKey; icon: string }>;

const BASE_COSMETIC_IDS = new Set(["frame_default", "title_default", "back_default", "vfx_default"]);

type CosmeticItem = { id: string; name?: string; price?: number; event_top?: number };

function cosmeticPool(slot: string): CosmeticItem[] {
  const meta: any = (baseGameConfig() as any).meta_config || {};
  const pools: any = meta.cosmetics || {};
  return Array.isArray(pools[slot]) ? pools[slot] : [];
}

function cosmeticName(item: CosmeticItem): string {
  return String(item.name || item.id || "Без названия").slice(0, 48);
}

function cosmeticCounts(owned: string[]): { total: number; owned: number } {
  const set = new Set(owned);
  let total = 0;
  let have = 0;
  for (const slot of COSMETIC_SLOTS) {
    for (const item of cosmeticPool(slot.key)) {
      total += 1;
      if (set.has(String(item.id))) have += 1;
    }
  }
  return { total, owned: have };
}

async function showStats(ctx: BotCtx): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const [agg, meta] = await Promise.all([getGameAggregateStats(ctx.env), getMetaAggregateStats(ctx.env)]);
  const stages = Object.entries(agg.stage_counts || {}).map(([st, n]) => `${st}:${n}`).join(" · ");
  const text = `${t(lang, "adm_stats_title")}\n\n` +
    `${t(lang, "adm_stats_players", { players: agg.total_players, winners: agg.winners_count })}\n` +
    `${t(lang, "adm_stats_runs", { runs: agg.total_runs, wins: agg.total_wins })}\n` +
    `${t(lang, "adm_stats_damage", { damage: Number(agg.total_damage || 0).toLocaleString("ru-RU") })}\n` +
    `${t(lang, "adm_stats_top", { top: agg.top_score })}\n` +
    `${t(lang, "adm_stats_endless", { players: agg.endless_players, wave: agg.max_endless_wave })}\n` +
    `${t(lang, "adm_stats_stages", { stages: stages || "—" })}\n\n` +
    t(lang, "adm_stats_meta", {
      profiles: meta.total || 0,
      level: meta.max_level || 0,
      tugriki: Number(meta.total_tugriki || 0).toLocaleString("ru-RU"),
    });
  await edit(ctx, text, new InlineKeyboard().text(t(lang, "adm_back"), "gadmin:home"));
}

async function showCasesAll(ctx: BotCtx, amount?: number): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const meta = await getMetaAggregateStats(ctx.env);
  const players = Number(meta.meta_players ?? meta.total ?? 0);
  if (amount !== undefined) {
    const n = Math.max(1, Math.min(100, Math.trunc(amount)));
    await edit(ctx,
      `${t(lang, "adm_cases_confirm_title")}\n\n${t(lang, "adm_cases_confirm", { n: players, amount: n })}`,
      new InlineKeyboard()
        .text(t(lang, "adm_cases_give", { n }), `gadmin:cases_all_ok:${n}`)
        .text(t(lang, "adm_cancel"), "gadmin:cases_all"));
    return;
  }
  const text = `${t(lang, "adm_cases_title")}\n\n${t(lang, "adm_cases_players", { n: players })}\n${t(lang, "adm_cases_choose")}`;
  const kb = new InlineKeyboard()
    .text("+1", "gadmin:cases_all:1").text("+5", "gadmin:cases_all:5").text("+10", "gadmin:cases_all:10").text("+25", "gadmin:cases_all:25").row()
    .text(t(lang, "adm_cases_own"), "gadmin:ed:cases_all").row()
    .text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, text, kb);
}

async function showCosmetics(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const counts = cosmeticCounts(profile.owned_cosmetics);
  const selected = profile.selected_cosmetics || {};
  const selectedLines = COSMETIC_SLOTS.map((s) => {
    const item = cosmeticPool(s.key).find((x) => String(x.id) === String(selected[s.key] || ""));
    return `${s.icon} ${t(lang, s.labelKey)}: <b>${escapeHtml(item ? cosmeticName(item) : "—")}</b>`;
  }).join("\n");
  const text = `${t(lang, "adm_cos_title", { uid })}\n\n${t(lang, "adm_cos_owned", { owned: counts.owned, total: counts.total })}\n\n` +
    `${t(lang, "adm_cos_selected", { lines: selectedLines })}\n\n` +
    t(lang, "adm_cos_hint");
  const kb = new InlineKeyboard();
  for (const slot of COSMETIC_SLOTS) {
    const items = cosmeticPool(slot.key);
    const have = items.filter((x) => profile.owned_cosmetics.includes(String(x.id))).length;
    kb.text(`${slot.icon} ${t(lang, slot.labelKey)} ${have}/${items.length}`, `gadmin:cos:${uid}:${slot.key}`).row();
  }
  kb.text(t(lang, "adm_cos_give_all"), `gadmin:cosall:${uid}:all`)
    .text(t(lang, "adm_cos_defaults"), `gadmin:cosall:${uid}:defaults`).row()
    .text(t(lang, "adm_cos_player"), `gadmin:pl:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showCosmeticSlot(ctx: BotCtx, uid: number, slot: string, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const slotCfg = COSMETIC_SLOTS.find((s) => s.key === slot);
  if (!slotCfg) return await showCosmetics(ctx, uid);
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const items = cosmeticPool(slot);
  const owned = new Set(profile.owned_cosmetics.map(String));
  const selected = String(profile.selected_cosmetics?.[slot] || "");
  const selectedItem = items.find((x) => String(x.id) === selected);
  const text = `${t(lang, "adm_cos_slot_title", { icon: slotCfg.icon, label: t(lang, slotCfg.labelKey), uid })}\n\n` +
    `${t(lang, "adm_cos_worn", { name: escapeHtml(selectedItem ? cosmeticName(selectedItem) : "—") })}\n` +
    t(lang, "adm_cos_click");
  const kb = new InlineKeyboard();
  for (const item of items) {
    const id = String(item.id || "");
    if (!id) continue;
    const isBase = BASE_COSMETIC_IDS.has(id);
    const mark = owned.has(id) ? "✅" : "⬜";
    const trophy = item.event_top ? "🏆 " : "";
    const label = `${mark} ${trophy}${cosmeticName(item)}`;
    kb.text(label, isBase ? `gadmin:cos:${uid}:${slot}` : `gadmin:cost:${uid}:${id}`).row();
  }
  kb.text(t(lang, "adm_cos_give_all"), `gadmin:cosall:${uid}:all`)
    .text(t(lang, "adm_cos_defaults"), `gadmin:cosall:${uid}:defaults`).row()
    .text(t(lang, "adm_cos_back"), `gadmin:cos:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showProgress(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const [game, profile] = await Promise.all([
    getPlayerGameStats(ctx.env, uid),
    getOrCreateMetaProfile(ctx.env, uid),
  ]);
  const st: any = profile.stats || {};
  const act1 = Boolean(profile.story_cleared_tanya);
  const act2 = Boolean(st.act2_cleared);
  const tier = Number.isFinite(Number(st.hardmode_best_tier)) ? Number(st.hardmode_best_tier) : -1;
  const mark = (on: boolean) => (on ? "✅" : "❌");
  const text = `${t(lang, "adm_prog_title", { uid })}\n\n` +
    `${t(lang, "adm_prog_act1", { mark: mark(act1), state: t(lang, act1 ? "adm_prog_act1_open" : "adm_prog_act1_closed") })}\n` +
    `${t(lang, "adm_prog_act2", { mark: mark(act2), state: t(lang, act2 ? "adm_prog_act2_open" : "adm_prog_act2_closed") })}\n` +
    `${t(lang, "adm_prog_hard", { tier: tier >= 0 ? `${tier}/10` : t(lang, "adm_prog_not_open"), ap: st.hardmode_ap ?? 0 })}\n` +
    `${t(lang, "adm_prog_max_stage", { n: game?.max_stage || 0 })}\n` +
    `${t(lang, "adm_prog_wave", { n: game?.endless_best_wave || 0 })}\n` +
    `${t(lang, "adm_prog_events", { sonya: st.sonya_runs ?? 0, vlad: st.vlad_solo_wins ?? 0 })}\n\n` +
    t(lang, "adm_prog_note");
  const kb = new InlineKeyboard()
    .text(`${mark(!act1)} ${t(lang, "adm_act1")}`, `gadmin:progt:${uid}:act1`)
    .text(`${mark(!act2)} ${t(lang, "adm_act2")}`, `gadmin:progt:${uid}:act2`).row()
    .text(t(lang, "adm_prog_hard10"), `gadmin:progt:${uid}:hardmode`)
    .text(t(lang, "adm_prog_tier"), `gadmin:proge:${uid}:hardmode_tier`).row()
    .text(t(lang, "adm_prog_max_btn"), `gadmin:proge:${uid}:max_stage`)
    .text(t(lang, "adm_prog_wave_btn"), `gadmin:proge:${uid}:endless_wave`).row()
    .text(t(lang, "adm_prog_rewards"), `gadmin:progevent:${uid}`)
    .text(t(lang, "adm_prog_unlock_all"), `gadmin:progall:${uid}`).row()
    .text(t(lang, "adm_prog_heroes"), `gadmin:proga:${uid}:heroes`)
    .text(t(lang, "adm_prog_cards"), `gadmin:proga:${uid}:cards`).row()
    .text(t(lang, "adm_prog_tree_reset"), `gadmin:proga:${uid}:tree`)
    .text(t(lang, "adm_prog_cases"), `gadmin:proga:${uid}:cases`).row()
    .text(t(lang, "adm_cos_player"), `gadmin:pl:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showPlayerEvents(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const st: any = profile.stats || {};
  const text = `${t(lang, "adm_ev_title", { uid })}\n\n` +
    `${t(lang, "adm_ev_access")}\n` +
    `${t(lang, "adm_ev_runs", { sonya: st.sonya_runs ?? 0, vlad: st.vlad_solo_wins ?? 0 })}\n\n` +
    t(lang, "adm_ev_hint");
  const kb = new InlineKeyboard()
    .text(`Vlad: ${t(lang, "adm_top3")}`, `gadmin:ev:${uid}:ev_vlad_top3`)
    .text(`Vlad: ${t(lang, "adm_top1")}`, `gadmin:ev:${uid}:ev_vlad_top1`).row()
    .text(`Sonya: ${t(lang, "adm_top3")}`, `gadmin:ev:${uid}:ev_sonya_top3`)
    .text(`Sonya: ${t(lang, "adm_top1")}`, `gadmin:ev:${uid}:ev_sonya_top1`).row()
    .text(t(lang, "adm_ev_back"), `gadmin:prog:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showPlayers(ctx: BotCtx, page = 0): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const rows = await getGameLeaderboard(ctx.env, 50);
  const per = 8;
  const maxPage = Math.max(0, Math.ceil(rows.length / per) - 1);
  const p = Math.max(0, Math.min(maxPage, page));
  const slice = rows.slice(p * per, p * per + per);
  const kb = new InlineKeyboard();
  for (const r of slice) {
    kb.text(`${r.rank}. ${clip(String(r.display_name || r.username || r.user_id), 20)} — ${r.best_score}`, `gadmin:pl:${r.user_id}`).row();
  }
  if (p > 0) kb.text("⬅️", `gadmin:players:${p - 1}`);
  if ((p + 1) * per < rows.length) kb.text("➡️", `gadmin:players:${p + 1}`);
  kb.row().text(t(lang, "adm_players_find"), "gadmin:find_player").row();
  kb.text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, t(lang, "adm_players_title", { n: rows.length }), kb);
}

async function showPlayer(ctx: BotCtx, uid: number): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const [stats, profile] = await Promise.all([getPlayerGameStats(ctx.env, uid), getOrCreateMetaProfile(ctx.env, uid)]);
  const handle = stats?.username ? ` (@${escapeHtml(stats.username)})` : "";
  const text = `${t(lang, "adm_player_title", { uid })}\n\n` +
    `${t(lang, "adm_player_name", { name: escapeHtml(stats?.display_name || t(lang, "adm_player_default_name")), handle })}\n` +
    `${t(lang, "adm_player_score", { score: stats?.best_score || 0, stage: stats?.max_stage || 0, wins: stats?.wins_count || 0 })}\n` +
    `${t(lang, "adm_player_damage", { damage: Number(stats?.total_damage || 0).toLocaleString("ru-RU"), runs: stats?.total_runs || 0 })}\n` +
    `${t(lang, "adm_player_wave", { wave: stats?.endless_best_wave || 0, score: stats?.endless_best_score || 0 })}\n\n` +
    t(lang, "adm_player_meta", { level: profile.level, xp: profile.xp, next: profile.xp_next, tugriki: profile.tugriki });
  const kb = new InlineKeyboard()
    .text(t(lang, "adm_btn_score_minus"), `gadmin:pladd:${uid}:-100`).text(t(lang, "adm_btn_score_plus"), `gadmin:pladd:${uid}:100`).text(t(lang, "adm_btn_score_500"), `gadmin:pladd:${uid}:500`).row()
    .text(t(lang, "adm_btn_tugriki_plus"), `gadmin:metaadd:${uid}:100`).text(t(lang, "adm_btn_tugriki_minus"), `gadmin:metaadd:${uid}:-100`).row()
    .text(t(lang, "adm_btn_score_manual"), `gadmin:ed:pl:${uid}:best_score`).text(t(lang, "adm_btn_meta"), `gadmin:plmeta:${uid}`).row()
    .text(t(lang, "adm_btn_content"), `gadmin:prog:${uid}`).text(t(lang, "adm_btn_cosmetics"), `gadmin:cos:${uid}`).row()
    .text(t(lang, "adm_btn_stars"), `gadmin:stars:${uid}`).text(t(lang, "adm_btn_case1"), `gadmin:cases:${uid}:1`).row()
    .text(t(lang, "adm_btn_case5"), `gadmin:cases:${uid}:5`).text(t(lang, "adm_btn_reset"), `gadmin:plreset:${uid}`).row()
    .text(t(lang, "adm_btn_delete"), `gadmin:pldel:${uid}`).row()
    .text(t(lang, "adm_players_back"), "gadmin:players");
  await edit(ctx, text, kb);
}

async function showPlayerMeta(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const stats: any = profile.stats || {};
  const text = `${t(lang, "adm_meta_title", { uid })}\n\n` +
    `${t(lang, "adm_meta_level", { n: profile.level })}\n` +
    `${t(lang, "adm_meta_xp", { xp: profile.xp, next: profile.xp_next })}\n` +
    `${t(lang, "adm_meta_tugriki", { n: profile.tugriki })}\n` +
    `${t(lang, "adm_meta_skill", { n: stats.skill_points_bonus ?? 0 })}\n` +
    `${t(lang, "adm_meta_ap", { n: profile.ascendancy_points_bonus ?? 0 })}\n` +
    `${t(lang, "adm_meta_cases", { n: stats.free_standard_cases ?? 0 })}`;
  const kb = new InlineKeyboard()
    .text(t(lang, "adm_btn_level"), `gadmin:ed:plmeta:${uid}:level`)
    .text(t(lang, "adm_btn_xp"), `gadmin:ed:plmeta:${uid}:xp`).row()
    .text(t(lang, "adm_btn_tugriki"), `gadmin:ed:plmeta:${uid}:tugriki`)
    .text(t(lang, "adm_btn_skills"), `gadmin:ed:plmeta:${uid}:skill_points_bonus`).row()
    .text(t(lang, "adm_btn_ap"), `gadmin:ed:plmeta:${uid}:ascendancy_points_bonus`)
    .text(t(lang, "adm_btn_cases"), `gadmin:ed:plmeta:${uid}:free_standard_cases`).row()
    .text(t(lang, "adm_btn_case1"), `gadmin:cases:${uid}:1`)
    .text(t(lang, "adm_btn_case5"), `gadmin:cases:${uid}:5`).row()
    .text(t(lang, "adm_btn_content"), `gadmin:prog:${uid}`)
    .text(t(lang, "adm_cos_player"), `gadmin:pl:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showRaid(ctx: BotCtx): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const active = await getActiveEventId(ctx.env);
  const ev = await getRaidEvent(ctx.env, active);
  const text = `${t(lang, "adm_raid_title")}\n\n${t(lang, "adm_raid_active", { title: escapeHtml(ev.title), id: ev.event_id })}\n` +
    `${t(lang, "adm_raid_boss", { name: escapeHtml(ev.boss_name) })}\n` +
    `${t(lang, "adm_raid_hp", { cur: ev.current_hp.toLocaleString("ru-RU"), max: ev.max_hp.toLocaleString("ru-RU") })}\n` +
    t(lang, "adm_raid_status", { status: ev.status });
  const kb = new InlineKeyboard()
    .text(t(lang, "adm_btn_boss_hp"), "gadmin:ed:raid:current_hp").text(t(lang, "adm_btn_max_hp"), "gadmin:ed:raid:max_hp").row()
    .text(t(lang, "adm_btn_raid_reset"), "gadmin:raid_reset").text(t(lang, "adm_btn_raid_archive"), "gadmin:raid_archive").row();
  const cfg = baseGameConfig();
  for (const e of cfg.raid_events || []) {
    const id = String(e.id || e.event_id);
    kb.text(`${id === active ? "✅ " : ""}${e.title || id}`, `gadmin:raid_set:${id}`).row();
  }
  kb.text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, text, kb);
}

async function showSettings(ctx: BotCtx): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const ov = await getGameOverrides(ctx.env);
  const s = ov.settings || {};
  const testers = Array.isArray(s.maintenance_testers) ? s.maintenance_testers : [];
  const state = (on: unknown) => t(lang, on ? "adm_on" : "adm_off");
  const text = `${t(lang, "adm_set_title")}\n\n` +
    `${t(lang, "adm_set_maint", { state: state(s.maintenance) })}\n` +
    `${t(lang, "adm_set_freeze", { state: state(s.freeze_leaderboard) })}\n` +
    `${t(lang, "adm_set_announce", { text: s.announcement ? escapeHtml(s.announcement) : "—" })}\n` +
    `${t(lang, "adm_set_patch", { text: s.patch_note_text ? escapeHtml(s.patch_note_text) : "—" })}\n` +
    `${t(lang, "adm_set_testers", { n: testers.length })}\n` +
    t(lang, "adm_set_maint_msg", { text: escapeHtml(s.maintenance_msg || "—") });
  const kb = new InlineKeyboard()
    .text(t(lang, "adm_btn_maint", { state: state(s.maintenance) }), "gadmin:tog:maint")
    .text(t(lang, "adm_btn_freeze", { state: state(s.freeze_leaderboard) }), "gadmin:tog:freeze").row()
    .text(t(lang, "adm_btn_maint_msg"), "gadmin:ed:st:maintenance_msg")
    .text(t(lang, "adm_btn_announce"), "gadmin:ed:st:announcement").row()
    .text(t(lang, "adm_btn_testers"), "gadmin:testers")
    .text(t(lang, "adm_btn_patch"), "gadmin:ed:st:patch_note_text").row()
    .text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, text, kb);
}

async function showTesters(ctx: BotCtx): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const ov = await getGameOverrides(ctx.env);
  const list: any[] = Array.isArray(ov.settings?.maintenance_testers) ? ov.settings.maintenance_testers : [];
  const kb = new InlineKeyboard();
  list.slice(0, 20).forEach((tester, i) => {
    const label = typeof tester === "string" ? tester : tester.label || tester.username || tester.uid;
    kb.text(`❌ ${clip(String(label), 24)}`, `gadmin:tester_del:${i}`).row();
  });
  kb.text(t(lang, "adm_btn_tester_add"), "gadmin:tester_add").row().text(t(lang, "adm_settings_back"), "gadmin:settings");
  await edit(ctx, `${t(lang, "adm_testers_title")}\n\n${list.length ? t(lang, "adm_testers_delete_hint") : t(lang, "adm_testers_empty")}`, kb);
}

function balanceInfo(ov: Record<string, any>, path: string): { labelKey: StringKey; standard: number; current: number } | null {
  const base: any = baseGameConfig();
  const hero = base.hero || {};
  const defaults: Record<string, { labelKey: StringKey; standard: number; current: number }> = {
    "hero.max_hp": {
      labelKey: "adm_bal_hero_hp",
      standard: Number(hero.max_hp || 0),
      current: Number(ov.hero?.max_hp ?? hero.max_hp ?? 0),
    },
    "hero.ult_dmg": {
      labelKey: "adm_bal_ult_dmg",
      standard: Number(hero.ult?.dmg || 0),
      current: Number(ov.hero?.ult_dmg ?? hero.ult?.dmg ?? 0),
    },
    "multipliers.player_dmg": { labelKey: "adm_bal_player_dmg", standard: 1, current: Number(ov.multipliers?.player_dmg ?? 1) },
    "multipliers.enemy_hp": { labelKey: "adm_bal_enemy_hp", standard: 1, current: Number(ov.multipliers?.enemy_hp ?? 1) },
    "multipliers.enemy_dmg": { labelKey: "adm_bal_enemy_dmg", standard: 1, current: Number(ov.multipliers?.enemy_dmg ?? 1) },
    "multipliers.score": { labelKey: "adm_bal_score", standard: 1, current: Number(ov.multipliers?.score ?? 1) },
  };
  return defaults[path] || null;
}

async function showBalance(ctx: BotCtx): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const ov = await getGameOverrides(ctx.env);
  const paths = [
    "hero.max_hp",
    "hero.ult_dmg",
    "multipliers.player_dmg",
    "multipliers.enemy_hp",
    "multipliers.enemy_dmg",
    "multipliers.score",
  ];
  const lines = paths.map((path) => {
    const info = balanceInfo(ov, path);
    return info ? `• ${t(lang, info.labelKey)}: <b>${info.standard}</b> → <b>${info.current}</b>` : "";
  }).filter(Boolean);
  const custom = Object.keys(ov).filter((k) => k !== "settings" && !paths.some((p) => p.split(".")[0] === k));
  const text = `${t(lang, "adm_bal_title")}\n\n${t(lang, "adm_bal_lines", { lines: lines.join("\n") })}\n\n` +
    (custom.length ? `${t(lang, "adm_bal_custom", { list: escapeHtml(custom.join(", ")) })}\n\n` : "") +
    t(lang, "adm_bal_hint");
  const kb = new InlineKeyboard()
    .text(t(lang, "adm_btn_hero_hp"), "gadmin:ed:balance:hero.max_hp")
    .text(t(lang, "adm_btn_ult_dmg"), "gadmin:ed:balance:hero.ult_dmg").row()
    .text(t(lang, "adm_btn_player_dmg"), "gadmin:ed:balance:multipliers.player_dmg")
    .text(t(lang, "adm_btn_enemy_hp"), "gadmin:ed:balance:multipliers.enemy_hp").row()
    .text(t(lang, "adm_btn_enemy_dmg"), "gadmin:ed:balance:multipliers.enemy_dmg")
    .text(t(lang, "adm_btn_score_mult"), "gadmin:ed:balance:multipliers.score").row()
    .text(t(lang, "adm_btn_balance_reset"), "gadmin:balance_reset")
    .text(t(lang, "adm_btn_json"), "gadmin:ed:balance:json").row()
    .text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, text, kb);
}

const PAY_ICONS: Record<string, string> = {
  done: "✅",
  completed: "✅",
  pending: "⏳",
  failed: "❌",
  processing: "🔄",
  telegram_refunded: "↩️",
  revocation_pending: "↩️",
  reconciliation_required: "⚠️",
  requested: "🕓",
};

async function showPayments(ctx: BotCtx, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const rows = await recentPaymentEvents(ctx.env, 8);
  const items = rows.map((r) => t(lang, "adm_pay_item", {
    icon: PAY_ICONS[r.status] || "•",
    status: escapeHtml(r.status),
    kind: escapeHtml(r.kind),
    attempts: r.attempts,
    short: escapeHtml(r.id.slice(0, 60)),
    error: escapeHtml((r.last_error || "—").slice(0, 120)),
  }));
  const text = `${t(lang, "adm_pay_title")}\n\n` +
    (items.length ? items.join("\n\n") : t(lang, "adm_pay_empty")) +
    `\n\n${t(lang, "adm_pay_note")}`;
  const kb = new InlineKeyboard();
  for (const r of rows) {
    if (r.kind !== "successful_payment" || (r.status !== "pending" && r.status !== "failed")) continue;
    kb.text(`${PAY_ICONS[r.status] || ""} ${t(lang, "adm_pay_retry")} ${r.id.slice(0, 20)}`, `gadmin:payretry:${r.seq}`).row();
  }
  kb.text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, notice ? `${notice}\n\n${text}` : text, kb);
}

interface StarsProduct {
  sku: string;
  title: string;
  stars: number;
  tugriki: number;
}

/** Shop catalog from the game Worker: the bot does not duplicate prices. */
async function starsCatalog(env: Env): Promise<StarsProduct[]> {
  const base = String(env.GAME_URL || "").replace(/\/+$/, "");
  if (!base) return [];
  try {
    const res = await fetch(`${base}/api/game/payments/config`, { signal: AbortSignal.timeout(5000) });
    if (!res.ok) return [];
    const data = (await res.json()) as { products?: unknown };
    if (!Array.isArray(data.products)) return [];
    return data.products
      .map((p: any) => ({
        sku: String(p?.sku || ""),
        title: String(p?.title || p?.sku || ""),
        stars: Math.trunc(Number(p?.stars) || 0),
        tugriki: Math.trunc(Number(p?.tugriki) || 0),
      }))
      .filter((p) => p.sku && p.stars > 0 && p.tugriki > 0);
  } catch {
    return [];
  }
}

async function showStars(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const [profile, paid, products] = await Promise.all([
    getOrCreateMetaProfile(ctx.env, uid),
    getPremiumTugriki(ctx.env, uid),
    starsCatalog(ctx.env),
  ]);
  const lines = products.map((p) => t(lang, "adm_stars_line", {
    stars: p.stars,
    tugriki: p.tugriki,
    title: escapeHtml(p.title),
  }));
  const text = `${t(lang, "adm_stars_title", { uid })}\n\n` +
    `${t(lang, "adm_stars_balance", { n: profile.tugriki, paid })}\n\n` +
    (lines.length ? lines.join("\n") : t(lang, "adm_stars_unavailable")) +
    `\n\n${t(lang, "adm_stars_note")}`;
  const kb = new InlineKeyboard();
  for (const p of products) kb.text(`⭐ ${p.stars} → ${p.tugriki}`, `gadmin:stargrant:${uid}:${p.sku}`).row();
  kb.text(t(lang, "adm_cos_player"), `gadmin:pl:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

interface PromoRow {
  code: string;
  reward_json: string;
  max_uses: number;
  used_count: number;
  active: number;
}

function formatPromoRewardSummary(raw: string): string {
  const rw = jparse<Record<string, any>>(raw, {});
  const parts: string[] = [];
  if (Number(rw.tugriki) > 0) parts.push(`${rw.tugriki} 🪙`);
  if (Number(rw.tugriki_paid) > 0) parts.push(`${rw.tugriki_paid} 💠 ЗТ`);
  if (Number(rw.free_cases) > 0) parts.push(`${rw.free_cases} кейс.`);
  if (Number(rw.free_vip_cases) > 0) parts.push(`${rw.free_vip_cases} VIP-к.`);
  if (Number(rw.bp_xp) > 0) parts.push(`${rw.bp_xp} БП XP`);
  if (rw.cosmetic) parts.push(`🎨 ${String(rw.cosmetic)}`);
  return parts.length ? parts.join(" · ") : "пусто";
}

function parsePromoRewardTokens(tokens: string[]): { rewards: Record<string, any>; maxUses?: number } {
  const rewards: Record<string, any> = {};
  let maxUses: number | undefined;
  for (const tok of tokens) {
    const m = /^([^=:]+)[=:](.+)$/.exec(tok.trim());
    if (!m) continue;
    const k = m[1].toLowerCase();
    const vRaw = m[2].trim();
    const n = Math.trunc(Number(vRaw));
    if (["tug", "tugriki", "тугр", "тугрики"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.tugriki = Math.min(100_000, n);
    } else if (["zt", "зт", "paid", "tugriki_paid", "stars"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.tugriki_paid = Math.min(50_000, n);
    } else if (["cases", "case", "free_cases", "кейс", "кейсы"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.free_cases = Math.min(50, n);
    } else if (["vipcases", "vip", "free_vip_cases", "вип", "випкейс"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.free_vip_cases = Math.min(20, n);
    } else if (["xp", "bp", "bp_xp", "бп", "опыт"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.bp_xp = Math.min(5000, n);
    } else if (["uses", "max", "max_uses", "лимит", "активаций"].includes(k) && Number.isFinite(n) && n > 0) {
      maxUses = Math.min(100_000, n);
    } else if (["cos", "cosmetic", "кос", "косметика"].includes(k) && vRaw) {
      rewards.cosmetic = vRaw.slice(0, 64);
    }
  }
  return { rewards, maxUses };
}

async function showPromos(ctx: BotCtx, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  let rows: PromoRow[] = [];
  try {
    rows = await all<PromoRow>(
      ctx.env,
      "SELECT code, reward_json, max_uses, used_count, active FROM promo_codes ORDER BY active DESC, code ASC LIMIT 25",
    );
  } catch {
    await edit(
      ctx,
      "⚠️ Таблица <code>promo_codes</code> ещё не создана в D1. Примени миграцию <code>0028_monetization_pass.sql</code>.",
      new InlineKeyboard().text(t(lang, "adm_back"), "gadmin:home"),
    );
    return;
  }
  const lines = rows.length
    ? rows.map((r) => `${r.active ? "🟢" : "🔴"} <code>${escapeHtml(r.code)}</code> (${r.used_count}/${r.max_uses}) — ${escapeHtml(formatPromoRewardSummary(r.reward_json))}`).join("\n")
    : "Пока промокодов нет.";
  const text = `🎟 <b>Управление промокодами</b>\n\n${lines}\n\nНажми на промокод, чтобы изменить, отключить или удалить.`;
  const kb = new InlineKeyboard()
    .text("➕ Создать промокод", "gadmin:promo_new")
    .text("⚡ Быстрый промо", "gadmin:promo_quick").row();
  for (const r of rows.slice(0, 12)) {
    kb.text(`${r.active ? "🟢" : "🔴"} ${r.code} (${r.used_count}/${r.max_uses})`, `gadmin:promo:${r.code}`).row();
  }
  kb.text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showPromoDetail(ctx: BotCtx, code: string, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const row = await first<PromoRow>(
    ctx.env,
    "SELECT code, reward_json, max_uses, used_count, active FROM promo_codes WHERE code = ?",
    code,
  );
  if (!row) return await showPromos(ctx, "Промокод не найден");
  const text = `🎟 <b>Промокод <code>${escapeHtml(row.code)}</code></b>\n\n` +
    `Статус: <b>${row.active ? "🟢 Активен" : "🔴 Выключен"}</b>\n` +
    `Использован: <b>${row.used_count} / ${row.max_uses}</b>\n` +
    `Награды: <b>${escapeHtml(formatPromoRewardSummary(row.reward_json))}</b>`;
  const kb = new InlineKeyboard()
    .text(row.active ? "🔴 Выключить" : "🟢 Включить", `gadmin:promo_tog:${row.code}`).row()
    .text("🎁 Изменить награды", `gadmin:promo_ed:${row.code}:rewards`)
    .text("🔢 Лимит активаций", `gadmin:promo_ed:${row.code}:uses`).row()
    .text("🗑 Удалить", `gadmin:promo_del:${row.code}`).row()
    .text("⬅️ К списку промокодов", "gadmin:promos");
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showLogs(ctx: BotCtx): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const rows = await recentAdminLog(ctx.env, 12);
  const text = `${t(lang, "adm_logs_title")}\n\n` +
    (rows.length
      ? rows.map((r) => t(lang, "adm_logs_line", {
          ts: escapeHtml(String(r.ts || "").slice(0, 16)),
          who: escapeHtml(r.admin_username ? `@${r.admin_username}` : String(r.admin_id ?? "?")),
          action: escapeHtml(r.action || "?"),
          detail: escapeHtml(String(r.detail || "").slice(0, 80)),
        })).join("\n")
      : t(lang, "adm_logs_empty"));
  await edit(ctx, text, new InlineKeyboard().text(t(lang, "adm_back"), "gadmin:home"));
}

export async function handleAdminCallback(ctx: BotCtx, data: string): Promise<void> {
  const env = ctx.env;
  const parts = data.split(":");
  const lang = await chatLang(env, ctx.chat!.id);
  try {
    if (data === "gadmin:home") {
      const [agg, profiles] = await Promise.all([getGameAggregateStats(env), import("../db/targets").then((m) => m.getAllTargetProfiles(env))]);
      const lang = await chatLang(env, ctx.chat!.id);
      await edit(ctx, await renderAdminHomeText(env, Object.keys(profiles).length, Object.values(profiles).filter((p) => p.auto_poop).length, agg, lang), adminHomeKb(lang));
      return;
    }
    if (data === "gadmin:stats") return await showStats(ctx);
    if (data.startsWith("gadmin:players")) return await showPlayers(ctx, safeInt(parts[2], 0, 20, 0));
    if (data === "gadmin:find_player") {
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: "find_player" });
      await ctx.reply(`${t(lang, "adm_find_prompt")}\n${t(lang, "adm_cancel_hint")}`);
      return;
    }
    if (parts[1] === "pl" && parts[2]) {
      const uid = safeInt(parts[2], 1, Number.MAX_SAFE_INTEGER, 0);
      if (uid) return await showPlayer(ctx, uid);
      return;
    }
    if (data.startsWith("gadmin:plmeta:")) return await showPlayerMeta(ctx, Number(parts[2]));
    if (data === "gadmin:cases_all") return await showCasesAll(ctx);
    if (data.startsWith("gadmin:cases_all:")) return await showCasesAll(ctx, safeInt(parts[2], 1, 100, 1));
    if (data.startsWith("gadmin:cases_all_ok:")) {
      const n = safeInt(parts[2], 1, 100, 1);
      const updated = await adminGiveCasesToAll(env, n);
      await edit(ctx, t(lang, "adm_cases_done", { n, updated }),
        new InlineKeyboard().text(t(lang, "adm_cases_more"), "gadmin:cases_all").text(t(lang, "adm_admin_home"), "gadmin:home"));
      return;
    }
    if (data.startsWith("gadmin:cases:")) {
      const uid = Number(parts[2]);
      const delta = safeInt(parts[3], -100, 100, 1);
      const value = await adminAddCases(env, uid, delta);
      return await showPlayerMeta(ctx, uid, t(lang, "adm_cases_now", { n: value }));
    }
    if (data.startsWith("gadmin:cosall_ok:")) {
      const uid = Number(parts[2]);
      const mode = parts[3] === "defaults" ? "defaults" : "all";
      await adminSetCosmeticsMode(env, uid, mode);
      return await showCosmetics(ctx, uid, mode === "all" ? t(lang, "adm_cos_all_given") : t(lang, "adm_cos_defaults_kept"));
    }
    if (data.startsWith("gadmin:cosall:")) {
      const uid = Number(parts[2]);
      const mode = parts[3] === "defaults" ? "defaults" : "all";
      const label = t(lang, mode === "all" ? "adm_cos_confirm_all" : "adm_cos_confirm_defaults");
      await edit(ctx, t(lang, "adm_cos_confirm", { label, uid }),
        new InlineKeyboard().text(t(lang, "adm_yes"), `gadmin:cosall_ok:${uid}:${mode}`).text(t(lang, "adm_cancel"), `gadmin:cos:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:cost:")) {
      const uid = Number(parts[2]);
      const cid = parts.slice(3).join(":");
      const profile = await getOrCreateMetaProfile(env, uid);
      const isOwned = profile.owned_cosmetics.includes(cid);
      const res = await adminSetCosmeticOwned(env, uid, cid, !isOwned);
      if (!res.ok) {
        await ctx.reply(`⚠️ ${escapeHtml(res.error || t(lang, "adm_cos_edit_failed"))}`).catch(() => undefined);
        return;
      }
      const slot = COSMETIC_SLOTS.find((s) => cosmeticPool(s.key).some((x) => String(x.id) === cid))?.key || "frames";
      return await showCosmeticSlot(ctx, uid, slot, isOwned ? t(lang, "adm_cos_item_closed") : t(lang, "adm_cos_item_opened"));
    }
    if (data.startsWith("gadmin:cos:")) {
      const uid = Number(parts[2]);
      const slot = parts[3] || "";
      if (slot) return await showCosmeticSlot(ctx, uid, slot);
      return await showCosmetics(ctx, uid);
    }
    if (data.startsWith("gadmin:progall_ok:")) {
      const uid = Number(parts[2]);
      await adminUnlockAllContent(env, uid);
      return await showProgress(ctx, uid, t(lang, "adm_prog_unlocked"));
    }
    if (data.startsWith("gadmin:progall:")) {
      const uid = Number(parts[2]);
      await edit(ctx, t(lang, "adm_prog_confirm_unlock", { uid }),
        new InlineKeyboard().text(t(lang, "adm_yes_open"), `gadmin:progall_ok:${uid}`).text(t(lang, "adm_cancel"), `gadmin:prog:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:progt:")) {
      const uid = Number(parts[2]);
      const flag = parts[3] || "";
      if (flag === "act1") {
        const prof = await getOrCreateMetaProfile(env, uid);
        await adminSetStoryCleared(env, uid, !prof.story_cleared_tanya);
        return await showProgress(ctx, uid);
      }
      if (flag === "act2") {
        const prof = await getOrCreateMetaProfile(env, uid);
        await adminSetProgressField(env, uid, "act2_cleared", prof.stats.act2_cleared ? 0 : 1);
        return await showProgress(ctx, uid);
      }
      if (flag === "hardmode") {
        await adminSetProgressField(env, uid, "hardmode_best_tier", 10);
        return await showProgress(ctx, uid);
      }
      return await showProgress(ctx, uid);
    }
    if (data.startsWith("gadmin:progevent:")) return await showPlayerEvents(ctx, Number(parts[2]));
    if (data.startsWith("gadmin:ev:")) {
      const uid = Number(parts[2]);
      const action = parts[3] || "";
      const result = await adminMetaAction(env, uid, action);
      return await showPlayerEvents(ctx, uid, result);
    }
    if (data.startsWith("gadmin:proge:")) {
      const uid = Number(parts[2]);
      const field = parts[3] || "";
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: `prog:${uid}:${field}` });
      const hint = field === "max_stage"
        ? t(lang, "adm_hint_stage")
        : field === "endless_wave"
          ? t(lang, "adm_hint_wave")
          : t(lang, "adm_hint_tier");
      await ctx.reply(`${hint}\n${t(lang, "adm_cancel_hint")}`);
      return;
    }
    if (data.startsWith("gadmin:proga_ok:")) {
      const uid = Number(parts[2]);
      if (parts[3] === "tree") await adminMetaAction(env, uid, "reset_tree");
      return await showProgress(ctx, uid, t(lang, "adm_prog_tree_reset_ok"));
    }
    if (data.startsWith("gadmin:proga:")) {
      const uid = Number(parts[2]);
      const action = parts[3] || "";
      if (action === "tree") {
        await edit(ctx, t(lang, "adm_prog_confirm_tree", { uid }),
          new InlineKeyboard().text(t(lang, "adm_yes"), `gadmin:proga_ok:${uid}:tree`).text(t(lang, "adm_cancel"), `gadmin:prog:${uid}`));
        return;
      }
      if (action === "heroes") {
        const msg = await adminMetaAction(env, uid, "all_heroes");
        return await showProgress(ctx, uid, msg);
      }
      if (action === "cards") {
        const msg = await adminMetaAction(env, uid, "cards_10");
        return await showProgress(ctx, uid, msg);
      }
      if (action === "cases") {
        await adminAddCases(env, uid, 10);
        return await showProgress(ctx, uid, t(lang, "adm_prog_cases_ok"));
      }
      return await showProgress(ctx, uid);
    }
    if (data.startsWith("gadmin:prog:")) return await showProgress(ctx, Number(parts[2]));
    if (data === "gadmin:raid") return await showRaid(ctx);
    if (data === "gadmin:settings") return await showSettings(ctx);
    if (data === "gadmin:testers") return await showTesters(ctx);
    if (data === "gadmin:balance") return await showBalance(ctx);
    if (data === "gadmin:payments") return await showPayments(ctx);
    if (data === "gadmin:promos") return await showPromos(ctx);
    if (data === "gadmin:promo_new") {
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: "promo_create" });
      await ctx.reply(
        `🎟 <b>Создание промокода</b>\n\n` +
        `Пришли одной строкой: <code>КОД параметры...</code>\n\n` +
        `<b>Доступные награды:</b>\n` +
        `• <code>tug=500</code> (или <code>тугр=500</code>) — 🪙 обычные Тугрики\n` +
        `• <code>zt=100</code> (или <code>зт=100</code>) — 💠 Звёздные тугрики\n` +
        `• <code>cases=2</code> (или <code>кейс=2</code>) — стандартные кейсы\n` +
        `• <code>vipcases=1</code> (или <code>вип=1</code>) — VIP-кейсы\n` +
        `• <code>xp=150</code> (или <code>бп=150</code>) — опыт Пропуска Смены\n` +
        `• <code>cos=frame_diamond_94</code> — ID косметики\n` +
        `• <code>uses=100</code> (или <code>лимит=100</code>) — макс. активаций (по умолч. 100)\n\n` +
        `<b>Пример:</b>\n<code>BIYSK26 tug=500 zt=100 cases=2 xp=100 uses=50</code>\n\n` +
        t(lang, "adm_cancel_hint"),
      );
      return;
    }
    if (data === "gadmin:promo_quick") {
      const rnd = Math.random().toString(36).slice(2, 6).toUpperCase();
      const code = `DYMOK${rnd}`;
      const rw = { tugriki: 300, tugriki_paid: 50, free_cases: 1, bp_xp: 75 };
      await run(
        env,
        "INSERT OR REPLACE INTO promo_codes (code, reward_json, max_uses, used_count, active) VALUES (?, ?, 50, 0, 1)",
        code,
        JSON.stringify(rw),
      );
      await logAdminAction(env, ctx.from!.id, ctx.from?.username || null, "promo_create", `${code} quick`);
      return await showPromoDetail(ctx, code, `Создан промокод ${code}`);
    }
    if (data.startsWith("gadmin:promo_tog:")) {
      const code = parts[2] || "";
      await run(env, "UPDATE promo_codes SET active = CASE WHEN active = 1 THEN 0 ELSE 1 END WHERE code = ?", code);
      await logAdminAction(env, ctx.from!.id, ctx.from?.username || null, "promo_toggle", code);
      return await showPromoDetail(ctx, code, "Статус обновлён");
    }
    if (data.startsWith("gadmin:promo_ed:")) {
      const code = parts[2] || "";
      const mode = parts[3] || "rewards";
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: `promo_${mode}:${code}` });
      await ctx.reply(
        mode === "uses"
          ? `🔢 Пришли новый лимит активаций для <code>${escapeHtml(code)}</code> (целое число, например <code>200</code>).\n${t(lang, "adm_cancel_hint")}`
          : `🎁 Пришли новые награды для <code>${escapeHtml(code)}</code>.\nПример: <code>tug=400 zt=100 cases=1 vipcases=1 xp=100</code>\n${t(lang, "adm_cancel_hint")}`,
      );
      return;
    }
    if (data.startsWith("gadmin:promo_del:")) {
      const code = parts[2] || "";
      await edit(
        ctx,
        `🗑 Удалить промокод <code>${escapeHtml(code)}</code> навсегда?`,
        new InlineKeyboard()
          .text("Да, удалить", `gadmin:promo_del_ok:${code}`)
          .text(t(lang, "adm_cancel"), `gadmin:promo:${code}`),
      );
      return;
    }
    if (data.startsWith("gadmin:promo_del_ok:")) {
      const code = parts[2] || "";
      await run(env, "DELETE FROM promo_codes WHERE code = ?", code);
      await logAdminAction(env, ctx.from!.id, ctx.from?.username || null, "promo_delete", code);
      return await showPromos(ctx, `Промокод ${code} удалён`);
    }
    if (data.startsWith("gadmin:promo:")) {
      const code = parts[2] || "";
      if (code) return await showPromoDetail(ctx, code);
      return await showPromos(ctx);
    }
    if (data === "gadmin:logs") return await showLogs(ctx);
    if (data.startsWith("gadmin:stars:")) {
      const uid = safeInt(parts[2], 1, Number.MAX_SAFE_INTEGER, 0);
      if (uid) return await showStars(ctx, uid);
      return;
    }
    if (data.startsWith("gadmin:stargrant_ok:")) {
      const uid = safeInt(parts[2], 1, Number.MAX_SAFE_INTEGER, 0);
      const sku = parts.slice(3).join(":");
      const product = uid ? (await starsCatalog(env)).find((p) => p.sku === sku) : null;
      if (!uid || !product) {
        if (uid) await showStars(ctx, uid, t(lang, "adm_stars_gone"));
        return;
      }
      await adminGrantPaidTugriki(env, uid, product.tugriki);
      await logAdminAction(env, ctx.from!.id, ctx.from?.username || null, "stars_grant", `${uid} ${sku} ${product.stars} stars -> +${product.tugriki}`);
      return await showStars(ctx, uid, t(lang, "adm_stars_done", { stars: product.stars, tugriki: product.tugriki }));
    }
    if (data.startsWith("gadmin:stargrant:")) {
      const uid = safeInt(parts[2], 1, Number.MAX_SAFE_INTEGER, 0);
      const sku = parts.slice(3).join(":");
      const product = uid ? (await starsCatalog(env)).find((p) => p.sku === sku) : null;
      if (!uid) return;
      if (!product) return await showStars(ctx, uid, t(lang, "adm_stars_gone"));
      await edit(ctx, t(lang, "adm_stars_confirm", { title: escapeHtml(product.title), stars: product.stars, tugriki: product.tugriki }),
        new InlineKeyboard().text(t(lang, "adm_yes"), `gadmin:stargrant_ok:${uid}:${sku}`).text(t(lang, "adm_cancel"), `gadmin:stars:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:payretry:")) {
      const seq = safeInt(parts[2], 1, Number.MAX_SAFE_INTEGER, 0);
      const row = seq ? await paymentEventBySeq(env, seq) : null;
      if (!row) return await showPayments(ctx, t(lang, "adm_pay_retry_missing"));
      const ok = await processPaymentEvent(env, row);
      return await showPayments(ctx, t(lang, ok ? "adm_pay_retry_ok" : "adm_pay_retry_fail"));
    }
    if (data === "gadmin:balance_reset") {
      const ov = await getGameOverrides(env);
      await saveGameOverrides(env, { settings: ov.settings || {} });
      return await showBalance(ctx);
    }

    if (data === "gadmin:tog:maint" || data === "gadmin:tog:freeze") {
      const ov = await getGameOverrides(env);
      ov.settings = ov.settings || {};
      const key = data.endsWith("maint") ? "maintenance" : "freeze_leaderboard";
      ov.settings[key] = !ov.settings[key];
      await saveGameOverrides(env, ov);
      return await showSettings(ctx);
    }
    if (data.startsWith("gadmin:raid_set:")) {
      const id = parts[2] || "";
      const known = (baseGameConfig().raid_events || []).some((e: any) => String(e.id || e.event_id) === id);
      if (!known) return await showRaid(ctx);
      await setActiveEvent(env, id);
      return await showRaid(ctx);
    }
    if (data === "gadmin:raid_reset") {
      await resetRaidEvent(env);
      return await showRaid(ctx);
    }
    if (data === "gadmin:raid_archive") {
      const active = await getActiveEventId(env);
      const ev = await getRaidEvent(env, active);
      await edit(ctx, t(lang, "adm_raid_archive_confirm", { title: escapeHtml(ev.title), id: escapeHtml(ev.event_id) }),
        new InlineKeyboard().text(t(lang, "adm_raid_yes_archive"), `gadmin:raid_archive_ok:${active}`).text(t(lang, "adm_cancel"), "gadmin:raid"));
      return;
    }
    if (data.startsWith("gadmin:raid_archive_ok:")) {
      await setEventStatus(env, parts[2] || "", "archived");
      return await showRaid(ctx);
    }
    if (data.startsWith("gadmin:pladd:")) {
      const uid = Number(parts[2]);
      const delta = safeInt(parts[3], -100000, 100000, 0);
      const stats = await getPlayerGameStats(env, uid);
      if (!stats) {
        await ctx.reply(t(lang, "adm_player_not_found"));
        return;
      }
      await adminUpdatePlayerScore(env, uid, "best_score", Math.max(0, stats.best_score + delta));
      return await showPlayer(ctx, uid);
    }
    if (data.startsWith("gadmin:metaadd:")) {
      const uid = Number(parts[2]);
      const delta = safeInt(parts[3], -100000, 100000, 0);
      const prof = await getOrCreateMetaProfile(env, uid);
      await adminUpdateMeta(env, uid, "tugriki", Math.max(0, Number(prof.tugriki || 0) + delta));
      return await showPlayer(ctx, uid);
    }
    if (data.startsWith("gadmin:plreset:")) {
      const uid = Number(parts[2]);
      await edit(ctx, t(lang, "adm_player_reset_confirm", { uid }), new InlineKeyboard().text(t(lang, "adm_yes"), `gadmin:plreset_ok:${uid}`).text(t(lang, "adm_cancel"), `gadmin:pl:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:plreset_ok:")) {
      const uid = Number(parts[2]);
      await adminResetSinglePlayerKeepName(env, uid);
      return await showPlayer(ctx, uid);
    }
    if (data.startsWith("gadmin:pldel:")) {
      const uid = Number(parts[2]);
      await edit(ctx, t(lang, "adm_player_delete_confirm", { uid }), new InlineKeyboard().text(t(lang, "adm_yes_delete"), `gadmin:pldelok:${uid}`).text(t(lang, "adm_cancel"), `gadmin:pl:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:pldelok:")) {
      await adminDeleteGamePlayer(env, Number(parts[2]));
      return await showPlayers(ctx);
    }
    if (data === "gadmin:reset_scores") {
      await edit(ctx, t(lang, "adm_reset_confirm"), new InlineKeyboard().text(t(lang, "adm_reset_yes"), "gadmin:reset_scores_ok").text(t(lang, "adm_cancel"), "gadmin:home"));
      return;
    }
    if (data === "gadmin:reset_scores_ok") {
      await resetAllGameScoresKeepNames(env);
      await edit(ctx, t(lang, "adm_reset_done"), new InlineKeyboard().text(t(lang, "adm_back"), "gadmin:home"));
      return;
    }
    if (data === "gadmin:wipe") {
      await edit(ctx, t(lang, "adm_wipe_confirm"), new InlineKeyboard().text(t(lang, "adm_wipe_yes"), "gadmin:wipe_ok").text(t(lang, "adm_cancel"), "gadmin:home"));
      return;
    }
    if (data === "gadmin:wipe_ok") {
      await resetAllPlayerProgressKeepNames(env);
      await edit(ctx, t(lang, "adm_wipe_done"), new InlineKeyboard().text(t(lang, "adm_back"), "gadmin:home"));
      return;
    }
    if (data.startsWith("gadmin:ed:")) {
      const spec = data.slice("gadmin:ed:".length);
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec });
      let hint: string;
      if (spec === "balance:json") {
        hint = t(lang, "adm_hint_json");
      } else if (spec.startsWith("balance:")) {
        const ov = await getGameOverrides(env);
        const info = balanceInfo(ov, spec.slice("balance:".length));
        hint = info
          ? t(lang, "adm_hint_balance", { label: t(lang, info.labelKey), std: info.standard, cur: info.current })
          : t(lang, "adm_hint_value", { spec: escapeHtml(spec) });
      } else if (spec.startsWith("st:")) {
        hint = t(lang, "adm_hint_value_clear", { spec: escapeHtml(spec) });
      } else if (spec === "cases_all") {
        hint = t(lang, "adm_hint_cases");
      } else {
        hint = t(lang, "adm_hint_value", { spec: escapeHtml(spec) });
      }
      await ctx.reply(`${hint}\n${t(lang, "adm_cancel_hint")}`);
      return;
    }
    if (data === "gadmin:announce") {
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: "st:announcement" });
      await ctx.reply(t(lang, "adm_announce_prompt"));
      return;
    }
    if (data === "gadmin:tester_add") {
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: "tester" });
      await ctx.reply(t(lang, "adm_tester_prompt"));
      return;
    }
    if (data.startsWith("gadmin:tester_del:")) {
      const ov = await getGameOverrides(env);
      const list: any[] = Array.isArray(ov.settings?.maintenance_testers) ? ov.settings.maintenance_testers : [];
      const idx = Number(parts[2]);
      if (!Number.isInteger(idx) || idx < 0 || idx >= list.length) return await showTesters(ctx);
      list.splice(idx, 1);
      ov.settings = ov.settings || {};
      ov.settings.maintenance_testers = list;
      await saveGameOverrides(env, ov);
      return await showTesters(ctx);
    }
  } catch (e) {
    console.error("gadmin callback", data, e);
    await ctx.reply(t(lang, "adm_action_error")).catch(() => undefined);
  }
}

export async function handleAdminInput(ctx: BotCtx): Promise<boolean> {
  const flow = await getFlow(ctx.env, ctx.from!.id);
  if (!flow) return false;
  if (flow.state !== "gadmin_value") return false;
  const rawText = (ctx.message?.text || "").trim();
  if (!rawText || rawText.startsWith("/") || NAV_TEXTS.has(rawText)) return false;
  const spec = String(flow.data.spec || "");
  const text = spec.startsWith("st:") && rawText === "-" ? "" : rawText;
  const env = ctx.env;
  const lang = await chatLang(env, ctx.chat!.id);
  try {
    if (spec === "promo_create") {
      const tokens = text.split(/\s+/).filter(Boolean);
      const code = String(tokens[0] || "").trim().toUpperCase().replace(/[^A-Z0-9_-]/g, "").slice(0, 32);
      if (!code || code.length < 3) {
        await ctx.reply("❌ Код должен содержать минимум 3 латинских символа или цифры (например: <code>BIYSK26 tug=500 zt=100</code>).");
        return true;
      }
      const parsed = parsePromoRewardTokens(tokens.slice(1));
      if (!Object.keys(parsed.rewards).length) {
        await ctx.reply("❌ Укажи хотя бы одну награду. Пример: <code>BIYSK26 tug=500 zt=100 cases=2 xp=100 uses=50</code>");
        return true;
      }
      const maxUses = parsed.maxUses ?? 100;
      await run(
        env,
        `INSERT INTO promo_codes (code, reward_json, max_uses, used_count, active)
         VALUES (?, ?, ?, 0, 1)
         ON CONFLICT(code) DO UPDATE SET reward_json = excluded.reward_json, max_uses = excluded.max_uses, active = 1`,
        code,
        JSON.stringify(parsed.rewards),
        maxUses,
      );
      await logAdminAction(env, ctx.from!.id, ctx.from?.username || null, "promo_create", `${code} max=${maxUses} ${JSON.stringify(parsed.rewards)}`);
      await showPromoDetail(ctx, code, `Промокод ${code} сохранён!`);
    } else if (spec.startsWith("promo_rewards:")) {
      const code = spec.slice("promo_rewards:".length);
      const parsed = parsePromoRewardTokens(text.split(/\s+/).filter(Boolean));
      if (!Object.keys(parsed.rewards).length) {
        await ctx.reply("❌ Не распознал награды. Пример: <code>tug=400 zt=100 cases=1 xp=100</code>");
        return true;
      }
      await run(env, "UPDATE promo_codes SET reward_json = ? WHERE code = ?", JSON.stringify(parsed.rewards), code);
      await logAdminAction(env, ctx.from!.id, ctx.from?.username || null, "promo_edit", `${code} ${JSON.stringify(parsed.rewards)}`);
      await showPromoDetail(ctx, code, "Награды обновлены");
    } else if (spec.startsWith("promo_uses:")) {
      const code = spec.slice("promo_uses:".length);
      const n = Math.trunc(Number(text));
      if (!Number.isInteger(n) || n < 1 || n > 100_000) {
        await ctx.reply("❌ Укажи целое число от 1 до 100000.");
        return true;
      }
      await run(env, "UPDATE promo_codes SET max_uses = ? WHERE code = ?", n, code);
      await logAdminAction(env, ctx.from!.id, ctx.from?.username || null, "promo_uses", `${code} max=${n}`);
      await showPromoDetail(ctx, code, `Лимит обновлён: ${n}`);
    } else if (spec.startsWith("st:")) {
      const key = spec.slice(3);
      const ov = await getGameOverrides(env);
      ov.settings = ov.settings || {};
      ov.settings[key] = text.slice(0, 500);
      await saveGameOverrides(env, ov);
      await showSettings(ctx);
    } else if (spec === "tester") {
      const ov = await getGameOverrides(env);
      ov.settings = ov.settings || {};
      const list: any[] = Array.isArray(ov.settings.maintenance_testers) ? ov.settings.maintenance_testers : [];
      const value = text.trim();
      list.push({ uid: /^\d+$/.test(value) ? Number(value) : null, username: value.replace(/^@/, "").toLowerCase(), label: value });
      ov.settings.maintenance_testers = list.slice(0, 100);
      await saveGameOverrides(env, ov);
      await showTesters(ctx);
    } else if (spec === "find_player") {
      const uid = Number(text.trim());
      if (!Number.isSafeInteger(uid) || uid <= 0) {
        await ctx.reply(t(lang, "adm_err_id"));
        return true;
      }
      await showPlayer(ctx, uid);
    } else if (spec === "cases_all") {
      const n = Number(text);
      if (!Number.isInteger(n) || n < 1 || n > 100) {
        await ctx.reply(t(lang, "adm_err_cases"));
        return true;
      }
      await showCasesAll(ctx, n);
    } else if (spec.startsWith("prog:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      const value = Number(text);
      if (!Number.isInteger(value) || value < 0) {
        await ctx.reply(t(lang, "adm_err_int"));
        return true;
      }
      if (field === "max_stage") {
        if (value > 12) {
          await ctx.reply(t(lang, "adm_err_stage"));
          return true;
        }
        await adminUpdatePlayerScore(env, uid, "max_stage", value);
        await showProgress(ctx, uid, t(lang, "adm_notice_stage", { n: value }));
      } else if (field === "endless_wave") {
        if (value > 999) {
          await ctx.reply(t(lang, "adm_err_wave"));
          return true;
        }
        await adminUpdatePlayerScore(env, uid, "endless_best_wave", value);
        await adminSetProgressField(env, uid, "max_endless_wave", value);
        await showProgress(ctx, uid, t(lang, "adm_notice_wave", { n: value }));
      } else if (field === "hardmode_tier") {
        if (value > 10) {
          await ctx.reply(t(lang, "adm_err_tier"));
          return true;
        }
        await adminSetProgressField(env, uid, "hardmode_best_tier", value);
        await showProgress(ctx, uid, t(lang, "adm_notice_tier", { n: value }));
      } else {
        await ctx.reply(t(lang, "adm_err_unknown_progress"));
      }
    } else if (spec.startsWith("raid:")) {
      const field = spec.split(":")[1];
      if (field === "max_hp" || field === "current_hp") {
        const value = Number(text);
        if (!Number.isInteger(value) || value < 0 || value > 1_000_000_000) {
          await ctx.reply(t(lang, "adm_err_number"));
          return true;
        }
        await updateRaidEvent(env, null, field === "max_hp" ? { max_hp: value } : { current_hp: value });
        await showRaid(ctx);
      }
    } else if (spec.startsWith("pl:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      const stats = await getPlayerGameStats(env, uid);
      if (!stats) {
        await ctx.reply(t(lang, "adm_player_not_found"));
        await clearFlow(env, ctx.from!.id);
        return true;
      }
      let value: any = text;
      if (["best_score", "max_stage", "wins_count", "best_turns", "total_runs", "total_damage", "endless_best_score", "endless_best_wave"].includes(field)) {
        const n = Number(text);
        if (!Number.isFinite(n)) {
          await ctx.reply(t(lang, "adm_err_number"));
          return true;
        }
        value = n;
      }
      await adminUpdatePlayerScore(env, uid, field, value);
      await showPlayer(ctx, uid);
    } else if (spec.startsWith("meta:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      const n = Number(text);
      if (!Number.isFinite(n)) {
        await ctx.reply(t(lang, "adm_err_number"));
        return true;
      }
      await adminUpdateMeta(env, uid, field, n);
      await showPlayer(ctx, uid);
    } else if (spec.startsWith("plmeta:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      const n = Number(text);
      if (!Number.isFinite(n)) {
        await ctx.reply(t(lang, "adm_err_number"));
        return true;
      }
      await adminUpdateMeta(env, uid, field, n);
      await showPlayerMeta(ctx, uid);
    } else if (spec.startsWith("balance:")) {
      const path = spec.slice("balance:".length);
      const ov = await getGameOverrides(env);
      if (path === "json") {
        let parsed: any;
        try {
          parsed = JSON.parse(text);
        } catch {
          await ctx.reply(t(lang, "adm_err_json"));
          return true;
        }
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          await ctx.reply(t(lang, "adm_err_json_object"));
          return true;
        }
        await saveGameOverrides(env, { ...parsed, settings: ov.settings || {} });
        await showBalance(ctx);
      } else {
        const [group, field] = path.split(".");
        const value = Number(text);
        if (!group || !field || !Number.isFinite(value)) {
          await ctx.reply(t(lang, "adm_err_number"));
          return true;
        }
        await saveGameOverrides(env, { ...ov, [group]: { ...(ov[group] || {}), [field]: value } });
        await showBalance(ctx);
      }
    } else {
      await ctx.reply(t(lang, "adm_err_unknown_input"));
    }
    await clearFlow(env, ctx.from!.id);
    return true;
  } catch (e) {
    console.error("admin input", e);
    await ctx.reply(t(lang, "adm_err_apply"));
    await clearFlow(env, ctx.from!.id);
    return true;
  }
}


