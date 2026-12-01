import type { Env } from "../env";
import { tgApi } from "../lib/telegram";
import { wait } from "../lib/wait";

const MEDIA_TYPES = new Set(["sticker", "photo", "animation", "video", "video_note", "document"]);

export function matchesProfileTriggers(text: string, triggers: string[]): boolean {
  if (!text || !triggers?.length) return false;
  const lower = text.toLowerCase().trim();
  for (const raw of triggers) {
    const t = String(raw || "").trim();
    if (!t) continue;
    if (![...t].some((ch) => /[\p{L}\p{N}]/u.test(ch))) {
      if (text.includes(t)) return true;
      continue;
    }
    if (t === t.toUpperCase() && t.length > 1) {
      if (text.includes(t)) return true;
      continue;
    }
    const tl = t.toLowerCase();
    if (tl === "ц" && /^[цЦ]+[!\.\?]*$/.test(text.trim())) return true;
    if ((tl === "хаха" || tl === "ахах") && /\b(?:(?:а?ха){2,}х?|ах(?:ах)+а?)\b/u.test(lower)) return true;
    if (tl.length <= 4 && !tl.includes(" ")) {
      const escaped = tl.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      if (new RegExp(`(?:\\b|^)${escaped}(?:\\b|$)`, "u").test(lower)) return true;
    } else if (lower.includes(tl)) {
      return true;
    }
  }
  return false;
}

export function parseProfileMedia(item: string): { kind: string; fileId: string } {
  if (typeof item === "string" && item.includes(":")) {
    const [kind, ...rest] = item.split(":");
    const fileId = rest.join(":");
    if (MEDIA_TYPES.has(kind) && fileId) return { kind, fileId };
  }
  return { kind: "sticker", fileId: String(item) };
}

export async function sendProfileMedia(
  env: Env,
  chatId: number,
  item: string,
  replyToMessageId?: number | null,
): Promise<number | null> {
  const { kind, fileId } = parseProfileMedia(item);
  const extra: Record<string, unknown> = { chat_id: chatId };
  if (replyToMessageId) extra.reply_to_message_id = replyToMessageId;
  const method =
    kind === "photo" ? "sendPhoto" :
    kind === "animation" ? "sendAnimation" :
    kind === "video" ? "sendVideo" :
    kind === "video_note" ? "sendVideoNote" :
    kind === "document" ? "sendDocument" : "sendSticker";
  const field = kind === "photo" ? "photo" : kind === "animation" ? "animation" : kind === "video" ? "video" : kind === "video_note" ? "video_note" : kind === "document" ? "document" : "sticker";
  const res = await tgApi<{ message_id: number }>(env, method, { ...extra, [field]: fileId });
  return res?.message_id ?? null;
}

export async function applyReactions(env: Env, chatId: number, messageIds: number[], addPoop: boolean): Promise<number> {
  const reaction = addPoop ? [{ type: "emoji", emoji: "💩" }] : [];
  let ok = 0;
  for (const messageId of messageIds.slice(0, 100)) {
    try {
      await tgApi(env, "setMessageReaction", { chat_id: chatId, message_id: messageId, reaction, is_big: false });
      ok += 1;
      // Telegram rate limits reactions; a small wall-clock delay is cheap here.
      await wait(70);
    } catch (err: any) {
      if (err?.retryAfter > 0) {
        await wait(Math.min(10_000, err.retryAfter * 1000));
        try {
          await tgApi(env, "setMessageReaction", { chat_id: chatId, message_id: messageId, reaction, is_big: false });
          ok += 1;
        } catch { /* message may be deleted */ }
      }
    }
  }
  return ok;
}

export function scheduleDelete(env: Env, ctx: ExecutionContext, chatId: number, messageId: number, delayMs: number): void {
  if (delayMs <= 0 || delayMs > 30_000) return;
  ctx.waitUntil(
    (async () => {
      await wait(delayMs);
      try {
        await tgApi(env, "deleteMessage", { chat_id: chatId, message_id: messageId });
      } catch { /* too old or already deleted */ }
    })(),
  );
}
