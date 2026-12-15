/**
 * Nakit Radarı: bir ekranda birbirini yalanlayan cümleler yan yana bulunamaz.
 *
 * Her çift için iki yönü de sınanır: "Defterle Doğrulandı" ile "zayıf kanıta dayanıyor", "nakit pisti" ile tarihli açık,
 * "tek toplam gösterilmiyor" ile üstte duran toplam, "eksiye düşüyor" ile kayıtlı alacağın olmayışı.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
const getMondayBriefing = vi.fn().mockResolvedValue(null);
const respondToMondayBriefing = vi.fn().mockResolvedValue({ decision_id: "dec1", chosen_option_label: "Yaptım" });

vi.mock("@/lib/api/ledger", () => ({
  getCashRadar: (...args: unknown[]) => getCashRadar(...args),
  getMondayBriefing: (...args: unknown[]) => getMondayBriefing(...args),
  respondToMondayBriefing: (...args: unknown[]) => respondToMondayBriefing(...args),
}));

vi.mock("@/lib/api/consolidation", () => ({ getConsolidatedRadar: vi.fn().mockResolvedValue(null) }));

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false,
    error: null,
    refresh: () => {},
    hasTrPack: true,
    focusMode: false,
    baseCurrency: "TRY",
    locale: "tr-TR",
  }),
}));

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) =>
    React.createElement("a", { href, ...rest }, children),
}));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { noBasis, openingCashFixture } from "./dashboard-mocks";

const week = (n: number, over: Record<string, unknown> = {}) => ({
  week: n,
  start_date: `2025-01-${String(1 + 7 * (n - 1)).padStart(2, "0")}`,
  end_date: `2025-01-${String(7 * n).padStart(2, "0")}`,
  inflow_cents: 0,
  outflow_cents: 0,
  net_cents: 0,
  end_balance_cents: 0,
  receivables: [],
  payables: [],
  inflow_basis: noBasis,
  outflow_basis: noBasis,
  ...over,
});

const radar = (over: Record<string, unknown> = {}) => ({
  anchor_date: "2025-01-01",
  starting_cash_cents: 100_000_00,
  starting_cash_as_of: "2025-01-01",
  opening_cash: openingCashFixture,
  weeks: [
    week(1, { end_balance_cents: 100_000_00 }),
    week(2, { inflow_cents: 50_000_00, net_cents: 50_000_00, end_balance_cents: 150_000_00 }),
    week(3, { outflow_cents: 30_000_00, net_cents: -30_000_00, end_balance_cents: 120_000_00 }),
  ],
  shortfall: null,
  overdue_receivables: [],
  overdue_payables_cents: 0,
  undated_receivables_cents: 0,
  undated_payables_cents: 0,
  beyond_horizon_cents: 0,
  other_currency_items: 0,
  not_included: ["Kira, maaş gibi düzenli ödemeler", "Vergi ve SGK yükümlülükleri", "Çek ve senetler"],
  other_currency_balances: [],
  unproven_statements: [],
  runway: null,
  ...over,
});

const runway = (over: Record<string, unknown> = {}) => ({
  status: "computed",
  message: "31 Mart 2026 ekstresindeki bakiyeye göre kasa ₺120.000,00. Bu hızla nakit yaklaşık 4,0 ay yeter.",
  months_needed: 3,
  months_used: 3,
  runway_months: 4,
  level: "warning",
  basis: "known",
  ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <NakitRadariPage />
    </QueryClientProvider>,
  );
}

// Braces: a function returned from beforeEach is run as its teardown.
beforeEach(() => {
  getCashRadar.mockReset();
});


const WEAK = "Bakiye zayıf kanıta dayanıyor ve varsayım olarak alındı:";
const briefing = {
  briefing_id: "b1", org_id: "org1", full_text: "Metin.", action_title: "", action_detail: "", action_amount_cents: 0,
  verified: true, has_data: true, balance_known: true, fallback_used: false, week_start: "2025-02-03", fingerprint: "fp", action_type: "none",
};
const gap = {
  week: 3, week_start: "2025-01-15", week_end: "2025-01-21", shortfall_cents: 50_000_00,
  driver: "3. haftada Tedarikçi ödemesi bakiyeyi eksiye düşürüyor.", actions: [],
};
const scope = (over: Record<string, unknown> = {}) => ({
  currency: "TRY", included_count: 2, included_cents: 150_000_00, none_recorded: false,
  statement: "Girişlerde yalnızca kayıtlı açık alacaklar var (söz verilen tarihler hesaba katılmaz); yeni satışlar dahil değil. Bu yüzden ileri haftalar olduğundan kötü görünebilir.",
  no_receivables: null, included_line: "Dahil edilen girişler: 2 kalem, ₺150.000,00.", text: "", ...over,
});

beforeEach(() => {
  getCashRadar.mockReset();
  getMondayBriefing.mockReset();
});

describe("Defterle Doğrulandı ile zayıf kanıt aynı ekranda bulunmaz", () => {
  it.each([
    ["known", false, true],
    ["assumed", true, false],
  ])("opening basis %s: weak sentence %s, badge %s", async (basis, weakShown, badgeShown) => {
    getMondayBriefing.mockResolvedValue(briefing);
    getCashRadar.mockResolvedValue(
      radar({ opening_cash: { ...openingCashFixture, basis, basis_note: basis === "assumed" ? "Ekstrede yalnız iki bakiye adımı var." : null } }),
    );
    show();
    await screen.findByText("Seyir Defteri");
    await waitFor(() => expect(screen.queryByText("Defterle Doğrulandı") !== null).toBe(badgeShown));
    expect(screen.queryByText(new RegExp(WEAK)) !== null).toBe(weakShown);
  });

  it("the two never appear together, whatever the basis", async () => {
    for (const basis of ["known", "assumed"]) {
      getMondayBriefing.mockResolvedValue(briefing);
      getCashRadar.mockResolvedValue(radar({ opening_cash: { ...openingCashFixture, basis, basis_note: "not" } }));
      const view = show();
      await screen.findByText("Seyir Defteri");
      const badge = screen.queryByText("Defterle Doğrulandı") !== null;
      const weak = screen.queryByText(new RegExp(WEAK)) !== null;
      expect(badge && weak).toBe(false);
      view.unmount();
    }
  });
});

describe("Nakit pisti ile tarihli açık", () => {
  it("the runway card says how it was measured and points to the earlier gap", async () => {
    getMondayBriefing.mockResolvedValue(null);
    getCashRadar.mockResolvedValue(
      radar({
        shortfall: gap,
        runway: runway({
          method_note: "Son 3 ayın ortalama net çıkışına göre; tarihli ödemeleri saymaz.",
          gap_note: "Tarihli ödemeler sayıldığında bakiye 3. haftada eksiye iniyor; bu, yukarıdaki süreden daha erken. İki sayı farklı yöntemlerle bulunur.",
          gap_before_runway: true,
        }),
      }),
    );
    show();
    expect((await screen.findByTestId("runway-method")).textContent).toContain("tarihli ödemeleri saymaz");
    expect(screen.getByTestId("runway-gap-note").textContent).toContain("daha erken");
  });
});

describe("Birden fazla para birimi cümlesi ile gösterilen toplam", () => {
  it("does not say no total is shown on a screen that shows one", async () => {
    getMondayBriefing.mockResolvedValue(null);
    getCashRadar.mockResolvedValue(radar({ base_state: "ambiguous", currency: "TRY" }));
    show();
    await screen.findByText("Başlangıç nakdi");
    expect(screen.queryByText(/tek bir toplam gösterilmiyor/)).toBeNull();
    expect(screen.getByText(/yalnızca TRY kayıtlarıdır/)).toBeTruthy();
  });
});

describe("Girişlerin kapsamı", () => {
  it("with no recorded receivables the headline is not a prediction and the claim carries its count", async () => {
    getMondayBriefing.mockResolvedValue(null);
    getCashRadar.mockResolvedValue(
      radar({
        shortfall: gap,
        inflow_scope: scope({
          none_recorded: true, included_count: 0, included_cents: 0, no_receivables: "Kayıtlı alacak yok; yalnızca bilinen ödemeler düşüldü.",
          included_line: "Dahil edilen giriş yok (0 kalem).",
        }),
      }),
    );
    show();
    const headline = await screen.findByText(/Kayıtlı alacak yok; yalnızca bilinen ödemeler düşüldü\. Bu ödemelerle kasa 3\. haftada/);
    expect(headline.textContent).not.toMatch(/eksiye düşüyor/);
    const note = screen.getByTestId("inflow-scope");
    expect(note.textContent).toContain("yeni satışlar dahil değil");
    expect(note.textContent).toContain("Dahil edilen giriş yok (0 kalem).");
    expect(screen.getByText("Bilinen ödemelerle görünen açık")).toBeTruthy();
  });

  it("with receivables the usual headline stays and the scope sentence shows the count and total", async () => {
    getMondayBriefing.mockResolvedValue(null);
    getCashRadar.mockResolvedValue(radar({ shortfall: gap, inflow_scope: scope() }));
    show();
    expect(await screen.findByText(/Kasan 3\. haftada eksiye düşüyor/)).toBeTruthy();
    expect(screen.getByTestId("inflow-scope").textContent).toContain("Dahil edilen girişler: 2 kalem, ₺150.000,00.");
  });
});

describe("Bir yükümlülük, bir satır", () => {
  it("names the merged sources and the open question on the row", async () => {
    getMondayBriefing.mockResolvedValue(null);
    const row = (id: string, over: Record<string, unknown>) => ({
      id, counterparty: "GİB / SGK", description: "SGK Prim Ödemesi", amount_cents: 121_000_00, due_date: "2025-01-15",
      expected_date: "2025-01-15", delay_days: 0, is_overdue: false, instrument: "tax", rescheduled: false, basis: "estimated",
      basis_reason: "tax_statement_amount_calendar_date", basis_inputs: { median_cents: 121_000_00, months_observed: 3 },
      sources: ["ekstredeki düzenli ödeme", "vergi takvimi"], possible_duplicate_of: [], duplicate_note: null, ...over,
    });
    getCashRadar.mockResolvedValue(
      radar({
        weeks: [
          week(1, { end_balance_cents: 100_000_00 }),
          week(2, { outflow_cents: 121_000_00, end_balance_cents: -21_000_00, payables: [row("tax_sgk_1", {})] }),
          week(3, { outflow_cents: 20_000_00, end_balance_cents: -41_000_00, payables: [row("rec_x", { instrument: "recurring", sources: ["ekstredeki düzenli ödeme"], possible_duplicate_of: ["tax_sgk_2"], duplicate_note: "Aynı ödeme olabilir — siz karar verin." })] }),
        ],
      }),
    );
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Haftayı göster".replace("Haftayı göster", "2. haftayı göster") }));
    expect((await screen.findByTestId("merged-sources")).textContent).toBe("Birleştirilen kaynaklar: ekstredeki düzenli ödeme + vergi takvimi");
    fireEvent.click(screen.getByRole("button", { name: "3. haftayı göster" }));
    expect((await screen.findByTestId("possible-duplicate")).textContent).toBe("Aynı ödeme olabilir — siz karar verin.");
  });
});
