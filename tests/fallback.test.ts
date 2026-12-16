import { describe, expect, it } from "vitest";
import { fallbackEndpoint, fallbackHeaders, fallbackModel } from "../src/ai/fallback";
import type { Env } from "../src/env";

const env = (vars: Record<string, unknown>) => vars as unknown as Env;

describe("fallback gateway helpers", () => {
  it("normalizes the base URL for chat and transcription", () => {
    expect(fallbackEndpoint(env({ AI_FALLBACK_URL: "https://host/v1" }), "chat/completions"))
      .toBe("https://host/v1/chat/completions");
    expect(fallbackEndpoint(env({ AI_FALLBACK_URL: "https://host/api/v1/chat/completions" }), "audio/transcriptions"))
      .toBe("https://host/api/v1/audio/transcriptions");
    expect(fallbackEndpoint(env({ AI_FALLBACK_URL: "https://host/v1/" }), "chat/completions"))
      .toBe("https://host/v1/chat/completions");
  });

  it("refuses plain http because the API key would travel in clear text", () => {
    expect(fallbackEndpoint(env({ AI_FALLBACK_URL: "http://host/v1" }), "chat/completions")).toBeNull();
    expect(fallbackEndpoint(env({ AI_FALLBACK_URL: "not a url" }), "chat/completions")).toBeNull();
    expect(fallbackEndpoint(env({}), "chat/completions")).toBeNull();
  });

  it("sends the key and the optional relay secret", () => {
    expect(fallbackHeaders(env({}))).toBeNull();
    expect(fallbackHeaders(env({ AI_FALLBACK_KEY: "k", AI_RELAY_SECRET: "s" }))).toMatchObject({
      authorization: "Bearer k",
      "x-relay-secret": "s",
    });
    expect(fallbackHeaders(env({ AI_FALLBACK_KEY: "k" }))).not.toHaveProperty("x-relay-secret");
  });

  it("defaults the model to auto", () => {
    expect(fallbackModel(env({}), "chat")).toBe("auto");
    expect(fallbackModel(env({ AI_FALLBACK_MODEL: "glm-5.3" }), "chat")).toBe("glm-5.3");
  });
});
