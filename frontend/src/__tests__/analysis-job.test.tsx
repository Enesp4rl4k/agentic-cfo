/**
 * The result pages follow the newest analysis when the address names none. They said "no data, upload a file"
 * to someone whose statement had been analysed minutes before, because only `?job=` told them which analysis.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, renderHook, screen } from "@testing-library/react";

const { state } = vi.hoisted(() => ({
  state: { search: "", jobs: [] as unknown[], loading: false, asked: [] as (string | null)[], jobStatus: "" },
}));

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(state.search) }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: state.jobs, isLoading: state.loading }),
  useDashboard: (id: string | null) => {
    state.asked.push(id);
    return { data: undefined, isLoading: false, running: false, job: state.jobStatus ? { status: state.jobStatus } : undefined, ledgerPending: false, ledgerStalled: false };
  },
}));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn().mockResolvedValue({ data: { data: null } }), post: vi.fn() } }));
vi.mock("@/components/held-rows/HeldRowsLink", () => ({ HeldRowsLink: () => null }));
vi.mock("recharts", () => ({}));

import { useAnalysisJob } from "@/hooks/useAnalysisJob";
import PnLPage from "@/app/(dashboard)/pnl/page";

const job = (id: string, status: string, over: Record<string, unknown> = {}) => ({ job_id: id, status, filename: `${id}.csv`, ...over });

beforeEach(() => {
  state.search = "";
  state.jobs = [];
  state.loading = false;
  state.asked = [];
  state.jobStatus = "";
});

describe("useAnalysisJob", () => {
  it("takes the analysis the address names", () => {
    state.search = "job=from-address";
    state.jobs = [job("newer", "completed")];
    expect(renderHook(() => useAnalysisJob()).result.current).toEqual({ jobId: "from-address", loading: false });
  });

  it("takes the newest finished analysis when the address names none", () => {
    state.jobs = [job("running", "analyzing"), job("done-new", "completed"), job("done-old", "completed")];
    expect(renderHook(() => useAnalysisJob()).result.current.jobId).toBe("done-new");
  });

  it("falls back to the newest one still on its way, so the page can say it is running", () => {
    state.jobs = [job("failed", "failed"), job("waiting", "awaiting_review")];
    expect(renderHook(() => useAnalysisJob()).result.current.jobId).toBe("waiting");
  });

  it("skips files nothing could be read from and failed runs", () => {
    state.jobs = [job("unreadable", "completed", { unreadable: true }), job("failed", "failed")];
    expect(renderHook(() => useAnalysisJob()).result.current.jobId).toBeNull();
  });

  it("is null with no analysis at all, and says it is still looking while the list loads", () => {
    state.loading = true;
    expect(renderHook(() => useAnalysisJob()).result.current).toEqual({ jobId: null, loading: true });
  });
});

describe("the P&L page without ?job=", () => {
  it("opens the newest finished analysis instead of asking for an upload", () => {
    state.jobs = [job("done-new", "completed")];
    render(<PnLPage />);
    expect(state.asked).toContain("done-new");
  });

  it("asks for an upload only when there truly is no analysis", () => {
    render(<PnLPage />);
    expect(screen.getByText("Gelir tablosu verisi yok")).toBeInTheDocument();
  });

  it("does not claim there is no data while the analyses are still being listed", () => {
    state.loading = true;
    render(<PnLPage />);
    expect(screen.getByText("Son analiz açılıyor…")).toBeInTheDocument();
    expect(screen.queryByText("Gelir tablosu verisi yok")).toBeNull();
  });

  it("says a finished analysis has nothing for this page, instead of asking again for the upload", () => {
    state.jobs = [job("done-new", "completed")];
    state.jobStatus = "completed";
    render(<PnLPage />);
    expect(screen.getByTestId("no-result-for-job")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nakit radarına git" })).toHaveAttribute("href", "/nakit-radari");
    expect(screen.queryByText("Gelir tablosu verisi yok")).toBeNull();
  });
});
