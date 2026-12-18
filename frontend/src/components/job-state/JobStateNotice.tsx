"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { SailMark } from "@/components/brand-landing/SailMark";
import { UnreadableNotice } from "@/components/held-analyses/UnreadableNotice";
import { useI18n } from "@/hooks/useI18n";
import { lastRestartOf, useRetryAnalysis } from "@/hooks/useRetryAnalysis";
import type { AnalysisJob } from "@/types";

/**
 * After this long a run is "longer than usual". The worker stops a job at 10 minutes and the server marks a
 * lost one failed after about 25; a normal analysis ends in a few minutes, so 3 minutes is where a person
 * waiting deserves to be told. The page keeps polling past it: only the server decides a job has failed.
 */
export const SLOW_RUN_MS = 3 * 60_000;

/** Whole minutes a run has been going, from its upload (or from the last restart made here). */
export function runningMinutes(job: Pick<AnalysisJob, "created_at"> | undefined, jobId: string | null, now: number): number {
  const created = job?.created_at ? Date.parse(job.created_at) : Number.NaN;
  const start = Math.max(Number.isNaN(created) ? now : created, lastRestartOf(jobId) ?? 0);
  return Math.max(0, Math.floor((now - start) / 60_000));
}

export function isSlowRun(job: Pick<AnalysisJob, "created_at"> | undefined, jobId: string | null, now: number): boolean {
  return runningMinutes(job, jobId, now) * 60_000 >= SLOW_RUN_MS;
}

/** The run is still going: said so, and after SLOW_RUN_MS said honestly that it is slow, with what the person can do. */
export function RunningNotice({ job, jobId }: Readonly<{ job?: AnalysisJob; jobId: string | null }>) {
  const { t } = useI18n();
  const copy = t.heldAnalysis.pnl;
  const state = t.jobState;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 15_000);
    return () => clearInterval(id);
  }, []);
  const slow = isSlowRun(job, jobId, now);
  return (
    <section aria-live="polite" className="m-5 flex items-center gap-4 rounded-xl border border-border bg-card p-5">
      <span className="shrink-0 animate-pulse text-foreground" aria-hidden="true">
        <SailMark size={44} />
      </span>
      <div className="space-y-1">
        <h2 className="tc-display m-0 text-[24px] leading-tight">{slow ? state.slowTitle : copy.runningTitle}</h2>
        <p className="m-0 text-sm text-muted-foreground">
          {slow ? state.slowBody.replace("{minutes}", String(runningMinutes(job, jobId, now))) : copy.runningBody}
        </p>
        {slow && <p className="m-0 text-sm text-muted-foreground">{state.slowHint}</p>}
      </div>
    </section>
  );
}

/** The run ended without results: said plainly, with a way forward (run it again, or upload another file). */
export function FailedNotice({ job, jobId }: Readonly<{ job?: AnalysisJob; jobId: string | null }>) {
  const { t } = useI18n();
  const copy = t.heldAnalysis.pnl;
  const state = t.jobState;
  const retry = useRetryAnalysis(jobId);
  return (
    <div role="alert" className="m-5 space-y-3 rounded-md border border-destructive/30 bg-destructive/5 p-4 text-sm">
      <div className="space-y-1">
        <p className="m-0 font-medium">{copy.failedTitle}</p>
        {job?.unreadable ? <UnreadableNotice unreadable={job.unreadable} /> : <p className="m-0 text-muted-foreground">{state.failedBody}</p>}
      </div>
      {retry.isError && (
        <p className="m-0 text-destructive">{state.retryFailed.replace("{reason}", retry.error instanceof Error ? retry.error.message : "")}</p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        {!job?.unreadable && (
          <button
            type="button"
            onClick={() => retry.mutate()}
            disabled={retry.isPending || !jobId}
            className="inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground disabled:opacity-60"
          >
            <RefreshCw className={retry.isPending ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} aria-hidden="true" />
            {retry.isPending ? state.retrying : state.retry}
          </button>
        )}
        <Link href="/baglan" className="font-medium underline underline-offset-2">
          {state.uploadOther}
        </Link>
      </div>
    </div>
  );
}
