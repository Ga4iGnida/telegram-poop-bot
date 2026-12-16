import type { Env } from "../env";
import { isMergeable, mergeBurst } from "../bot/batching";

/** The slice of DurableObjectStorage the batcher needs; tests pass a fake. */
export interface BatcherStorage {
  get<T = unknown>(key: string): Promise<T | undefined>;
  put(key: string, value: unknown): Promise<void>;
  delete(key: string): Promise<boolean>;
  setAlarm(ts: number): Promise<void>;
}

interface Buffered {
  at: number;
  update: any;
}

const BUFFER_KEY = "buffer";
/** Quiet time after the last message before the burst is released. */
const DEBOUNCE_MS = 1500;
/** Do not let a fast typer postpone the answer forever. */
const MAX_BUFFER = 10;
const MAX_FIRST_AGE_MS = 8000;

/**
 * One instance per chat. Buffers incoming updates for a short debounce window
 * and releases them to the update queue merged, so quick follow-up messages are
 * answered once with the whole burst in context.
 */
export class ChatBatcher {
  constructor(private state: { storage: BatcherStorage }, private env: Env) {}

  async fetch(req: Request): Promise<Response> {
    if (req.method !== "POST") return new Response("method not allowed", { status: 405 });
    const update = await req.json().catch(() => null);
    if (!update) return new Response("bad request", { status: 400 });
    await this.enqueue(update);
    return new Response("ok");
  }

  async enqueue(update: any): Promise<void> {
    const now = Date.now();
    const buffer = (await this.state.storage.get<Buffered[]>(BUFFER_KEY)) ?? [];
    buffer.push({ at: now, update });
    await this.state.storage.put(BUFFER_KEY, buffer);
    const firstAt = buffer[0]?.at ?? now;
    // Commands and media should not wait out the debounce; a long burst should not postpone forever.
    const releaseNow = !isMergeable(update) || buffer.length >= MAX_BUFFER || now - firstAt >= MAX_FIRST_AGE_MS;
    await this.state.storage.setAlarm(releaseNow ? now : now + DEBOUNCE_MS);
  }

  async alarm(): Promise<void> {
    const buffer = (await this.state.storage.get<Buffered[]>(BUFFER_KEY)) ?? [];
    if (!buffer.length) return;
    const queue = this.env.UPDATE_QUEUE;
    if (!queue) {
      console.error("chat batcher: UPDATE_QUEUE is not bound, dropping", buffer.length, "updates");
      await this.state.storage.delete(BUFFER_KEY);
      return;
    }
    // Send before deleting: a failed send throws, the alarm retries, and the
    // consumer's update_id claim makes the resent updates no-ops.
    for (const update of mergeBurst(buffer.map((b) => b.update))) {
      await queue.send(update);
    }
    await this.state.storage.delete(BUFFER_KEY);
  }
}
