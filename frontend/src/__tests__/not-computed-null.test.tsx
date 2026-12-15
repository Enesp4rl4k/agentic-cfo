/**
 * A figure the analysis never computed arrives as null and is shown as "—", never as ₺0 (resilience audit P1):
 * /cashflow, /pnl, /cfo and /forecast. A real zero is still "₺0"; a chart point that is null is a gap; a total or
 * a percentage derived from a missing input is missing, not 0 or NaN.
 */
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { box, charts } = vi.hoisted(() => ({
  box: { current: {} as Record<string, unknown> },
  charts: { composed: [] as unknown[][] },
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => "j1", useContextRefused: () => false }));
vi.mock("@/lib/api/cfo", () => ({ downloadReport: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn().mockResolvedValue({ data: { data: null } }), post: vi.fn() } }));
vi.mock("@/components/held-rows/HeldRowsLink", () => ({ HeldRowsLink: () => null }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: [], isLoading: false }),
  useDashboard: () => ({ data: box.current, isLoading: false, error: null, job: { job_id: "j1", status: "completed", filename: "f.csv" } }),
  useTopAlerts: () => ({ data: { top_alerts: [], total_raw: 0, has_critical: false, company_runway: null } }),
  useReports: () => ({ data: [], isLoading: false }),
}));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  const Composed = ({ data, children }: { data?: unknown[]; children?: React.ReactNode }) => {
    charts.composed.push(data ?? []);
    return <div>{children}</div>;
  };
  return {
    Area: Null, AreaChart: Box, Bar: Null, BarChart: Box, CartesianGrid: Null, Cell: Null, ComposedChart: Composed,
    Legend: Null, Line: Null, ReferenceLine: Null, ResponsiveContainer: Box, Tooltip: Null, XAxis: Null, YAxis: Null,
  };
});

import CashflowPage from "@/app/(dashboard)/cashflow/page";
import CFOPage from "@/app/(dashboard)/cfo/page";
import ForecastPage from "@/app/(dashboard)/forecast/page";
import PnLPage from "@/app/(dashboard)/pnl/page";
import { getMessages } from "@/lib/i18n";
import { centsToLira, diffKnown, isKnown, negate, nonNegative, orMissing, shareOf, sumKnown } from "@/lib/missing";
import { formatPercent, formatPercentLocale } from "@/lib/utils";

const body = getMessages("tr").roleDashboards.cfo.body;
const page = (ui: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

const nullPnl = {
  computed: false, not_computed_reason: "Gelir tablosu hesaplanmadı: gelir ya da gider satırı yok.",
  revenue: null, cogs: null, gross_profit: null, gross_margin: null, ebitda: null, ebitda_margin: null,
  net_income: null, net_margin: null, opex: { rent: null, salary: null }, narrative: "Gelir tablosu hesaplanmadı: gelir ya da gider satırı yok.",
  currency: "TRY", base_state: "confirmed", other_currencies: [],
};
const nullCashflow = {
  computed: false, not_computed_reason: "Nakit akışı hesaplanmadı: nakit hareketi yok (fatura nakit değildir).",
  operating: null, investing: null, financing: null, net_change: null, monthly_series: [], alerts: [],
  narrative: "Nakit akışı hesaplanmadı: nakit hareketi yok (fatura nakit değildir).", currency: "TRY", base_state: "confirmed", other_currencies: [],
};
const realPnl = {
  revenue: 60_000, cogs: 0, gross_profit: 60_000, gross_margin: 1, ebitda: 0, ebitda_margin: 0, net_income: 0, net_margin: 0,
  opex: {}, narrative: "", currency: "TRY", base_state: "confirmed", other_currencies: [],
};
const realCashflow = {
  operating: 0, investing: 0, financing: 0, net_change: 0, monthly_series: [], alerts: [], narrative: "",
  currency: "TRY", base_state: "confirmed", other_currencies: [],
};
const noForecast = { scenarios: {}, narrative: "", alerts: [] };

afterEach(() => {
  charts.composed.length = 0;
});

describe("missing-value helpers", () => {
  it("writes null as a dash and a real zero as a number", () => {
    const f = (n: number) => `₺${n}`;
    expect(orMissing(null, f)).toBe("—");
    expect(orMissing(undefined, f)).toBe("—");
    expect(orMissing(0, f)).toBe("₺0");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(0)).toBe("0.0%");
    expect(formatPercentLocale(null, "tr")).toBe("—");
    expect(formatPercentLocale(0.5, "tr")).toBe("%50,0");
  });

  it("derives nothing from a missing input: no 0, no NaN", () => {
    expect(sumKnown(1, 2)).toBe(3);
    expect(sumKnown(1, null)).toBeNull();
    expect(diffKnown(5, null)).toBeNull();
    expect(diffKnown(5, 2)).toBe(3);
    expect(shareOf(1, 0)).toBeNull();
    expect(shareOf(null, 10)).toBeNull();
    expect(shareOf(5, 10)).toBe(0.5);
    expect(negate(null)).toBeNull();
    expect(Object.is(negate(0), 0)).toBe(true); // never -0: it would print as "-₺0"
    expect(nonNegative(null)).toBeUndefined();
    expect(nonNegative(0)).toBe(true);
    expect(isKnown(Number.NaN)).toBe(false);
    expect(centsToLira(null)).toBeNull();
    expect(centsToLira(0)).toBe(0);
    expect(centsToLira(250)).toBe(2.5);
  });
});

describe("/cashflow", () => {
  it("shows a cash flow that was not computed as dashes with one plain line, not ₺0", () => {
    box.current = { cashflow: nullCashflow, pnl: realPnl, forecast: noForecast, alerts: [] };
    page(<CashflowPage />);
    expect(screen.getByTestId("section-not-computed").textContent).toContain("hesaplanmadı");
    expect(document.body.textContent).not.toMatch(/₺\s?0/);
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(4);
  });

  it("still shows a real zero as ₺0", () => {
    box.current = { cashflow: realCashflow, pnl: realPnl, forecast: noForecast, alerts: [] };
    page(<CashflowPage />);
    expect(screen.queryByTestId("section-not-computed")).toBeNull();
    expect(screen.getAllByText("₺0").length).toBeGreaterThanOrEqual(4);
  });
});

describe("/pnl", () => {
  it("shows every figure of a P&L that was not computed as a dash, with the reason once", () => {
    box.current = { pnl: nullPnl, cashflow: realCashflow, forecast: noForecast, alerts: [] };
    page(<PnLPage />);
    expect(screen.getByTestId("section-not-computed").textContent).toContain("Gelir tablosu hesaplanmadı");
    expect(document.body.textContent).not.toMatch(/₺\s?0/);
    expect(document.body.textContent).not.toContain("NaN");
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(8);
  });

  it("keeps real zeros as ₺0", () => {
    box.current = { pnl: realPnl, cashflow: realCashflow, forecast: noForecast, alerts: [] };
    page(<PnLPage />);
    expect(screen.queryByTestId("section-not-computed")).toBeNull();
    expect(screen.getAllByText("₺0").length).toBeGreaterThan(0);
  });
});

describe("/cfo", () => {
  it("shows missing P&L and cash flow figures as dashes, with a line for each section", () => {
    box.current = { pnl: nullPnl, cashflow: nullCashflow, forecast: noForecast, alerts: [], transaction_count: 3 };
    page(<CFOPage />);
    const notes = screen.getAllByTestId("section-not-computed").map((n) => n.textContent);
    expect(notes.some((t) => t?.includes("Gelir tablosu"))).toBe(true);
    expect(notes.some((t) => t?.includes("Nakit akışı"))).toBe(true);
    expect(document.body.textContent).not.toMatch(/₺\s?0/);
    expect(document.body.textContent).not.toContain("NaN");
  });

  it("falls back to the app's own wording when the payload carries no reason", () => {
    box.current = { pnl: { ...nullPnl, not_computed_reason: null }, cashflow: realCashflow, forecast: noForecast, alerts: [], transaction_count: 3 };
    page(<CFOPage />);
    expect(screen.getByTestId("section-not-computed").textContent).toBe(body.pnlNotComputed);
  });
});

describe("/forecast", () => {
  const scenario = (over: Record<string, unknown>) => ({
    label: "S", description: "", runway_months: null, runway_basis: "no_balance", twelve_month_net: 0, computed: true,
    months: [{ month: "2026-01", in: 100, out: 50, net: 50 }, { month: "2026-02", in: 0, out: 0, net: 0 }], ...over,
  });

  it("says a forecast that was not projected once, with no figures", () => {
    const off = { computed: false, not_computed_reason: "12 aylık tahmin hesaplanmadı: tam ay yok.", twelve_month_net: null, months: [] };
    box.current = {
      alerts: [],
      forecast: { narrative: "yorum", alerts: [], scenarios: { optimistic: scenario(off), base: scenario(off), pessimistic: scenario(off) } },
    };
    page(<ForecastPage />);
    expect(screen.getByTestId("section-not-computed").textContent).toContain("tam ay yok");
    expect(document.body.textContent).not.toMatch(/₺\s?0/);
    expect(document.body.textContent).not.toContain("yorum");
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });

  it("draws a scenario's missing month as a gap, and a projected zero as a zero", () => {
    box.current = {
      alerts: [],
      forecast: {
        narrative: "", alerts: [],
        scenarios: {
          optimistic: scenario({ months: [{ month: "2026-01", in: 0, out: 0, net: 80 }] }), // no second month
          base: scenario({}),
          pessimistic: scenario({ months: [{ month: "2026-01", in: 0, out: 0, net: 20 }, { month: "2026-02", in: 0, out: 0, net: 0 }] }),
        },
      },
    };
    page(<ForecastPage />);
    const fan = charts.composed.find((d) => d.length === 2 && "band" in (d[0] as object)) as Record<string, unknown>[];
    expect(fan[0]).toMatchObject({ optimistic: 0.8, base: 0.5, pessimistic: 0.2, band: [0.2, 0.8] });
    expect(fan[1].optimistic).toBeNull(); // a gap, not a zero
    expect(fan[1].band).toBeNull();
    expect(fan[1].base).toBe(0); // projected zero
    expect(fan[1].pessimistic).toBe(0);
  });
});
