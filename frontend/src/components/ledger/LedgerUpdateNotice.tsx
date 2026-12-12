"use client";

import { Loader2, TriangleAlert } from "lucide-react";
import { useI18n } from "@/hooks/useI18n";

/** "guncelleniyor": an upload's rows are still being written to the ledger; "takildi": owed but stuck (failed or lost). */
export type LedgerUpdate = string | null | undefined;

/**
 * Said wherever a figure reads the ledger, while the ledger does not yet hold what the last upload brought.
 * Without it the page would read "no balance" or "not enough history" for a company whose rows are seconds away.
 * A stuck update is not "updating": it says it is taking too long, so nobody waits for ever.
 */
export function LedgerUpdateNotice({ state }: Readonly<{ state: LedgerUpdate }>) {
  const { t } = useI18n();
  if (state !== "guncelleniyor" && state !== "takildi") return null;
  const copy = t.ledgerUpdate;
  const stuck = state === "takildi";
  const Icon = stuck ? TriangleAlert : Loader2;
  return (
    <section
      role={stuck ? "alert" : "status"}
      aria-live="polite"
      data-testid="ledger-update-notice"
      className="flex items-start gap-3 rounded-xl border border-border bg-card p-4"
    >
      <Icon className={stuck ? "mt-0.5 h-4 w-4 text-destructive" : "mt-0.5 h-4 w-4 animate-spin text-muted-foreground"} aria-hidden="true" />
      <div className="space-y-1">
        <p className="m-0 text-sm font-semibold">{stuck ? copy.stalled : copy.updating}</p>
        <p className="m-0 text-xs text-muted-foreground">{stuck ? copy.stalledBody : copy.updatingBody}</p>
      </div>
    </section>
  );
}
