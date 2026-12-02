import type { Env } from "../env";

const ENDPOINT_SUFFIX = /(?:\/chat\/completions|\/audio\/transcriptions)$/i;

/** Resolve an OpenAI-compatible endpoint from AI_FALLBACK_URL, e.g. https://host/v1. */
export function fallbackEndpoint(env: Env, path: "chat/completions" | "audio/transcriptions"): string | null {
  const raw = env.AI_FALLBACK_URL?.trim();
  if (!raw) return null;
  try {
    const url = new URL(raw);
    // A public HTTP endpoint would expose the FreeLLMAPI key in transit.
    if (url.protocol !== "https:") {
      console.error("ai: fallback URL must use https");
      return null;
    }
    const base = url.pathname.replace(ENDPOINT_SUFFIX, "").replace(/\/+$/, "");
    url.pathname = `${base}/${path}`;
    return url.toString();
  } catch {
    console.error("ai: invalid fallback URL");
    return null;
  }
}

export function fallbackHeaders(env: Env, extra: Record<string, string> = {}): Record<string, string> | null {
  const key = env.AI_FALLBACK_KEY?.trim();
  if (!key) return null;
  return {
    authorization: `Bearer ${key}`,
    ...(env.AI_RELAY_SECRET ? { "x-relay-secret": env.AI_RELAY_SECRET } : {}),
    ...extra,
  };
}

export function fallbackModel(env: Env, kind: "chat" | "transcribe"): string {
  const value = (kind === "chat" ? env.AI_FALLBACK_MODEL : env.AI_FALLBACK_TRANSCRIBE_MODEL)?.trim();
  return value || "auto";
}
