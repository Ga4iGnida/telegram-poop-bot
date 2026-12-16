import { describe, expect, it } from "vitest";
import { isMergeable, mergeBurst } from "../src/bot/batching";
import { ChatBatcher } from "../src/objects/chat_batcher";

function msg(text: string, id = 1, from = 7, chat = 42): any {
  return {
    update_id: id,
    message: {
      message_id: id,
      date: 1,
      chat: { id: chat, type: "private" },
      from: { id: from, is_bot: false, first_name: "T" },
      text,
    },
  };
}

describe("mergeBurst", () => {
  it("merges consecutive texts from one author into the first update", () => {
    const merged = mergeBurst([msg("Гачигнида", 1), msg("как дела", 2), msg("ответь", 3)]);

    expect(merged).toHaveLength(1);
    expect(merged[0].message.text).toBe("Гачигнида\nкак дела\nответь");
    expect(merged[0].message.message_id).toBe(1);
    expect(merged[0].message.entities).toBeUndefined();
  });

  it("does not merge across authors, commands or media", () => {
    expect(mergeBurst([msg("раз", 1), msg("другое", 4, 8), msg("два", 2)]).map((u) => u.message.text))
      .toEqual(["раз", "другое", "два"]);
    expect(mergeBurst([msg("раз", 1), msg("/help", 2), msg("два", 3)]).map((u) => u.message.text))
      .toEqual(["раз", "/help", "два"]);

    const media: any = msg("", 5);
    delete media.message.text;
    media.message.photo = [{ file_id: "x" }];
    expect(mergeBurst([media])).toHaveLength(1);
  });

  it("flags only plain text as mergeable", () => {
    expect(isMergeable(msg("привет"))).toBe(true);
    expect(isMergeable(msg("/start"))).toBe(false);
    expect(isMergeable({ update_id: 1, callback_query: {} })).toBe(false);
  });
});

class FakeStorage {
  map = new Map<string, unknown>();
  alarmAt: number | null = null;
  async get<T>(key: string): Promise<T | undefined> {
    return this.map.get(key) as T | undefined;
  }
  async put(key: string, value: unknown): Promise<void> {
    this.map.set(key, value);
  }
  async delete(key: string): Promise<boolean> {
    return this.map.delete(key);
  }
  async setAlarm(ts: number): Promise<void> {
    this.alarmAt = ts;
  }
}

function fakeBatcher() {
  const storage = new FakeStorage();
  const sent: any[] = [];
  const env = { UPDATE_QUEUE: { send: async (u: any) => { sent.push(u); } } } as any;
  return { storage, sent, batcher: new ChatBatcher({ storage }, env) };
}

describe("ChatBatcher", () => {
  it("releases a merged burst when the alarm fires", async () => {
    const { storage, sent, batcher } = fakeBatcher();

    await batcher.fetch(new Request("https://do/enqueue", { method: "POST", body: JSON.stringify(msg("Гачигнида", 1)) }));
    await batcher.fetch(new Request("https://do/enqueue", { method: "POST", body: JSON.stringify(msg("как дела", 2)) }));
    expect(storage.alarmAt! - Date.now()).toBeGreaterThan(1000);

    await batcher.alarm();

    expect(sent).toHaveLength(1);
    expect(sent[0].message.text).toBe("Гачигнида\nкак дела");
    expect(storage.map.size).toBe(0);
  });

  it("releases immediately when a command arrives", async () => {
    const { storage, sent, batcher } = fakeBatcher();

    await batcher.enqueue(msg("привет", 1));
    await batcher.enqueue(msg("/help", 2));
    expect(storage.alarmAt! - Date.now()).toBeLessThan(500);

    await batcher.alarm();

    expect(sent.map((u) => u.message.text)).toEqual(["привет", "/help"]);
  });

  it("keeps the buffer when the queue send fails so the alarm retries", async () => {
    const storage = new FakeStorage();
    let fail = true;
    const batcher = new ChatBatcher({ storage }, {
      UPDATE_QUEUE: { send: async () => { if (fail) throw new Error("queue down"); } },
    } as any);
    await batcher.enqueue(msg("привет", 1));

    await expect(batcher.alarm()).rejects.toThrow("queue down");
    expect(storage.map.size).toBe(1);

    fail = false;
    await batcher.alarm();
    expect(storage.map.size).toBe(0);
  });
});
