import { InlineKeyboard } from "grammy";
import type { BotCtx } from "./index";
import type { Env } from "../env";
import { escapeHtml, safeInt } from "../lib/http";
import { getGameOverrides, saveGameOverrides } from "../db/settings";
import {
  adminDeleteGamePlayer, adminResetSinglePlayerKeepName, adminUpdatePlayerScore,
  getGameAggregateStats, getGameLeaderboard, getPlayerGameStats, resetAllGameScoresKeepNames,
  resetAllPlayerProgressKeepNames,
} from "../db/scores";
import { getActiveEventId, getRaidEvent, resetRaidEvent, setActiveEvent, setEventStatus, updateRaidEvent } from "../db/raid";
import {
  adminAddCases, adminGiveCasesToAll, adminMetaAction, adminSetCosmeticOwned, adminSetCosmeticsMode,
  adminSetProgressField, adminSetStoryCleared, adminUnlockAllContent, adminUpdateMeta,
  getMetaAggregateStats, getOrCreateMetaProfile,
} from "../db/meta";
import { baseGameConfig } from "../game/config";
import { clearFlow, getFlow, setFlow } from "./flow";
import { NAV_TEXTS } from "./nav";
import { chatLang, t, type Lang } from "./i18n";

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
    .text(t(lang, "admin_btn_announce"), "gadmin:announce")
    .text(t(lang, "admin_btn_reset_scores"), "gadmin:reset_scores").row()
    .text(t(lang, "admin_btn_wipe"), "gadmin:wipe").row()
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
  { key: "frames", label: "Рамки", icon: "🖼" },
  { key: "titles", label: "Титулы", icon: "🏷" },
  { key: "card_backs", label: "Фоны карт", icon: "🃏" },
  { key: "vfx", label: "Эффекты", icon: "✨" },
] as const;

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
  const [agg, meta] = await Promise.all([getGameAggregateStats(ctx.env), getMetaAggregateStats(ctx.env)]);
  const stages = Object.entries(agg.stage_counts || {}).map(([st, n]) => `${st}:${n}`).join(" · ");
  const text = "📊 <b>Статистика игры</b>\n\n" +
    `👥 Игроков: <b>${agg.total_players}</b> (с победами: ${agg.winners_count})\n` +
    `🎮 Забегов: <b>${agg.total_runs}</b> · побед: <b>${agg.total_wins}</b>\n` +
    `💥 Урона: <b>${Number(agg.total_damage || 0).toLocaleString("ru-RU")}</b>\n` +
    `🏆 Топ-скор: <b>${agg.top_score}</b>\n` +
    `♾ Бесконечный: игроков ${agg.endless_players}, макс. волна ${agg.max_endless_wave}\n` +
    `📈 Стадии: ${stages || "—"}\n\n` +
    `🧬 Мета: профилей ${meta.total || 0}, макс. уровень ${meta.max_level || 0}, Тугриков ${Number(meta.total_tugriki || 0).toLocaleString("ru-RU")}`;
  await edit(ctx, text, new InlineKeyboard().text("⬅️ Назад", "gadmin:home"));
}

async function showCasesAll(ctx: BotCtx, amount?: number): Promise<void> {
  const meta = await getMetaAggregateStats(ctx.env);
  const players = Number(meta.meta_players ?? meta.total ?? 0);
  if (amount !== undefined) {
    const n = Math.max(1, Math.min(100, Math.trunc(amount)));
    await edit(ctx,
      `🎁 <b>Выдать кейсы всем</b>\n\nИгроков с профилем: <b>${players}</b>\nБудет добавлено по <b>${n}</b> бесплатных стандартных кейсов.\n\nУже открытые кейсы сохранятся (максимум 999).`,
      new InlineKeyboard()
        .text(`✅ Выдать по ${n}`, `gadmin:cases_all_ok:${n}`)
        .text("Отмена", "gadmin:cases_all"));
    return;
  }
  const text = `🎁 <b>Кейсы всем игрокам</b>\n\nИгроков с профилем: <b>${players}</b>\n` +
    "Выбери, сколько бесплатных стандартных кейсов добавить каждому.\n" +
    "Это не тугрики: кейсы открываются в магазине.";
  const kb = new InlineKeyboard()
    .text("+1", "gadmin:cases_all:1").text("+5", "gadmin:cases_all:5").text("+10", "gadmin:cases_all:10").text("+25", "gadmin:cases_all:25").row()
    .text("✏️ Своё число", "gadmin:ed:cases_all").row()
    .text("⬅️ Назад", "gadmin:home");
  await edit(ctx, text, kb);
}

async function showCosmetics(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const counts = cosmeticCounts(profile.owned_cosmetics);
  const selected = profile.selected_cosmetics || {};
  const selectedLines = COSMETIC_SLOTS.map((s) => {
    const item = cosmeticPool(s.key).find((x) => String(x.id) === String(selected[s.key] || ""));
    return `${s.icon} ${s.label}: <b>${escapeHtml(item ? cosmeticName(item) : "—")}</b>`;
  }).join("\n");
  const text = `🎨 <b>Косметика игрока ${uid}</b>\n\nОткрыто: <b>${counts.owned} / ${counts.total}</b>\n\n` +
    `Надето сейчас:\n${selectedLines}\n\n` +
    "Открой категорию, чтобы включать и выключать предметы. Базовые предметы защищены.";
  const kb = new InlineKeyboard();
  for (const slot of COSMETIC_SLOTS) {
    const items = cosmeticPool(slot.key);
    const have = items.filter((x) => profile.owned_cosmetics.includes(String(x.id))).length;
    kb.text(`${slot.icon} ${slot.label} ${have}/${items.length}`, `gadmin:cos:${uid}:${slot.key}`).row();
  }
  kb.text("✅ Выдать всё", `gadmin:cosall:${uid}:all`)
    .text("🧹 Только базовые", `gadmin:cosall:${uid}:defaults`).row()
    .text("⬅️ Игрок", `gadmin:pl:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showCosmeticSlot(ctx: BotCtx, uid: number, slot: string, notice = ""): Promise<void> {
  const slotCfg = COSMETIC_SLOTS.find((s) => s.key === slot);
  if (!slotCfg) return await showCosmetics(ctx, uid);
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const items = cosmeticPool(slot);
  const owned = new Set(profile.owned_cosmetics.map(String));
  const selected = String(profile.selected_cosmetics?.[slot] || "");
  const selectedItem = items.find((x) => String(x.id) === selected);
  const text = `🎨 <b>${slotCfg.icon} ${slotCfg.label}</b> · игрок ${uid}\n\n` +
    `Надето: <b>${escapeHtml(selectedItem ? cosmeticName(selectedItem) : "—")}</b>\n` +
    "Нажми на предмет, чтобы открыть или закрыть его.";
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
  kb.text("✅ Выдать всё", `gadmin:cosall:${uid}:all`)
    .text("🧹 Только базовые", `gadmin:cosall:${uid}:defaults`).row()
    .text("⬅️ Косметика", `gadmin:cos:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showProgress(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const [game, profile] = await Promise.all([
    getPlayerGameStats(ctx.env, uid),
    getOrCreateMetaProfile(ctx.env, uid),
  ]);
  const st: any = profile.stats || {};
  const act1 = Boolean(profile.story_cleared_tanya);
  const act2 = Boolean(st.act2_cleared);
  const tier = Number.isFinite(Number(st.hardmode_best_tier)) ? Number(st.hardmode_best_tier) : -1;
  const text = `🧩 <b>Контент игрока ${uid}</b>\n\n` +
    `${act1 ? "✅" : "❌"} <b>Акт I</b> — ${act1 ? "открыты Акт II, рейд и Бесконечность" : "закрыт"}\n` +
    `${act2 ? "✅" : "❌"} <b>Акт II</b> — ${act2 ? "открыт хардмод" : "закрыт"}\n` +
    `🎚 Хардмод: <b>${tier >= 0 ? `${tier}/10` : "не открыт"}</b> · AP ${st.hardmode_ap ?? 0}\n` +
    `🏁 Макс. стадия: <b>${game?.max_stage || 0}</b>\n` +
    `♾ Лучшая волна: <b>${game?.endless_best_wave || 0}</b>\n` +
    `🎉 Ивенты: Sonya runs ${st.sonya_runs ?? 0} · Vlad wins ${st.vlad_solo_wins ?? 0}\n\n` +
    "Бесконечность открывается вместе с Актом I (или первой победой), отдельного флага в игре нет.";
  const kb = new InlineKeyboard()
    .text(`${act1 ? "❌" : "✅"} Акт I`, `gadmin:progt:${uid}:act1`)
    .text(`${act2 ? "❌" : "✅"} Акт II`, `gadmin:progt:${uid}:act2`).row()
    .text("🔓 Хардмод 10/10", `gadmin:progt:${uid}:hardmode`)
    .text("✏️ Tier", `gadmin:proge:${uid}:hardmode_tier`).row()
    .text("✏️ Макс. стадия", `gadmin:proge:${uid}:max_stage`)
    .text("✏️ Волна", `gadmin:proge:${uid}:endless_wave`).row()
    .text("🎉 Награды ивентов", `gadmin:progevent:${uid}`)
    .text("🔓 Открыть всё", `gadmin:progall:${uid}`).row()
    .text("👥 Все герои", `gadmin:proga:${uid}:heroes`)
    .text("🃏 Карты 10", `gadmin:proga:${uid}:cards`).row()
    .text("🌳 Сброс дерева", `gadmin:proga:${uid}:tree`)
    .text("🎁 +10 кейсов", `gadmin:proga:${uid}:cases`).row()
    .text("⬅️ Игрок", `gadmin:pl:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showPlayerEvents(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const st: any = profile.stats || {};
  const text = `🎉 <b>Ивенты игрока ${uid}</b>\n\n` +
    `Доступ к ивентам общий: активный рейд и архив видны в хабе.\n` +
    `Sonya runs: <b>${st.sonya_runs ?? 0}</b> · Vlad solo wins: <b>${st.vlad_solo_wins ?? 0}</b>\n\n` +
    "Ниже можно выдать награды первого закрытия. Повторное нажатие не создаёт дубликаты.";
  const kb = new InlineKeyboard()
    .text("Vlad: Топ-3", `gadmin:ev:${uid}:ev_vlad_top3`)
    .text("Vlad: Топ-1", `gadmin:ev:${uid}:ev_vlad_top1`).row()
    .text("Sonya: Топ-3", `gadmin:ev:${uid}:ev_sonya_top3`)
    .text("Sonya: Топ-1", `gadmin:ev:${uid}:ev_sonya_top1`).row()
    .text("⬅️ Контент", `gadmin:prog:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showPlayers(ctx: BotCtx, page = 0): Promise<void> {
  const rows = await getGameLeaderboard(ctx.env, 50);
  const per = 8;
  const maxPage = Math.max(0, Math.ceil(rows.length / per) - 1);
  const p = Math.max(0, Math.min(maxPage, page));
  const slice = rows.slice(p * per, p * per + per);
  const kb = new InlineKeyboard();
  for (const r of slice) {
    kb.text(`${r.rank}. ${String(r.display_name || r.username || r.user_id).slice(0, 20)} — ${r.best_score}`, `gadmin:pl:${r.user_id}`).row();
  }
  if (p > 0) kb.text("⬅️", `gadmin:players:${p - 1}`);
  if ((p + 1) * per < rows.length) kb.text("➡️", `gadmin:players:${p + 1}`);
  kb.row().text("🔎 Найти по ID", "gadmin:find_player").row();
  kb.text("⬅️ Назад", "gadmin:home");
  await edit(ctx, `👥 <b>Игроки</b> (${rows.length})\n\nВыбери игрока:`, kb);
}

async function showPlayer(ctx: BotCtx, uid: number): Promise<void> {
  const [stats, profile] = await Promise.all([getPlayerGameStats(ctx.env, uid), getOrCreateMetaProfile(ctx.env, uid)]);
  const text = `👤 <b>Игрок ${uid}</b>\n\n` +
    `Имя: <b>${escapeHtml(stats?.display_name || "Игрок")}</b>${stats?.username ? ` (@${escapeHtml(stats.username)})` : ""}\n` +
    `🏆 Очки: <b>${stats?.best_score || 0}</b> · стадия ${stats?.max_stage || 0} · побед ${stats?.wins_count || 0}\n` +
    `💥 Урон: ${Number(stats?.total_damage || 0).toLocaleString("ru-RU")} · забегов ${stats?.total_runs || 0}\n` +
    `♾ Волна: ${stats?.endless_best_wave || 0} · очки ${stats?.endless_best_score || 0}\n\n` +
    `🧬 Уровень: ${profile.level} · XP ${profile.xp}/${profile.xp_next} · Тугрики ${profile.tugriki}`;
  const kb = new InlineKeyboard()
    .text("-100 оч.", `gadmin:pladd:${uid}:-100`).text("+100 оч.", `gadmin:pladd:${uid}:100`).text("+500 оч.", `gadmin:pladd:${uid}:500`).row()
    .text("+100 Тугриков", `gadmin:metaadd:${uid}:100`).text("-100 Тугриков", `gadmin:metaadd:${uid}:-100`).row()
    .text("✏️ Очки вручную", `gadmin:ed:pl:${uid}:best_score`).text("🧬 Мета", `gadmin:plmeta:${uid}`).row()
    .text("🧩 Контент", `gadmin:prog:${uid}`).text("🎨 Косметика", `gadmin:cos:${uid}`).row()
    .text("🎁 +1 кейс", `gadmin:cases:${uid}:1`).text("🎁 +5 кейсов", `gadmin:cases:${uid}:5`).row()
    .text("🧹 Сбросить", `gadmin:plreset:${uid}`).text("❌ Удалить", `gadmin:pldel:${uid}`).row()
    .text("⬅️ Игроки", "gadmin:players");
  await edit(ctx, text, kb);
}

async function showPlayerMeta(ctx: BotCtx, uid: number, notice = ""): Promise<void> {
  const profile = await getOrCreateMetaProfile(ctx.env, uid);
  const stats: any = profile.stats || {};
  const text = `🧬 <b>Мета игрока ${uid}</b>\n\n` +
    `Уровень: <b>${profile.level}</b>\n` +
    `XP: <b>${profile.xp} / ${profile.xp_next}</b>\n` +
    `Тугрики: <b>${profile.tugriki}</b>\n` +
    `Очки навыков: <b>${stats.skill_points_bonus ?? 0}</b>\n` +
    `AP-бонус: <b>${profile.ascendancy_points_bonus ?? 0}</b>\n` +
    `Бесплатные кейсы: <b>${stats.free_standard_cases ?? 0}</b>`;
  const kb = new InlineKeyboard()
    .text("✏️ Уровень", `gadmin:ed:plmeta:${uid}:level`)
    .text("✏️ XP", `gadmin:ed:plmeta:${uid}:xp`).row()
    .text("✏️ Тугрики", `gadmin:ed:plmeta:${uid}:tugriki`)
    .text("✏️ Очки навыков", `gadmin:ed:plmeta:${uid}:skill_points_bonus`).row()
    .text("✏️ AP-бонус", `gadmin:ed:plmeta:${uid}:ascendancy_points_bonus`)
    .text("✏️ Кейсы", `gadmin:ed:plmeta:${uid}:free_standard_cases`).row()
    .text("🎁 +1 кейс", `gadmin:cases:${uid}:1`)
    .text("🎁 +5 кейсов", `gadmin:cases:${uid}:5`).row()
    .text("🧩 Контент", `gadmin:prog:${uid}`)
    .text("⬅️ Игрок", `gadmin:pl:${uid}`);
  await edit(ctx, notice ? `✅ ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

async function showRaid(ctx: BotCtx): Promise<void> {
  const active = await getActiveEventId(ctx.env);
  const ev = await getRaidEvent(ctx.env, active);
  const text = `👑 <b>Рейд</b>\n\nАктивный: <b>${escapeHtml(ev.title)}</b> (${ev.event_id})\n` +
    `Босс: ${escapeHtml(ev.boss_name)}\nHP: <b>${ev.current_hp.toLocaleString("ru-RU")} / ${ev.max_hp.toLocaleString("ru-RU")}</b>\n` +
    `Статус: ${ev.status}`;
  const kb = new InlineKeyboard()
    .text("✏️ HP босса", "gadmin:ed:raid:current_hp").text("✏️ Макс HP", "gadmin:ed:raid:max_hp").row()
    .text("🔁 Сбросить рейд", "gadmin:raid_reset").text("📦 Архивировать", "gadmin:raid_archive").row();
  const cfg = baseGameConfig();
  for (const e of cfg.raid_events || []) {
    const id = String(e.id || e.event_id);
    kb.text(`${id === active ? "✅ " : ""}${e.title || id}`, `gadmin:raid_set:${id}`).row();
  }
  kb.text("⬅️ Назад", "gadmin:home");
  await edit(ctx, text, kb);
}

async function showSettings(ctx: BotCtx): Promise<void> {
  const ov = await getGameOverrides(ctx.env);
  const s = ov.settings || {};
  const testers = Array.isArray(s.maintenance_testers) ? s.maintenance_testers : [];
  const text = `⚙️ <b>Настройки</b>\n\n` +
    `🔧 Техработы: <b>${s.maintenance ? "ВКЛ" : "ВЫКЛ"}</b>\n` +
    `❄️ Заморозка рейтинга: <b>${s.freeze_leaderboard ? "ВКЛ" : "ВЫКЛ"}</b>\n` +
    `📣 Анонс: ${s.announcement ? escapeHtml(s.announcement) : "—"}\n` +
    `📝 Патч-ноут: ${s.patch_note_text ? escapeHtml(s.patch_note_text) : "—"}\n` +
    `🧪 Тестеры: ${testers.length}\n` +
    `💬 Сообщение техработ: ${escapeHtml(s.maintenance_msg || "—")}`;
  const kb = new InlineKeyboard()
    .text(`🧪 Техработы: ${s.maintenance ? "ВКЛ" : "ВЫКЛ"}`, "gadmin:tog:maint")
    .text(`❄️ Заморозка: ${s.freeze_leaderboard ? "ВКЛ" : "ВЫКЛ"}`, "gadmin:tog:freeze").row()
    .text("✏️ Сообщение техработ", "gadmin:ed:st:maintenance_msg")
    .text("📣 Анонс", "gadmin:ed:st:announcement").row()
    .text("🧪 Тестеры", "gadmin:testers")
    .text("📝 Патч-ноут", "gadmin:ed:st:patch_note_text").row()
    .text("⬅️ Назад", "gadmin:home");
  await edit(ctx, text, kb);
}

async function showTesters(ctx: BotCtx): Promise<void> {
  const ov = await getGameOverrides(ctx.env);
  const list: any[] = Array.isArray(ov.settings?.maintenance_testers) ? ov.settings.maintenance_testers : [];
  const kb = new InlineKeyboard();
  list.slice(0, 20).forEach((t, i) => {
    const label = typeof t === "string" ? t : t.label || t.username || t.uid;
    kb.text(`❌ ${String(label).slice(0, 24)}`, `gadmin:tester_del:${i}`).row();
  });
  kb.text("➕ Добавить тестера", "gadmin:tester_add").row().text("⬅️ Настройки", "gadmin:settings");
  await edit(ctx, `🧪 <b>Тестеры техработ</b>\n\n${list.length ? "Нажми, чтобы удалить:" : "Список пуст."}`, kb);
}

function balanceInfo(ov: Record<string, any>, path: string): { label: string; standard: number; current: number } | null {
  const base: any = baseGameConfig();
  const hero = base.hero || {};
  const defaults: Record<string, { label: string; standard: number; current: number }> = {
    "hero.max_hp": {
      label: "HP героя",
      standard: Number(hero.max_hp || 0),
      current: Number(ov.hero?.max_hp ?? hero.max_hp ?? 0),
    },
    "hero.ult_dmg": {
      label: "Урон ульты",
      standard: Number(hero.ult?.dmg || 0),
      current: Number(ov.hero?.ult_dmg ?? hero.ult?.dmg ?? 0),
    },
    "multipliers.player_dmg": { label: "Урон игрока ×", standard: 1, current: Number(ov.multipliers?.player_dmg ?? 1) },
    "multipliers.enemy_hp": { label: "HP врагов ×", standard: 1, current: Number(ov.multipliers?.enemy_hp ?? 1) },
    "multipliers.enemy_dmg": { label: "Урон врагов ×", standard: 1, current: Number(ov.multipliers?.enemy_dmg ?? 1) },
    "multipliers.score": { label: "Очки ×", standard: 1, current: Number(ov.multipliers?.score ?? 1) },
  };
  return defaults[path] || null;
}

async function showBalance(ctx: BotCtx): Promise<void> {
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
    return info ? `• ${info.label}: <b>${info.standard}</b> → <b>${info.current}</b>` : "";
  }).filter(Boolean);
  const custom = Object.keys(ov).filter((k) => k !== "settings" && !paths.some((p) => p.split(".")[0] === k));
  const text = `⚖️ <b>Оверрайды баланса</b>\n\nСтандарт → сейчас:\n${lines.join("\n")}\n\n` +
    (custom.length ? `Есть дополнительные правки: <code>${escapeHtml(custom.join(", "))}</code>\n\n` : "") +
    "Меняй поля кнопками ниже. «Сбросить все правки» очищает оверрайды, настройки бота остаются.";
  const kb = new InlineKeyboard()
    .text("❤️ HP героя", "gadmin:ed:balance:hero.max_hp")
    .text("⚔️ Урон ульты", "gadmin:ed:balance:hero.ult_dmg").row()
    .text("💥 Урон игрока ×", "gadmin:ed:balance:multipliers.player_dmg")
    .text("❤️ HP врагов ×", "gadmin:ed:balance:multipliers.enemy_hp").row()
    .text("💀 Урон врагов ×", "gadmin:ed:balance:multipliers.enemy_dmg")
    .text("🏆 Очки ×", "gadmin:ed:balance:multipliers.score").row()
    .text("🧹 Сбросить все правки", "gadmin:balance_reset")
    .text("📝 JSON", "gadmin:ed:balance:json").row()
    .text("⬅️ Назад", "gadmin:home");
  await edit(ctx, text, kb);
}

export async function handleAdminCallback(ctx: BotCtx, data: string): Promise<void> {
  const env = ctx.env;
  const parts = data.split(":");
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
      await ctx.reply("🔎 Отправь Telegram ID игрока (только цифры).\n/cancel — отмена.");
      return;
    }
    if (parts[1] === "pl" && parts[2]) return await showPlayer(ctx, Number(parts[2]));
    if (data.startsWith("gadmin:plmeta:")) return await showPlayerMeta(ctx, Number(parts[2]));
    if (data === "gadmin:cases_all") return await showCasesAll(ctx);
    if (data.startsWith("gadmin:cases_all:")) return await showCasesAll(ctx, safeInt(parts[2], 1, 100, 1));
    if (data.startsWith("gadmin:cases_all_ok:")) {
      const n = safeInt(parts[2], 1, 100, 1);
      const updated = await adminGiveCasesToAll(env, n);
      await edit(ctx, `✅ Выдано по <b>${n}</b> бесплатных кейсов. Обновлено профилей: <b>${updated}</b>.`,
        new InlineKeyboard().text("🎁 Ещё", "gadmin:cases_all").text("🏠 Админка", "gadmin:home"));
      return;
    }
    if (data.startsWith("gadmin:cases:")) {
      const uid = Number(parts[2]);
      const delta = safeInt(parts[3], -100, 100, 1);
      const value = await adminAddCases(env, uid, delta);
      return await showPlayerMeta(ctx, uid, `Кейсов теперь: ${value}`);
    }
    if (data.startsWith("gadmin:cosall_ok:")) {
      const uid = Number(parts[2]);
      const mode = parts[3] === "defaults" ? "defaults" : "all";
      await adminSetCosmeticsMode(env, uid, mode);
      return await showCosmetics(ctx, uid, mode === "all" ? "Выдана вся косметика" : "Оставлены только базовые предметы");
    }
    if (data.startsWith("gadmin:cosall:")) {
      const uid = Number(parts[2]);
      const mode = parts[3] === "defaults" ? "defaults" : "all";
      const label = mode === "all" ? "выдать всю косметику" : "оставить только базовые предметы";
      await edit(ctx, `🎨 Точно ${label} игроку <b>${uid}</b>?`,
        new InlineKeyboard().text("Да", `gadmin:cosall_ok:${uid}:${mode}`).text("Отмена", `gadmin:cos:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:cost:")) {
      const uid = Number(parts[2]);
      const cid = parts.slice(3).join(":");
      const profile = await getOrCreateMetaProfile(env, uid);
      const isOwned = profile.owned_cosmetics.includes(cid);
      const res = await adminSetCosmeticOwned(env, uid, cid, !isOwned);
      if (!res.ok) {
        await ctx.reply(`⚠️ ${escapeHtml(res.error || "Не удалось изменить косметику")}`).catch(() => undefined);
        return;
      }
      const slot = COSMETIC_SLOTS.find((s) => cosmeticPool(s.key).some((x) => String(x.id) === cid))?.key || "frames";
      return await showCosmeticSlot(ctx, uid, slot, isOwned ? "Предмет закрыт" : "Предмет открыт");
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
      return await showProgress(ctx, uid, "Открыты все герои, косметика, Акт I/II и хардмод");
    }
    if (data.startsWith("gadmin:progall:")) {
      const uid = Number(parts[2]);
      await edit(ctx, `🔓 Открыть игроку <b>${uid}</b> весь контент?\n\nАкт I/II, все герои, вся косметика, хардмод 10/10.`,
        new InlineKeyboard().text("Да, открыть", `gadmin:progall_ok:${uid}`).text("Отмена", `gadmin:prog:${uid}`));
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
        ? "Максимальная стадия (0–12):"
        : field === "endless_wave"
          ? "Лучшая волна Бесконечности (0–999):"
          : "Уровень хардмода (0–10). Открывает Акт II и все ступени до выбранной:";
      await ctx.reply(`${hint}\n/cancel — отмена.`);
      return;
    }
    if (data.startsWith("gadmin:proga_ok:")) {
      const uid = Number(parts[2]);
      if (parts[3] === "tree") await adminMetaAction(env, uid, "reset_tree");
      return await showProgress(ctx, uid, "Дерево талантов сброшено");
    }
    if (data.startsWith("gadmin:proga:")) {
      const uid = Number(parts[2]);
      const action = parts[3] || "";
      if (action === "tree") {
        await edit(ctx, `🌳 Сбросить дерево талантов игроку <b>${uid}</b>?`,
          new InlineKeyboard().text("Да", `gadmin:proga_ok:${uid}:tree`).text("Отмена", `gadmin:prog:${uid}`));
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
        return await showProgress(ctx, uid, "Добавлено 10 кейсов");
      }
      return await showProgress(ctx, uid);
    }
    if (data.startsWith("gadmin:prog:")) return await showProgress(ctx, Number(parts[2]));
    if (data === "gadmin:raid") return await showRaid(ctx);
    if (data === "gadmin:settings") return await showSettings(ctx);
    if (data === "gadmin:testers") return await showTesters(ctx);
    if (data === "gadmin:balance") return await showBalance(ctx);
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
      await edit(ctx, `📦 Архивировать ивент <b>${escapeHtml(ev.title)}</b> (${escapeHtml(ev.event_id)})?`,
        new InlineKeyboard().text("Да, в архив", `gadmin:raid_archive_ok:${active}`).text("Отмена", "gadmin:raid"));
      return;
    }
    if (data.startsWith("gadmin:raid_archive_ok:")) {
      await setEventStatus(env, parts[2] || "", "archived");
      return await showRaid(ctx);
    }
    if (data.startsWith("gadmin:pladd:")) {
      const uid = Number(parts[2]);
      const delta = Number(parts[3] || 0);
      const stats = await getPlayerGameStats(env, uid);
      if (!stats) {
        await ctx.reply("❌ Игрок не найден в рейтинге.");
        return;
      }
      await adminUpdatePlayerScore(env, uid, "best_score", Math.max(0, stats.best_score + delta));
      return await showPlayer(ctx, uid);
    }
    if (data.startsWith("gadmin:metaadd:")) {
      const uid = Number(parts[2]);
      const delta = Number(parts[3] || 0);
      const prof = await getOrCreateMetaProfile(env, uid);
      await adminUpdateMeta(env, uid, "tugriki", Math.max(0, Number(prof.tugriki || 0) + delta));
      return await showPlayer(ctx, uid);
    }
    if (data.startsWith("gadmin:plreset:")) {
      const uid = Number(parts[2]);
      await edit(ctx, `🧹 Сбросить прогресс игрока <b>${uid}</b> (имя сохранится)?`, new InlineKeyboard().text("Да", `gadmin:plreset_ok:${uid}`).text("Отмена", `gadmin:pl:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:plreset_ok:")) {
      const uid = Number(parts[2]);
      await adminResetSinglePlayerKeepName(env, uid);
      return await showPlayer(ctx, uid);
    }
    if (data.startsWith("gadmin:pldel:")) {
      const uid = Number(parts[2]);
      await edit(ctx, `❌ Удалить игрока <b>${uid}</b> из рейтинга?`, new InlineKeyboard().text("Да, удалить", `gadmin:pldelok:${uid}`).text("Отмена", `gadmin:pl:${uid}`));
      return;
    }
    if (data.startsWith("gadmin:pldelok:")) {
      await adminDeleteGamePlayer(env, Number(parts[2]));
      return await showPlayers(ctx);
    }
    if (data === "gadmin:reset_scores") {
      await edit(ctx, "🧹 Обнулить очки и прогресс всех игроков, сохранив имена?", new InlineKeyboard().text("Да, сбросить", "gadmin:reset_scores_ok").text("Отмена", "gadmin:home"));
      return;
    }
    if (data === "gadmin:reset_scores_ok") {
      await resetAllGameScoresKeepNames(env);
      await edit(ctx, "✅ Рейтинг сброшен.", new InlineKeyboard().text("⬅️ Назад", "gadmin:home"));
      return;
    }
    if (data === "gadmin:wipe") {
      await edit(ctx, "💣 <b>Полный вайп прогресса</b> (мета, карты, таланты, рейды). Очки останутся? Нет — это полный сброс игровых данных игроков.", new InlineKeyboard().text("Да, вайпнуть", "gadmin:wipe_ok").text("Отмена", "gadmin:home"));
      return;
    }
    if (data === "gadmin:wipe_ok") {
      await resetAllPlayerProgressKeepNames(env);
      await edit(ctx, "💣 Прогресс игроков очищен.", new InlineKeyboard().text("⬅️ Назад", "gadmin:home"));
      return;
    }
    if (data.startsWith("gadmin:ed:")) {
      const spec = data.slice("gadmin:ed:".length);
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec });
      let hint: string;
      if (spec === "balance:json") {
        hint = "Отправь JSON-объект оверрайдов, например {\"hero\":{\"max_hp\":9999}}.";
      } else if (spec.startsWith("balance:")) {
        const ov = await getGameOverrides(env);
        const info = balanceInfo(ov, spec.slice("balance:".length));
        hint = info
          ? `✏️ <b>${info.label}</b>\nСтандарт: <b>${info.standard}</b>\nСейчас: <b>${info.current}</b>\nОтправь новое число.`
          : `Отправь новое значение для <code>${escapeHtml(spec)}</code>.`;
      } else if (spec.startsWith("st:")) {
        hint = `Отправь новое значение для <code>${escapeHtml(spec)}</code> или «-», чтобы очистить.`;
      } else if (spec === "cases_all") {
        hint = "Сколько бесплатных кейсов добавить каждому игроку? Введи число от 1 до 100.";
      } else {
        hint = `Отправь новое значение для <code>${escapeHtml(spec)}</code>.`;
      }
      await ctx.reply(`${hint}\n/cancel — отмена.`);
      return;
    }
    if (data === "gadmin:announce") {
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: "st:announcement" });
      await ctx.reply("📣 Отправь текст анонса или «-», чтобы очистить.");
      return;
    }
    if (data === "gadmin:tester_add") {
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: "tester" });
      await ctx.reply("🧪 Отправь @username или Telegram ID тестера.");
      return;
    }
    if (data.startsWith("gadmin:tester_del:")) {
      const ov = await getGameOverrides(env);
      const list: any[] = Array.isArray(ov.settings?.maintenance_testers) ? ov.settings.maintenance_testers : [];
      list.splice(Number(parts[2]), 1);
      ov.settings = ov.settings || {};
      ov.settings.maintenance_testers = list;
      await saveGameOverrides(env, ov);
      return await showTesters(ctx);
    }
  } catch (e) {
    console.error("gadmin callback", data, e);
    await ctx.reply("⚠️ Ошибка выполнения админ-действия.").catch(() => undefined);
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
  try {
    if (spec.startsWith("st:")) {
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
        await ctx.reply("❌ Нужен числовой Telegram ID. Попробуй ещё раз или /cancel.");
        return true;
      }
      await showPlayer(ctx, uid);
    } else if (spec === "cases_all") {
      const n = Number(text);
      if (!Number.isInteger(n) || n < 1 || n > 100) {
        await ctx.reply("❌ Нужно целое число от 1 до 100. Попробуй ещё раз или /cancel.");
        return true;
      }
      await showCasesAll(ctx, n);
    } else if (spec.startsWith("prog:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      const value = Number(text);
      if (!Number.isInteger(value) || value < 0) {
        await ctx.reply("❌ Нужно неотрицательное целое число. Попробуй ещё раз или /cancel.");
        return true;
      }
      if (field === "max_stage") {
        if (value > 12) {
          await ctx.reply("❌ Максимальная стадия: 0–12. Попробуй ещё раз или /cancel.");
          return true;
        }
        await adminUpdatePlayerScore(env, uid, "max_stage", value);
        await showProgress(ctx, uid, `Макс. стадия: ${value}`);
      } else if (field === "endless_wave") {
        if (value > 999) {
          await ctx.reply("❌ Волна: 0–999. Попробуй ещё раз или /cancel.");
          return true;
        }
        await adminUpdatePlayerScore(env, uid, "endless_best_wave", value);
        await adminSetProgressField(env, uid, "max_endless_wave", value);
        await showProgress(ctx, uid, `Лучшая волна: ${value}`);
      } else if (field === "hardmode_tier") {
        if (value > 10) {
          await ctx.reply("❌ Хардмод: 0–10. Попробуй ещё раз или /cancel.");
          return true;
        }
        await adminSetProgressField(env, uid, "hardmode_best_tier", value);
        await showProgress(ctx, uid, `Хардмод открыт до tier ${value}`);
      } else {
        await ctx.reply("⚠️ Неизвестное поле прогресса.");
      }
    } else if (spec.startsWith("raid:")) {
      const field = spec.split(":")[1];
      if (field === "max_hp" || field === "current_hp") {
        await updateRaidEvent(env, null, field === "max_hp" ? { max_hp: Number(text) } : { current_hp: Number(text) });
        await showRaid(ctx);
      }
    } else if (spec.startsWith("pl:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      const stats = await getPlayerGameStats(env, uid);
      if (!stats) {
        await ctx.reply("❌ Игрок не найден в рейтинге.");
        await clearFlow(env, ctx.from!.id);
        return true;
      }
      let value: any = text;
      if (["best_score", "max_stage", "wins_count", "best_turns", "total_runs", "total_damage", "endless_best_score", "endless_best_wave"].includes(field)) value = Number(text);
      await adminUpdatePlayerScore(env, uid, field, value);
      await showPlayer(ctx, uid);
    } else if (spec.startsWith("meta:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      await adminUpdateMeta(env, uid, field, Number(text));
      await showPlayer(ctx, uid);
    } else if (spec.startsWith("plmeta:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      await adminUpdateMeta(env, uid, field, Number(text));
      await showPlayerMeta(ctx, uid);
    } else if (spec.startsWith("balance:")) {
      const path = spec.slice("balance:".length);
      const ov = await getGameOverrides(env);
      if (path === "json") {
        let parsed: any;
        try {
          parsed = JSON.parse(text);
        } catch {
          await ctx.reply("❌ Некорректный JSON. Попробуй ещё раз или /cancel.");
          return true;
        }
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          await ctx.reply("❌ Нужен JSON-объект. Попробуй ещё раз или /cancel.");
          return true;
        }
        await saveGameOverrides(env, { ...parsed, settings: ov.settings || {} });
        await showBalance(ctx);
      } else {
        const [group, field] = path.split(".");
        const value = Number(text);
        if (!group || !field || !Number.isFinite(value)) {
          await ctx.reply("❌ Нужно число. Попробуй ещё раз или /cancel.");
          return true;
        }
        await saveGameOverrides(env, { ...ov, [group]: { ...(ov[group] || {}), [field]: value } });
        await showBalance(ctx);
      }
    } else {
      await ctx.reply("⚠️ Неизвестный сценарий ввода.");
    }
    await clearFlow(env, ctx.from!.id);
    return true;
  } catch (e) {
    console.error("admin input", e);
    await ctx.reply("⚠️ Не удалось применить значение.");
    await clearFlow(env, ctx.from!.id);
    return true;
  }
}


