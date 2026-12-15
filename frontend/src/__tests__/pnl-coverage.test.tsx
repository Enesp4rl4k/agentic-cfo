/**
 * The P&L is one stored calculation over a whole run, so it offers no period selector: it says which months
 * its rows fall in (the ledger card's month wording), which months inside the range hold no row, whether the
 * last month is still running, and says so when it cannot tell. It never presents a range it was not told.
 */
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { dashboardBox, search } = vi.hoisted(() => ({
  dashboardBox: { current: {} as Record<string, unknown> },
  search: { value: "job=j1" },
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
// The address bar carries a period (?donem=…) for the ledger card; this page must not be driven by it.
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(search.value) }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: [], isLoading: false }),
  useDashboard: () => ({ data: dashboardBox.current, isLoading: false, error: null }),
}));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn().mockResolvedValue({ data: { data: null } }), post: vi.fn() } }));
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

const pnl = {
  revenue: 500_000, cogs: 100_000, gross_profit: 400_000, gross_margin: 0.8, ebitda: 300_000, ebitda_margin: 0.6,
  net_income: 250_000, net_margin: 0.5, opex: { rent: 100_000 }, narrative: "", currency: "TRY", base_state: "confirmed",
  other_currencies: [],
};
const covered = (over: Record<string, unknown> = {}) => ({
  start: "2026-01", end: "2026-03", months_with_data: 3, months_no_movement: 0, span_months: 3, source: "file", incomplete: false,
  selectable: false, ...over,
});
function show(coveredPeriod: unknown) {
  dashboardBox.current = { pnl, ...(coveredPeriod === undefined ? {} : { covered_period: coveredPeriod }) };
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={qc}><PnLPage /></QueryClientProvider>);
  return screen.queryByTestId("pnl-coverage") as HTMLElement;
}

afterEach(() => {
  search.value = "job=j1";
});

describe("P&L coverage", () => {
  it("says which months the stored result covers, and that no period can be chosen", () => {
    const box = show(covered());
    expect(within(box).getByText("Tarihli kayıtlara göre kapsadığı dönem: Oca 2026 – Mar 2026")).toBeInTheDocument();
    expect(within(box).getByText(/tek seferlik hesabıdır; dönem seçilemez/)).toBeInTheDocument();
    expect(within(box).getByText("3 ayın 3 tanesinde tarihli kayıt var")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Bu çeyrek" })).toBeNull();   // no picker
    expect(screen.queryByRole("group", { name: /dönem/i })).toBeNull();
  });

  it("names months inside the range that hold no record as missing, not zero", () => {
    const box = show(covered({ months_with_data: 2 }));
    expect(box.textContent).toContain("3 ayın 2 tanesinde tarihli kayıt var");
    expect(box.textContent).toContain("Aralıktaki 1 ayda rakamlara giren kayıt yok; bu aylar sıfır değil, eksiktir.");
  });

  it("says 'to date, month not over yet' when the last month is the current one", () => {
    const box = show(covered({ incomplete: true }));
    expect(box.textContent).toContain("Tarihli kayıtlara göre kapsadığı dönem: Oca 2026 – Mar 2026 (bugüne kadar, ay henüz bitmedi)");
  });

  it("says the period is not known when the result has no dated rows, instead of showing a range", () => {
    const box = show(covered({ start: null, end: null, months_with_data: 0, span_months: 0, source: null }));
    expect(box.textContent).toContain("dönem bilinmiyor");
    expect(box.textContent).not.toContain("kapsadığı dönem:");
  });

  it("says nothing when the payload carries no coverage at all (no claim of a failed read)", () => {
    show(undefined);
    expect(screen.queryByTestId("pnl-coverage")).toBeNull();
    expect(document.body.textContent).not.toContain("dönem bilinmiyor");
  });

  it("reports months a statement proves empty apart from months nothing proves", () => {
    const box = show(covered({ span_months: 6, months_with_data: 3, months_no_movement: 2 }));
    expect(box.textContent).toContain("6 ayın 3 tanesinde tarihli kayıt var");
    expect(box.textContent).toContain("2 ayda hareket yok (ekstre bu ayları kapsıyor).");
    expect(box.textContent).toContain("Aralıktaki 1 ayda rakamlara giren kayıt yok; bu aylar sıfır değil, eksiktir.");
  });

  it("is not driven by the period in the address bar", () => {
    search.value = "job=j1&donem=bu-ay";
    const box = show(covered({ start: "2025-10", end: "2025-12" }));
    expect(box.textContent).toContain("Eki 2025 – Ara 2025");
    expect(box.textContent).not.toMatch(/Bu ay|bu-ay/);
  });

  it("names the ledger as the source when the result was read from it", () => {
    const box = show(covered({ source: "ledger" }));
    expect(box.textContent).toContain("şirket defterinin");
  });
});
