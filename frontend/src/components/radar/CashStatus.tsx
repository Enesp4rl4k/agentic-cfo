"use client";

import { formatDateRange, proseDates } from "@/lib/format-date";
import { Card } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { useI18n } from "@/hooks/useI18n";
import type { CashRadar } from "@/lib/api/ledger";
import { RunwayCard } from "@/components/radar/RunwayCard";
import Link from "next/link";
import { formatDay, formatDayYear, StaleBalanceNotice } from "@/components/radar/basis";
import { isStaleVerdict } from "@/lib/radar-verdict";
import { missingPhrase } from "@/components/radar/RadarAnswer";
import { chequeClearText, chequeGapNote } from "@/components/radar/chequeRoute";

type Copy = ReturnType<typeof useI18n>["t"]["cashRadar"];
type Fmt = (value: number) => string;

/** The cash status blocks of the radar: the proven balance (or its absence), the runway, the first gap. Shared by /nakit-radari and /bu-hafta. */
export function StartingCash({ radar, copy, fmt, locale }: { radar: CashRadar; copy: Copy; fmt: Fmt; locale: string }) {
  if (radar.starting_cash_cents === null) {
    return (
      <Card className="space-y-1 p-4">
        <p className="text-sm font-semibold">{copy.unknownCash}</p>
        <p className="text-xs text-muted-foreground">{copy.unknownCashBody}</p>
      </Card>
    );
  }
  const opening = radar.opening_cash;
  const stale = isStaleVerdict(radar);
  return (
    <div className="space-y-2">
      <Card className="p-4">
        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">{stale ? copy.lastKnownBalance : copy.startingCash}</dt>
            <dd className="text-lg font-semibold tabular-nums">{fmt(radar.starting_cash_cents / 100)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">{copy.asOf}</dt>
            <dd className="font-medium">{opening ? statementLabel(opening, stale, copy, locale) : formatDayYear(radar.starting_cash_as_of ?? "", locale)}</dd>
          </div>
        </dl>
      </Card>
      {stale && opening && <StaleBalanceNotice asOf={opening.as_of} ageDays={opening.age_days} locale={locale} />}
      <LeftOutAccounts radar={radar} copy={copy} fmt={fmt} locale={locale} />
    </div>
  );
}

/** What exactly the starting cash adds up: "1 hesap, 15 Aralık ekstresi"; when the balance is too old, only its date and age. */
function statementLabel(opening: NonNullable<CashRadar["opening_cash"]>, stale: boolean, copy: Copy, locale: string): string {
  if (stale) return copy.lastKnownAsOf.replace("{date}", formatDayYear(opening.as_of, locale)).replace("{days}", String(opening.age_days));
  return copy.cashAsOfAccounts.replace("{n}", String(Math.max(1, opening.accounts?.length ?? 1))).replace("{date}", formatDay(opening.as_of, locale));
}

/**
 * Accounts whose last statement is too old against the freshest one: listed apart with their own date and balance,
 * NOT in the starting cash above. The only way back in is a current statement (no confirm button: none exists).
 */
export function LeftOutAccounts({ radar, copy, fmt, locale }: { radar: CashRadar; copy: Copy; fmt: Fmt; locale: string }) {
  const left = radar.opening_cash?.left_out ?? [];
  if (left.length === 0) return null;
  return (
    <ul className="m-0 list-none space-y-2 p-0" data-testid="left-out-accounts">
      {left.map((a) => (
        <li key={`${a.job_id}-${a.as_of}`}>
          <Alert variant="warning">
            <AlertDescription>
          {copy.leftOutLine
            .replace("{account}", a.name ?? copy.leftOutUnnamed)
            .replace("{date}", formatDayYear(a.as_of, locale))
            .replace("{days}", String(a.age_days))
            .replace("{amount}", fmt(a.balance_cents / 100))}{" "}
          <Link href="/baglan" className="inline-flex min-h-[44px] items-center font-medium text-primary underline underline-offset-4">
            {copy.leftOutUpload}
          </Link>
            </AlertDescription>
          </Alert>
        </li>
      ))}
    </ul>
  );
}

export function Runway({
  radar, copy, locale, foldLong = false,
}: { radar: CashRadar; copy: Copy; locale: string; foldLong?: boolean }) {
  const runway = radar.runway;
  if (!runway) return null;
  // The server decides (`radar_verdict.balance_figures`); a payload that still carries a runway figure beside a stale
  // verdict is not shown: a runway from a balance of a past day is unknown, whoever computed it.
  const stale = isStaleVerdict(radar);
  const ageDays = radar.opening_cash?.age_days ?? runway.age_days ?? 0;
  return (
    <RunwayCard
      status={stale ? "stale_balance" : runway.status}
      level={stale ? null : (runway.level ?? null)}
      basis={stale ? null : (runway.basis ?? null)}
      months={stale ? null : (runway.runway_months ?? null)}
      text={stale && runway.status !== "stale_balance" ? copy.runwayStaleText.replace("{n}", String(ageDays)) : runway.message}
      attention={stale ? false : runway.attention}
      cashGone={stale ? false : runway.cash_gone}
      uploadHref={runway.stale || stale ? runway.upload_path : null}
      methodNote={stale ? null : (runway.method_note ?? null)}
      gapNote={stale ? null : (runway.gap_note ?? null)}
      foldLong={foldLong}
      copy={copy}
      locale={locale}
    />
  );
}

/** What the radar's inflows are (server `inflow_scope`), with the count and total behind it; said wherever a gap is. */
export function InflowScopeNote({ radar }: Readonly<{ radar: CashRadar }>) {
  const scope = radar.inflow_scope;
  if (!scope) return null;
  return (
    <div className="space-y-0.5 text-xs text-muted-foreground" data-testid="inflow-scope">
      {scope.no_receivables && <p className="m-0 font-medium text-foreground">{scope.no_receivables}</p>}
      <p className="m-0">{scope.statement}</p>
      <p className="m-0 tabular-nums">{scope.included_line}</p>
      {scope.cheque_line && <p className="m-0" data-testid="cheque-scope">{scope.cheque_line}</p>}
      {scope.overdue_line && <p className="m-0">{scope.overdue_line}</p>}
    </div>
  );
}

/** "No gap" in the words its evidence allows: a route built from the statement alone says so (see `RadarAnswer`). */
function noGapText(radar: CashRadar, copy: Copy): string {
  const onCheque = chequeClearText(radar, copy, radar.verdict?.evidence === "partial" ? missingPhrase(radar, copy) : "");
  if (onCheque) return onCheque;
  const scoped = (radar.opening_cash?.left_out?.length ?? 0) > 0;
  if (radar.verdict?.evidence === "entered") return scoped ? copy.noGapScoped : copy.noGap;
  if (radar.verdict?.evidence === "partial") {
    return (scoped ? copy.noGapPartialScoped : copy.noGapPartial).replace("{missing}", missingPhrase(radar, copy));
  }
  return scoped ? copy.noGapHistoryScoped : copy.noGapHistory;
}

export function Shortfall({ radar, copy, fmt, locale }: { radar: CashRadar; copy: Copy; fmt: Fmt; locale: string }) {
  const gap = radar.shortfall;
  // A route from a balance that is too old is no verdict: neither a gap nor the absence of one is said.
  if (isStaleVerdict(radar)) return null;
  if (gap === null) {
    // No gap is only a claim when a balance was proven.
    return radar.starting_cash_cents === null ? null : (
      <p className="text-sm text-muted-foreground">
        {noGapText(radar, copy)}
      </p>
    );
  }
  return (
    <Card className="space-y-3 border-destructive/40 p-4" role="alert">
      <p className="text-sm font-semibold text-destructive">{radar.inflow_scope?.none_recorded ? copy.gapTitleKnownOnly : copy.gapTitle}</p>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-xs text-muted-foreground">{copy.gapWeek}</dt>
          <dd className="font-medium tabular-nums">{gap.week} ({formatDateRange(gap.week_start, gap.week_end, locale)})</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">{copy.gapLowest}</dt>
          <dd className="font-medium tabular-nums">{fmt(-gap.shortfall_cents / 100)}</dd>
        </div>
      </dl>
      <p className="text-sm">{gap.driver}</p>
      {chequeGapNote(radar, copy, fmt) && <p className="text-sm" data-testid="cheque-gap-note">{chequeGapNote(radar, copy, fmt).trim()}</p>}
      <InflowScopeNote radar={radar} />
      <div>
        <p className="text-xs font-medium text-muted-foreground">{copy.gapActions}</p>
        <ul className="mt-1 space-y-2">
          {gap.actions.map((action) => (
            <li key={action.type} className="text-sm">
              <p className="font-medium">{proseDates(action.title, locale)}</p>
              <p className="text-xs text-muted-foreground">{proseDates(action.detail, locale)}</p>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}
