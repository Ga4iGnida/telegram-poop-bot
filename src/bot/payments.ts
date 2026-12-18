import type { Bot } from "grammy";
import type { BotCtx } from "./index";
import { isAdmin } from "../db/settings";
import { markEvent, paymentEvent, processPaymentEvent, recordPaymentEvent } from "../db/payment_events";
import { gamePaymentCall } from "../payments/game";
import { escapeHtml } from "../lib/http";
import { tgApi } from "../lib/telegram";

function gameUrl(env: BotCtx["env"], path: string): string {
  return `${String(env.GAME_URL || "").replace(/\/+$/, "")}${path}`;
}

export function registerPaymentHandlers(bot: Bot<BotCtx>): void {
  bot.on("pre_checkout_query", async (ctx) => {
    const q = ctx.preCheckoutQuery;
    try {
      const res = await gamePaymentCall(ctx.env, "/api/game/payments/precheckout", {
        order_id: q.invoice_payload,
        user_id: q.from.id,
        total_amount: q.total_amount,
        currency: q.currency,
      });
      if (res.ok && res.data?.ok) return await ctx.answerPreCheckoutQuery(true);
      await ctx.answerPreCheckoutQuery(false, "Заказ недоступен или устарел. Создай новый счёт в игре.");
    } catch {
      // Telegram expects a decision within 10 seconds; fail closed.
      await ctx.answerPreCheckoutQuery(false, "Оплата временно недоступна. Попробуй позже.");
    }
  });

  bot.on("message:successful_payment", async (ctx) => {
    const payment = ctx.message.successful_payment;
    if (!payment) return;
    const orderId = String(payment.invoice_payload || "");
    const chargeId = String(payment.telegram_payment_charge_id || "");
    if (!orderId || !chargeId) return;
    const eventId = `sp:${chargeId}`;
    const payload = {
      order_id: orderId,
      charge_id: chargeId,
      total_amount: payment.total_amount,
      currency: payment.currency,
      user_id: ctx.from?.id || 0,
    };
    const created = await recordPaymentEvent(ctx.env, {
      id: eventId,
      updateId: String(ctx.update.update_id),
      kind: "successful_payment",
      payload,
    });
    const row = await paymentEvent(ctx.env, eventId);
    if (!row) return;
    if (!created && row.status !== "pending") return;
    const ok = await processPaymentEvent(ctx.env, row);
    const backMarkup = {
      inline_keyboard: [[{ text: "🎮 Вернуться в игру", url: gameUrl(ctx.env, "/game/") }]],
    };
    await ctx.reply(
      ok
        ? "✅ Оплата получена! Товар зачислен на твой аккаунт — возвращайся в игру."
        : "⏳ Оплата получена, но зачисление задерживается. Поддержка уже видит заказ.",
      { reply_markup: backMarkup },
    ).catch(() => undefined);
  });

  bot.command(["paysupport", "terms", "support"], async (ctx) => {
    const terms = gameUrl(ctx.env, "/game/terms.html");
    const privacy = gameUrl(ctx.env, "/game/privacy.html");
    const admin = String(ctx.env.ADMIN_USERNAME || "").replace(/^@/, "");
    const contact = admin ? `@${admin}` : "владельцу бота через /support";
    await ctx.reply(
      `💳 <b>Поддержка и правила</b>\n\n` +
      `Условия: ${escapeHtml(terms)}\n` +
      `Конфиденциальность: ${escapeHtml(privacy)}\n\n` +
      `Вопросы по оплате: ${escapeHtml(contact)}\n` +
      `Укажи номер заказа и Telegram payment charge id — так быстрее.`,
      { link_preview_options: { is_disabled: true } },
    );
  });

  bot.command("refund", async (ctx) => {
    if (!(await isAdmin(ctx.env, ctx.from?.id))) return void await ctx.reply("⛔ Только владелец бота.");
    const orderId = (ctx.message?.text || "").split(/\s+/)[1] || "";
    if (!orderId) return void await ctx.reply("Использование: /refund <order_id>");
    try {
      const lookup = await gamePaymentCall(ctx.env, "/api/game/payments/internal/order", { order_id: orderId });
      const order = lookup.data?.order;
      if (!lookup.ok || !order?.charge_id) return void await ctx.reply("Заказ не найден или ещё не оплачен.");
      if (order.status === "refunded") return void await ctx.reply("Этот заказ уже возвращён.");
      const refundId = `refund:${orderId}:${String(order.charge_id).slice(0, 64)}`;
      let existing = await paymentEvent(ctx.env, refundId);
      if (existing?.status === "completed") return void await ctx.reply("Этот заказ уже возвращён.");
      if (existing?.status === "processing") return void await ctx.reply("Возврат уже обрабатывается.");
      if (existing?.status === "reconciliation_required") {
        return void await ctx.reply("Возврат в неопределённом состоянии после сбоя Telegram. Нужна ручная сверка, повторный вызов не отправлен.");
      }
      if (existing?.status === "failed") {
        await markEvent(ctx.env, refundId, "requested", "manual retry");
      } else if (!existing) {
        await recordPaymentEvent(ctx.env, {
          id: refundId,
          updateId: `refund:${orderId}`,
          kind: "refund",
          payload: {
            order_id: orderId,
            user_id: order.user_id,
            charge_id: order.charge_id,
            reason: "admin refund",
          },
        });
        existing = await paymentEvent(ctx.env, refundId);
        if (!existing) return void await ctx.reply("Не удалось создать durable refund request.");
      }

      if (existing?.status === "telegram_refunded" || existing?.status === "revocation_pending") {
        const res = await gamePaymentCall(ctx.env, "/api/game/payments/refund", {
          order_id: orderId,
          telegram_payment_charge_id: order.charge_id,
          reason: "admin refund recovery",
        });
        if (res.ok) {
          await markEvent(ctx.env, refundId, "completed");
          return void await ctx.reply("Отзыв товара завершён.");
        }
        await markEvent(ctx.env, refundId, "revocation_pending", `game ${res.status}`);
        return void await ctx.reply("Stars уже возвращены, отзыв товара повторяется автоматически.");
      }

      await markEvent(ctx.env, refundId, "processing");
      try {
        await tgApi(ctx.env, "refundStarPayment", {
          user_id: order.user_id,
          telegram_payment_charge_id: order.charge_id,
        });
      } catch (e) {
        // Timeout may mean Telegram refunded already; do not blindly retry.
        await markEvent(ctx.env, refundId, "reconciliation_required", String(e));
        return void await ctx.reply("Telegram вернул неоднозначный ответ. Повторный refund автоматически не отправляется — нужна ручная сверка.");
      }
      await markEvent(ctx.env, refundId, "telegram_refunded");
      const res = await gamePaymentCall(ctx.env, "/api/game/payments/refund", {
        order_id: orderId,
        telegram_payment_charge_id: order.charge_id,
        reason: "admin refund",
      });
      if (res.ok) {
        await markEvent(ctx.env, refundId, "completed");
        await ctx.reply("Возврат выполнен, товар отозван.");
      } else {
        await markEvent(ctx.env, refundId, "revocation_pending", `game ${res.status}`);
        await ctx.reply("Stars возвращены, но игра временно недоступна. Отзыв товара повторяется автоматически.");
      }
    } catch (e) {
      await ctx.reply(`Возврат не выполнен: ${String(e).slice(0, 200)}`);
    }
  });
}
