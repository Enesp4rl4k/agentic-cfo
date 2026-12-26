/** The sector panel of the P&L page: a high expense ratio is not painted as a success, and a figure the report did not
 *  compute is "Veri yok", not 0 %. */
import React from "react";
import { expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import benchmarkWire from "./fixtures/server-benchmark.json";

const { wire } = vi.hoisted(() => ({ wire: { current: null as unknown } }));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: [], isLoading: false }),
  useDashboard: () => ({ data: { pnl: {
    revenue: 100, cogs: 0, gross_profit: 100, gross_margin: 1, ebitda: 60, ebitda_margin: 0.6, net_income: 60, net_margin: 0.6,
    opex: { rent: 40 }, narrative: "", currency: "TRY", base_state: "confirmed", other_currencies: [],
  } }, isLoading: false, error: null }),
}));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(async () => ({ data: { data: wire.current } })), post: vi.fn() } }));
vi.mock("@/components/held-rows/HeldRowsLink", () => ({ HeldRowsLink: () => null }));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Area: Null, AreaChart: Box, Bar: Null, BarChart: Box, CartesianGrid: Null, Cell: Null, ReferenceLine: Null,
    ResponsiveContainer: Box, Tooltip: Null, XAxis: Null, YAxis: Null,
  };
});

import PnLPage from "@/app/(dashboard)/pnl/page";

async function openPanel(metrics: Record<string, unknown>) {
  wire.current = { ...benchmarkWire, metrics };
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={qc}><PnLPage /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: /Sektör Karşılaştırması/ }));
  await screen.findByText("Gider/Ciro Oranı");
}

const opexRow = benchmarkWire.metrics.opex_to_revenue;

it("paints a high expense ratio as the bad end", async () => {
  await openPanel({ opex_to_revenue: opexRow });
  expect(screen.getByText("%40,0").className).toContain("text-red-400");
});

it("says there is no data for a figure that was not computed", async () => {
  await openPanel({ opex_to_revenue: { ...opexRow, company_value: null, percentile_position: null, vs_median_pct: null } });
  expect(screen.getByText("Veri yok")).toBeInTheDocument();
  expect(screen.queryByText("%0,0")).toBeNull();
  expect(screen.queryByText(/medyana göre/)).toBeNull();
});
