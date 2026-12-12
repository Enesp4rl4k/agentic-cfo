"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { APPROVAL_AFFECTED_KEYS } from "@/hooks/useWaitingCounts";
import {
  getDashboard,
  getJobStatus,
  startAnalysis,
  approveJob,
  listReports,
  uploadFile,
  listJobs,
  listTransactions,
  correctCategory,
  listAnomalies,
  scanAnomalies,
  acknowledgeAnomaly,
  getCommandCenterData,
} from "@/lib/api/cfo";
import { useToast } from "@/components/ui/toast";
import { useI18n } from "@/hooks/useI18n";
import { refetchWhilePending, useRefreshWhenLedgerDone } from "@/hooks/useLedgerRefresh";

/** The run is still working: its dashboard does not exist yet, and asking for it only caches "no data". */
export const isRunning = (status: string | undefined) =>
  status === "pending" || status === "ingesting" || status === "analyzing";

/**
 * A run's dashboard. While the run is going it is not asked for (it would answer "none" and keep
 * that for the page's lifetime); the run's own status is polled instead, and the dashboard is read the
 * moment the run stops. `isLoading` stays true until then, so a page shows its loading state, not "no data".
 */
export function useDashboard(jobId: string | null) {
  const job = useJobStatus(jobId);
  const running = isRunning(job.data?.status);
  const statusKnown = job.isSuccess || job.isError;
  const dashboard = useQuery({
    queryKey: ["dashboard", jobId],
    queryFn: () => getDashboard(jobId!),
    enabled: !!jobId && statusKnown && !running,
    staleTime: 30_000,
    retry: 2,
  });
  return {
    ...dashboard,
    isLoading: dashboard.isLoading || (!!jobId && !statusKnown) || running,
    running,
    job: job.data,
    /** The run reads "completed" but its rows are not in the ledger yet (a missing field is false). */
    ledgerPending: job.data?.ledger_pending === true,
    ledgerStalled: job.data?.ledger_stalled === true,
  };
}

export function useJobStatus(jobId: string | null, enabled = true) {
  const query = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => getJobStatus(jobId!),
    enabled: !!jobId && enabled,
    // "completed" is not the end: the ledger is written some seconds later (`ledger_pending`).
    refetchInterval: (q) =>
      isRunning(q.state.data?.status) ? 2_000 : refetchWhilePending(q.state.data?.ledger_pending === true),
  });
  // Once the ledger write is done, everything that read the ledger meanwhile is read again.
  useRefreshWhenLedgerDone(query.data?.ledger_pending === true);
  return query;
}

export function useStartAnalysis() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: startAnalysis,
    onSuccess: (_data, jobId) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      // dashboard will pick up the new job via SSE stream
      queryClient.invalidateQueries({ queryKey: ["dashboard", jobId] });
    },
  });
}

export function useApproveJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: approveJob,
    onSuccess: (_data, jobId) => {
      // After approval, invalidate dashboard so it refetches when SSE signals done
      queryClient.invalidateQueries({ queryKey: ["dashboard", jobId] });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      // The held list, its counts, the radar and the company view change with an approval too.
      for (const key of APPROVAL_AFFECTED_KEYS) queryClient.invalidateQueries({ queryKey: [...key] });
    },
  });
}

export function useReports(jobId: string | null) {
  return useQuery({
    queryKey: ["reports", jobId],
    queryFn: () => listReports(jobId!),
    enabled: !!jobId,
  });
}

/**
 * Upload hook — uploads file and immediately starts analysis.
 * Returns the job_id so callers can redirect to /?job={job_id}.
 *
 * onJobReady: optional callback that fires with the job_id once analysis
 * has been enqueued. Use this for navigation instead of navigating in onSuccess
 * to keep the hook composable.
 */
export function useUpload(onJobReady?: (jobId: string) => void) {
  const queryClient = useQueryClient();
  const startMutation = useMutation({ mutationFn: startAnalysis });

  return useMutation({
    mutationFn: uploadFile,
    onSuccess: async (data) => {
      const jobId = data.job_id;
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      try {
        // Auto-start analysis immediately after upload
        await startMutation.mutateAsync(jobId);
        onJobReady?.(jobId);
      } catch {
        // startAnalysis may fail if job was already auto-started by validateAndUpload
        // In that case, still fire the callback so navigation happens
        onJobReady?.(jobId);
      }
    },
  });
}

/** Recent jobs list — used by sidebar history */
export function useJobs() {
  return useQuery({
    queryKey: ["jobs"],
    queryFn: listJobs,
    staleTime: 10_000,
    refetchOnWindowFocus: true,
  });
}

/** Paginated transactions for a job */
export function useTransactions(
  jobId: string | null,
  limit = 100,
  offset = 0
) {
  return useQuery({
    queryKey: ["transactions", jobId, limit, offset],
    queryFn: () => listTransactions(jobId!, limit, offset),
    enabled: !!jobId,
    staleTime: 60_000,
  });
}

/** Correct a transaction's category — invalidates transactions + dashboard */
export function useCorrectCategory(jobId: string | null) {
  const queryClient = useQueryClient();
  const { success, error: toastError } = useToast();
  const { t } = useI18n();
  return useMutation({
    mutationFn: ({
      transactionId,
      category,
      applyAlways,
    }: {
      transactionId: string;
      category: string;
      applyAlways?: boolean;
    }) => correctCategory(transactionId, category, applyAlways),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["transactions", jobId] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", jobId] });
      success(
        t.categoryEditor.updated,
        vars.applyAlways ? t.categoryEditor.savedAsRule : undefined,
        "category-updated-toast"
      );
    },
    onError: (err: Error) => {
      toastError(t.categoryEditor.updateFailed, err.message, "category-update-failed-toast");
    },
  });
}

/** List anomalies for a job */
export function useAnomalies(jobId: string | null, severity?: string) {
  return useQuery({
    queryKey: ["anomalies", jobId, severity],
    queryFn: () => listAnomalies(jobId!, severity),
    enabled: !!jobId,
    staleTime: 60_000,
  });
}

/** Trigger a fresh anomaly scan for a completed job */
export function useScanAnomalies(jobId: string | null) {
  const queryClient = useQueryClient();
  const { success, error: toastError } = useToast();
  const { t } = useI18n();
  return useMutation({
    mutationFn: () => scanAnomalies(jobId!),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["anomalies", jobId] });
      success(
        t.scanToast.complete.replace("{n}", String(data.anomalies_found)),
        data.critical > 0 ? t.scanToast.critical.replace("{n}", String(data.critical)) : undefined
      );
    },
    onError: (err: Error) => {
      toastError(t.scanToast.failed, err.message);
    },
  });
}

/** Acknowledge / dismiss an anomaly */
export function useAcknowledgeAnomaly(jobId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ack }: { id: string; ack: boolean }) =>
      acknowledgeAnomaly(id, ack),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["anomalies", jobId] });
    },
  });
}

/**
 * Command Center — fetches CEO pipeline result and maps it to agent health,
 * cross-domain risks and quick wins.
 *
 * Caches for 5 minutes; auto-refetches when the window regains focus.
 * Pass jobId to anchor analysis to a specific uploaded dataset.
 */
export function useCommandCenter(jobId?: string | null) {
  return useQuery({
    queryKey: ["command-center", jobId ?? "global"],
    queryFn: () => getCommandCenterData(jobId),
    staleTime: 5 * 60 * 1000,    // 5 min
    refetchOnWindowFocus: false,  // CEO pipeline is expensive — don't spam
    retry: 1,
  });
}

export interface TopAlert {
  level: "critical" | "error" | "warning" | "info";
  message: string;
  source: string;
  domain: string;
  score: number;
  action: string;
}

/** The company's runway as the cash radar says it (one source), whatever file the page is about. */
export interface CompanyRunway {
  status: string;
  runway_months: number | null;
  level: "critical" | "warning" | null;
  /** The sentence the radar and the briefing use: balance, date and months, or why there is no runway. */
  line: string;
  message: string;
  opening_cash_cents: number | null;
  as_of: string | null;
  currency: string | null;
}

export interface TopAlertsData {
  top_alerts: TopAlert[];
  total_raw: number;
  has_critical: boolean;
  company_runway?: CompanyRunway | null;
}

async function fetchTopAlerts(jobId: string, limit = 3): Promise<TopAlertsData> {
  const res = await apiClient.get<{ data: TopAlertsData; error: null }>(
    `/alerts/top/${jobId}`,
    { params: { limit } }
  );
  return res.data.data;
}

/**
 * Top prioritized alerts for the ActionBar "What should I do now?" widget.
 * Only fetches when a job is completed — does not poll.
 */
export function useTopAlerts(jobId: string | null) {
  return useQuery<TopAlertsData>({
    queryKey: ["alerts-top", jobId],
    queryFn: () => fetchTopAlerts(jobId!),
    enabled: !!jobId,
    staleTime: 60_000,
    retry: 1,
  });
}
