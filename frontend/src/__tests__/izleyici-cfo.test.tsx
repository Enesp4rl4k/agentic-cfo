/** /cfo: 403 says no permission (not "analiz için veri gerekli"), 200 with nothing keeps the empty state, 500 says it failed. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { useSession } from "next-auth/react";

import { getMessages } from "@/lib/i18n";

const { st } = vi.hoisted(() => ({
  st: {
    dash: { data: undefined as unknown, isLoading: false, isError: false, error: null as unknown, running: false, job: { job_id: "j1", status: "completed" } },
    reports: { data: undefined as unknown, isLoading: false, isError: false, error: null as unknown },
  },
}));

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => "j1", useContextRefused: () => false }));
vi.mock("@/lib/api/cfo", () => ({ downloadReport: vi.fn() }));
vi.mock("@/hooks/useBuHaftaRadar", () => ({
  useBuHaftaRadar: () => ({ query: { data: undefined, isLoading: false }, fmt: (v: number) => String(v), locale: "tr-TR" }),
}));
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true }) }));
vi.mock("@/hooks/useCFO", () => ({
  useDashboard: () => st.dash,
  useTopAlerts: () => ({ data: {} }),
  useReports: () => st.reports,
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

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("boom"), { status: 500 });
const DASHBOARD = {
  generated_at: "2026-11-25T10:00:00Z", transaction_count: 4,
  pnl: {
    revenue: 60_000, cogs: 24_000, gross_profit: 36_000, gross_margin: 0.6, ebitda: 36_000, ebitda_margin: 0.6,
    net_income: 36_000, net_margin: 0.6, opex: {}, narrative: "",
  },
  cashflow: { net_change: 0, operating: 0, investing: 0, financing: 0, monthly_series: [], alerts: [] },
  forecast: { scenarios: {}, narrative: "" },
};

beforeEach(() => {
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role: "viewer", orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
  st.dash = { data: undefined, isLoading: false, isError: false, error: null, running: false, job: { job_id: "j1", status: "completed" } };
  st.reports = { data: [], isLoading: false, isError: false, error: null };
});

describe("/cfo", () => {
  it("403 says no permission, not 'veri gerekli'", () => {
    st.dash = { ...st.dash, isError: true, error: refused };
    render(<CFOPage />);
    expect(screen.getByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.roleDashboards.cfo.body.emptyHeading)).toBeNull();
  });
  it("200 with no dashboard keeps the empty state", () => {
    render(<CFOPage />);
    expect(screen.getByText(tr.roleDashboards.cfo.body.emptyHeading)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", () => {
    st.dash = { ...st.dash, isError: true, error: broken };
    render(<CFOPage />);
    expect(screen.getByRole("alert").textContent).toBe(tr.roleGate.loadFailed);
    expect(screen.queryByText(tr.roleDashboards.cfo.body.emptyHeading)).toBeNull();
  });
  it("a refused report list says no permission, not 'no reports'", () => {
    st.dash = { ...st.dash, data: DASHBOARD };
    st.reports = { data: undefined, isLoading: false, isError: true, error: refused };
    render(<CFOPage />);
    expect(screen.getAllByTestId("no-permission").length).toBeGreaterThan(0);
    expect(screen.queryByText(tr.roleDashboards.cfo.body.reportsEmpty)).toBeNull();
  });
});
