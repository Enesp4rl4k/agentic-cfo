import { describe, expect, it } from "vitest";

import {
  currencyLine,
  deferralSentences,
  formatDay,
  missingItemsSentence,
  proposedText,
  statementText,
  unknownSentence,
  type CurrencyOutcome,
  type Deferral,
  type OutcomeBody,
  type OwnerStatement,
} from "@/lib/decision-outcome";
import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";

const money = (c: number | null | undefined) => (c === null || c === undefined ? "—" : `₺${c / 100}`);
const base: CurrencyOutcome = {
  currency: "TRY", expected_cents: 60000_00, matched_cents: 60000_00, matched_on: "2026-12-12", status: "confirmed",
  due_on: "2026-12-01", overdue_days: 0, before_response: false,
};
const line = (c: Partial<CurrencyOutcome>, m = tr) => currencyLine({ ...base, ...c }, { m: m.decisionOutcome, locale: "tr-TR", money });

describe("currency line", () => {
  it("confirmed: expected, actual and the bank record's date", () => {
    const { text, notes } = line({});
    expect(text).toBe("Beklenen ₺60000 · Gerçekleşen ₺60000 — 12 Aralık 2026 tarihli banka kaydıyla eşleşti");
    expect(notes).toEqual([]);
  });
  it("confirmed without a date says no date", () => {
    expect(line({ matched_on: null }).text).toBe("Beklenen ₺60000 · Gerçekleşen ₺60000 — banka kaydıyla eşleşti");
  });
  it("partial: matched / expected", () => {
    expect(line({ status: "partial", matched_cents: 20000_00, matched_on: null }).text).toBe("Beklenen ₺60000 · Gerçekleşen ₺20000 / ₺60000");
    expect(line({ status: "partial", matched_cents: 20000_00 }).text).toContain("son eşleşme 12 Aralık 2026");
  });
  it("not yet: no matching payment, and how many days past due only when overdue", () => {
    const early = line({ status: "not_yet", matched_cents: 0, matched_on: null });
    expect(early.text).toBe("Beklenen ₺60000 · Henüz eşleşen ödeme yok");
    const late = line({ status: "not_yet", matched_cents: 0, matched_on: null, overdue_days: 9 });
    expect(late.text).toBe("Beklenen ₺60000 · Henüz eşleşen ödeme yok · vadesi 9 gün geçti");
  });
  it("a missing figure is a dash, never 0", () => {
    const t = line({ status: "unknown", expected_cents: null, matched_cents: null, matched_on: null }).text;
    expect(t).toContain("—");
    expect(t).not.toMatch(/₺0\b/);
  });
  it("money that came before the answer is stated neutrally", () => {
    expect(line({ before_response: true }).notes).toEqual(["Ödeme, yanıtınızdan önce gelmişti"]);
  });
  it("English follows the same shape", () => {
    expect(line({}, en).text).toContain("Expected ₺60000 · Actual ₺60000");
  });
});

const body = (o: Partial<OutcomeBody>): OutcomeBody => ({
  status: "unknown", kind: null, unknown_reason: null, currencies: [], missing_item_count: 0, deferral: null, ...o,
});

describe("unknown outcomes", () => {
  const m = tr.decisionOutcome;
  it("an old row without invoice ids", () => {
    expect(unknownSentence(body({ unknown_reason: "no_item_ids" }), m)).toBe("Bilinmiyor: bu karar kaydında fatura bilgisi yok");
  });
  it("invoices that no longer exist", () => {
    expect(unknownSentence(body({ unknown_reason: "items_missing" }), m)).toContain("artık yok");
  });
  it("is null when currency lines carry the outcome", () => {
    expect(unknownSentence(body({ currencies: [base] }), m)).toBeNull();
  });
  it("some missing invoices are counted next to the lines", () => {
    expect(missingItemsSentence(body({ currencies: [base], missing_item_count: 2 }), m)).toContain("2 tanesi artık yok");
    expect(missingItemsSentence(body({ currencies: [base] }), m)).toBeNull();
  });
});

describe("deferral", () => {
  const d = (x: Partial<Deferral>): Deferral => ({ state: "unknown", original_due_date: null, new_date: "2026-12-17", paid_on: null, ...x });
  const s = (x: Partial<Deferral>) => deferralSentences(d(x), tr.decisionOutcome, "tr-TR");
  it("paid on or after the new date", () => {
    expect(s({ state: "paid_on_or_after_new_date", paid_on: "2026-12-18" })[0]).toBe("Yeni tarihte ya da sonrasında ödendi (18 Aralık 2026; yeni tarih 17 Aralık 2026)");
  });
  it("paid before the new date", () => {
    expect(s({ state: "paid_before_new_date", paid_on: "2026-12-15" })[0]).toContain("Yeni tarihten önce ödendi");
  });
  it("not paid yet", () => {
    expect(s({ state: "not_yet" })[0]).toBe("Henüz ödenmedi (yeni tarih 17 Aralık 2026)");
  });
  it("no new date recorded", () => {
    expect(s({ state: "unknown", new_date: null })).toEqual(["Yeni tarih kaydı yok"]);
  });
  it("names the previous due date when there is one, and nothing for a non-deferral", () => {
    expect(s({ state: "not_yet", original_due_date: "2026-12-10" })[1]).toBe("Önceki vade: 10 Aralık 2026");
    expect(deferralSentences(null, tr.decisionOutcome, "tr-TR")).toEqual([]);
  });
});

describe("owner statement and dates", () => {
  const st = (x: Partial<OwnerStatement>): OwnerStatement => ({
    label: "Sahibin beyanı", response: "done", response_label: "Yaptım", responded_at: "2026-12-12T09:00:00+00:00", note: null, verified: false, ...x,
  });
  it("the answer with its date", () => {
    expect(statementText(st({}), tr.decisionOutcome, "tr-TR")).toBe("Yaptım · 12 Aralık 2026");
    expect(statementText(st({ response: "deferred" }), tr.decisionOutcome, "tr-TR")).toContain("Ertele");
    expect(statementText(st({ response: "dismissed" }), tr.decisionOutcome, "tr-TR")).toContain("Gerek yok");
  });
  it("a missing answer or date is a dash", () => {
    expect(statementText(st({ response: null, response_label: null, responded_at: null }), tr.decisionOutcome, "tr-TR")).toBe("— · —");
    expect(formatDay("not a date", "tr-TR")).toBe("—");
  });
  it("proposed text drops the briefing prefix", () => {
    const row = { topic: "Pazartesi Bülteni: Müşteri A tahsilatı" } as never;
    expect(proposedText(row)).toBe("Müşteri A tahsilatı");
    expect(proposedText({ topic: null } as never)).toBe("—");
  });
});

describe("forbidden words", () => {
  const FORBIDDEN = /sayesinde|işe yaradı|ise yaradi|başarı|basari|başarısız|succe|fail|worked|thanks to|because of|due to your|caused|✓|✔|✅|❌/i;
  const strings = (o: unknown): string[] =>
    typeof o === "string" ? [o] : o && typeof o === "object" ? Object.values(o).flatMap(strings) : [];
  it("no message of the section claims a cause or a verdict", () => {
    // the page-level error sentence says the screen could not be read; it is about the request, not an outcome
    for (const m of [tr, en]) {
      const { failed: _failed, ...rest } = m.decisionOutcome;
      void _failed;
      for (const s of strings(rest)) expect(s, s).not.toMatch(FORBIDDEN);
    }
  });
  it("neither does any produced sentence, in either language", () => {
    const all: string[] = [];
    for (const m of [tr, en]) {
      for (const status of ["confirmed", "partial", "not_yet", "unknown"] as const) {
        for (const before of [true, false]) {
          const c = { ...base, status, before_response: before, overdue_days: 5, matched_on: before ? null : base.matched_on };
          const r = currencyLine(c, { m: m.decisionOutcome, locale: "tr-TR", money });
          all.push(r.text, ...r.notes);
        }
      }
      for (const state of ["paid_on_or_after_new_date", "paid_before_new_date", "not_yet", "unknown"] as const) {
        all.push(...deferralSentences({ state, original_due_date: "2026-12-10", new_date: "2026-12-17", paid_on: "2026-12-18" }, m.decisionOutcome, "tr-TR"));
      }
      for (const reason of ["no_item_ids", "items_missing", "other"]) all.push(unknownSentence(body({ unknown_reason: reason }), m.decisionOutcome) ?? "");
      all.push(missingItemsSentence(body({ currencies: [base], missing_item_count: 3 }), m.decisionOutcome) ?? "");
    }
    expect(all.length).toBeGreaterThan(20);
    for (const s of all) expect(s, s).not.toMatch(FORBIDDEN);
  });
});
