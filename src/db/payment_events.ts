import type { Env } from "../env";
import { all, first, run } from "./client";
import { gamePaymentCall } from "../payments/game";

export interface PaymentEventRow {
  id: string;
  update_id: string;
  kind: string;
  payload_json: string;
  status: string;
  attempts: number;
  last_error: string;
  created_at: string;
  updated_at: string;
}

export async function recordPaymentEvent(
  env: Env,
  args: { id: string; updateId: string; kind: string; payload: Record<string, unknown> },
): Promise<boolean> {
  const inserted = await run(
    env,
    `INSERT OR IGNORE INTO bot_payment_events (id, update_id, kind, payload_json)
     VALUES (?, ?, ?, ?)`,
    args.id,
    args.updateId,
    args.kind,
    JSON.stringify(args.payload),
  );
  return inserted > 0;
}

export async function paymentEvent(env: Env, id: string): Promise<PaymentEventRow | null> {
  return first<PaymentEventRow>(env, "SELECT * FROM bot_payment_events WHERE id = ?", id);
}

/** Newest payment events for the admin screen; rowid is a short, stable button key. */
export async function recentPaymentEvents(env: Env, limit = 8): Promise<Array<PaymentEventRow & { seq: number }>> {
  return all<PaymentEventRow & { seq: number }>(
    env,
    "SELECT rowid AS seq, * FROM bot_payment_events ORDER BY rowid DESC LIMIT ?",
    Math.max(1, Math.min(20, Math.trunc(limit))),
  );
}

export async function paymentEventBySeq(env: Env, seq: number): Promise<PaymentEventRow | null> {
  return first<PaymentEventRow>(env, "SELECT * FROM bot_payment_events WHERE rowid = ?", seq);
}

export async function pendingPaymentEvents(env: Env, limit = 20): Promise<PaymentEventRow[]> {
  // Five-minute backoff: a game outage would otherwise rewrite the same rows every cron minute.
  return all<PaymentEventRow>(
    env,
    "SELECT * FROM bot_payment_events WHERE status = 'pending' AND updated_at <= datetime('now', '-5 minutes') ORDER BY created_at LIMIT ?",
    limit,
  );
}

export async function markEvent(env: Env, id: string, status: string, error = ""): Promise<void> {
  await run(
    env,
    "UPDATE bot_payment_events SET status = ?, attempts = attempts + 1, last_error = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
    status,
    error.slice(0, 500),
    id,
  );
}

export async function processPaymentEvent(env: Env, row: PaymentEventRow): Promise<boolean> {
  if (row.kind !== "successful_payment") {
    await markEvent(env, row.id, "failed", `unknown kind ${row.kind}`);
    return false;
  }
  let payload: Record<string, any> = {};
  try { payload = JSON.parse(row.payload_json); } catch { /* handled below */ }
  if (!payload.order_id || !payload.charge_id) {
    await markEvent(env, row.id, "failed", "malformed payment payload");
    return false;
  }
  try {
    const res = await gamePaymentCall(env, "/api/game/payments/confirm", {
      order_id: payload.order_id,
      telegram_payment_charge_id: payload.charge_id,
      total_amount: payload.total_amount,
      currency: payload.currency || "XTR",
    });
    if (res.ok && res.data?.ok) {
      await markEvent(env, row.id, "done");
      return true;
    }
    // 4xx is terminal (wrong order/amount); 5xx/network stays pending for cron.
    const terminal = res.status >= 400 && res.status < 500;
    await markEvent(env, row.id, terminal ? "failed" : "pending", `game ${res.status}: ${JSON.stringify(res.data)}`);
    return false;
  } catch (e) {
    await markEvent(env, row.id, "pending", String(e));
    return false;
  }
}

export async function retryRefundEvents(env: Env): Promise<{ completed: number; pending: number }> {
  const rows = await all<PaymentEventRow>(
    env,
    "SELECT * FROM bot_payment_events WHERE kind = 'refund' AND status IN ('telegram_refunded', 'revocation_pending') AND updated_at <= datetime('now', '-5 minutes') ORDER BY created_at LIMIT 20",
  );
  let completed = 0;
  let pending = 0;
  for (const row of rows) {
    let payload: Record<string, any> = {};
    try { payload = JSON.parse(row.payload_json); } catch { /* handled below */ }
    if (!payload.order_id || !payload.charge_id) {
      await markEvent(env, row.id, "failed", "malformed refund payload");
      continue;
    }
    const res = await gamePaymentCall(env, "/api/game/payments/refund", {
      order_id: payload.order_id,
      telegram_payment_charge_id: payload.charge_id,
      reason: payload.reason || "refund recovery",
    });
    if (res.ok && res.data?.ok) {
      await markEvent(env, row.id, "completed");
      completed += 1;
    } else {
      await markEvent(env, row.id, "revocation_pending", `game ${res.status}: ${JSON.stringify(res.data)}`);
      pending += 1;
    }
  }
  return { completed, pending };
}

/** Keeps the payment inbox bounded; finished rows older than 90 days are only history. */
export async function prunePaymentEvents(env: Env, days = 90): Promise<void> {
  await run(
    env,
    "DELETE FROM bot_payment_events WHERE status IN ('done', 'failed', 'completed') AND created_at < datetime('now', ?)",
    `-${Math.max(1, Math.trunc(days))} days`,
  );
}

export async function retryPaymentEvents(env: Env): Promise<{ processed: number; failed: number }> {
  const rows = await pendingPaymentEvents(env);
  let processed = 0;
  let failed = 0;
  for (const row of rows) {
    if (row.attempts >= 10) {
      await markEvent(env, row.id, "failed", "retry limit reached");
      failed += 1;
      continue;
    }
    if (await processPaymentEvent(env, row)) processed += 1;
  }
  return { processed, failed };
}
