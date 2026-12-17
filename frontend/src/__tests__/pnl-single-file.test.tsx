/**
 * Without ?job= the P&L opens the newest finished analysis by itself. Its figures are that one file's, not the
 * company's: the page says so at the top, by file name. With ?job= the address named the analysis, so nothing is added.
 */
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { state } = vi.hoisted(() => ({
  state: { search: "", jobs: [] as unknown[], covered: undefined as unknown },
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(state.search) }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: state.jobs, isLoading: false }),
  useDashboard: () => ({
    data: {
      pnl: {
        revenue: 21_500, cogs: 0, gross_profit: 21_500, gross_margin: 1, ebitda: 18_300, ebitda_margin: 0.8,
        net_income: 18_300, net_margin: 0.85, opex: {}, narrative: "", currency: "USD", base_state: "confirmed", other_currencies: [],
      },
      ...(state.covered ? { covered_period: state.covered } : {}),
    },
    isLoading: false,
    error: null,
  }),
}));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn().mockResolvedValue({ data: { data: null } }), post: vi.fn() } }));
vi.mock("@/components/held-rows/HeldRowsLink", () => ({ HeldRowsLink: () => null }));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return { Area: Null, AreaChart: Box, Bar: Null, BarChart: Box, CartesianGrid: Null, Cell: Null, ReferenceLine: Null, ResponsiveContainer: Box, Tooltip: Null, XAxis: Null, YAxis: Null };
});

import PnLPage from "@/app/(dashboard)/pnl/page";

const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><PnLPage /></QueryClientProvider>);

afterEach(() => {
  state.search = "";
  state.jobs = [];
  state.covered = undefined;
});

describe("P&L without ?job=", () => {
  it("says at the top, by file name, that the figures are that file's and not the company total", () => {
    state.jobs = [{ job_id: "j9", status: "completed", filename: "usd-ekstre.csv" }];
    show();
    const note = screen.getByTestId("pnl-single-file");
    expect(note.textContent).toBe("Bu rakamlar yalnızca \"usd-ekstre.csv\" dosyasının sonucudur. Şirketin toplamı değildir.");
  });

  it("still says it when the list of analyses does not name the file", () => {
    state.jobs = [{ job_id: "j9", status: "completed", filename: "" }];
    show();
    expect(screen.getByTestId("pnl-single-file").textContent).toContain("Şirketin toplamı değildir");
  });

  it("adds nothing when the address names the analysis", () => {
    state.search = "job=j9";
    state.jobs = [{ job_id: "j9", status: "completed", filename: "usd-ekstre.csv" }];
    show();
    expect(screen.queryByTestId("pnl-single-file")).toBeNull();
  });

  it("adds nothing when the figures are the company ledger's own", () => {
    state.jobs = [{ job_id: "j9", status: "completed", filename: "usd-ekstre.csv" }];
    state.covered = { start: "2026-01", end: "2026-03", months_with_data: 3, months_no_movement: 0, span_months: 3, source: "ledger", incomplete: false, selectable: false };
    show();
    expect(screen.queryByTestId("pnl-single-file")).toBeNull();
  });
});
