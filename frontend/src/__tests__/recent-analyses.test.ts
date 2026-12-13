import { describe, it, expect } from "vitest";
import { recentAnalyses } from "@/lib/recent-analyses";
import type { JobSummary } from "@/lib/api/cfo";

const job = (id: string, extra: Partial<JobSummary> = {}): JobSummary => ({
  job_id: id, status: "completed", filename: `${id}.csv`, created_at: "2026-12-13T10:00:00Z", completed_at: null, ...extra,
});

describe("the sidebar's recent analyses", () => {
  const refused = job("r", { status: "failed", unreadable: true, filename: "toplanti-notlari.csv" });

  it("leaves a file refused before analysis out of the list", () => {
    const list = recentAnalyses([refused, job("a"), { ...refused, job_id: "r2" }, job("b")], null);
    expect(list.map((j) => j.job_id)).toEqual(["a", "b"]);
  });

  it("shows it once while it is the open one, so the upload's outcome stays visible", () => {
    const list = recentAnalyses([refused, job("a"), { ...refused, job_id: "r2" }], "r");
    expect(list.map((j) => j.job_id)).toEqual(["r", "a"]);
  });

  it("keeps a failed analysis that did read the file, and an older backend's rows without the flag", () => {
    const failedRun = job("f", { status: "failed" });
    expect(recentAnalyses([failedRun, job("a")], null).map((j) => j.job_id)).toEqual(["f", "a"]);
  });

  it("fills the six places with real analyses, not refusals", () => {
    const many = [refused, ...Array.from({ length: 8 }, (_, i) => job(`j${i}`))];
    expect(recentAnalyses(many, null)).toHaveLength(6);
    expect(recentAnalyses(undefined, null)).toEqual([]);
  });
});
