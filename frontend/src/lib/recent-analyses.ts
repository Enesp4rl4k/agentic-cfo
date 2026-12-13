import type { JobSummary } from "@/lib/api/cfo";

/**
 * The analyses the sidebar lists. A file refused before any analysis (nothing could be read from it) is not an
 * analysis: it stays out of the list, except while it is the one open, right after the upload, where it shows
 * once, muted and labelled, so the person can still see what happened to it.
 */
export function recentAnalyses(jobs: JobSummary[] | undefined, openJobId: string | null, limit = 6): JobSummary[] {
  return (jobs ?? []).filter((j) => !j.unreadable || j.job_id === openJobId).slice(0, limit);
}
