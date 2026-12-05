"use client";

import { useI18n } from "@/hooks/useI18n";
import { rangeLabel } from "@/lib/ledgerPeriod";
import type { CoveredPeriod } from "@/types";

/**
 * What period the P&L figures cover. The result is one stored calculation over the whole run, so there is
 * no selector (unlike the ledger card): it says which months its rows fall in, which months inside that
 * range hold no row (missing, not zero), whether the last month is still running, and says so when it
 * cannot tell. The wording of "to date" is the ledger card's own.
 */
export function PnLCoverage({ covered }: { covered: CoveredPeriod | undefined }) {
  const { t, locale } = useI18n();
  const copy = t.pnl.coverage;
  // Absent: this payload did not come from GET /dashboard, so nothing is claimed either way.
  if (!covered) return null;
  if (!covered.start || !covered.end) {
    return (
      <p role="status" data-testid="pnl-coverage" className="mt-1 text-xs text-muted-foreground">
        {copy.unknown}
      </p>
    );
  }
  const empty = covered.months_no_movement ?? 0;
  const missing = covered.span_months - covered.months_with_data - empty;
  const shown =
    rangeLabel(covered.start, covered.end, locale) + (covered.incomplete ? ` (${t.ledger.periodIncomplete})` : "");
  return (
    <div role="status" data-testid="pnl-coverage" className="mt-1 space-y-0.5 text-xs text-muted-foreground">
      <p>{covered.source === "ledger" ? copy.scopeLedger : copy.scopeFile}</p>
      <p className="font-medium text-foreground">{copy.covers.replace("{period}", shown)}</p>
      {covered.months_with_data > 0 && covered.span_months > 1 && (
        <p>
          {copy.monthsWithData
            .replace("{n}", String(covered.months_with_data))
            .replace("{span}", String(covered.span_months))}
          {empty > 0 && ` · ${copy.noMovement.replace("{k}", String(empty))}`}
          {missing > 0 && ` · ${copy.gaps.replace("{missing}", String(missing))}`}
        </p>
      )}
    </div>
  );
}
