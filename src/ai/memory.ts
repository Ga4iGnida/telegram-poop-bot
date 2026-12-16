import type { Env } from "../env";
import { getBacklogChatIds, getChatMemory, getCompactionBatch, saveChatMemory } from "../db/memory";
import type { ChatMessageRow } from "../db/targets";
import { fallbackEndpoint, fallbackHeaders, fallbackModel } from "./fallback";
import { DEFAULT_AI_MODEL } from "./brain";
import { aiResponseText } from "./response";

const compacting = new Set<number>();
const SUMMARY_TIMEOUT_MS = 45_000;
/** The prompt asks for 80–150 words; anything this short means the model ignored it. */
const MIN_MEMORY_WORDS = 25;
const MAX_MEMORY_CHARS = 5000;

/**
 * A tiny summary must never erase what the chat already knew: keep the previous
 * memory and append the new text, capped to the newest MAX_MEMORY_CHARS.
 */
export function keepMemory(previous: string, summary: string): string | null {
  const next = summary.trim();
  if (!next) return null;
  const words = next.split(/\s+/).filter(Boolean).length;
  if (words >= MIN_MEMORY_WORDS) return next.slice(0, MAX_MEMORY_CHARS);
  if (!previous.trim()) return null;
  return `${previous.trim()}\n${next}`.slice(-MAX_MEMORY_CHARS);
}

function label(row: ChatMessageRow): string {
  if (row.role === "assistant") return "Бот";
  return row.display_name || (row.username ? `@${row.username}` : "кто-то");
}

function transcript(rows: ChatMessageRow[]): string {
  return rows.map((row) => `${label(row)}: ${row.text}`).join("\n");
}

/** One summary request: Workers AI first (works with the home PC off), FreeLLMAPI as the reserve. */
async function runSummaryModel(env: Env, system: string, user: string, maxTokens = 1200): Promise<string | null> {
  const messages = [
    { role: "system", content: system },
    { role: "user", content: user },
  ];
  if (env.AI) {
    // The gpt-oss binding throws a parse error when reasoning eats the whole
    // max_tokens; one retry with a bigger budget is cheap and often enough.
    for (const budget of [maxTokens, Math.max(maxTokens, 4000)]) {
      try {
        const res = await env.AI.run(env.AI_MODEL || DEFAULT_AI_MODEL, {
          messages,
          max_tokens: budget,
          temperature: 0.25,
        });
        const text = aiResponseText(res)?.trim() ?? "";
        if (text && /[А-Яа-яЁё]/.test(text)) return text.slice(0, 6000);
        break; // An empty answer is not a budget problem: go to the reserve.
      } catch (err) {
        console.error("ai: memory summary failed", err);
      }
    }
  }
  const endpoint = fallbackEndpoint(env, "chat/completions");
  const headers = fallbackHeaders(env);
  if (!endpoint || !headers) return null;
  const body = JSON.stringify({
    model: fallbackModel(env, "chat"),
    messages,
    max_tokens: maxTokens,
    temperature: 0.25,
  });
  headers["content-type"] = "application/json";
  headers["content-length"] = String(new TextEncoder().encode(body).length);
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers,
      body,
      signal: AbortSignal.timeout(SUMMARY_TIMEOUT_MS),
    });
    if (!res.ok) {
      console.error("ai: memory summary HTTP", res.status);
      return null;
    }
    const data = (await res.json()) as { choices?: Array<{ message?: { content?: unknown } }> };
    const content = data.choices?.[0]?.message?.content;
    const text = typeof content === "string" ? content.trim() : "";
    if (!text || !/[А-Яа-яЁё]/.test(text)) return null;
    return text.slice(0, 6000);
  } catch (err) {
    console.error("ai: memory summary failed", err);
    return null;
  }
}

async function summarize(env: Env, previous: string, rows: ChatMessageRow[]): Promise<string | null> {
  const system = [
    "Ты ведёшь долговременную память закрытого дружеского чата.",
    "Сожми старую переписку в компактную память на русском языке.",
    "Сохрани: кто есть кто, отношения, устойчивые шутки, важные события, планы, обещания и повторяющиеся темы.",
    "Называй участников по @username: в чате бывают тёзки, и бот тоже носит человеческое имя — не путай их.",
    "Не выдумывай, не морализируй, не пиши анализ и не переходи на английский.",
    "Верни только текст памяти, 80–150 слов.",
    previous ? `\nПредыдущая память:\n${previous.slice(0, 5000)}` : "",
  ].join("\n");
  return runSummaryModel(env, system, `Новые старые сообщения:\n${transcript(rows)}`);
}

/** Short digest of recent messages for /sum; does not touch the rolling memory. */
export async function digestMessages(env: Env, rows: ChatMessageRow[]): Promise<string | null> {
  if (!rows.length) return null;
  const system = [
    "Ты кратко пересказываешь недавнюю переписку закрытого дружеского чата.",
    "Сделай дайджест на русском: о чём говорили, кто что сказал, шутки и итоги.",
    "Без морали, без анализа и без английского. 80–200 слов.",
  ].join("\n");
  return runSummaryModel(env, system, `Переписка:\n${transcript(rows)}`);
}

/** Compact old chat history into ai_chat_memory. Safe to call after every AI reply. */
export async function compactChatMemory(env: Env, chatId: number): Promise<void> {
  if ((!env.AI && !env.AI_FALLBACK_URL) || compacting.has(chatId)) return;
  compacting.add(chatId);
  try {
    const memory = await getChatMemory(env, chatId);
    const batch = await getCompactionBatch(env, chatId, memory?.coveredMessageId ?? 0);
    if (!batch) return;
    const summary = await summarize(env, memory?.summary ?? "", batch.messages);
    if (!summary) return;
    const kept = keepMemory(memory?.summary ?? "", summary);
    if (!kept) return;
    await saveChatMemory(env, chatId, kept, batch.lastMessageId);
  } catch (err) {
    console.error("ai: memory compaction failed", err);
  } finally {
    compacting.delete(chatId);
  }
}

/** Cron safety net: compact one backlogged chat, one or two small batches. */
export async function compactDueChats(env: Env): Promise<void> {
  const [chatId] = await getBacklogChatIds(env);
  if (!chatId) return;
  await compactChatMemory(env, chatId);
  await compactChatMemory(env, chatId);
}
