"use client";

import { Star, Target, ShieldCheck, CheckCircle2, Clock, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { useI18n } from "@/hooks/useI18n";
import { useCurrencyFormat } from "@/hooks/useCurrencyFormat";
import type { BriefingAnswerTotals, RadarBacktest } from "@/lib/api/pilot";
import { formatDate } from "@/lib/format-date";
import { formatShare } from "@/lib/format-amount";

// The panels of the operator's pilot page (`app/(dashboard)/pilot/page.tsx`).

// ── Stat card ─────────────────────────────────────────────────────────────────

export function StatCard({ label, value, sub, color = "text-foreground" }: {
  label: string;
  value: string | number;
  sub?: string;
  color?: string;
}) {
  return (
    <div className="rounded-lg border border-border bg-card px-4 py-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className={cn("mt-1 text-xl font-semibold tabular-nums", color)}>{value}</p>
      {sub && <p className="mt-0.5 text-xs text-muted-foreground">{sub}</p>}
    </div>
  );
}

// ── NPS gauge ─────────────────────────────────────────────────────────────────

export function NpsGauge({ score }: { score: number | null }) {
  const { t } = useI18n();
  if (score === null) return <p className="text-sm text-muted-foreground">{t.pilot.noData}</p>;
  const color = score >= 50 ? "text-emerald-400" : score >= 0 ? "text-yellow-400" : "text-destructive";
  return (
    <div className="flex items-end gap-2">
      <span className={cn("text-3xl font-bold tabular-nums", color)}>{score}</span>
      <span className="mb-1 text-xs text-muted-foreground">{t.pilot.npsOutOf}</span>
    </div>
  );
}

// ── Stars display ─────────────────────────────────────────────────────────────

export function StarDisplay({ value }: { value: number | null }) {
  if (!value) return <span className="text-xs text-muted-foreground">—</span>;
  return (
    <span className="flex items-center gap-0.5">
      {[1, 2, 3, 4, 5].map((s) => (
        <Star key={s} className={cn("h-3.5 w-3.5", s <= Math.round(value) ? "fill-amber-400 text-amber-400" : "text-muted-foreground")} />
      ))}
      <span className="ml-1 text-xs tabular-nums text-muted-foreground">{value.toFixed(1)}</span>
    </span>
  );
}

// ── Radar Backtest Section ────────────────────────────────────────────────────

export function RadarBacktestSection({ data }: { data: RadarBacktest }) {
  const { t, locale } = useI18n();
  const fmt = useCurrencyFormat();
  const rb = t.pilot.radarBacktest;

  const tierBadgeColor = {
    HIGH: "bg-emerald-950/30 text-emerald-400 border-emerald-500/30",
    MODERATE: "bg-yellow-950/30 text-yellow-400 border-yellow-500/30",
    LOW: "bg-destructive/10 text-destructive border-destructive/30",
    NO_ACTUAL: "bg-muted text-muted-foreground border-border",
    NO_FORECAST_SNAPSHOT: "bg-muted text-muted-foreground border-border",
    ZERO_ACTUAL: "bg-muted text-muted-foreground border-border",
  }[data.accuracy_tier];

  const tierLabel = {
    HIGH: rb.tierHigh,
    MODERATE: rb.tierModerate,
    LOW: rb.tierLow,
    NO_ACTUAL: rb.tierNoActual,
    NO_FORECAST_SNAPSHOT: rb.tierNoForecastSnapshot,
    ZERO_ACTUAL: rb.tierZeroActual,
  }[data.accuracy_tier];

  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <Target className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold">{rb.heading}</h2>
        </div>
        <span className={cn("rounded border px-2 py-0.5 text-xs font-medium", tierBadgeColor)}>
          {tierLabel}
        </span>
      </div>
      <p className="text-xs text-muted-foreground mb-4">{rb.subheading}</p>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-md border border-border/60 bg-muted/20 p-3">
          <p className="text-xs text-muted-foreground">{rb.projected}</p>
          <p className="mt-1 text-base font-semibold tabular-nums">
            {data.projected_end_balance_cents !== null
              ? fmt(data.projected_end_balance_cents / 100)
              : rb.noForecastSnapshot}
          </p>
        </div>
        <div className="rounded-md border border-border/60 bg-muted/20 p-3">
          <p className="text-xs text-muted-foreground">{rb.actual}</p>
          <p className="mt-1 text-base font-semibold tabular-nums">
            {data.actual_proven_balance_cents !== null
              ? fmt(data.actual_proven_balance_cents / 100)
              : rb.noActual}
            {data.actual_proven_balance_cents !== null && data.actual_proven_balance_as_of
              ? ` · ${formatDate(data.actual_proven_balance_as_of, locale)}`
              : null}
          </p>
        </div>
        <div className="rounded-md border border-border/60 bg-muted/20 p-3">
          <p className="text-xs text-muted-foreground">{rb.variance}</p>
          <p className={cn(
            "mt-1 text-base font-semibold tabular-nums",
            data.variance_cents !== null && data.variance_cents < 0 ? "text-destructive" : "text-foreground"
          )}>
            {data.variance_cents !== null ? fmt(data.variance_cents / 100) : "—"}
          </p>
        </div>
        <div className="rounded-md border border-border/60 bg-muted/20 p-3">
          <p className="text-xs text-muted-foreground">{rb.variancePct}</p>
          <p className={cn(
            "mt-1 text-base font-semibold tabular-nums",
            data.variance_pct !== null && data.variance_pct > 25 ? "text-destructive" :
            data.variance_pct !== null && data.variance_pct > 10 ? "text-yellow-400" :
            data.variance_pct !== null ? "text-emerald-400" : "text-muted-foreground"
          )}>
            {data.variance_pct !== null ? formatShare(data.variance_pct / 100, locale) : "—"}
          </p>
        </div>
      </div>

      {data.summary && (
        <p className="mt-3 text-xs text-muted-foreground border-t border-border/50 pt-2.5">
          {data.summary}
        </p>
      )}
    </div>
  );
}

// ── Briefing answers ──────────────────────────────────────────────────────────

const pct = (value: number | null, locale: string) => formatShare(value === null ? null : value / 100, locale);

/** What the owners answered to the Monday briefing's action: totals over all companies, no company named. */
export function BriefingAnswersSection({ data }: { data: BriefingAnswerTotals }) {
  const { t, locale } = useI18n();
  const dm = t.pilot.decisionMetrics;

  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="flex items-center gap-2 mb-3">
        <ShieldCheck className="h-4 w-4 text-primary" />
        <h2 className="text-sm font-semibold">{dm.heading}</h2>
      </div>
      <p className="text-xs text-muted-foreground mb-4">{dm.subheading}</p>

      <div className="grid grid-cols-3 gap-3 mb-4">
        <StatCard
          label={dm.answered}
          value={data.answered_count}
          sub={dm.answeringCompanies.replace("{count}", String(data.organisations_answering))}
        />
        <StatCard label={dm.adoptionRate} value={pct(data.adoption_rate_pct, locale)} color="text-emerald-400" />
        <StatCard label={dm.dismissalRate} value={pct(data.dismissal_rate_pct, locale)} color="text-yellow-400" />
      </div>

      <div className="flex flex-wrap gap-4 text-xs text-muted-foreground border-t border-border/50 pt-3">
        <span className="flex items-center gap-1.5 text-emerald-400">
          <CheckCircle2 className="h-3.5 w-3.5" />
          {dm.adopted}: <strong className="tabular-nums">{data.adopted_count}</strong>
        </span>
        <span className="flex items-center gap-1.5 text-yellow-400">
          <Clock className="h-3.5 w-3.5" />
          {dm.deferred}: <strong className="tabular-nums">{data.deferred_count}</strong>
        </span>
        <span className="flex items-center gap-1.5 text-muted-foreground">
          <XCircle className="h-3.5 w-3.5" />
          {dm.dismissed}: <strong className="tabular-nums">{data.dismissed_count}</strong>
        </span>
      </div>
    </div>
  );
}
