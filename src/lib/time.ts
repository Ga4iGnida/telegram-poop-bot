const UNIT_SECONDS: Record<string, number> = {
  s: 1, "с": 1,
  m: 60, "м": 60,
  h: 3600, "ч": 3600,
  d: 86400, "д": 86400,
};

/** Parses "90s", "10m", "2h30m", "1d" (Latin or Cyrillic units) into seconds. */
export function parseDelay(raw: string): number | null {
  const s = String(raw || "").trim().toLowerCase().replace(/\s+/g, "");
  if (!s) return null;
  let total = 0;
  let consumed = 0;
  for (const m of s.matchAll(/(\d+)([smhdсмчд])/gu)) {
    total += Number(m[1]) * (UNIT_SECONDS[m[2]] || 0);
    consumed += m[0].length;
  }
  return consumed === s.length && total > 0 ? total : null;
}

export function formatDelay(seconds: number): string {
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return [d ? `${d}д` : "", h ? `${h}ч` : "", m ? `${m}м` : ""].filter(Boolean).join(" ") || "<1м";
}
