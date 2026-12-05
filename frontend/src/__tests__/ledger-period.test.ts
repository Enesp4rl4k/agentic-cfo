/**
 * The ledger period selector: month arithmetic on the company's calendar (Europe/Istanbul, as the backend's
 * `Period` / `current_month()`), the URL round trip, and the parameters sent to GET /ledger/summary.
 */
import { describe, expect, it } from "vitest";

import {
  addMonths,
  choiceFromQuery,
  choiceToQuery,
  currentMonth,
  monthLabel,
  presetRange,
  rangeLabel,
  resolveChoice,
  summaryParams,
} from "@/lib/ledgerPeriod";

describe("addMonths", () => {
  it.each([
    ["2026-01", -1, "2025-12"],
    ["2026-12", 1, "2027-01"],
    ["2026-03", -11, "2025-04"],
    ["2026-01", -12, "2025-01"],
    ["2026-06", 0, "2026-06"],
  ])("%s + %i = %s", (m, n, out) => expect(addMonths(m, n)).toBe(out));
});

describe("currentMonth follows Istanbul, not UTC", () => {
  it("is still November at 23:59 Turkish time on the 30th", () => {
    expect(currentMonth(new Date("2026-11-30T20:59:59Z"))).toBe("2026-11");
  });
  it("is December from Turkish midnight, while UTC is still November", () => {
    const at = new Date("2026-11-30T21:00:00Z");
    expect(at.toISOString().slice(0, 7)).toBe("2026-11");
    expect(currentMonth(at)).toBe("2026-12");
  });
  it("rolls the year at Turkish midnight on 1 January", () => {
    expect(currentMonth(new Date("2026-12-31T21:00:00Z"))).toBe("2027-01");
  });
});

describe("presetRange", () => {
  it("this month / last month", () => {
    expect(presetRange("thisMonth", "2026-11")).toEqual({ start: "2026-11", end: "2026-11" });
    expect(presetRange("lastMonth", "2026-11")).toEqual({ start: "2026-10", end: "2026-10" });
  });
  it("last month in January is December of the previous year", () => {
    expect(presetRange("lastMonth", "2026-01")).toEqual({ start: "2025-12", end: "2025-12" });
  });
  it.each([
    ["2026-01", "2026-01"],
    ["2026-03", "2026-01"],
    ["2026-04", "2026-04"],
    ["2026-06", "2026-04"],
    ["2026-07", "2026-07"],
    ["2026-09", "2026-07"],
    ["2026-10", "2026-10"],
    ["2026-12", "2026-10"],
  ])("this quarter at %s starts %s and ends in the current month", (current, start) => {
    expect(presetRange("thisQuarter", current)).toEqual({ start, end: current });
  });
  it("this year runs from January to the current month", () => {
    expect(presetRange("thisYear", "2026-01")).toEqual({ start: "2026-01", end: "2026-01" });
    expect(presetRange("thisYear", "2026-12")).toEqual({ start: "2026-01", end: "2026-12" });
  });
  it("last 12 months is twelve whole months ending now", () => {
    expect(presetRange("last12", "2026-01")).toEqual({ start: "2025-02", end: "2026-01" });
  });
});

describe("resolveChoice and the API parameters", () => {
  const now = new Date("2026-11-25T10:00:00Z");
  it("the default sends no parameters, so the backend keeps its own 12 months of data", () => {
    const r = resolveChoice({ kind: "preset", id: "last12" }, now);
    expect(r).toEqual({ state: "default" });
    expect(summaryParams(r)).toBeUndefined();
  });
  it("a preset sends explicit start and end months", () => {
    expect(summaryParams(resolveChoice({ kind: "preset", id: "thisQuarter" }, now))).toEqual({
      start: "2026-10",
      end: "2026-11",
    });
  });
  it("a custom range is sent as typed", () => {
    expect(summaryParams(resolveChoice({ kind: "custom", start: "2025-12", end: "2026-02" }, now))).toEqual({
      start: "2025-12",
      end: "2026-02",
    });
  });
  it.each([
    ["", "2026-02"],
    ["2026-02", ""],
    ["2026-03", "2026-02"],
    ["2026-13", "2026-14"],
    ["2026-1", "2026-02"],
  ])("custom %j to %j is invalid and sends nothing", (start, end) => {
    const r = resolveChoice({ kind: "custom", start, end }, now);
    expect(r).toEqual({ state: "invalid" });
    expect(summaryParams(r)).toBeUndefined();
  });
  it("one month alone (start = end) is valid", () => {
    expect(resolveChoice({ kind: "custom", start: "2026-02", end: "2026-02" }, now).state).toBe("range");
  });
});

describe("URL round trip", () => {
  const read = (qs: string) => {
    const p = new URLSearchParams(qs);
    return choiceFromQuery((k) => p.get(k));
  };
  it("no parameters is the default period and the default writes none", () => {
    expect(read("")).toEqual({ kind: "preset", id: "last12" });
    expect(choiceToQuery({ kind: "preset", id: "last12" })).toEqual({});
  });
  it.each(["thisMonth", "lastMonth", "thisQuarter", "thisYear"] as const)("%s survives", (id) => {
    const q = choiceToQuery({ kind: "preset", id });
    expect(read(new URLSearchParams(q).toString())).toEqual({ kind: "preset", id });
  });
  it("a custom range survives, even a broken one (it is then shown as invalid, not replaced)", () => {
    expect(read("donem=ozel&bas=2026-01&bit=2026-03")).toEqual({ kind: "custom", start: "2026-01", end: "2026-03" });
    expect(resolveChoice(read("donem=ozel&bas=2026-05"), new Date()).state).toBe("invalid");
  });
  it("an unknown value falls back to the default", () => {
    expect(read("donem=whatever")).toEqual({ kind: "preset", id: "last12" });
  });
});

describe("labels", () => {
  it("do not move a month with the zone", () => {
    expect(monthLabel("2026-01", "tr-TR")).toMatch(/Oca.*2026/);
    expect(rangeLabel("2026-03", "2026-03", "tr-TR")).toBe(monthLabel("2026-03", "tr-TR"));
    expect(rangeLabel("2025-02", "2026-01", "tr-TR")).toContain(" – ");
  });
});
