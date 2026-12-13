"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { startAnalysis } from "@/lib/api/cfo";

/** When each job was last restarted from this browser: a restarted run's clock starts then, not at its upload. */
const restartedAt = new Map<string, number>();
export const lastRestartOf = (jobId: string | null | undefined): number | null =>
  (jobId ? restartedAt.get(jobId) : undefined) ?? null;

/**
 * Run a failed analysis again from its stored file (`POST /analyze/{id}` accepts "failed").
 * The job's status is read again at once, so the page leaves "failed" without waiting for a poll.
 */
export function useRetryAnalysis(jobId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => startAnalysis(jobId!),
    onSuccess: async () => {
      if (jobId) restartedAt.set(jobId, Date.now());
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["job", jobId] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard", jobId] }),
        queryClient.invalidateQueries({ queryKey: ["jobs"] }),
      ]);
    },
  });
}
