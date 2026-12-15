/**
 * /cfo and /sensitivity learn the active analysis from the company-context summary. When the server refuses that
 * summary (403) there is no job id, and the page used to say "no analysis yet": it says no permission now.
 * 200 with no active job keeps the empty text.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { getMessages } from "@/lib/i18n";

const { ctx } = vi.hoisted(() => ({ ctx: { refused: false } }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => null, useContextRefused: () => ctx.refused }));
vi.mock("@/hooks/useCFO", () => ({
  useDashboard: () => ({ data: undefined, isLoading: false, isError: false, error: null, running: false, job: null }),
  useTopAlerts: () => ({ data: undefined }),
  useReports: () => ({ data: [], isLoading: false, isError: false, error: null }),
}));
vi.mock("@/hooks/useBuHaftaRadar", () => ({
  useBuHaftaRadar: () => ({ query: { data: undefined, isLoading: false }, fmt: (v: number) => String(v), locale: "tr-TR" }),
}));
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true }) }));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Area: Null, AreaChart: Box, Bar: Null, BarChart: Box, CartesianGrid: Null, Cell: Null, ReferenceLine: Null,
    ResponsiveContainer: Box, Tooltip: Null, XAxis: Null, YAxis: Null,
  };
});

import CFOPage from "@/app/(dashboard)/cfo/page";
import SensitivityPage from "@/app/(dashboard)/sensitivity/page";

const tr = getMessages("tr");
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

beforeEach(() => { ctx.refused = false; });

describe("/cfo without a known analysis", () => {
  it("403 on the context summary says no permission, not 'veri gerekli'", async () => {
    ctx.refused = true;
    wrap(<CFOPage />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.roleDashboards.cfo.body.emptyHeading)).toBeNull();
  });
  it("200 with no active job keeps the empty state", async () => {
    wrap(<CFOPage />);
    expect(await screen.findByText(tr.roleDashboards.cfo.body.emptyHeading)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
});

describe("/sensitivity without a known analysis", () => {
  it("403 on the context summary says no permission, not 'analysis needed'", async () => {
    ctx.refused = true;
    wrap(<SensitivityPage />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.sensitivity.noJob.heading)).toBeNull();
  });
  it("200 with no active job keeps the 'analysis needed' state", async () => {
    wrap(<SensitivityPage />);
    expect(await screen.findByText(tr.sensitivity.noJob.heading)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
});
