/**
 * One helper per kind of text: a day, a range of days, a moment, the days inside server prose, an amount in a
 * sentence, a share and an axis tick. The Turkish UI never shows `2026-12-22`, `10000.00` or `100.0%`.
 */
import { describe, expect, it } from "vitest";
import { formatDate, formatDateRange, formatDateTime, formatMoment, proseDates } from "@/lib/format-date";
import { formatAmountText, formatCompactTick, formatShare } from "@/lib/format-amount";

describe("dates", () => {
  it("a day in words, with the year", () => {
    expect(formatDate("2026-12-22", "tr-TR")).toBe("22 Aralık 2026");
    expect(formatDate("2026-12-22T00:00:00", "tr-TR")).toBe("22 Aralık 2026");
  });

  it("a range is written once, not as two ISO dates", () => {
    expect(formatDateRange("2026-12-22", "2026-12-28", "tr-TR")).toBe("22–28 Aralık 2026");
    expect(formatDateRange("2026-12-29", "2027-01-04", "tr-TR")).toBe("29 Aralık 2026 – 4 Ocak 2027");
    expect(formatDateRange("2026-12-22", "2026-12-22", "tr-TR")).toBe("22 Aralık 2026");
  });

  it("a value that is not a day is shown as it came, never invented", () => {
    expect(formatDate("yarın", "tr-TR")).toBe("yarın");
    expect(formatDate(null, "tr-TR")).toBe("");
  });

  it("a moment with its zone said: the report list shows the same time as the file (Istanbul, UTC+3)", () => {
    expect(formatMoment("2026-12-15T15:06:00+00:00", "tr-TR")).toBe("15 Aralık 2026 18:06 (GMT+3)");
    expect(formatMoment("2026-12-15T15:06:00", "tr-TR")).toBe("15 Aralık 2026 18:06 (GMT+3)");
    expect(formatMoment(null, "tr-TR")).toBe("");
    expect(formatMoment("dün", "tr-TR")).toBe("dün");
  });

  it("a moment is the company's clock (Istanbul), whatever the browser's; a stamp with no offset is UTC", () => {
    expect(formatDateTime("2026-12-15T02:36:00", "tr-TR")).toContain("05:36");
    expect(formatDateTime("2026-12-15T02:36:00Z", "tr-TR")).toContain("05:36");
    expect(formatDateTime("2026-12-15T05:36:00+03:00", "tr-TR")).toContain("05:36");
    expect(formatDateTime("2026-12-15T02:36:00", "tr-TR", "UTC")).toContain("02:36");
  });

  it("server prose has its days written out, single and ranged", () => {
    expect(proseDates("Kasa 2. haftada eksiye düşüyor (2026-12-22 – 2026-12-28).", "tr-TR"))
      .toBe("Kasa 2. haftada eksiye düşüyor (22–28 Aralık 2026).");
    expect(proseDates("2026-12-16 vadeli ₺64.500,00", "tr-TR")).toBe("16 Aralık 2026 vadeli ₺64.500,00");
    expect(proseDates("30 Kasım 2026 ekstresi", "tr-TR")).toBe("30 Kasım 2026 ekstresi");
  });
});

describe("amounts and shares", () => {
  it("a balance in a sentence is the locale's amount with kuruş", () => {
    expect(formatAmountText("10000.00", "TRY", "tr-TR")).toBe("₺10.000,00");
    expect(formatAmountText("-6995.95", "TRY", "tr-TR")).toMatch(/^\u2212₺6\.995,95$/);
    expect(formatAmountText("10000.00", "TRY", "en-US")).toBe("TRY\u00a010,000.00");
  });

  it("no amount is a dash, not zero; a code Intl does not know keeps the number and the code", () => {
    expect(formatAmountText(undefined, "TRY", "tr-TR")).toBe("—");
    expect(formatAmountText("", "TRY", "tr-TR")).toBe("—");
    expect(formatAmountText("12.5", "??", "tr-TR")).toBe("12,50 ??");
  });

  it("a share is %100,0 in Turkish and 100.0% in English", () => {
    expect(formatShare(1, "tr-TR")).toBe("%100,0");
    expect(formatShare(1, "en-US")).toBe("100.0%");
    expect(formatShare(null, "tr-TR")).toBe("—");
  });

  it("every chart axis uses one compact form", () => {
    expect(formatCompactTick(15000, "₺", "tr-TR")).toBe("₺15\u00a0B");
    expect(formatCompactTick(65000, "₺", "tr-TR")).toBe("₺65\u00a0B");
    expect(formatCompactTick(65000, "₺", "en-US")).toBe("₺65K");
  });
});
