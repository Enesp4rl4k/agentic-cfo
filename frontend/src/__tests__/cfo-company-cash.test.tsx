/**
 * /cfo says the company's cash and runway from the company ledger (the radar's own sentence), says which
 * file its tables cover, and no longer shows a file's own "0 tam ay" runway sentence as a company alert
 * or a forecast "Stabil" for a runway that was simply not calculated.
 */
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";

const { state } = vi.hoisted(() => ({ state: { alerts: {} as Record<string, unknown>, alertsError: undefined as unknown, radar: undefined as Record<string, unknown> | undefined } }));

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => "j1", useContextRefused: () => false }));
vi.mock("@/lib/api/cfo", () => ({ downloadReport: vi.fn() }));
vi.mock("@/hooks/useBuHaftaRadar", () => ({
  useBuHaftaRadar: () => ({ query: { data: state.radar, isLoading: false }, fmt: (v: number) => String(v), locale: "tr-TR" }),
}));
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true }) }));
vi.mock("@/hooks/useCFO", () => ({
  useDashboard: () => ({
    data: {
      generated_at: "2026-11-25T10:00:00Z", transaction_count: 4,
      pnl: {
        revenue: 60_000, cogs: 24_000, gross_profit: 36_000, gross_margin: 0.6, ebitda: 36_000, ebitda_margin: 0.6,
        net_income: 36_000, net_margin: 0.6, opex: {}, narrative: "",
      },
      cashflow: { net_change: 0, operating: 0, investing: 0, financing: 0, monthly_series: [], alerts: [] },
      forecast: {
        scenarios: {
          base: { label: "Base", description: "", runway_months: null, runway_basis: "insufficient_history", twelve_month_net: 0, months: [] },
          steady: { label: "Steady", description: "", runway_months: null, runway_basis: "not_burning", twelve_month_net: 0, months: [] },
        },
        narrative: "",
      },
    },
    isLoading: false,
    job: { job_id: "j1", status: "completed", filename: "faturalar.csv" },
  }),
  useTopAlerts: () => ({ data: state.alerts, error: state.alertsError }),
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

const LINE = "31 Mart 2026 ekstresindeki bakiyeye göre kasa ₺116.500,00; … Bu hızla nakit yaklaşık 21,8 ay yeter.";
const runway = (over: Record<string, unknown> = {}) => ({
  status: "computed", message: LINE, runway_months: 21.8, level: null, basis: "known", attention: false,
  cash_gone: false, stale: false, upload_path: "/upload", ...over,
});

describe("/cfo company cash", () => {
  afterEach(() => { state.alertsError = undefined; });

  it("shows the radar's own runway card for the company, not the file's", () => {
    state.alerts = { top_alerts: [], total_raw: 0, has_critical: false, company_runway: null };
    state.radar = { runway: runway() };
    render(<CFOPage />);
    const box = screen.getByTestId("company-cash");
    expect(within(box).getByTestId("runway-value")).toHaveTextContent("21,8 ay");
    expect(within(box).getByTestId("runway-text")).toHaveTextContent(LINE);
    expect(within(box).getByRole("link", { name: /Nakit Radarı/ })).toHaveAttribute("href", "/nakit-radari");
    expect(document.body.textContent).not.toContain("Üst üste 0 tam ay");
  });

  it("carries the radar's assumption label where the number is", () => {
    state.alerts = { top_alerts: [], total_raw: 0, has_critical: false, company_runway: null };
    state.radar = { runway: runway({ basis: "assumed" }) };
    render(<CFOPage />);
    expect(within(screen.getByTestId("company-cash")).getByTestId("runway-assumed")).toBeInTheDocument();
  });

  it("names the file its tables cover", () => {
    state.alerts = { top_alerts: [], total_raw: 0, has_critical: false, company_runway: null };
    state.radar = { runway: runway() };
    render(<CFOPage />);
    expect(screen.getByTestId("cfo-file-scope").textContent).toContain("yalnızca şu dosyayı kapsar: faturalar.csv");
  });

  it("says the company runway once: a runway alert is not listed twice", () => {
    state.alerts = {
      top_alerts: [
        { level: "warning", message: "Nakit pisti yaklaşık 4,0 ay", source: "runway", domain: "cfo", score: 45, action: "Radara bakın" },
        { level: "warning", message: "Baz senaryoda 12 aylık net nakit negatif", source: "forecast", domain: "cfo", score: 28, action: "Senaryoları gözden geçirin" },
      ],
      total_raw: 2, has_critical: false, company_runway: null,
    };
    state.radar = { runway: runway({ message: "Nakit pisti yaklaşık 4,0 ay", runway_months: 4, level: "warning" }) };
    render(<CFOPage />);
    expect(screen.getAllByText("Nakit pisti yaklaşık 4,0 ay")).toHaveLength(1);
    expect(screen.getByText("Baz senaryoda 12 aylık net nakit negatif")).toBeInTheDocument();
  });

  it("keeps no runway column of its own in the forecast table, and never calls an uncalculated one 'Stabil'", () => {
    state.alerts = { top_alerts: [], total_raw: 0, has_critical: false, company_runway: null };
    state.radar = { runway: runway() };
    render(<CFOPage />);
    expect(screen.queryByText("Nakit Süresi")).toBeNull();
    expect(screen.queryByText("Stabil")).toBeNull();
  });

  it("says 'not computed' with no figure when the radar has no runway to give", () => {
    state.alerts = { top_alerts: [], total_raw: 0, has_critical: false, company_runway: null };
    state.radar = { runway: null };
    render(<CFOPage />);
    expect(screen.getByTestId("company-runway-unavailable")).toHaveTextContent("hesaplanmadı");
    expect(screen.queryByTestId("runway-value")).toBeNull();
  });
  it("says the alerts could not be loaded instead of dropping the section (a failed request is not 'no alerts')", () => {
    state.alerts = {};
    state.alertsError = Object.assign(new Error("boom"), { status: 500 });
    state.radar = { runway: runway() };
    render(<CFOPage />);
    expect(screen.getByRole("alert")).toHaveTextContent("Uyarılar yüklenemedi; bu, uyarı olmadığı anlamına gelmez.");
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });

  it("says 'no permission' for the alerts when the server refuses (403), not 'no alerts'", () => {
    state.alerts = {};
    state.alertsError = Object.assign(new Error("forbidden"), { status: 403 });
    state.radar = { runway: runway() };
    render(<CFOPage />);
    expect(screen.getByTestId("no-permission")).toBeInTheDocument();
    expect(screen.queryByText(/Uyarılar yüklenemedi/)).toBeNull();
  });
});
