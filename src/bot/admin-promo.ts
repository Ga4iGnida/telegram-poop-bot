import { InlineKeyboard } from "grammy";
import { all, first, jparse } from "../db/client";
import { escapeHtml } from "../lib/http";
import { chatLang, t } from "./i18n";
import { edit } from "./admin-shared";
import type { BotCtx } from "./index";

interface PromoRow {
  code: string;
  reward_json: string;
  max_uses: number;
  used_count: number;
  active: number;
}

export function formatPromoRewardSummary(raw: string): string {
  const rw = jparse<Record<string, any>>(raw, {});
  const parts: string[] = [];
  if (Number(rw.tugriki) > 0) parts.push(`${rw.tugriki} рџЄ™`);
  if (Number(rw.tugriki_paid) > 0) parts.push(`${rw.tugriki_paid} рџ’  Р—Рў`);
  if (Number(rw.free_cases) > 0) parts.push(`${rw.free_cases} РєРµР№СЃ.`);
  if (Number(rw.free_vip_cases) > 0) parts.push(`${rw.free_vip_cases} VIP-Рє.`);
  if (Number(rw.bp_xp) > 0) parts.push(`${rw.bp_xp} Р‘Рџ XP`);
  if (rw.cosmetic) parts.push(`рџЋЁ ${String(rw.cosmetic)}`);
  return parts.length ? parts.join(" В· ") : "РїСѓСЃС‚Рѕ";
}

export function parsePromoRewardTokens(tokens: string[]): { rewards: Record<string, any>; maxUses?: number } {
  const rewards: Record<string, any> = {};
  let maxUses: number | undefined;
  for (const tok of tokens) {
    const m = /^([^=:]+)[=:](.+)$/.exec(tok.trim());
    if (!m) continue;
    const k = m[1].toLowerCase();
    const vRaw = m[2].trim();
    const n = Math.trunc(Number(vRaw));
    if (["tug", "tugriki", "С‚СѓРіСЂ", "С‚СѓРіСЂРёРєРё"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.tugriki = Math.min(100_000, n);
    } else if (["zt", "Р·С‚", "paid", "tugriki_paid", "stars"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.tugriki_paid = Math.min(50_000, n);
    } else if (["cases", "case", "free_cases", "РєРµР№СЃ", "РєРµР№СЃС‹"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.free_cases = Math.min(50, n);
    } else if (["vipcases", "vip", "free_vip_cases", "РІРёРї", "РІРёРїРєРµР№СЃ"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.free_vip_cases = Math.min(20, n);
    } else if (["xp", "bp", "bp_xp", "Р±Рї", "РѕРїС‹С‚"].includes(k) && Number.isFinite(n) && n > 0) {
      rewards.bp_xp = Math.min(5000, n);
    } else if (["uses", "max", "max_uses", "Р»РёРјРёС‚", "Р°РєС‚РёРІР°С†РёР№"].includes(k) && Number.isFinite(n) && n > 0) {
      maxUses = Math.min(100_000, n);
    } else if (["cos", "cosmetic", "РєРѕСЃ", "РєРѕСЃРјРµС‚РёРєР°"].includes(k) && vRaw) {
      rewards.cosmetic = vRaw.slice(0, 64);
    }
  }
  return { rewards, maxUses };
}

export async function showPromos(ctx: BotCtx, notice = ""): Promise<void> {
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
      "вљ пёЏ РўР°Р±Р»РёС†Р° <code>promo_codes</code> РµС‰С‘ РЅРµ СЃРѕР·РґР°РЅР° РІ D1. РџСЂРёРјРµРЅРё РјРёРіСЂР°С†РёСЋ <code>0028_monetization_pass.sql</code>.",
      new InlineKeyboard().text(t(lang, "adm_back"), "gadmin:home"),
    );
    return;
  }
  const lines = rows.length
    ? rows.map((r) => `${r.active ? "рџџў" : "рџ”ґ"} <code>${escapeHtml(r.code)}</code> (${r.used_count}/${r.max_uses}) вЂ” ${escapeHtml(formatPromoRewardSummary(r.reward_json))}`).join("\n")
    : "РџРѕРєР° РїСЂРѕРјРѕРєРѕРґРѕРІ РЅРµС‚.";
  const text = `рџЋџ <b>РЈРїСЂР°РІР»РµРЅРёРµ РїСЂРѕРјРѕРєРѕРґР°РјРё</b>\n\n${lines}\n\nРќР°Р¶РјРё РЅР° РїСЂРѕРјРѕРєРѕРґ, С‡С‚РѕР±С‹ РёР·РјРµРЅРёС‚СЊ, РѕС‚РєР»СЋС‡РёС‚СЊ РёР»Рё СѓРґР°Р»РёС‚СЊ.`;
  const kb = new InlineKeyboard()
    .text("вћ• РЎРѕР·РґР°С‚СЊ РїСЂРѕРјРѕРєРѕРґ", "gadmin:promo_new")
    .text("вљЎ Р‘С‹СЃС‚СЂС‹Р№ РїСЂРѕРјРѕ", "gadmin:promo_quick").row();
  for (const r of rows.slice(0, 12)) {
    kb.text(`${r.active ? "рџџў" : "рџ”ґ"} ${r.code} (${r.used_count}/${r.max_uses})`, `gadmin:promo:${r.code}`).row();
  }
  kb.text(t(lang, "adm_back"), "gadmin:home");
  await edit(ctx, notice ? `вњ… ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

export async function showPromoDetail(ctx: BotCtx, code: string, notice = ""): Promise<void> {
  const lang = await chatLang(ctx.env, ctx.chat!.id);
  const row = await first<PromoRow>(
    ctx.env,
    "SELECT code, reward_json, max_uses, used_count, active FROM promo_codes WHERE code = ?",
    code,
  );
  if (!row) return await showPromos(ctx, "РџСЂРѕРјРѕРєРѕРґ РЅРµ РЅР°Р№РґРµРЅ");
  const text = `рџЋџ <b>РџСЂРѕРјРѕРєРѕРґ <code>${escapeHtml(row.code)}</code></b>\n\n` +
    `РЎС‚Р°С‚СѓСЃ: <b>${row.active ? "рџџў РђРєС‚РёРІРµРЅ" : "рџ”ґ Р’С‹РєР»СЋС‡РµРЅ"}</b>\n` +
    `РСЃРїРѕР»СЊР·РѕРІР°РЅ: <b>${row.used_count} / ${row.max_uses}</b>\n` +
    `РќР°РіСЂР°РґС‹: <b>${escapeHtml(formatPromoRewardSummary(row.reward_json))}</b>`;
  const kb = new InlineKeyboard()
    .text(row.active ? "рџ”ґ Р’С‹РєР»СЋС‡РёС‚СЊ" : "рџџў Р’РєР»СЋС‡РёС‚СЊ", `gadmin:promo_tog:${row.code}`).row()
    .text("рџЋЃ РР·РјРµРЅРёС‚СЊ РЅР°РіСЂР°РґС‹", `gadmin:promo_ed:${row.code}:rewards`)
    .text("рџ”ў Р›РёРјРёС‚ Р°РєС‚РёРІР°С†РёР№", `gadmin:promo_ed:${row.code}:uses`).row()
    .text("рџ—‘ РЈРґР°Р»РёС‚СЊ", `gadmin:promo_del:${row.code}`).row()
    .text("в¬…пёЏ Рљ СЃРїРёСЃРєСѓ РїСЂРѕРјРѕРєРѕРґРѕРІ", "gadmin:promos");
  await edit(ctx, notice ? `вњ… ${escapeHtml(notice)}\n\n${text}` : text, kb);
}

