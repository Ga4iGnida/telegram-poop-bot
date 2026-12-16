import type { Env } from "../env";
import { nowSec } from "../db/client";
import { tgApi } from "./telegram";

const THROTTLE_SEC = 600;

/**
 * Best-effort owner alert, throttled through D1 so a retry storm sends one
 * message. Never throws: an alert must not break the path that already failed.
 */
export async function alertAdmin(env: Env, text: string, key = "alert:last"): Promise<void> {
  const adminId = (env.ADMIN_ID || "").trim();
  if (!adminId) return;
  try {
    const now = nowSec();
    const row = await env.DB.prepare("SELECT value FROM settings WHERE key = ?")
      .bind(key)
      .first<{ value: string }>();
    if (now - Number(row?.value || 0) < THROTTLE_SEC) return;
    await env.DB.prepare(
      "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
    )
      .bind(key, String(now))
      .run();
    await tgApi(env, "sendMessage", {
      chat_id: Number(adminId),
      text: `🚨 ${text}`.slice(0, 3900),
      link_preview_options: { is_disabled: true },
    });
  } catch (err) {
    console.error("admin alert failed", err);
  }
}
