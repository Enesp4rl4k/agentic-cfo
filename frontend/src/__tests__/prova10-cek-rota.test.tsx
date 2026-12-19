/**
 * Prova 10 bulgu 1: a received cheque is in the route only "if collected"; a headline that rests on it says so, and
 * the week's breakdown keeps it apart from the other money. Adding a cheque refreshes the radar the page reads.
 */
import React from "react";
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { tr } from "@/lib/i18n/messages/tr";
import type { CashRadar } from "@/lib/api/ledger";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import { RadarAnswer } from "@/components/radar/RadarAnswer";
import { Shortfall } from "@/components/radar/CashStatus";
import { WeekDetail } from "@/components/radar/WeekDetail";

const copy = tr.cashRadar;
const fmt = (v: number) => `₺${Math.round(v).toLocaleString("tr-TR")}`;
const route = (over: Record<string, unknown> = {}) => ({
  received_cents: 50_000_00, given_cents: 0, gap_depends: false, lowest_depends: false, end_depends: true,
  phrase: "çek tahsil edilirse", gap_week_without: null, lowest_cents_without: 0, ...over,
});
function radar(over: Record<string, unknown> = {}): CashRadar {
  return {
    starting_cash_cents: 120_000_00, starting_cash_as_of: "2026-12-17", shortfall: null, weeks: [],
    opening_cash: { as_of: "2026-12-17", age_days: 2, stale: false, left_out: [], accounts: [{}] },
    inflow_scope: { none_recorded: false }, verdict: { state: "clear", evidence: "entered", missing: [] }, ...over,
  } as unknown as CashRadar;
}
const text = (r: CashRadar) => render(<RadarAnswer radar={r} copy={copy} fmt={fmt} locale="tr" />).container.textContent ?? "";
const gap = { week: 3, week_start: "2027-01-04", week_end: "2027-01-10", shortfall_cents: 60_000_00, driver: "x", actions: [], lowest_week: 3 };

describe("başlık: çeke dayanıyorsa söyler", () => {
  it("a route that is clear only if the cheque is collected does not say plainly that the cash stays above zero", () => {
    const t = text(radar({ cheque_route: route({ gap_depends: true, gap_week_without: 11 }) }));
    expect(t).toBe("Çek tahsil edilirse kasa eksiye düşmüyor; tahsil edilmezse 11. haftada eksi görünüyor.");
  });

  it("keeps naming what was not entered when the evidence is partial", () => {
    const t = text(radar({
      verdict: { state: "clear", evidence: "partial", missing: ["tax"] },
      cheque_route: route({ gap_depends: true, gap_week_without: 11 }),
    }));
    expect(t).toContain("tahsil edilmezse 11. haftada eksi görünüyor. vergi girilmedi.");
  });

  it("a gap whose lowest point rests on the cheque names the figure without it", () => {
    const t = text(radar({
      verdict: { state: "gap" }, shortfall: gap,
      cheque_route: route({ lowest_depends: true, lowest_cents_without: -110_000_00 }),
    }));
    expect(t).toContain("Bu, çek tahsil edilirse; tahsil edilmezse en düşük nokta");
    expect(t).toContain("110.000");
  });

  it("a gap that does not depend on the cheque carries no cheque sentence", () => {
    const t = text(radar({ verdict: { state: "gap" }, shortfall: gap, cheque_route: route() }));
    expect(t).not.toContain("çek");
  });

  it("the gap card says it too", () => {
    const r = radar({ verdict: { state: "gap" }, shortfall: gap, cheque_route: route({ lowest_depends: true, lowest_cents_without: -110_000_00 }) });
    const { container } = render(<Shortfall radar={r} copy={copy} fmt={fmt} locale="tr" />);
    expect(container.querySelector("[data-testid=cheque-gap-note]")?.textContent).toContain("tahsil edilmezse");
  });
});

describe("hafta dökümü: çek, bankayla kanıtlı paradan ayrı", () => {
  it("lists a received cheque under its own 'only if collected' heading", () => {
    const item = (id: string, instrument: string, amount: number) => ({
      id, counterparty: id, description: null, amount_cents: amount, due_date: "2027-01-15", expected_date: "2027-01-15",
      delay_days: 0, is_overdue: false, instrument, basis: "known", basis_reason: "document_due_date", basis_inputs: {},
    });
    const week = {
      week: 4, start_date: "2027-01-09", end_date: "2027-01-15", inflow_cents: 60_000_00, outflow_cents: 0, net_cents: 0, end_balance_cents: 0,
      receivables: [item("Fatura A", "invoice", 10_000_00), item("Demir Yapı", "cheque", 50_000_00)], payables: [],
    };
    const { container } = render(<WeekDetail week={week as never} copy={copy} fmt={fmt} locale="tr" />);
    const t = container.textContent ?? "";
    expect(t).toContain("Tahsilatlar · ₺10.000");
    expect(t).toContain("Alacak çeki/senedi · yalnız tahsil edilirse · ₺50.000");
  });
});
