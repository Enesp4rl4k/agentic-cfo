/** A metric a period does not have reads "—" in the comparison table, not ₺0 (a percentage never as a currency). */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { api } = vi.hoisted(() => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", async () => ({ ...(await vi.importActual<object>("@/lib/api/client")), apiClient: api }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Area: Null, AreaChart: Box, Bar: Null, BarChart: Box, CartesianGrid: Null, Cell: Null, Legend: Null, Line: Null, LineChart: Box,
    ReferenceLine: Null, ResponsiveContainer: Box, Tooltip: Null, XAxis: Null, YAxis: Null,
  };
});

import ComparisonPage from "@/app/(dashboard)/comparison/page";
import { getMessages } from "@/lib/i18n";

describe("comparison table", () => {
  it("shows a metric the period does not have as a dash, not as ₺0", async () => {
    api.get.mockResolvedValue({ data: { data: { jobs: [
      { job_id: "a", filename: "ocak.csv", status: "completed", created_at: "2026-01-31T00:00:00Z" },
      { job_id: "b", filename: "subat.csv", status: "completed", created_at: "2026-02-28T00:00:00Z" },
    ], total: 2 } } });
    const period = (name: string, over: Record<string, unknown>) => ({ period: name, job_id: name, revenue: 1000, ...over });
    api.post.mockResolvedValue({ data: { data: { periods: [period("2026-01", { gross_margin: 0.4 }), period("2026-02", {})], changes: [], narrative: "" } } });
    render(<QueryClientProvider client={new QueryClient()}><ComparisonPage /></QueryClientProvider>);
    fireEvent.click(await screen.findByLabelText(/ocak\.csv/));
    fireEvent.click(screen.getByLabelText(/subat\.csv/));
    fireEvent.click(screen.getByRole("button", { name: getMessages("tr").comparison.selector.compare }));
    const label = getMessages("tr").comparison.metrics.labels.gross_margin;
    const row = (await screen.findAllByText(label)).map((e) => e.closest("tr")).find(Boolean)!;
    expect(row.textContent).toContain("—");
    expect(row.textContent).not.toMatch(/₺\s?0|0,00/);
  });
});
