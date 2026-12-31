/**
 * Pilot rehearsal 5: "Önizle" answered 404, "JSON İndir" did nothing and the management PDF answered 500. In focus mode
 * the Reports page offers only the pilot's own exports (the weekly summary as a printable page, the decision history) and
 * draws no analysis report card: no preview, no JSON, no download that can fail.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

const org = vi.hoisted(() => ({ focus: true }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({ org: { org_id: "o" }, loading: false, error: null, refresh: () => {}, hasTrPack: true, focusMode: org.focus, sizeProfile: "micro", baseCurrency: "TRY", locale: "tr-TR" }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
const reportsFor = vi.hoisted(() => vi.fn());
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: [{ job_id: "a", status: "completed", created_at: "2026-12-01", completed_at: null, filename: "a.csv" }], isLoading: false, isError: false }),
  useReports: (id: string | null) => {
    reportsFor(id);
    return { data: id ? [{ id: "r", job_id: id, report_type: "full", report_format: "json", has_file: false, created_at: "2026-12-01T10:00:00Z" }] : undefined, isLoading: false, isError: false };
  },
}));
vi.mock("@/lib/api/cfo", () => ({ downloadReport: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ fetchWithAuth: vi.fn() }));
vi.mock("@/components/held-rows/HeldRowsLink", () => ({ HeldRowsLink: () => null }));
vi.mock("@/components/radar/ForecastScorecard", () => ({ ForecastScorecard: () => <div>karne</div> }));
vi.mock("@/components/brand-app/PageHead", () => ({ PageHead: () => null }));
vi.mock("@/components/brand-app/OodaFooter", () => ({ OodaFooter: () => null }));

import ReportsPage from "@/app/(dashboard)/reports/page";

beforeEach(() => { reportsFor.mockClear(); org.focus = true; });

describe("Raporlar in focus mode", () => {
  it("offers the weekly summary page and the decision history, and no preview or JSON download", () => {
    render(<ReportsPage />);
    const box = screen.getByTestId("pilot-exports");
    expect(box.querySelector('a[href="/bu-hafta/yazdir"]')).not.toBeNull();
    expect(box.querySelector('a[href="/kararlar"]')).not.toBeNull();
    expect(screen.queryByText(/Önizle/)).toBeNull();
    expect(screen.queryByText(/JSON/)).toBeNull();
    expect(screen.getByText("karne")).toBeInTheDocument();
  });
  it("does not even ask for the analysis reports", () => {
    render(<ReportsPage />);
    expect(reportsFor.mock.calls.every(([id]) => id === null)).toBe(true);
  });
  it("outside focus mode the analysis report cards are still there", () => {
    org.focus = false;
    render(<ReportsPage />);
    expect(screen.queryByTestId("pilot-exports")).toBeNull();
    expect(reportsFor).toHaveBeenCalledWith("a");
  });
});
