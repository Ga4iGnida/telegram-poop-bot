import type { Env } from "./env";
import { nowSec } from "./db/client";
import {
  dueScheduledTasks,
  markScheduledTaskAttempt,
  markScheduledTaskSent,
  pruneScheduledTasks,
} from "./db/tasks";
import { TelegramApiError, tgApi } from "./lib/telegram";
import { alertAdmin } from "./lib/alert";
import { pruneAiLatency } from "./ai/stats";
import { prunePaymentEvents, retryPaymentEvents, retryRefundEvents } from "./db/payment_events";
import { pruneAdminLog } from "./db/settings";
import { pruneExpiredFlows } from "./bot/flow";

const MAX_ATTEMPTS = 3;
const PRUNE_AFTER_SEC = 30 * 86400;

/** Sends every due scheduled task. Runs from the per-minute Cron Trigger. */
export async function runScheduledTasks(env: Env, now: number = nowSec()): Promise<{ sent: number; failed: number }> {
  const tasks = await dueScheduledTasks(env, now);
  let sent = 0;
  let failed = 0;
  for (const task of tasks) {
    try {
      await tgApi(env, "sendMessage", {
        chat_id: task.chat_id,
        text: `⏰ ${task.text}`,
        ...(task.thread_id ? { message_thread_id: task.thread_id } : {}),
        link_preview_options: { is_disabled: true },
      });
      await markScheduledTaskSent(env, task.id);
      sent += 1;
    } catch (err) {
      // Rate limited: leave the task pending, the next tick retries it.
      if (err instanceof TelegramApiError && err.retryAfter > 0) continue;
      const failedNow = task.attempts + 1 >= MAX_ATTEMPTS;
      await markScheduledTaskAttempt(env, task.id, failedNow);
      if (failedNow) failed += 1;
    }
  }
  if (failed) {
    await alertAdmin(env, `Не удалось отправить напоминаний: ${failed}. Проверь /debug и логи воркера.`);
  }
  if (new Date(now * 1000).getUTCMinutes() === 0) {
    await pruneScheduledTasks(env, now - PRUNE_AFTER_SEC).catch(() => undefined);
    await Promise.all([
      prunePaymentEvents(env).catch((e) => console.error("payment prune", e)),
      pruneAdminLog(env).catch((e) => console.error("admin log prune", e)),
      pruneExpiredFlows(env, now).catch((e) => console.error("flow prune", e)),
      pruneAiLatency(env, now).catch((e) => console.error("latency prune", e)),
      env.DB.prepare("DELETE FROM processed_updates WHERE created_at < ?")
        .bind(now - PRUNE_AFTER_SEC)
        .run()
        .catch((e) => console.error("update prune", e)),
    ]);
  }
  await Promise.all([
    retryPaymentEvents(env).catch((e) => {
      console.error("payment retry", e);
      return alertAdmin(env, `Повторы платежей падают: ${String(e).slice(0, 300)}`);
    }),
    retryRefundEvents(env).catch((e) => {
      console.error("refund retry", e);
      return alertAdmin(env, `Повторы возвратов падают: ${String(e).slice(0, 300)}`);
    }),
  ]);
  return { sent, failed };
}
