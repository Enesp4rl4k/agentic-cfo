/** The upload whose reports are shown: the one chosen, else the one in the link, else the newest finished one. */
export function pickReportJob(
  jobs: { job_id: string; status: string; created_at: string }[] | undefined,
  chosen: string | null,
  linked: string | null,
): string | null {
  if (chosen) return chosen;
  if (linked) return linked;
  const finished = (jobs ?? []).filter((j) => j.status === "completed");
  finished.sort((a, b) => b.created_at.localeCompare(a.created_at));
  return finished[0]?.job_id ?? null;
}
