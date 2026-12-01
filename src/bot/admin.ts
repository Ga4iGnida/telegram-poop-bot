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
import { adminUpdateMeta, getMetaAggregateStats, getOrCreateMetaProfile } from "../db/meta";
import { baseGameConfig } from "../game/config";
import { clearFlow, getFlow, setFlow } from "./flow";

export async function renderAdminHomeText(env: Env, targets: number, autoTargets: number, agg: Record<string, any>): Promise<string> {
  const ov = await getGameOverrides(env);
  const settings = ov.settings || {};
  return "🎛 <b>Главное меню управления ботом</b>\n\n" +
    `💩 <b>Реакции:</b> целей ${targets} (авто-💩: ${autoTargets})\n` +
    `🎮 <b>Игра:</b> ${settings.maintenance ? "🔴 ТЕХРАБОТЫ" : "🟢 онлайн"} · игроков ${agg.total_players || 0} · побед ${agg.total_wins || 0}\n\n` +
    "👇 Выбери раздел:";
}

function adminHomeKb(): InlineKeyboard {
  return new InlineKeyboard()
    .text("📊 Статистика", "gadmin:stats")
    .text("👥 Игроки", "gadmin:players").row()
    .text("👑 Рейд", "gadmin:raid")
    .text("⚙️ Настройки", "gadmin:settings").row()
    .text("⚖️ Баланс", "gadmin:balance")
    .text("📣 Анонс", "gadmin:announce").row()
    .text("🧹 Сбросить рейтинг", "gadmin:reset_scores")
    .text("💣 Вайп прогресса", "gadmin:wipe").row()
    .text("⬅️ Выбор режима", "menu_mode:root");
}

async function edit(ctx: BotCtx, text: string, kb?: InlineKeyboard): Promise<void> {
  if (ctx.callbackQuery?.message) {
    await ctx.editMessageText(text, { reply_markup: kb }).catch(async () => { await ctx.reply(text, { reply_markup: kb }); });
  } else {
    await ctx.reply(text, { reply_markup: kb });
  }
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
  kb.row().text("⬅️ Назад", "gadmin:home");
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
    .text("🧹 Сбросить", `gadmin:plreset:${uid}`).text("❌ Удалить", `gadmin:pldel:${uid}`).row()
    .text("⬅️ Игроки", "gadmin:players");
  await edit(ctx, text, kb);
}

async function showPlayerMeta(ctx: BotCtx, uid: number): Promise<void> {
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
    .text("⬅️ Игрок", `gadmin:pl:${uid}`);
  await edit(ctx, text, kb);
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
      await edit(ctx, await renderAdminHomeText(env, Object.keys(profiles).length, Object.values(profiles).filter((p) => p.auto_poop).length, agg), adminHomeKb());
      return;
    }
    if (data === "gadmin:stats") return await showStats(ctx);
    if (data.startsWith("gadmin:players")) return await showPlayers(ctx, safeInt(parts[2], 0, 20, 0));
    if (parts[1] === "pl" && parts[2]) return await showPlayer(ctx, Number(parts[2]));
    if (data.startsWith("gadmin:plmeta:")) return await showPlayerMeta(ctx, Number(parts[2]));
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

const NAV_TEXTS = new Set([
  "💩 Реакции", "🎮 Игры", "ℹ️ Помощь", "👱‍♀️ Лиза", "👩 Таня", "🎯 Мои цели", "➕ Добавить цель",
  "⚡ Авто-говно", "🖼 Стикеры", "💩 Забомбить N", "🧹 Снять реакции", "⬅️ Выбор режима",
  "🎮 Запустить игру", "🏆 Глобальный рейтинг", "🛠 Админ-панель игры", "⚙️ Баланс (ХП/Урон)",
  "🧹 Сбросить рейтинг", "📊 Сводка игроков", "Помощь", "help",
]);
