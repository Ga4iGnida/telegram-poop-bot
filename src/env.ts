export interface Env {
  DB: D1Database;

  BOT_TOKEN: string;
  WEBHOOK_SECRET: string;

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
