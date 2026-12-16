/**
 * "Bu hafta" says this week and nothing else. The radar's first week starts on the day it is read; the weeks after it are
 * other weeks, and the cheque/note card and the payables list must not call them "bu hafta". Run with the clock on a Friday
 * and on a Monday: the first week is "bu hafta" on both, the second one never is.
 */
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
vi.mock("@/lib/api/ledger", () => ({ getCashRadar: (...a: unknown[]) => getCashRadar(...a) }));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: vi.fn().mockResolvedValue({ marks: [], customer_delays: [], can_mark: false }),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import { CashLink } from "@/components/cek-senet/CashLink";
import { PayablesSection } from "@/components/bu-hafta/MoneySections";
import type { CekItem } from "@/lib/api/cek-senet";
import { noBasis, openingCashFixture } from "./dashboard-mocks";

const iso = (d: Date) => d.toISOString().slice(0, 10);
const plus = (d: Date, days: number) => new Date(d.getTime() + days * 86_400_000);

/** A radar read today: week n runs from today + 7(n-1) for seven days, as the server builds it. */
function radarFromToday(over: { payables?: Record<string, unknown>[]; overdueCents?: number } = {}) {
  const today = new Date();
  const week = (n: number) => ({
    week: n, start_date: iso(plus(today, 7 * (n - 1))), end_date: iso(plus(today, 7 * (n - 1) + 6)),
    inflow_cents: 0, outflow_cents: 0, net_cents: 0, end_balance_cents: 50_000_00,
    receivables: [], payables: n === 1 ? (over.payables ?? []) : [], inflow_basis: noBasis, outflow_basis: noBasis,
  });
  return {
    anchor_date: iso(today), currency: "TRY", starting_cash_cents: 100_000_00, starting_cash_as_of: iso(plus(today, -1)),
    opening_cash: openingCashFixture, weeks: [week(1), week(2), week(3)], shortfall: null, overdue_receivables: [],
    overdue_payables_cents: over.overdueCents ?? 0, undated_receivables_cents: 0, undated_payables_cents: 0,
    beyond_horizon_cents: 0, other_currency_items: 0, other_currency_totals: [], other_currency_balances: [],
    unproven_statements: [], not_included: [], runway: null,
  };
}

const cheque = (id: string, dueOn: string): CekItem => ({
  id, instrument: "cheque", direction: "payable", counterparty: "Tedarikçi AŞ", description: null, amount_cents: 35_000_00,
  currency: "TRY", due_date: dueOn, status: "not_due", group: "next_30_days", matched_on: null, has_proposed_match: false,
  owner_stated: true, cancellable: true,
});

function show(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

// 2026-12-18 is a Friday, 2026-12-21 a Monday.
const DAYS: [string, string][] = [["Friday", "2026-12-18T10:00:00Z"], ["Monday", "2026-12-21T10:00:00Z"]];

describe.each(DAYS)("with the clock on a %s", (_name, now) => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(now));
    getCashRadar.mockResolvedValue(radarFromToday());
  });
  afterEach(() => vi.useRealTimers());

  it("a cheque falling due in the second week is not called 'bu hafta'", async () => {
    const today = new Date();
    getCashRadar.mockResolvedValue(radarFromToday());
    show(<CashLink items={[cheque("c2", iso(plus(today, 8)))]} />);
    expect(await screen.findByText(/Bu tarihler arasında vadesi gelen verdiğimiz çek\/senet/)).toBeInTheDocument();
    expect(screen.queryByText(/Bu hafta vadesi gelen verdiğimiz çek\/senet/)).toBeNull();
  });

  it("a cheque falling due in the first week is 'bu hafta'", async () => {
    const today = new Date();
    show(<CashLink items={[cheque("c1", iso(plus(today, 2)))]} />);
    expect(await screen.findByText(/Bu hafta vadesi gelen verdiğimiz çek\/senet/)).toBeInTheDocument();
  });

  it("the payables list keeps what is past due apart from what falls due this week", async () => {
    const today = new Date();
    const due = (id: string, who: string, day: string, late: boolean) => ({
      id, counterparty: who, description: null, amount_cents: 10_000_00, due_date: day, expected_date: iso(today),
      delay_days: 0, is_overdue: late, instrument: "invoice", basis: "documented", basis_reason: "document_due_date",
      basis_inputs: {}, sources: [],
    });
    getCashRadar.mockResolvedValue(radarFromToday({
      payables: [due("p1", "Zamanında Tedarikçi", iso(plus(today, 2)), false), due("p2", "Geçmiş Tedarikçi", iso(plus(today, -20)), true)],
      overdueCents: 10_000_00,
    }));
    show(<PayablesSection />);
    expect(await screen.findByText("Bu hafta vadesi gelenler")).toBeInTheDocument();
    expect(screen.getByText("Vadesi geçmiş, ödenmemiş")).toBeInTheDocument();
    const dueCard = screen.getByText("Bu hafta vadesi gelenler").closest("div")!;
    expect(dueCard.textContent).toContain("Zamanında Tedarikçi");
    expect(dueCard.textContent).not.toContain("Geçmiş Tedarikçi");
    expect(screen.getByText("Geçmiş Tedarikçi").closest("li")!.textContent).toMatch(/gün gecikmiş/);
  });
});
