export interface Env {
  DB: D1Database;
  /** Optional when AI_FALLBACK_URL is configured. */
  AI?: Ai;

  BOT_TOKEN: string;
  WEBHOOK_SECRET: string;
  /** Workers AI model id; override if the default is retired. */
  AI_MODEL?: string;
  /** Workers AI vision model for photos; default @cf/google/gemma-4-26b-a4b-it. */
  AI_VISION_MODEL?: string;

  /** OpenAI-compatible fallback endpoint, e.g. https://host/v1 (the worker appends /chat/completions). */
  AI_FALLBACK_URL?: string;
  AI_FALLBACK_KEY?: string;
  /** Model id for the fallback gateway. Default: auto. */
  AI_FALLBACK_MODEL?: string;
  /** Transcription model id for the fallback gateway. Default: auto. */
  AI_FALLBACK_TRANSCRIBE_MODEL?: string;
  /** Optional shared secret sent to the local FreeLLMAPI proxy as x-relay-secret. */
  AI_RELAY_SECRET?: string;

  ADMIN_ID?: string;
  ADMIN_USERNAME?: string;
  ADMIN_HTTP_SECRET?: string;

  /** Public URL of this bot Worker (used for the Telegram webhook). */
  PUBLIC_URL?: string;
  /** Public URL of the separate game Worker (used for game links). */
  GAME_URL?: string;
  GAME_SHORT_NAME?: string;
  BOT_USERNAME?: string;

  /** Shared with the Game Worker; never exposed to the Mini App. */
  PAYMENTS_WEBHOOK_SECRET?: string;

  /** When bound, the webhook enqueues updates and the queue consumer handles them. */
  UPDATE_QUEUE?: Queue;
  /** Per-chat debounce buffer in front of the queue (see src/objects/chat_batcher.ts). */
  CHAT_BATCHER?: DurableObjectNamespace;
}
