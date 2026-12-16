/** Media fields that make a message non-mergeable: each one needs its own handling. */
const MEDIA_FIELDS = [
  "photo", "voice", "audio", "video", "document", "sticker", "animation",
  "video_note", "poll", "location", "contact", "story", "dice", "game",
];

interface BurstPart {
  chatId: number;
  userId: number;
  text: string;
}

/** One plain-text message that may join a burst: same chat and author, no command, no media. */
function burstPart(update: any): BurstPart | null {
  const m = update?.message;
  if (!m || typeof m.text !== "string" || !m.text.trim()) return null;
  if (m.text.startsWith("/")) return null;
  if (m.from?.is_bot) return null;
  if (MEDIA_FIELDS.some((k) => m[k])) return null;
  return { chatId: Number(m.chat?.id), userId: Number(m.from?.id), text: m.text };
}

/** True when the update can join a burst (plain text, no command, no media, not a bot). */
export function isMergeable(update: any): boolean {
  return burstPart(update) !== null;
}

/**
 * Merges consecutive plain-text messages of one author into the first update,
 * so a burst typed in a row reaches the bot as one message and gets one answer.
 * Anything else (commands, media, other authors) stays its own update, in order.
 */
export function mergeBurst(updates: any[]): any[] {
  const out: any[] = [];
  let head: any = null;
  let headPart: BurstPart | null = null;
  let parts: string[] = [];
  const flush = () => {
    if (head) {
      out.push({ ...head, message: { ...head.message, text: parts.join("\n"), entities: undefined } });
    }
    head = null;
    headPart = null;
    parts = [];
  };
  for (const update of updates) {
    const part = burstPart(update);
    if (!part) {
      flush();
      out.push(update);
      continue;
    }
    if (headPart && headPart.chatId === part.chatId && headPart.userId === part.userId) {
      parts.push(part.text);
    } else {
      flush();
      head = update;
      headPart = part;
      parts = [part.text];
    }
  }
  flush();
  return out;
}
