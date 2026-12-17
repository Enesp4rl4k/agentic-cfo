/**
 * Guard: while the radar says the freshest statement is too old (`verdict.state === "stale"`), no owner surface may
 * render a figure that starts from the balance: runway months, "eksiye iniyor", the lowest or deepest balance, a
 * financing need, a week-end balance. Table-driven over the surfaces; the payload is the WORST one: a server that still
 * carries the figures beside the stale verdict, so a surface that forgets the rule fails here.
 * What does not depend on the balance (scheduled payments, open invoices with their days) must stay visible.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
const getReceivableChases = vi.fn();
vi.mock("@/lib/api/ledger", () => ({
  getAssumedSettlements: vi.fn().mockResolvedValue([]),
  undoSettlement: vi.fn(),
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getMondayBriefing: vi.fn().mockResolvedValue(null),
  respondToMondayBriefing: vi.fn(),
  getPossibleDuplicates: vi.fn().mockResolvedValue([]),
  getProposedSettlements: vi.fn().mockResolvedValue([]),
}));
vi.mock("@/lib/api/briefing", () => ({ getMondayBriefing: vi.fn().mockResolvedValue(null), respondToMondayBriefing: vi.fn() }));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: (...a: unknown[]) => getReceivableChases(...a),
  markReceivableChased: vi.fn(), undoReceivableChase: vi.fn(),
}));
vi.mock("@/lib/api/reminder-drafts", () => ({ getReminderCustomers: vi.fn().mockResolvedValue([]) }));
vi.mock("@/lib/api/cek-senet", () => ({ getCekSenet: vi.fn().mockResolvedValue({ today: "2026-12-23", can_edit: true, items: [], totals: [] }) }));
vi.mock("@/lib/api/heldAnalyses", () => ({ listHeldAnalyses: vi.fn().mockResolvedValue([]) }));
vi.mock("@/lib/api/heldRows", () => ({ listHeldRows: vi.fn().mockResolvedValue([]) }));
vi.mock("@/lib/api/planChanges", () => ({ listPlanChanges: vi.fn().mockResolvedValue({ changes: [] }), decidePlanChange: vi.fn(), withdrawPlanChange: vi.fn(), proposePlanChange: vi.fn() }));
vi.mock("@/lib/api/agentReview", () => ({ getReviewQueue: vi.fn().mockResolvedValue([]) }));
vi.mock("@/lib/api/accountQuestions", () => ({ listAccountQuestions: vi.fn().mockResolvedValue({ questions: [] }) }));
vi.mock("@/lib/api/weekly-change", () => ({
  getWeeklyChange: vi.fn().mockResolvedValue({ week_start: "2026-12-21", as_of: "2026-12-21", previous: { available: false, sentence: "Geçen hafta için kayıtlı bir özet yok" }, rows: null }),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import BuHaftaPage from "@/app/(dashboard)/bu-hafta/page";
import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import TakvimPage from "@/app/(dashboard)/takvim/page";
import { noBasis, openingCashFixture } from "./dashboard-mocks";

const wk = (n: number, close: number, extra: Record<string, unknown> = {}) => ({
  week: n, start_date: `2026-12-${20 + n}`, end_date: `2026-12-${21 + n}`, inflow_cents: 0, outflow_cents: 0, net_cents: 0,
  end_balance_cents: close, receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis, ...extra,
});
const payable = {
  id: "p1", counterparty: "Ana Tedarikçi", description: null, amount_cents: 700_000_00, due_date: "2026-12-30", expected_date: "2026-12-30",
  delay_days: 0, is_overdue: false, basis: "known", basis_reason: "document_due_date", basis_inputs: {}, instrument: "invoice", rules_verified: null,
};
const HELD = "16 fatura yüklendi; yönü belirtilmediği için hesaba katılmadı.";
const SENTENCE = "Son ekstre 15 Aralık 2026 — 8 gün önce. Bu haftanın nakit durumu bu veriyle söylenemez.";

/** A stale radar as the OLD server sent it: the verdict says stale, but the runway, the gap and the balances are still in the payload. */
const leaking = {
  anchor_date: "2026-12-23", currency: "TRY", starting_cash_cents: 528_578_00, starting_cash_as_of: "2026-12-15",
  opening_cash: { ...openingCashFixture, as_of: "2026-12-15", age_days: 8, stale: true },
  verdict: { state: "stale", as_of: "2026-12-15", age_days: 8, text: SENTENCE, upload_path: "/baglan" },
  weeks: [wk(1, 528_578_00), wk(2, -171_422_00, { payables: [payable], outflow_cents: 700_000_00, net_cents: -700_000_00 }), wk(3, -171_422_00)],
  shortfall: {
    week: 2, week_start: "2026-12-30", week_end: "2027-01-05", shortfall_cents: 171_422_00, driver: "2. haftada Ana Tedarikçi ödemesi bakiyeyi eksiye düşürüyor.",
    actions: [{ type: "financing", title: "En düşük bakiye: eksi ₺171.422,00", detail: "Açık 2. haftada başlıyor.", amount_cents: 171_422_00 }],
  },
  runway: {
    status: "computed", message: "15 Aralık 2026 ekstresindeki bakiyeye göre kasa ₺528.578,00. Bu hızla nakit yaklaşık 2,2 ay yeter.", runway_months: 2.2,
    level: "warning", basis: "assumed", attention: true, cash_gone: false, stale: true, upload_path: "/upload", months_needed: 3, months_used: 3,
    gap_note: "Tarihli ödemeler sayıldığında bakiye 2. haftada eksiye iniyor. Ayrıntı Nakit açığı kutusunda.", method_note: "Son 3 ayın ortalama net çıkışına göre.",
  },
  overdue_receivables: [], overdue_payables_cents: 0, undated_receivables_cents: 0, undated_payables_cents: 0, beyond_horizon_cents: 0,
  other_currency_items: 0, other_currency_totals: [], other_currency_balances: [], unproven_statements: [], not_included: [],
  held_open_invoices: null, inflow_scope: null,
};

// Every figure that starts from the balance, as the screen words it.
const BALANCE_DERIVED = [/Nakit pisti\s*\d/, /\b\d+,\d ay\b/, /yaklaşık \d+,\d ay yeter/, /eksiye iniyor/, /eksiye düşüyor/, /eksi görünüyor/, /En düşük bakiye/, /Asıl tahminde en düşük kasa/, /Senaryoda en düşük kasa/, /Nakit açığı/, /-₺171\.422/, /₺171\.422/];

const SURFACES: [string, () => React.ReactElement, RegExp][] = [
  ["/bu-hafta", () => <BuHaftaPage />, /Nakit pisti: bilinmiyor/],
  ["/nakit-radari", () => <NakitRadariPage />, /Nakit pisti: bilinmiyor/],
  ["/takvim", () => <TakvimPage />, /Son ekstre 15 Aralık 2026/],
];

describe("a stale balance shows no figure that starts from it", () => {
  beforeEach(() => {
    getCashRadar.mockReset().mockResolvedValue(leaking);
    getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
  });

  it.each(SURFACES)("%s", async (_name, page, missing) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}>{page()}</QueryClientProvider>);
    const found = (await screen.findAllByText(missing)).length;
    expect(found).toBeGreaterThan(0);
    const text = document.body.textContent ?? "";
    for (const figure of BALANCE_DERIVED) expect(text, String(figure)).not.toMatch(figure);
  });

  it("what does not depend on the balance stays visible: the scheduled payment on the calendar", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}>{<TakvimPage />}</QueryClientProvider>);
    expect(await screen.findByText("Ana Tedarikçi")).toBeTruthy();
  });

  it("the held-invoice sentence and a failing section's retry state coexist with the stale sentence, with no balance figure", async () => {
    getCashRadar.mockResolvedValue({ ...leaking, held_open_invoices: { count: 16, files: 1, text: HELD, path: "/bekleyen-kayitlar" } });
    getReceivableChases.mockRejectedValue(new Error("down"));
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}>{<BuHaftaPage />}</QueryClientProvider>);
    expect((await screen.findAllByText(HELD)).length).toBeGreaterThan(0);
    expect((await screen.findAllByText(/Nakit pisti: bilinmiyor/)).length).toBeGreaterThan(0);
    expect((await screen.findAllByRole("button", { name: /yeniden dene|tekrar dene/i })).length).toBeGreaterThan(0);
    const text = document.body.textContent ?? "";
    for (const figure of BALANCE_DERIVED) expect(text, String(figure)).not.toMatch(figure);
  });
});
