/** Pilot rehearsal 7, findings 4/6/7 (frontend): the radar headline speaks only of the accounts counted and names the others;
 * a column-decision sentence says rows are held only when rows are held; one count of analyses for every screen. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen } from "@testing-library/react";

vi.mock("@/lib/api/ledger", async () => (await import("./dashboard-mocks")).ledgerModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => await import("./dashboard-mocks").then((m) => m.nextLinkModule));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { ledgerSpies, noBasis, openingCashFixture, renderWithQuery } from "./dashboard-mocks";
import { sutunKarariMetni } from "@/components/veri/onizleme-metin";
import { getMessages } from "@/lib/i18n";

const week = (n: number, close: number) => ({
  week: n, start_date: `2025-02-${String(1 + 7 * (n - 1)).padStart(2, "0")}`, end_date: `2025-02-${String(7 * n).padStart(2, "0")}`,
  inflow_cents: 0, outflow_cents: 0, net_cents: 0, end_balance_cents: close, receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis,
});
const leftOut = [
  { job_id: "j1", name: "f3.csv", as_of: "2024-12-01", age_days: 62, balance_cents: -190_000, behind_days: 60 },
  { job_id: "j2", name: "eski.csv", as_of: "2024-11-01", age_days: 92, balance_cents: 50_000, behind_days: 90 },
];
const radar = (left: unknown[]) => ({
  anchor_date: "2025-02-01", starting_cash_cents: 80_000_00, starting_cash_as_of: "2025-01-30",
  opening_cash: { ...openingCashFixture, balance_cents: 80_000_00, as_of: "2025-01-30", age_days: 2, left_out: left },
  weeks: [week(1, 80_000_00), week(2, 80_000_00)], shortfall: null, overdue_receivables: [], overdue_payables_cents: 0,
  undated_receivables_cents: 0, undated_payables_cents: 0, beyond_horizon_cents: 0, other_currency_items: 0, not_included: [], currency: "TRY",
  verdict: { state: "clear", evidence: "entered" },  // the headline under test is the one an entered-documents route may carry
});

beforeEach(() => ledgerSpies.getCashRadar.mockReset());

describe("the radar headline with accounts left out of the cash", () => {
  it("says it of the accounts counted, names the others and says one is below zero", async () => {
    ledgerSpies.getCashRadar.mockResolvedValue(radar(leftOut));
    renderWithQuery(<NakitRadariPage />);
    const summary = await screen.findByTestId("left-out-summary");
    expect(summary.textContent).toBe("Kasaya eklenmeyen 2 hesap var: f3.csv, eski.csv. Bunlardan 1 tanesinin son bilinen bakiyesi eksi.");
    expect(document.body.textContent).toContain("Girilen kalemlere göre, kasaya eklenen 1 hesapta bakiye 13 hafta içinde eksiye düşmüyor.");
    expect(document.body.textContent).not.toContain("Girilen kalemlere göre kasa 13 hafta içinde eksiye düşmüyor.");
  });

  it("keeps the plain headline when nothing is left out", async () => {
    ledgerSpies.getCashRadar.mockResolvedValue(radar([]));
    renderWithQuery(<NakitRadariPage />);
    expect(await screen.findByText("Girilen kalemlere göre kasa 13 hafta içinde eksiye düşmüyor.")).toBeInTheDocument();
    expect(screen.queryByTestId("left-out-summary")).toBeNull();
  });
});

describe("a conflicting decimal sign", () => {
  const o = getMessages("tr").baglan.onizleme;
  const k = { karar: "ondalik_ayraci", sutun: "Borç, Alacak", durum: "celiskili", sonuc: null, kanit: { ",": 2, ".": 3 }, azinlik: 2, esik: { oran: 0.8, en_az: 4 }, satirlar: [] } as never;

  it("says rows are held only when rows are held for it", () => {
    expect(sutunKarariMetni(k, o, ["amount_uncertain"])).toContain("Tutarı belirsiz satırlar bekliyor");
    const none = sutunKarariMetni(k, o, []);
    expect(none).toContain("Bu yüzden bekleyen satır yok.");
    expect(none).not.toContain("satırlar bekliyor");
  });
});
