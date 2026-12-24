"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { getJobStatus } from "@/lib/api/cfo";
import type { AnalysisJob } from "@/types";
import { IngestCounts } from "@/components/held-rows/IngestCounts";
import { LedgerUpdateNotice } from "@/components/ledger/LedgerUpdateNotice";
import { useI18n } from "@/hooks/useI18n";

const EVERY_MS = 2000;
const GIVE_UP_AFTER = 45; // polls (about 90 seconds); the Belgeler list below keeps the real status after that

/**
 * The result card of one upload, on the screen the upload was made on: "N satır okundu: X toplamlara girdi, Y onayınızı
 * bekliyor". It reads the same ingest summary as the pending-rows screen (`/bekleyen-kayitlar?job=`), polled until the
 * rows were read and the ledger holds them, so a person never has to know that address to see where their rows went.
 */
export function UploadResult({ jobId, onSettled }: Readonly<{ jobId: string; onSettled?: () => void }>) {
  const { t } = useI18n();
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [gaveUp, setGaveUp] = useState(false);

  useEffect(() => {
    let alive = true;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      let done = false;
      try {
        const next = await getJobStatus(jobId);
        if (!alive) return;
        setJob(next);
        // A run that ended without row counts (failed, or finished with none to show) is as final as one with them:
        // the card says so instead of "Dosya okunuyor" for ever.
        done = (Boolean(next.ingest) && next.ledger_pending !== true) || next.status === "failed"
          || (next.status === "completed" && !next.ingest && next.ledger_pending !== true);
      } catch {
        // A failed read is tried again; the card says nothing it does not know.
      }
      tries += 1;
      if (done || !alive) return;
      if (tries >= GIVE_UP_AFTER) {
        setGaveUp(true);
        return;
      }
      timer = setTimeout(() => void tick(), EVERY_MS);
    };
    void tick();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [jobId]);

  const ingest = job?.ingest;
  const copy = t.baglan;
  const ended = job?.status === "failed" ? copy.resultFailed : job?.status === "completed" && !ingest && job.ledger_pending !== true ? copy.resultNoCounts : null;
  // The card has its answer (counts, or that there are none): what was said while it was being read is superseded.
  const settled = Boolean(ingest && job?.ledger_pending !== true) || Boolean(ended);
  const notify = useRef(onSettled);
  notify.current = onSettled;
  useEffect(() => {
    if (settled) notify.current?.();
  }, [settled]);
  const waiting = (ingest?.held ?? 0) > 0 || ingest?.totals?.state === "awaiting_approval";
  return (
    <div className="mt-2 space-y-2 border-t border-border pt-2" data-testid="upload-result">
      {ingest ? <IngestCounts ingest={ingest} /> : ended ? <p className="m-0 text-xs text-muted-foreground" data-testid="upload-result-ended">{ended}</p> : !gaveUp && <p className="m-0 text-xs text-muted-foreground">{copy.resultReading}</p>}
      <LedgerUpdateNotice state={job?.ledger_pending ? "guncelleniyor" : job?.ledger_stalled ? "takildi" : null} />
      {waiting && (
        <Link href={`/bekleyen-kayitlar?job=${jobId}`} className="inline-flex min-h-[44px] items-center text-xs font-medium text-primary underline-offset-4 hover:underline">
          {copy.resultHeldLink}
        </Link>
      )}
      {/* The account question is answered on the approvals screen, not among the pending rows. */}
      {(ingest?.totals?.held_duplicates ?? 0) > 0 && (
        <Link href="/onay" className="inline-flex min-h-[44px] items-center text-xs font-medium text-primary underline-offset-4 hover:underline">
          {copy.resultQuestionLink}
        </Link>
      )}
    </div>
  );
}
