/**
 * "Today" on the screen is the company's day (Europe/Istanbul), the one the API uses, not the UTC date:
 * `backend/tests/test_business_time.py` pins the same instants.
 */
import { describe, expect, it } from "vitest";

import { businessDaysAgo, businessToday } from "@/lib/businessDate";

describe("businessToday", () => {
  it.each([
    ["2026-11-30T20:59:59Z", "2026-11-30"], // 23:59:59 in Türkiye
    ["2026-11-30T21:00:00Z", "2026-12-01"], // Turkish midnight: a new day, a new month
    ["2026-12-01T00:30:00Z", "2026-12-01"],
    ["2026-07-15T21:30:00Z", "2026-07-16"], // no daylight saving: the offset is +03 in July too
    ["2026-01-15T21:30:00Z", "2026-01-16"],
  ])("%s is %s", (instant, day) => {
    expect(businessToday(new Date(instant), "Europe/Istanbul")).toBe(day);
  });

  it("differs from the UTC date for the three hours after Turkish midnight", () => {
    const at = new Date("2026-11-30T22:00:00Z");
    expect(at.toISOString().slice(0, 10)).toBe("2026-11-30");
    expect(businessToday(at, "Europe/Istanbul")).toBe("2026-12-01");
  });

  it("follows another configured zone", () => {
    expect(businessToday(new Date("2026-11-30T22:00:00Z"), "UTC")).toBe("2026-11-30");
  });
});

describe("businessDaysAgo", () => {
  it("counts calendar days back from the business today, across a month boundary", () => {
    expect(businessDaysAgo(0, new Date("2026-11-30T21:30:00Z"), "Europe/Istanbul")).toBe("2026-12-01");
    expect(businessDaysAgo(1, new Date("2026-11-30T21:30:00Z"), "Europe/Istanbul")).toBe("2026-11-30");
    expect(businessDaysAgo(90, new Date("2026-03-02T10:00:00Z"), "Europe/Istanbul")).toBe("2025-12-02");
  });
});
