/**
 * /cfo below the company-cash box: a forecast that was not computed is said as such (no ₺0, no risk sentence),
 * COGS counts as an expense, and the CFO commentary is plain Turkish (no markup, severity words, Turkish numbers).
 */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { plainNarrative } from "@/lib/narrative-text";

const RAW =
  "₺60,000 gelir üzerinden %60.0 net marj.\n\nRiskler:\n• [CRITICAL] Marj düşük\n**Önerilen Eylemler:**\n1. Gideri azaltın\n*Sektör ~%35-40.*";

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => "j1", useContextRefused: () => false }));
vi.mock("@/lib/api/cfo", () => ({ downloadReport: vi.fn() }));
vi.mock("@/hooks/useBuHaftaRadar", () => ({
  useBuHaftaRadar: () => ({ query: { data: { runway: null }, isLoading: false }, fmt: (v: number) => String(v), locale: "tr-TR" }),
}));
vi.mock("@/hooks/useCFO", () => ({
  useDashboard: () => ({
    data: {
      generated_at: "2026-11-25T10:00:00Z", transaction_count: 2,
      pnl: {
        revenue: 60_000, cogs: 24_000, gross_profit: 36_000, gross_margin: 0.6, ebitda: 36_000, ebitda_margin: 0.6,
        net_income: 36_000, net_margin: 0.6, opex: {}, narrative: RAW,
      },
      cashflow: { net_change: 0, operating: 0, investing: 0, financing: 0, monthly_series: [], alerts: [] },
      forecast: {
        scenarios: Object.fromEntries(["optimistic", "base", "pessimistic"].map((k) => [k, {
          label: k, description: "", runway_months: null, runway_basis: "no_balance", twelve_month_net: 0,
          computed: false, not_computed_reason: "12 aylık tahmin hesaplanmadı: tam ay yok. Eksik olan veri: banka ekstresi.",
          months: [],
        }])),
        narrative: "Baz senaryoda 12 aylık net nakit akışı 0 ile negatif öngörülmektedir. sürdürülebilirlik riski mevcuttur.",
      },
    },
    isLoading: false,
    job: { job_id: "j1", status: "completed", filename: "fatura-listesi.csv" },
  }),
  useTopAlerts: () => ({ data: { top_alerts: [], total_raw: 0, has_critical: false, company_runway: null } }),
  useReports: () => ({ data: [], isLoading: false }),
}));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Area: Null, AreaChart: Box, Bar: Null, BarChart: Box, CartesianGrid: Null, Cell: Null, ReferenceLine: Null,
    ResponsiveContainer: Box, Tooltip: Null, XAxis: Null, YAxis: Null,
  };
});

import CFOPage from "@/app/(dashboard)/cfo/page";

describe("/cfo lower half", () => {
  it("shows a forecast that was not computed as not computed, with the reason, and no risk sentence", () => {
    render(<CFOPage />);
    const note = screen.getByTestId("forecast-not-computed");
    expect(note.textContent).toContain("Eksik olan veri: banka ekstresi");
    expect(screen.getAllByText("Hesaplanmadı").length).toBeGreaterThanOrEqual(3); // net, three scenarios (no runway column of its own)
    expect(document.body.textContent).not.toContain("sürdürülebilirlik riski");
    expect(document.body.textContent).not.toMatch(/\+₺0/);
  });

  it("does not say there is no expense data while COGS exists", () => {
    render(<CFOPage />);
    expect(screen.queryByText("Bu dosyada gider kalemi yok")).toBeNull();
  });

  it("renders the CFO commentary as plain Turkish", () => {
    render(<CFOPage />);
    const text = document.body.textContent ?? "";
    for (const raw of ["**", "[CRITICAL]", "₺60,000", "%60.0"]) expect(text).not.toContain(raw);
    expect(text).toContain("Kritik: Marj düşük");
    expect(text).toContain("₺60.000 gelir üzerinden %60,0 net marj.");
    expect(screen.getByText("Gelir")).toBeInTheDocument();
    expect(text).not.toContain("(Revenue)");
  });
});

describe("plainNarrative", () => {
  it("leaves Turkish numbers alone and keeps English text in English", () => {
    expect(plainNarrative("₺62.500 ve %60,5", "tr")).toBe("₺62.500 ve %60,5");
    expect(plainNarrative("₺62,500 [HIGH]", "en")).toBe("₺62,500 High:");
    expect(plainNarrative("Net: -₺3,500.00 (2026-11 dahil, 2026-11-25 değil)", "tr")).toBe(
      "Net: -₺3.500,00 (Kasım 2026 dahil, 2026-11-25 değil)",
    );
  });
});
