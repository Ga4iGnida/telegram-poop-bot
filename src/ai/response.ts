/**
 * Text of a Workers AI answer in any of its shapes: legacy `response`,
 * chat-completions `choices[0].message.content`, or the Responses API
 * `output_text`/`output[]` used by the gpt-oss binding. Reasoning fields are
 * deliberately ignored so an English analysis never reaches the chat.
 */
export function aiResponseText(res: unknown): string | null {
  if (!res || typeof res !== "object") return null;
  const r = res as {
    response?: unknown;
    choices?: Array<{ message?: { content?: unknown } }>;
    output_text?: unknown;
    output?: unknown;
  };
  const response = r.response;
  if (typeof response === "string") return response.trim() ? response : null;
  if (response != null) return JSON.stringify(response);
  const content = r.choices?.[0]?.message?.content;
  if (typeof content === "string" && content.trim()) return content;
  if (typeof r.output_text === "string" && r.output_text.trim()) return r.output_text;
  if (Array.isArray(r.output)) {
    const parts: string[] = [];
    for (const item of r.output) {
      const message = item as { type?: unknown; content?: unknown };
      if (message?.type !== "message" || !Array.isArray(message.content)) continue;
      for (const part of message.content) {
        const p = part as { type?: unknown; text?: unknown };
        if ((p?.type === "output_text" || p?.type === "text") && typeof p.text === "string") parts.push(p.text);
      }
    }
    const text = parts.join("").trim();
    if (text) return text;
  }
  return null;
}
