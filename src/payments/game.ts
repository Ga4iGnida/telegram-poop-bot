import type { Env } from "../env";

async function hmacHex(secret: string, text: string): Promise<string> {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(text));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function gamePaymentCall(
  env: Env,
  path: string,
  body: Record<string, unknown>,
): Promise<{ ok: boolean; status: number; data: any }> {
  const secret = String(env.PAYMENTS_WEBHOOK_SECRET || "");
  if (!secret) throw new Error("PAYMENTS_WEBHOOK_SECRET is not configured");
  const base = String(env.GAME_URL || "").replace(/\/+$/, "");
  if (!base) throw new Error("GAME_URL is not configured");
  const raw = JSON.stringify(body);
  const timestamp = Math.floor(Date.now() / 1000);
  const signature = await hmacHex(secret, `${timestamp}.${raw}`);
  const res = await fetch(`${base}${path}`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-payments-timestamp": String(timestamp),
      "x-payments-signature": signature,
    },
    body: raw,
    signal: AbortSignal.timeout(5000),
  });
  let data: any = null;
  try { data = await res.json(); } catch { /* non-JSON error */ }
  return { ok: res.ok, status: res.status, data };
}
