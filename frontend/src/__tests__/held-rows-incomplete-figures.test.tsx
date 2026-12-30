/**
 * /cashflow and /reports say that their figures are incomplete while rows wait for a person (review of #326): the notice
 * stands beside the figures it is about, for the same upload, and the company-wide exports of the focus mode name them all.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { heldRowFixture, heldRowsSpies, renderWithQuery } from "./dashboard-mocks";

const org = vi.hoisted(() => ({ focus: false }));
vi.mock("@/lib/api/heldRows", async () => (await import("./dashboard-mocks")).heldRowsModule);
vi.mock("@/hooks/useOrgSettings", async () => {
  const { orgSettingsModule } = await import("./dashboard-mocks");
  return { ...orgSettingsModule, useOrgSettings: () => ({ ...orgSettingsModule.useOrgSettings(), focusMode: org.focus }) };
});
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useAnalysisJob", () => ({ useAnalysisJob: () => ({ jobId: "j1", loading: false, named: true }) }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: [{ job_id: "j1", status: "completed", created_at: "2026-12-01", completed_at: null, filename: "a.csv" }], isLoading: false, isError: false }),
  useReports: () => ({ data: [], isLoading: false, isError: false }),
  useDashboard: () => ({
    data: { cashflow: { operating: 100, investing: 0, financing: 0, net_change: 100, monthly_series: [], alerts: [], narrative: "", currency: "TRY", base_state: "confirmed", other_currencies: [] } },
    isLoading: false, running: false, job: { job_id: "j1", status: "completed", filename: "a.csv" },
  }),
}));
vi.mock("@/lib/api/cfo", () => ({ downloadReport: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ fetchWithAuth: vi.fn(), apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/components/radar/ForecastScorecard", () => ({ ForecastScorecard: () => null }));
vi.mock("@/components/brand-app/PageHead", () => ({ PageHead: () => null }));
vi.mock("@/components/brand-app/OodaFooter", () => ({ OodaFooter: () => null }));

import CashflowPage from "@/app/(dashboard)/cashflow/page";
import ReportsPage from "@/app/(dashboard)/reports/page";

const { listHeldRows } = heldRowsSpies;
const EKSIK = /Buradaki rakamlar eksik: yanıtınızı bekleyen kayıtlar hiçbir toplama dahil değil/;

beforeEach(() => {
  org.focus = false;
  listHeldRows.mockReset();
  listHeldRows.mockResolvedValue([heldRowFixture]);
});

describe.each([["/cashflow", CashflowPage], ["/reports", ReportsPage]])("%s", (_ad, Page) => {
  it("says the figures are incomplete and links to the waiting rows of the same upload", async () => {
    renderWithQuery(<Page />);
    expect(await screen.findByRole("note")).toHaveTextContent(EKSIK);
    expect(screen.getByRole("link", { name: "Bu yüklemeden 1 kayıt incelemenizi bekliyor" })).toHaveAttribute("href", "/bekleyen-kayitlar?job=j1");
    expect(listHeldRows).toHaveBeenCalledWith("j1");
  });

  it("says nothing when no row waits", async () => {
    listHeldRows.mockResolvedValue([]);
    renderWithQuery(<Page />);
    await waitFor(() => expect(listHeldRows).toHaveBeenCalled());
    expect(screen.queryByText(EKSIK)).not.toBeInTheDocument();
  });
});

it("/reports in focus mode: the exports cover the company, so every waiting row counts", async () => {
  org.focus = true;
  renderWithQuery(<ReportsPage />);
  expect(await screen.findByRole("note")).toHaveTextContent(EKSIK);
  expect(screen.getByRole("link", { name: "1 kayıt incelemenizi bekliyor" })).toHaveAttribute("href", "/bekleyen-kayitlar");
});
