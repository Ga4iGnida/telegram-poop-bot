import type { Env } from "../env";
import { getBacklogChatIds, getChatMemory, getCompactionBatch, saveChatMemory } from "../db/memory";
import type { ChatMessageRow } from "../db/targets";
import { fallbackEndpoint, fallbackHeaders, fallbackModel } from "./fallback";
import { DEFAULT_AI_MODEL } from "./brain";
import { aiResponseText } from "./response";

const compacting = new Set<number>();
const SUMMARY_TIMEOUT_MS = 45_000;

function label(row: ChatMessageRow): string {
  if (row.role === "assistant") return "Бот";
  return row.display_name || (row.username ? `@${row.username}` : "кто-то");
}

function transcript(rows: ChatMessageRow[]): string {
  return rows.map((row) => `${label(row)}: ${row.text}`).join("\n");
}

async function summarize(env: Env, previous: string, rows: ChatMessageRow[]): Promise<string | null> {
  const messages = [
    {
      role: "system",
      content: [
        "Ты ведёшь долговременную память закрытого дружеского чата.",
        "Сожми старую переписку в компактную память на русском языке.",
        "Сохрани: кто есть кто, отношения, устойчивые шутки, важные события, планы, обещания и повторяющиеся темы.",
        "Не выдумывай, не морализируй, не пиши анализ и не переходи на английский.",
        "Верни только текст памяти, 80–150 слов.",
        previous ? `\nПредыдущая память:\n${previous.slice(0, 5000)}` : "",
      ].join("\n"),
    },
    { role: "user", content: `Новые старые сообщения:\n${transcript(rows)}` },
  ];
  // Workers AI first so memory keeps working when the home PC is off; FreeLLMAPI is the reserve.
  if (env.AI) {
    try {
      const res = await env.AI.run(env.AI_MODEL || DEFAULT_AI_MODEL, {
        messages,
        max_tokens: 300,
        temperature: 0.25,
      });
      const text = aiResponseText(res)?.trim() ?? "";
      if (text && /[А-Яа-яЁё]/.test(text)) return text.slice(0, 6000);
    } catch (err) {
      console.error("ai: memory summary failed", err);
    }
  }
  const endpoint = fallbackEndpoint(env, "chat/completions");
  const headers = fallbackHeaders(env);
  if (!endpoint || !headers) return null;
  const body = JSON.stringify({
    model: fallbackModel(env, "chat"),
    messages,
    max_tokens: 300,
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
    await saveChatMemory(env, chatId, summary, batch.lastMessageId);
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
