export interface Env {
  DB: D1Database;
  AI: Ai;

  BOT_TOKEN: string;
  WEBHOOK_SECRET: string;
  /** Workers AI model id; override if the default is retired. */
  AI_MODEL?: string;

  ADMIN_ID?: string;
  ADMIN_USERNAME?: string;
  ADMIN_HTTP_SECRET?: string;

  /** Public URL of this bot Worker (used for the Telegram webhook). */
  PUBLIC_URL?: string;
  /** Public URL of the separate game Worker (used for game links). */
  GAME_URL?: string;
  GAME_SHORT_NAME?: string;
  BOT_USERNAME?: string;
}
