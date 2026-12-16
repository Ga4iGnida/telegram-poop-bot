import type { Env } from "../env";
import { bytesToBase64 } from "../lib/base64";
import { downloadTelegramFile, tgApi } from "../lib/telegram";
import { aiResponseText } from "./response";

export const DEFAULT_VISION_MODEL = "@cf/google/gemma-4-26b-a4b-it";
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

function mimeFor(path: string): string {
  return path.toLowerCase().endsWith(".png") ? "image/png" : "image/jpeg";
}

/** Short Russian description of an image through a Workers AI vision model. */
export async function describeImage(env: Env, bytes: Uint8Array, mime = "image/jpeg"): Promise<string | null> {
  if (!env.AI || !bytes.length || bytes.length > MAX_IMAGE_BYTES) return null;
  const dataUrl = `data:${mime};base64,${bytesToBase64(bytes)}`;
  try {
    const res = await env.AI.run(env.AI_VISION_MODEL || DEFAULT_VISION_MODEL, {
      messages: [
        {
          role: "user",
          content: [
            {
              type: "text",
              text: "Опиши коротко по-русски, что на картинке: люди, текст, эмоции, важные детали. Без рассуждений, 1–3 предложения.",
            },
            { type: "image_url", image_url: { url: dataUrl } },
          ],
        },
      ],
      max_tokens: 300,
      temperature: 0.2,
    });
    const text = aiResponseText(res)?.trim() ?? "";
    return text ? text.slice(0, 600) : null;
  } catch (err) {
    console.error("vision failed", err);
    return null;
  }
}

/** Downloads a Telegram photo and describes it. Returns null when it is too big or unreadable. */
export async function describeTelegramPhoto(env: Env, fileId: string): Promise<string | null> {
  if (!env.AI) return null;
  try {
    const file = await tgApi<{ file_path?: string; file_size?: number }>(env, "getFile", { file_id: fileId });
    if (!file?.file_path || (file.file_size ?? 0) > MAX_IMAGE_BYTES) return null;
    const bytes = await downloadTelegramFile(env, file.file_path);
    if (!bytes?.length) return null;
    return describeImage(env, bytes, mimeFor(file.file_path));
  } catch (err) {
    console.error("vision failed", err);
    return null;
  }
}
