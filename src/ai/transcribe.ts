import type { Env } from "../env";
import { downloadTelegramFile, tgApi } from "../lib/telegram";
import { fallbackEndpoint, fallbackHeaders, fallbackModel } from "./fallback";

export const WHISPER_MODEL = "@cf/openai/whisper-large-v3-turbo";
const MAX_AUDIO_BYTES = 20 * 1024 * 1024;
const FALLBACK_TIMEOUT_MS = 45_000;

function toBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function mimeFor(path: string): string {
  const ext = path.toLowerCase().match(/\.[a-z0-9]+$/)?.[0] ?? ".ogg";
  if (ext === ".mp4") return "video/mp4";
  if (ext === ".m4a") return "audio/mp4";
  if (ext === ".mp3") return "audio/mpeg";
  return "audio/ogg";
}

function multipartBody(bytes: Uint8Array, filePath: string, model: string): { body: Uint8Array; contentType: string } {
  const boundary = `----tanya${crypto.randomUUID()}`;
  const filename = `voice${filePath.toLowerCase().match(/\.[a-z0-9]+$/)?.[0] ?? ".ogg"}`;
  const head = new TextEncoder().encode(
    `--${boundary}\r\n` +
      `Content-Disposition: form-data; name="model"\r\n\r\n${model}\r\n` +
      `--${boundary}\r\n` +
      `Content-Disposition: form-data; name="response_format"\r\n\r\njson\r\n` +
      `--${boundary}\r\n` +
      `Content-Disposition: form-data; name="file"; filename="${filename}"\r\n` +
      `Content-Type: ${mimeFor(filePath)}\r\n\r\n`,
  );
  const tail = new TextEncoder().encode(`\r\n--${boundary}--\r\n`);
  const body = new Uint8Array(head.length + bytes.length + tail.length);
  body.set(head, 0);
  body.set(bytes, head.length);
  body.set(tail, head.length + bytes.length);
  return { body, contentType: `multipart/form-data; boundary=${boundary}` };
}

async function transcribeWithFallback(env: Env, bytes: Uint8Array, filePath: string): Promise<string | null> {
  const endpoint = fallbackEndpoint(env, "audio/transcriptions");
  const headers = fallbackHeaders(env);
  if (!endpoint || !headers) return null;
  const { body, contentType } = multipartBody(bytes, filePath, fallbackModel(env, "transcribe"));
  headers["content-type"] = contentType;
  // Same Funnel workaround as chat: explicit length, otherwise POST hangs.
  headers["content-length"] = String(body.length);
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers,
      body: body.buffer as ArrayBuffer,
      signal: AbortSignal.timeout(FALLBACK_TIMEOUT_MS),
    });
    if (!res.ok) {
      const detail = (await res.text().catch(() => "")).slice(0, 200);
      console.error("transcribe: fallback HTTP", res.status, detail);
      return null;
    }
    const data = (await res.json()) as { text?: unknown };
    return typeof data.text === "string" && data.text.trim() ? data.text.trim() : null;
  } catch (err) {
    console.error("transcribe: fallback failed", err);
    return null;
  }
}

/** Voice notes and video notes → text. Returns null when the audio is too big or unreadable. */
export async function transcribeTelegramAudio(env: Env, fileId: string, sizeHint = 0): Promise<string | null> {
  if (!env.AI && !env.AI_FALLBACK_URL) return null;
  if (sizeHint > MAX_AUDIO_BYTES) return null;
  try {
    const file = await tgApi<{ file_path?: string; file_size?: number }>(env, "getFile", { file_id: fileId });
    if (!file?.file_path) return null;
    if ((file.file_size ?? 0) > MAX_AUDIO_BYTES) return null;
    const bytes = await downloadTelegramFile(env, file.file_path);
    if (!bytes?.length) return null;

    if (env.AI) {
      try {
        const res = (await env.AI.run(WHISPER_MODEL, {
          audio: toBase64(bytes),
          language: "ru",
          vad_filter: true,
        })) as unknown as { text?: unknown };
        const text = typeof res?.text === "string" ? res.text.trim() : "";
        if (text) return text;
      } catch (err) {
        console.error("transcribe failed", err);
      }
    }
    return await transcribeWithFallback(env, bytes, file.file_path);
  } catch (err) {
    console.error("transcribe failed", err);
    return null;
  }
}
