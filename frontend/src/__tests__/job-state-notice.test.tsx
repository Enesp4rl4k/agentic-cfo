/**
 * A run that failed, or that takes longer than usual, is said so on /cfo, /cashflow, /forecast and /pnl,
 * with a way forward. It used to read "no data, upload a file" (or an endless skeleton) on the first three.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

const { cfo, param } = vi.hoisted(() => ({
  cfo: { getJobStatus: vi.fn(), getDashboard: vi.fn(), startAnalysis: vi.fn() },
  param: { job: "job-1" },
}));
vi.mock("@/lib/api/cfo", async () => ({ ...(await vi.importActual<object>("@/lib/api/cfo")), ...cfo }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(`job=${param.job}`),
  usePathname: () => "/cfo",
  useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => param.job, useContextRefused: () => false }));
vi.mock("@/lib/api/heldRows", () => ({ listHeldRows: async () => [] }));

import CFOPage from "@/app/(dashboard)/cfo/page";
import CashflowPage from "@/app/(dashboard)/cashflow/page";
import ForecastPage from "@/app/(dashboard)/forecast/page";
import PnLPage from "@/app/(dashboard)/pnl/page";
import { SLOW_RUN_MS, isSlowRun, runningMinutes } from "@/components/job-state/JobStateNotice";
import { getMessages } from "@/lib/i18n";

const held = getMessages("tr").heldAnalysis.pnl;
const state = getMessages("tr").jobState;
const job = (status: string, over: Record<string, unknown> = {}) => ({
  job_id: "job-1", status, filename: "f.csv", awaiting_review: false, min_confidence: null, logs: [],
  error: "Traceback (most recent call last): KeyError", created_at: new Date().toISOString(), ...over,
});

beforeEach(() => {
  vi.clearAllMocks();
  param.job = "job-1";
  cfo.startAnalysis.mockResolvedValue(undefined);
});

describe.each([
  ["/cfo", CFOPage],
  ["/cashflow", CashflowPage],
  ["/forecast", ForecastPage],
  ["/pnl", PnLPage],
])("%s with a failed analysis", (_name, Page) => {
  it("says it failed (not 'no data'), never shows the raw error, and offers retry and another file", async () => {
    cfo.getJobStatus.mockResolvedValue(job("failed"));
    cfo.getDashboard.mockRejectedValue(new Error("404"));
    renderWithQuery(<Page />);
    expect(await screen.findByText(held.failedTitle)).toBeInTheDocument();
    expect(screen.getByText(state.failedBody)).toBeInTheDocument();
    expect(screen.queryByText(/Traceback|KeyError/)).toBeNull();
    expect(screen.getByRole("link", { name: state.uploadOther })).toHaveAttribute("href", "/upload");
    expect(cfo.getDashboard).not.toHaveBeenCalled(); // a failed run has no dashboard: not asked for
    fireEvent.click(screen.getByRole("button", { name: state.retry }));
    await waitFor(() => expect(cfo.startAnalysis).toHaveBeenCalledWith("job-1"));
  });

  it("says why a retry did not start", async () => {
    cfo.getJobStatus.mockResolvedValue(job("failed"));
    cfo.startAnalysis.mockRejectedValue(Object.assign(new Error("Bu analiz şu anda yeniden çalıştırılamaz."), { status: 409 }));
    renderWithQuery(<Page />);
    fireEvent.click(await screen.findByRole("button", { name: state.retry }));
    expect(await screen.findByText(/Bu analiz şu anda yeniden çalıştırılamaz/)).toBeInTheDocument();
  });
});

describe.each([
  ["/cfo", CFOPage],
  ["/cashflow", CashflowPage],
  ["/forecast", ForecastPage],
  ["/pnl", PnLPage],
])("%s with a run still going", (_name, Page) => {
  it("shows the plain running message for a fresh run", async () => {
    param.job = "job-fresh"; // a run restarted from this browser keeps its own clock, so each case has its own job
    cfo.getJobStatus.mockResolvedValue(job("analyzing"));
    renderWithQuery(<Page />);
    expect(await screen.findByText(held.runningTitle)).toBeInTheDocument();
    expect(screen.queryByText(state.slowTitle)).toBeNull();
  });

  it("says honestly that it is slow after the threshold, and keeps waiting", async () => {
    param.job = "job-slow";
    cfo.getJobStatus.mockResolvedValue(job("analyzing", { created_at: new Date(Date.now() - 7 * 60_000).toISOString() }));
    renderWithQuery(<Page />);
    expect(await screen.findByText(state.slowTitle)).toBeInTheDocument();
    expect(screen.getByText(state.slowBody.replace("{minutes}", "7"))).toBeInTheDocument();
    expect(screen.getByText(state.slowHint)).toBeInTheDocument();
    expect(cfo.getDashboard).not.toHaveBeenCalled();
  });
});

describe("slow-run threshold", () => {
  const now = Date.parse("2026-12-13T12:00:00Z");
  const created = (msAgo: number) => ({ created_at: new Date(now - msAgo).toISOString() });
  it("is 3 minutes", () => {
    expect(SLOW_RUN_MS).toBe(180_000);
    expect(isSlowRun(created(2 * 60_000 + 59_000), null, now)).toBe(false);
    expect(isSlowRun(created(3 * 60_000), null, now)).toBe(true);
    expect(runningMinutes(created(7 * 60_000 + 5_000), null, now)).toBe(7);
  });
  it("is not slow when the start is unknown", () => {
    expect(isSlowRun(undefined, null, now)).toBe(false);
  });
});
