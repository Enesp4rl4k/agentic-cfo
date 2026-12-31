/**
 * /tax: a new analysis shows deadlines from the verified calendar and no tax amount; a stored older analysis (fixed-rate
 * estimate) is shown as it was, with the notice that its rates and dates are unsourced. Nothing is rewritten.
 */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

const state: { dashboard: unknown } = { dashboard: null };
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCFO", () => ({ useDashboard: () => ({ data: state.dashboard, isLoading: false }) }));

import TaxPage from "@/app/(dashboard)/tax/page";
import { tr } from "@/lib/i18n/messages/tr";

const item = (over: Record<string, unknown>) => ({
  type: "KDV (VAT)", due_date: "2027-01-28", description: "KDV Ödemesi (dönem 12/2026)", amount: null,
  verified: true, source_label: "GİB beyanname verme ve ödeme süreleri tablosu", checked_on: "2026-12-14",
  applicability: "Bu vadenin şirketinize uygulanıp uygulanmadığı bilinmiyor.", ...over,
});

describe("tax page", () => {
  it("shows no amount for a new analysis, and labels each date with its verification and source", () => {
    state.dashboard = { tax: {
      estimate_basis: "not_computed", reference_month: "2026-12", narrative: "", paid: { total: 500_00, row_count: 2, by_month: {} },
      payment_calendar: [item({}), item({ type: "SGK Prim", verified: false, due_date: "2027-02-01" })],
    } };
    render(<TaxPage />);
    expect(screen.getByText(tr.tax.notComputed.heading)).toBeInTheDocument();
    expect(screen.getAllByText(tr.tax.calendar.amountNotComputed)).toHaveLength(2);
    expect(screen.getByText(new RegExp(tr.tax.calendar.unverified))).toBeInTheDocument();
    expect(screen.getAllByText(/GİB beyanname verme ve ödeme süreleri tablosu, kontrol tarihi 14 Aralık 2026/)).toHaveLength(2);
    expect(screen.queryByText(tr.tax.legacy.banner)).not.toBeInTheDocument();
  });

  it("shows a stored older analysis with its notice and its dates marked unverified", () => {
    state.dashboard = { tax: {
      reference_month: "2024-12", narrative: "", payment_calendar: [
        { type: "KDV (VAT)", due_date: "2025-01-28", amount: 800_000, description: "KDV beyannamesi" },
      ],
      vat: { output_vat: 2_000_000, input_vat: 1_200_000, net_vat_payable: 800_000 },
      withholding: { salary_base: 0, income_tax_withholding: 0, ssi_employer: 0, total_payroll_tax: 0 },
      corporate: { taxable_income: 0, corporate_tax_estimate: 0, effective_rate: 0 }, total_tax_burden: 800_000,
    } };
    render(<TaxPage />);
    expect(screen.getByText(tr.tax.legacy.banner)).toBeInTheDocument();
    expect(screen.getByText(tr.tax.legacy.dateNote)).toBeInTheDocument();
    expect(screen.queryByText(tr.tax.notComputed.heading)).not.toBeInTheDocument();
  });
});
