"use client";

import { formatDateRange, proseDates } from "@/lib/format-date";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import type { CashRadar } from "@/lib/api/ledger";
import { RunwayCard } from "@/components/radar/RunwayCard";
import { formatDay, StaleBalanceNotice } from "@/components/radar/basis";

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
  return (
    <div className="space-y-2">
      <Card className="p-4">
        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">{copy.startingCash}</dt>
            <dd className="text-lg font-semibold tabular-nums">{fmt(radar.starting_cash_cents / 100)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">{copy.asOf}</dt>
            <dd className="font-medium">
              {opening ? copy.cashAsOf.replace("{date}", formatDay(opening.as_of, locale)) : radar.starting_cash_as_of}
            </dd>
          </div>
        </dl>
      </Card>
      {opening?.stale && <StaleBalanceNotice asOf={opening.as_of} ageDays={opening.age_days} locale={locale} />}
    </div>
  );
}

export function Runway({ radar, copy, locale }: { radar: CashRadar; copy: Copy; locale: string }) {
  const runway = radar.runway;
  if (!runway) return null;
  return (
    <RunwayCard
      status={runway.status}
      level={runway.level ?? null}
      basis={runway.basis ?? null}
      months={runway.runway_months ?? null}
      text={runway.message}
      attention={runway.attention}
      cashGone={runway.cash_gone}
      uploadHref={runway.stale ? runway.upload_path : null}
      methodNote={runway.method_note ?? null}
      gapNote={runway.gap_note ?? null}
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
    </div>
  );
}

export function Shortfall({ radar, copy, fmt, locale }: { radar: CashRadar; copy: Copy; fmt: Fmt; locale: string }) {
  const gap = radar.shortfall;
  if (gap === null) {
    // No gap is only a claim when a balance was proven.
    return radar.starting_cash_cents === null ? null : (
      <p className="text-sm text-muted-foreground">{copy.noGap}</p>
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
