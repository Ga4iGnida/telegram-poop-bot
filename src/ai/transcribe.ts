import type { Env } from "../env";
import { downloadTelegramFile, tgApi } from "../lib/telegram";

export const WHISPER_MODEL = "@cf/openai/whisper-large-v3-turbo";
const MAX_AUDIO_BYTES = 20 * 1024 * 1024;

function toBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

/** Voice notes and video notes → text. Returns null when the audio is too big or unreadable. */
export async function transcribeTelegramAudio(env: Env, fileId: string, sizeHint = 0): Promise<string | null> {
  if (!env.AI) return null;
  if (sizeHint > MAX_AUDIO_BYTES) return null;
  try {
    const file = await tgApi<{ file_path?: string; file_size?: number }>(env, "getFile", { file_id: fileId });
    if (!file?.file_path) return null;
    if ((file.file_size ?? 0) > MAX_AUDIO_BYTES) return null;
    const bytes = await downloadTelegramFile(env, file.file_path);
    if (!bytes?.length) return null;
    const res = (await env.AI.run(WHISPER_MODEL, {
      audio: toBase64(bytes),
      language: "ru",
      vad_filter: true,
    })) as unknown as { text?: unknown };
    const text = typeof res?.text === "string" ? res.text.trim() : "";
    return text || null;
  } catch (err) {
    console.error("transcribe failed", err);
    return null;
  }
}
