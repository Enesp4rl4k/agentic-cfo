"use client";

import { useSearchParams } from "next/navigation";
import { useJobs } from "@/hooks/useCFO";

/**
 * Which analysis a result page (P&L, transactions, cash flow) is about.
 *
 * The page used to know it only from `?job=` in the address. A person who opened it from the menu from a page that had
 * no `?job=` (the cash radar, the week, the setup page) got "no data, upload a file" although their statement had
 * been analysed minutes ago. The address still decides when it names a job; otherwise it is the newest analysis that
 * finished, else the newest one still on its way (so the page can say it is running or waiting), else none, and only
 * then is "nothing uploaded yet" the truth. A read-only member cannot list analyses (403): there the address decides.
 */
export function useAnalysisJob(): { jobId: string | null; loading: boolean } {
  const fromAddress = useSearchParams()?.get("job") ?? null;
  const jobs = useJobs();
  if (fromAddress) return { jobId: fromAddress, loading: false };
  const usable = (jobs.data ?? []).filter((j) => !j.unreadable && j.status !== "failed");
  const latest = usable.find((j) => j.status === "completed") ?? usable[0] ?? null;
  return { jobId: latest?.job_id ?? null, loading: jobs.isLoading };
}
