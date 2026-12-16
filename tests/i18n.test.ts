import { describe, expect, it } from "vitest";
import { normalizeLang, t } from "../src/bot/i18n";

describe("i18n", () => {
  it("falls back to Russian for unknown languages", () => {
    expect(normalizeLang("en")).toBe("en");
    expect(normalizeLang("de")).toBe("ru");
    expect(normalizeLang(undefined)).toBe("ru");
  });

  it("interpolates variables", () => {
    expect(t("ru", "stats_line", { day: "2026-12-16", n: 2, avg: 500, max: 900 })).toBe(
      "2026-12-16: 2 отв., средн 500 мс, макс 900 мс",
    );
    expect(t("en", "stats_line", { day: "2026-12-16", n: 2, avg: 500, max: 900 })).toBe(
      "2026-12-16: 2 replies, avg 500 ms, max 900 ms",
    );
  });

  it("has English text for the owner screens", () => {
    expect(t("en", "settings_title")).toContain("Chat settings");
    expect(t("en", "help")).toContain("Help");
    expect(t("ru", "settings_title")).toContain("Настройки");
  });
});
