import { describe, expect, it } from "vitest";
import { delayFor, promisePassedFirst, promiseState } from "@/lib/receivable-promise";
import { tr } from "@/lib/i18n/messages/tr";
import { en } from "@/lib/i18n/messages/en";
import type { ChaseMark } from "@/lib/api/receivable-chase";

const mark = (over: Partial<ChaseMark> = {}): ChaseMark => ({
  open_item_id: "a", chased_on: "2025-01-01", note: null, promised_on: "2025-01-10", matched_on: null, history: [], ...over,
});

describe("promiseState", () => {
  it("no promise, a future promise, today", () => {
    expect(promiseState(undefined, "2025-01-12").kind).toBe("none");
    expect(promiseState(mark({ promised_on: null }), "2025-01-12").kind).toBe("none");
    expect(promiseState(mark(), "2025-01-09").kind).toBe("waiting");
    expect(promiseState(mark(), "2025-01-10").kind).toBe("waiting");
  });
  it("passed counts whole days; a confirmed match wins", () => {
    expect(promiseState(mark(), "2025-01-13")).toEqual({ kind: "passed", daysAgo: 3 });
    expect(promiseState(mark({ matched_on: "2025-01-11" }), "2025-01-13")).toEqual({ kind: "matched", on: "2025-01-11" });
  });
});

describe("promisePassedFirst and delayFor", () => {
  it("moves passed promises first and keeps the rest in order", () => {
    const rows = [{ id: "a" }, { id: "b" }, { id: "c" }];
    const marks = [mark({ open_item_id: "c" }), mark({ open_item_id: "a", promised_on: "2099-01-01" })];
    expect(promisePassedFirst(rows, marks, "2025-01-13").map((r) => r.id)).toEqual(["c", "a", "b"]);
  });
  it("matches a customer on the exact ledger name only", () => {
    const d = [{ counterparty: "Acme AS", closed_count: 3, average_delay_days: 1, earliest_delay_days: 0, latest_delay_days: 2 }];
    expect(delayFor(d, "Acme AS")).toBe(d[0]);
    expect(delayFor(d, "ACME A.S.")).toBeUndefined();
    expect(delayFor(d, null)).toBeUndefined();
  });
});

describe("the copy never predicts, advises legally, or lays blame", () => {
  const keys = ["chasePromiseLabel", "chasePrivacyHint", "chaseAgain", "chasePromise", "promisePassed", "promiseMatched", "chaseHistory",
    "chaseHistoryCalled", "chaseHistoryWithdrawn", "sortPromisePassed", "customerDelay", "delayAfter", "delayBefore", "delayOnDue"] as const;
  const banned = /ödeyecek|ödemez|muhtemelen|büyük ihtimal|icra|ihtar|temerrüt|kötü niyet|will pay|won't pay|likely|probably|expected to pay|legal action|default/i;
  for (const [name, bundle] of [["tr", tr], ["en", en]] as const) {
    it(`${name}: new keys exist and carry no forbidden words`, () => {
      const copy = bundle.buHafta as Record<string, string>;
      for (const key of keys) {
        expect(typeof copy[key], key).toBe("string");
        expect(copy[key], key).not.toMatch(banned);
      }
    });
  }
});
