/**
 * "Bu hafta" data shaping: what each section is made of, from the radar's own fields.
 * Every case is a radar payload in the shape backend/app/api/radar_schema.py pins.
 */
import { describe, it, expect } from "vitest";
import type { CashRadar, RadarItem } from "@/lib/api/ledger";
import { ageingBucketOf, cashView, daysLate, notIncluded, payablesThisWeek, receivablesAgeing, receivablesThisWeek } from "@/lib/bu-hafta";

const item = (id: string, over: Partial<RadarItem> = {}): RadarItem =>
  ({
    id,
    counterparty: `Firma ${id}`,
    description: null,
    amount_cents: 1_000_00,
    due_date: "2025-01-03",
    expected_date: "2025-01-03",
    delay_days: 0,
    is_overdue: false,
    instrument: "invoice",
    rescheduled: false,
    basis: "known",
    basis_reason: "document_due_date",
    basis_inputs: {},
    ...over,
  }) as RadarItem;

const split = { known_cents: 0, estimated_cents: 0, assumed_cents: 0 };
const week = (n: number, over: Record<string, unknown> = {}) => ({
  week: n, start_date: "2025-01-01", end_date: "2025-01-07", inflow_cents: 0, outflow_cents: 0, net_cents: 0,
  end_balance_cents: 0, payables: [], receivables: [], inflow_basis: split, outflow_basis: split, ...over,
});

const radar = (over: Record<string, unknown> = {}): CashRadar =>
  ({
    anchor_date: "2025-01-10",
    currency: "TRY",
    starting_cash_cents: 50_000_00,
    starting_cash_as_of: "2025-01-09",
    shortfall: null,
    weeks: [week(1), week(2)],
    overdue_receivables: [],
    overdue_payables_cents: 0,
    undated_receivables_cents: 0,
    undated_payables_cents: 0,
    beyond_horizon_cents: 0,
    other_currency_items: 0,
    other_currency_totals: [],
    other_currency_balances: [],
    unproven_statements: [],
    not_included: [],
    ...over,
  }) as unknown as CashRadar;

describe("daysLate", () => {
  it("counts whole days from the document's own due date to the anchor day", () => {
    expect(daysLate("2025-01-10", "2025-01-03")).toBe(7);
  });
  it("is null without a due date, and null when the due date has not passed", () => {
    expect(daysLate("2025-01-10", null)).toBeNull();
    expect(daysLate("2025-01-10", "2025-01-10")).toBeNull();
    expect(daysLate("2025-01-10", "2025-02-01")).toBeNull();
    expect(daysLate("2025-01-10", "not a date")).toBeNull();
  });
});

describe("payablesThisWeek / receivablesThisWeek", () => {
  const full = radar({
    weeks: [
      week(1, {
        payables: [
          item("p-late", { amount_cents: 2_000_00, is_overdue: true, due_date: "2025-01-02", expected_date: "2025-01-02" }),
          item("p-new", { amount_cents: 500_00, expected_date: "2025-01-12" }),
        ],
        receivables: [item("r1", { amount_cents: 3_000_00, expected_date: "2025-01-11" })],
      }),
      week(2, { payables: [item("later")] }),
    ],
    overdue_payables_cents: 2_000_00,
    overdue_receivables: [
      item("o-short", { amount_cents: 100_00, is_overdue: true, due_date: "2025-01-08", expected_date: "2025-01-09" }),
      item("o-long", { amount_cents: 900_00, is_overdue: true, due_date: "2024-12-10", expected_date: "2024-12-20" }),
      item("o-nodue", { amount_cents: 50_00, is_overdue: true, due_date: null, expected_date: "2025-01-01" }),
    ],
  });

  it("lists only week 1, soonest first, and keeps the overdue total as a part of the week, not an addition", () => {
    const view = payablesThisWeek(full);
    expect(view.rows.map((r) => r.id)).toEqual(["p-late", "p-new"]);
    expect(view.totalCents).toBe(2_500_00);
    expect(view.overdueCents).toBe(2_000_00);
    expect(view.rows[0].daysLate).toBe(8);
  });

  it("orders overdue receivables by days late, counted from the due date only; no due date means no number", () => {
    const view = receivablesThisWeek(full);
    expect(view.overdueRows.map((r) => [r.id, r.daysLate])).toEqual([["o-long", 31], ["o-short", 2], ["o-nodue", null]]);
    expect(view.overdueTotalCents).toBe(1_050_00);
    expect(view.weekRows.map((r) => r.id)).toEqual(["r1"]);
    expect(view.weekTotalCents).toBe(3_000_00);
  });

  it("an empty week is empty, not an error", () => {
    const view = payablesThisWeek(radar());
    expect(view.rows).toEqual([]);
    expect(view.totalCents).toBe(0);
    const recv = receivablesThisWeek(radar());
    expect(recv.weekRows).toEqual([]);
    expect(recv.overdueRows).toEqual([]);
  });

  it("a radar with no weeks at all does not throw", () => {
    expect(payablesThisWeek(radar({ weeks: [] })).rows).toEqual([]);
    expect(receivablesThisWeek(radar({ weeks: [] })).weekRows).toEqual([]);
  });

  it("overdue only: the week is empty and the overdue list stands alone", () => {
    const only = radar({ overdue_receivables: [item("o", { is_overdue: true, due_date: "2025-01-01" })] });
    const view = receivablesThisWeek(only);
    expect(view.weekRows).toEqual([]);
    expect(view.overdueRows).toHaveLength(1);
  });
});

describe("notIncluded", () => {
  it("is empty when the radar leaves nothing out", () => {
    expect(notIncluded(radar()).isEmpty).toBe(true);
  });

  it("keeps each other currency on its own line and never adds them or converts them", () => {
    const view = notIncluded(
      radar({
        other_currency_items: 3,
        other_currency_totals: [
          { currency: "USD", count: 2, receivable_cents: 1_000_00, payable_cents: 0, recurring_payable_cents: 0, tax_payable_cents: 0 },
          { currency: "EUR", count: 1, receivable_cents: 0, payable_cents: 400_00, recurring_payable_cents: 0, tax_payable_cents: 0 },
        ],
        other_currency_balances: [{ currency: "USD", balance_cents: 5_000_00, as_of: "2025-01-01", accounts: 1 }],
      }),
    );
    expect(view.isEmpty).toBe(false);
    expect(view.otherCurrencies.map((o) => [o.currency, o.receivableCents, o.payableCents])).toEqual([
      ["USD", 1_000_00, 0],
      ["EUR", 0, 400_00],
    ]);
    expect(view.otherCurrencyBalances).toEqual([{ currency: "USD", balanceCents: 5_000_00, asOf: "2025-01-01", accounts: 1 }]);
    expect(view.undatedReceivablesCents).toBe(0);
  });

  it("passes the radar's own sentences through, minus the ones the waiting section carries", () => {
    const view = notIncluded(
      radar({
        not_included: ["Çek ve senetler", "3 kayıt onayınızı bekliyor"],
        awaiting_decision: { rows: { count: 3, path: "/bekleyen-kayitlar", text: "3 kayıt onayınızı bekliyor" } },
        undated_payables_cents: 700_00,
      }),
    );
    expect(view.lines).toEqual(["Çek ve senetler"]);
    expect(view.undatedPayablesCents).toBe(700_00);
    expect(view.isEmpty).toBe(false);
  });

  it("says other-currency items exist even when their amounts are missing", () => {
    const view = notIncluded(radar({ other_currency_items: 2 }));
    expect(view.isEmpty).toBe(false);
    expect(view.otherCurrencies).toEqual([]);
    expect(view.otherCurrencyItems).toBe(2);
  });
});

describe("cashView", () => {
  it("a statement without a proven balance is not a balance, and no gap is claimed", () => {
    const view = cashView(radar({ starting_cash_cents: null, unproven_statements: [{ filename: "ekstre.pdf", reason: "Bakiye sütunu yok" }] }));
    expect(view.balanceKnown).toBe(false);
    expect(view.mayClaimNoGap).toBe(false);
    expect(view.unproven).toEqual([{ filename: "ekstre.pdf", reason: "Bakiye sütunu yok" }]);
  });

  it("a proven balance with no gap may say there is none", () => {
    const view = cashView(radar());
    expect(view.balanceKnown).toBe(true);
    expect(view.mayClaimNoGap).toBe(true);
  });

  it("an old statement may claim neither a gap nor no gap", () => {
    const view = cashView(radar({ shortfall: { week: 3 }, opening_cash: { stale: true } } as never));
    expect(view.mayClaimNoGap).toBe(false);
    expect(view.hasShortfall).toBe(false);
    expect(cashView(radar({ opening_cash: { stale: true } } as never)).mayClaimNoGap).toBe(false);
  });

  it("a gap is a gap", () => {
    const view = cashView(radar({ shortfall: { week: 3 } }));
    expect(view.hasShortfall).toBe(true);
    expect(view.mayClaimNoGap).toBe(false);
  });
});

describe("receivablesAgeing", () => {
  // Anchor 2025-01-10. Days late = anchor minus the document's due date.
  const late = (id: string, due: string | null, cents: number) =>
    item(id, { amount_cents: cents, is_overdue: true, due_date: due, expected_date: "2025-01-01" });

  it("puts 1-30, 31-60 and over 60 days in their own buckets, with the edges where they are said to be", () => {
    expect(ageingBucketOf(1)).toBe("late1to30");
    expect(ageingBucketOf(30)).toBe("late1to30");
    expect(ageingBucketOf(31)).toBe("late31to60");
    expect(ageingBucketOf(60)).toBe("late31to60");
    expect(ageingBucketOf(61)).toBe("lateOver60");
  });

  it("counts and totals each bucket, longest-late first, in the radar's currency", () => {
    const view = receivablesAgeing(radar({
      overdue_receivables: [
        late("a", "2025-01-09", 100_00),   // 1 day
        late("b", "2024-12-11", 200_00),   // 30 days
        late("c", "2024-12-10", 400_00),   // 31 days
        late("d", "2024-11-11", 800_00),   // 60 days
        late("e", "2024-11-10", 1_600_00), // 61 days
        late("f", "2024-06-01", 3_200_00), // long
      ],
    }));
    expect(view.currency).toBe("TRY");
    expect(view.buckets.map((b) => [b.id, b.count, b.totalCents])).toEqual([
      ["late1to30", 2, 300_00],
      ["late31to60", 2, 1_200_00],
      ["lateOver60", 2, 4_800_00],
    ]);
    expect(view.buckets[0].rows.map((r) => [r.id, r.daysLate])).toEqual([["b", 30], ["a", 1]]);
    expect(view.buckets[2].rows.map((r) => r.id)).toEqual(["f", "e"]);
    expect(view.unknownDueRows).toEqual([]);
    expect(view.hasAny).toBe(true);
  });

  it("an item with no due date is never put in a bucket; the radar's undated total is its own figure", () => {
    const view = receivablesAgeing(radar({
      overdue_receivables: [late("n", null, 50_00), late("x", "2025-01-05", 70_00)],
      undated_receivables_cents: 900_00,
    }));
    expect(view.buckets.map((b) => b.count)).toEqual([1, 0, 0]);
    expect(view.buckets[0].totalCents).toBe(70_00);
    expect(view.unknownDueRows.map((r) => r.id)).toEqual(["n"]);
    expect(view.undatedTotalCents).toBe(900_00);
    expect(view.unknownDueTotalCents).toBe(950_00);
  });

  it("only undated money still counts as something to show; nothing at all does not", () => {
    expect(receivablesAgeing(radar({ undated_receivables_cents: 10_00 })).hasAny).toBe(true);
    const none = receivablesAgeing(radar());
    expect(none.hasAny).toBe(false);
    expect(none.buckets.every((b) => b.count === 0 && b.totalCents === 0)).toBe(true);
  });

  it("a due date that has not passed is not late, even on an overdue-marked row", () => {
    const view = receivablesAgeing(radar({ overdue_receivables: [late("z", "2025-02-01", 10_00)] }));
    expect(view.buckets.every((b) => b.count === 0)).toBe(true);
    expect(view.unknownDueRows.map((r) => r.id)).toEqual(["z"]);
  });
});
