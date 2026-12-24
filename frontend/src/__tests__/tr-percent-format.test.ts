import { describe, expect, it } from "vitest";
import { formatShare } from "@/lib/format-amount";
import { formatPercentLocale } from "@/lib/utils";

describe("percentages as the reader writes them", () => {
  it("puts the sign before the percent sign and uses a decimal comma in Turkish", () => {
    for (const format of [formatShare, formatPercentLocale]) {
      expect(format(1, "tr")).toBe("%100,0");
      expect(format(-0.056, "tr-TR")).toBe("-%5,6");
    }
  });

  it("keeps English as it was", () => {
    expect(formatShare(1, "en")).toBe("100.0%");
    expect(formatPercentLocale(-0.056, "en")).toBe("-5.6%");
  });

  it("writes the digits asked for, and nothing for a ratio that was never computed", () => {
    expect(formatShare(0.45, "tr", 0)).toBe("%45");
    expect(formatShare(null, "tr", 0)).toBe("—");
  });
});
