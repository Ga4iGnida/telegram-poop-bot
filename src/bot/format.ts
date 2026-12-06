import { InlineKeyboard, Keyboard } from "grammy";
import { escapeHtml } from "../lib/http";
import type { AnyObj } from "../types";

function formatInt(value: unknown): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return "0";
  return Math.trunc(n).toLocaleString("ru-RU").replace(/\u00A0/g, " ");
}

function proofMark(row: AnyObj): string {
  if (row.verification_status === "verified") return " \u2705";
  if (row.verification_status === "mixed") return " \u26a0\ufe0f";
  return " \u26a0\ufe0f legacy";
}

function difficultyLabel(value: unknown): string {
  const d = Math.max(0, Math.trunc(Number(value) || 0));
  return d > 0 ? `+${d}` : "Обычный";
}

function actProgress(row: AnyObj): string {
  // Act fields are absent when the bot reads a database that predates the
  // shared game migration; then keep the legacy single-score display.
  if (!Object.prototype.hasOwnProperty.call(row, "act1_best_score")) return "";
  const act = (score: unknown, difficulty: unknown): string => {
    const value = Number(score || 0);
    return value > 0 ? `${formatInt(value)} (${difficultyLabel(difficulty)})` : "не начат";
  };
  return ` · Акт I: ${act(row.act1_best_score, row.act1_best_difficulty)}` +
    ` · Акт II: ${act(row.act2_best_score, row.act2_best_difficulty)}`;
}

export function rootKeyboard(): Keyboard {
  return new Keyboard().text("💩 Реакции").text("🎮 Игры").row().text("ℹ️ Помощь").resized();
}

export function reactionsKeyboard(): Keyboard {
  return new Keyboard()
    .text("👱‍♀️ Лиза").text("👩 Таня").row()
    .text("🎯 Мои цели").text("➕ Добавить цель").row()
    .text("⚡ Авто-говно").text("🖼 Стикеры").row()
    .text("💩 Забомбить N").text("🧹 Снять реакции").row()
    .text("⬅️ Выбор режима").resized();
}

export function gamesKeyboard(): Keyboard {
  return new Keyboard()
    .text("🎮 Запустить игру").text("🏆 Глобальный рейтинг").row()
    .text("🛠 Админ-панель игры").text("⚙️ Баланс (ХП/Урон)").row()
    .text("🧹 Сбросить рейтинг").text("📊 Сводка игроков").row()
    .text("⬅️ Выбор режима").resized();
}

export function rootAdminInline(): InlineKeyboard {
  return new InlineKeyboard()
    .text("🎛 Главная панель", "adm").row()
    .text("💩 Реакции и стикеры", "menu_mode:reactions")
    .text("🎮 Игры и админ-панель", "menu_mode:games");
}

export function profilesInline(profiles: Record<string, AnyObj>): InlineKeyboard {
  const kb = new InlineKeyboard();
  const entries = Object.entries(profiles).sort(([a], [b]) => a.localeCompare(b));
  entries.forEach(([u, prof], idx) => {
    const auto = prof.auto_poop ? "🟢" : "🔴";
    kb.text(`${auto} @${u} (🖼 ${(prof.stickers || []).length})`, `prof_view:${u}`);
    if (idx % 2 === 1) kb.row();
  });
  if (entries.length % 2 === 1) kb.row();
  return kb.text("➕ Добавить новую цель", "btn_add_target").row().text("⬅️ Выбор режима", "menu_mode:root");
}

export function profileCardInline(username: string, isAuto: boolean): InlineKeyboard {
  const autoText = isAuto ? "⚡ Авто-говно: 🟢 ВКЛ" : "⚡ Авто-говно: 🔴 ВЫКЛ";
  return new InlineKeyboard()
    .text(autoText, `prof_toggle_auto:${username}`).row()
    .text("💩 Забомбить N", `prof_poop_n:${username}`)
    .text("🧹 Снять реакции", `prof_unpoop_n:${username}`).row()
    .text("🖼 Стикеры", `prof_stickers:${username}`)
    .text("📝 Фразы-триггеры", `prof_triggers:${username}`).row()
    .text("❌ Удалить цель", `prof_delete:${username}`)
    .text("⬅️ Все цели", "btn_show_all_profiles");
}

export function countSelectInline(action: string, target: string): InlineKeyboard {
  const kb = new InlineKeyboard();
  const verb = action === "poop" ? "💩" : "🧹";
  [5, 10, 20, 50, 100].forEach((c, idx) => {
    kb.text(`${verb} ${c} шт.`, `exec:${action}:${target}:${c}`);
    if (idx === 2) kb.row();
  });
  return kb.row()
    .text("✍️ Ввести своё число (до 100)", `custom_count:${action}:${target}`).row()
    .text("⬅️ Назад в профиль", `prof_view:${target}`);
}

export function triggersInline(username: string): InlineKeyboard {
  return new InlineKeyboard()
    .text("➕ Добавить фразу", `trg_add:${username}`)
    .text("🗑 Очистить фразы", `trg_clear:${username}`).row()
    .text("👱‍♀️ Пресет Лизы", `trg_preset_liza:${username}`)
    .text("👩 Пресет Тани", `trg_preset_tanya:${username}`).row()
    .text("⬅️ Назад в профиль", `prof_view:${username}`);
}

export function leaderboardInline(tab = "global", playUrl = ""): InlineKeyboard {
  const g = tab === "global" ? "✅ 🏆 Сюжет" : "🏆 Сюжет";
  const e = tab === "endless" ? "✅ ♾ Бесконечный" : "♾ Бесконечный";
  const r = tab === "raid" ? "✅ 👑 Ивент" : "👑 Ивент";
  const kb = new InlineKeyboard()
    .text(g, "game_leaderboard_tab:global")
    .text(e, "game_leaderboard_tab:endless")
    .text(r, "game_leaderboard_tab:raid").row();
  if (playUrl) kb.url("🎮 Играть", playUrl).row();
  return kb.text("🔄 Обновить", `game_leaderboard_refresh:${tab}`);
}

export function leaderboardText(rows: AnyObj[], requesterId: number | null, totalPlayers: number): string {
  if (!rows.length) return "🏆 <b>Рейтинг «Таня vs Бывшие» пуст!</b>\n\nЗапусти <code>/game</code> и стань первым!";
  const medals: Record<number, string> = { 1: "🥇", 2: "🥈", 3: "🥉" };
  const lines = [
    "🏆 <b>ГЛОБАЛЬНЫЙ РЕЙТИНГ: ТАНЯ VS БЫВШИЕ (90-е)</b>",
    `<i>Общий по всем чатам · Игроков: ${totalPlayers || rows.length}</i>\n`,
  ];
  for (const r of rows.slice(0, 15)) {
    const name = escapeHtml((r.display_name || "Игрок").trim() || "Игрок") + (r.username ? ` (@${escapeHtml(r.username)})` : "");
    const stage = Number(r.max_stage || 0);
    const label = stage >= 8 && Number(r.wins_count) > 0 ? "👑 ВСЕХ РАЗЪЕБАЛА" : stage > 0 ? `стадия ${stage}` : "старт";
    const turns = r.best_turns ? ` · ⚡ ${r.best_turns} х.` : "";
    const you = requesterId && Number(r.user_id) === requesterId ? " ⬅️ ТЫ" : "";
    const total = Number(r.leaderboard_score ?? r.best_score ?? 0);
    lines.push(
      `${medals[Number(r.rank)] || `${r.rank}.`} <b>${name}${proofMark(r)}</b> — <b>${formatInt(total)}</b> очк.` +
      `${actProgress(r)} · ${label}, побед: ${Number(r.wins_count || 0)}${turns}${you}`,
    );
  }
  return lines.join("\n");
}

export function endlessLeaderboardText(rows: AnyObj[], requesterId: number | null): string {
  const header = "♾ <b>РЕЙТИНГ: БЕСКОНЕЧНЫЙ РЕЖИМ</b>\n";
  if (!rows.length) return header + "\nПока пусто. Зайди в Бесконечный режим и поставь рекорд!";
  const medals: Record<number, string> = { 1: "🥇", 2: "🥈", 3: "🥉" };
  const lines = [header];
  for (const r of rows.slice(0, 15)) {
    const name = escapeHtml((r.display_name || "Игрок").trim() || "Игрок") + (r.username ? ` (@${escapeHtml(r.username)})` : "");
    const you = requesterId && Number(r.user_id) === requesterId ? " ⬅️ ТЫ" : "";
    lines.push(`${medals[Number(r.rank)] || `${r.rank}.`} <b>${name}${proofMark(r)}</b> — Волна <b>${r.endless_best_wave || 0}</b> · <b>${r.endless_best_score || 0}</b> очк.${you}`);
  }
  return lines.join("\n");
}

export function raidLeaderboardText(rows: AnyObj[], requesterId: number | null, ev: AnyObj): string {
  const cur = Number(ev.current_hp || 0);
  const max = Math.max(1, Number(ev.max_hp || 500000));
  const pct = Math.round((cur / max) * 1000) / 10;
  const header = `👑 <b>РЕЙТИНГ ИВЕНТА: ${escapeHtml(ev.boss_name || "ВЛАДОСОС")}</b>\n<i>HP босса: ${cur.toLocaleString("ru-RU").replaceAll(",", " ")} / ${max.toLocaleString("ru-RU").replaceAll(",", " ")} (${pct}%)</i>\n`;
  if (!rows.length) return header + "\nПока никто не нанёс урон. Запусти <code>/game</code> и врывайся в рейд!";
  const medals: Record<number, string> = { 1: "🥇", 2: "🥈", 3: "🥉" };
  const lines = [header];
  for (const r of rows.slice(0, 15)) {
    const name = escapeHtml((r.display_name || "Игрок").trim() || "Игрок") + (r.username ? ` (@${escapeHtml(r.username)})` : "");
    const you = requesterId && Number(r.user_id) === requesterId ? " ⬅️ ТЫ" : "";
    lines.push(`${medals[Number(r.rank)] || `${r.rank}.`} <b>${name}${proofMark(r)}</b> — <b>${Number(r.total_damage || 0).toLocaleString("ru-RU").replaceAll(",", " ")}</b> урона (макс: ${Number(r.best_run_damage || 0).toLocaleString("ru-RU").replaceAll(",", " ")}, кентов: ${r.kents_killed || 0})${you}`);
  }
  return lines.join("\n");
}
