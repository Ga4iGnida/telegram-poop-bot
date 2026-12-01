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
import { getActiveEventId, getRaidEvent, resetRaidEvent, setActiveEvent, updateRaidEvent } from "../db/raid";
import { adminUpdateMeta, getMetaAggregateStats } from "../db/meta";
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
  const p = Math.max(0, Math.min(Math.floor(rows.length / per), page));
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
  const [stats, profile] = await Promise.all([getPlayerGameStats(ctx.env, uid), import("../db/meta").then((m) => m.getOrCreateMetaProfile(ctx.env, uid))]);
  const text = `👤 <b>Игрок ${uid}</b>\n\n` +
    `Имя: <b>${escapeHtml(stats?.display_name || "Игрок")}</b>${stats?.username ? ` (@${escapeHtml(stats.username)})` : ""}\n` +
    `🏆 Очки: <b>${stats?.best_score || 0}</b> · стадия ${stats?.max_stage || 0} · побед ${stats?.wins_count || 0}\n` +
    `💥 Урон: ${Number(stats?.total_damage || 0).toLocaleString("ru-RU")} · забегов ${stats?.total_runs || 0}\n` +
    `♾ Волна: ${stats?.endless_best_wave || 0} · очки ${stats?.endless_best_score || 0}\n\n` +
    `🧬 Уровень: ${profile.level} · XP ${profile.xp}/${profile.xp_next} · Тугрики ${profile.tugriki}`;
  const kb = new InlineKeyboard()
    .text("-100 оч.", `gadmin:pladd:${uid}:-100`).text("+100 оч.", `gadmin:pladd:${uid}:100`).text("+500 оч.", `gadmin:pladd:${uid}:500`).row()
    .text("+100 Тугриков", `gadmin:metaadd:${uid}:100`).text("-100 Тугриков", `gadmin:metaadd:${uid}:-100`).row()
    .text("✏️ Очки вручную", `gadmin:ed:pl:${uid}:best_score`).text("✏️ Тугрики", `gadmin:ed:meta:${uid}:tugriki`).row()
    .text("🧹 Сбросить", `gadmin:plreset:${uid}`).text("❌ Удалить", `gadmin:pldel:${uid}`).row()
    .text("⬅️ Игроки", "gadmin:players");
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
    .text("🔁 Сбросить рейд", "gadmin:raid_reset").row();
  const cfg = (await import("../game/config")).baseGameConfig();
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

async function showBalance(ctx: BotCtx): Promise<void> {
  const ov = await getGameOverrides(ctx.env);
  const keys = Object.keys(ov).filter((k) => k !== "settings");
  const lines = keys.map((k) => `• <b>${escapeHtml(k)}</b>: ${JSON.stringify(ov[k]).slice(0, 120)}`);
  const text = `⚖️ <b>Оверрайды баланса</b>\n\n${lines.length ? lines.join("\n") : "Пока нет правок."}\n\n` +
    "Глубокий редактор баланса не перенесён в Workers (он правил игровые данные из Python). " +
    "Правки хранятся в D1 <code>settings.game_overrides</code> и применяются на лету.";
  await edit(ctx, text, new InlineKeyboard().text("⬅️ Назад", "gadmin:home"));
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
    if (data === "gadmin:raid") return await showRaid(ctx);
    if (data === "gadmin:settings") return await showSettings(ctx);
    if (data === "gadmin:testers") return await showTesters(ctx);
    if (data === "gadmin:balance") return await showBalance(ctx);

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
    if (data.startsWith("gadmin:pladd:")) {
      const uid = Number(parts[2]);
      const delta = Number(parts[3] || 0);
      const stats = await getPlayerGameStats(env, uid);
      if (stats) await adminUpdatePlayerScore(env, uid, "best_score", Math.max(0, stats.best_score + delta));
      return await showPlayer(ctx, uid);
    }
    if (data.startsWith("gadmin:metaadd:")) {
      const uid = Number(parts[2]);
      const delta = Number(parts[3] || 0);
      await adminUpdateMeta(env, uid, "tugriki", delta);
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
      await ctx.reply(`✏️ Отправь новое значение для <code>${escapeHtml(spec)}</code>.\n/cancel — отмена.`);
      return;
    }
    if (data === "gadmin:announce") {
      await setFlow(ctx.env, ctx.from!.id, "gadmin_value", { spec: "st:announcement" });
      await ctx.reply("📣 Отправь текст анонса (или пустое сообщение для очистки).");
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
  const text = (ctx.message?.text || "").trim();
  if (!text || text.startsWith("/") || NAV_TEXTS.has(text)) return false;
  const spec = String(flow.data.spec || "");
  const env = ctx.env;
  try {
    if (spec.startsWith("st:")) {
      const key = spec.slice(3);
      const ov = await getGameOverrides(env);
      ov.settings = ov.settings || {};
      if (key === "maintenance_msg" || key === "patch_note_text") ov.settings[key] = text.slice(0, 500);
      else ov.settings[key] = text.slice(0, 500);
      await saveGameOverrides(env, ov);
      await ctx.reply(`✅ Сохранено: <code>${escapeHtml(key)}</code>`);
    } else if (spec === "tester") {
      const ov = await getGameOverrides(env);
      ov.settings = ov.settings || {};
      const list: any[] = Array.isArray(ov.settings.maintenance_testers) ? ov.settings.maintenance_testers : [];
      const value = text.trim();
      list.push({ uid: /^\d+$/.test(value) ? Number(value) : null, username: value.replace(/^@/, "").toLowerCase(), label: value });
      ov.settings.maintenance_testers = list.slice(0, 100);
      await saveGameOverrides(env, ov);
      await ctx.reply("✅ Тестер добавлен.");
    } else if (spec.startsWith("raid:")) {
      const field = spec.split(":")[1];
      if (field === "max_hp" || field === "current_hp") {
        await updateRaidEvent(env, null, field === "max_hp" ? { max_hp: Number(text) } : { current_hp: Number(text) });
        await ctx.reply("✅ HP рейда обновлён.");
      }
    } else if (spec.startsWith("pl:")) {
      const [, uidRaw, field] = spec.split(":");
      const uid = Number(uidRaw);
      const stats = await getPlayerGameStats(env, uid);
      if (stats) {
        let value: any = text;
        if (["best_score", "max_stage", "wins_count", "best_turns", "total_runs", "total_damage", "endless_best_score", "endless_best_wave"].includes(field)) value = Number(text);
        await adminUpdatePlayerScore(env, uid, field, value);
        await ctx.reply("✅ Поле игрока обновлено.");
      }
    } else if (spec.startsWith("meta:")) {
      const [, uidRaw, field] = spec.split(":");
      await adminUpdateMeta(env, Number(uidRaw), field, Number(text));
      await ctx.reply("✅ Мета игрока обновлена.");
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
