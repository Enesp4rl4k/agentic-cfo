/**
 * "Raporlar" opens on the company's newest finished analysis without an id in the address, offers the
 * others in a selector, never says "job kimliği", and an empty company gets an empty state with the way
 * forward, not an error.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { pickReportJob } from "@/lib/reports-job";

const { jobsBox, search, reportsFor } = vi.hoisted(() => ({
  jobsBox: { current: { data: undefined as unknown, isLoading: false, isError: false } },
  search: { value: "" },
  reportsFor: vi.fn(),
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(search.value) }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => jobsBox.current,
  useReports: (id: string | null) => {
    reportsFor(id);
    return id ? { data: [{ id: `r-${id}`, job_id: id, report_type: "full", report_format: "json", has_file: false, created_at: "2026-11-25T10:00:00Z" }], isLoading: false, isError: false } : { data: undefined, isLoading: false, isError: false };
  },
}));
vi.mock("@/lib/api/cfo", () => ({ downloadReport: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ fetchWithAuth: vi.fn() }));
vi.mock("@/components/held-rows/HeldRowsLink", () => ({ HeldRowsLink: () => null }));
vi.mock("@/components/radar/ForecastScorecard", () => ({ ForecastScorecard: () => <div>karne</div> }));
vi.mock("@/components/brand-app/PageHead", () => ({ PageHead: () => null }));
vi.mock("@/components/brand-app/OodaFooter", () => ({ OodaFooter: () => null }));

import ReportsPage from "@/app/(dashboard)/reports/page";

const job = (id: string, status: string, created: string, filename = `${id}.csv`) => ({ job_id: id, status, created_at: created, completed_at: null, filename });

beforeEach(() => {
  reportsFor.mockClear();
  search.value = "";
  jobsBox.current = { data: undefined, isLoading: false, isError: false };
});

describe("pickReportJob", () => {
  const jobs = [job("old", "completed", "2026-11-01"), job("new", "completed", "2026-11-20"), job("run", "analyzing", "2026-11-21")];
  it("takes the choice, then the link, then the newest finished one", () => {
    expect(pickReportJob(jobs, "old", "new")).toBe("old");
    expect(pickReportJob(jobs, null, "old")).toBe("old");
    expect(pickReportJob(jobs, null, null)).toBe("new");
    expect(pickReportJob([], null, null)).toBeNull();
    expect(pickReportJob(undefined, null, null)).toBeNull();
  });
});

describe("Raporlar page: the time of a report", () => {
  it("is the company's clock with its zone, the same as the file says (not UTC shown as local)", () => {
    jobsBox.current = { data: [job("a", "completed", "2026-11-20", "ekstre.csv")], isLoading: false, isError: false };
    render(<ReportsPage />);
    // the mock report was made at 2026-11-25T10:00:00Z = 13:00 in Istanbul
    expect(screen.getByText("25 Kasım 2026 13:00 (GMT+3)")).toBeInTheDocument();
  });
});

describe("Raporlar page", () => {
  it("opens on the newest finished analysis with no id in the address, and lets the person pick another", () => {
    jobsBox.current = { data: [job("a", "completed", "2026-11-01", "ekstre.csv"), job("b", "completed", "2026-11-20", "faturalar.csv")], isLoading: false, isError: false };
    render(<ReportsPage />);
    expect(reportsFor).toHaveBeenLastCalledWith("b");
    const select = screen.getByRole("combobox") as HTMLSelectElement;
    expect(select.value).toBe("b");
    fireEvent.change(select, { target: { value: "a" } });
    expect(reportsFor).toHaveBeenLastCalledWith("a");
    expect(document.body.textContent).not.toMatch(/job kimli|kimliğiyle/i);
  });

  it("a company with no finished analysis gets an empty state with the upload link, not an alert", () => {
    jobsBox.current = { data: [job("p", "analyzing", "2026-11-20")], isLoading: false, isError: false };
    render(<ReportsPage />);
    expect(screen.getByText("Henüz rapor yok")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Belge yükle" })).toHaveAttribute("href", "/baglan");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(document.body.textContent).not.toMatch(/job kimli|kimliğiyle/i);
  });

  it("an address with ?job= still opens that analysis", () => {
    search.value = "job=zzz";
    jobsBox.current = { data: [job("b", "completed", "2026-11-20")], isLoading: false, isError: false };
    render(<ReportsPage />);
    expect(reportsFor).toHaveBeenLastCalledWith("zzz");
  });
});
