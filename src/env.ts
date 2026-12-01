export interface Env {
  DB: D1Database;
  ASSETS: Fetcher;

  BOT_TOKEN: string;
  WEBHOOK_SECRET: string;

  ADMIN_ID?: string;
  ADMIN_USERNAME?: string;
  ADMIN_HTTP_SECRET?: string;

  PUBLIC_URL?: string;
  GAME_SHORT_NAME?: string;
  BOT_USERNAME?: string;
}
