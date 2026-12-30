"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useAnalysisJob } from "@/hooks/useAnalysisJob";
import { OpeningLatest } from "@/components/job-state/OpeningLatest";
import { NoResultForJob } from "@/components/job-state/NoResultForJob";
import {
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { Upload, TrendingUp, TrendingDown, ChevronDown, ChevronRight, BarChart3, ChevronUp, RefreshCw } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { LedgerUpdateNotice } from "@/components/ledger/LedgerUpdateNotice";
import { useDashboard, useJobs } from "@/hooks/useCFO";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { CurrencyScope, useCurrencyFormat, useCurrencySymbol } from "@/hooks/useCurrencyFormat";
import { effectiveCurrencyOf } from "@/lib/effective-currency";
import { apiClient } from "@/lib/api/client";
import { formatPercentLocale, cn } from "@/lib/utils";
import { formatCompactTick, formatShare } from "@/lib/format-amount";
import { useOrgLocale } from "@/hooks/useOrgLocale";
import { FigureSplit } from "@/components/ledger/FigureParts";
import { ProvenanceBadge } from "@/components/ui/provenance-badge";
import { BaseCurrencyNotice, DominantCaption, LeftOutNote, OtherCurrencyLines } from "@/components/ui/other-currency-lines";
import { PnLCoverage } from "@/components/pnl/PnLCoverage";
import { HeldRowsLink } from "@/components/held-rows/HeldRowsLink";
import { FailedNotice, RunningNotice } from "@/components/job-state/JobStateNotice";
import { NotComputedNote } from "@/components/job-state/NotComputedNote";
import { WaterfallChart } from "@/components/pnl/PnLWaterfall";
import { axisStyle, expenseColor, titleCaseKey, tooltipStyle } from "@/components/pnl/chart-style";
import { isKnown, negate, nonNegative } from "@/lib/missing";
import type { PnLData, ProvenanceBlock } from "@/types";

// ── KPI strip ─────────────────────────────────────────────────────────────────

function MarginBar({ value, max = 1 }: { value: number; max?: number }) {
  const pct = Math.min(Math.max((value / max) * 100, 0), 100);
  const color = value >= 0.2 ? "bg-emerald-400" : value >= 0 ? "bg-yellow-400" : "bg-destructive";
  return (
    <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-muted">
      <div className={cn("h-full rounded-full transition-all", color)} style={{ width: `${pct}%` }} />
    </div>
  );
}

function KPIStrip({ pnl, prov }: { pnl: PnLData; prov?: ProvenanceBlock }) {
  const fmt = useCurrencyFormat();
  const locale = useOrgLocale();
  const { org } = useOrgSettings();
  const { t } = useI18n();
  const { kpi } = t.pnl;

  const items = [
    {
      label: kpi.revenue,
      value: fmt(pnl.revenue),
      sub: kpi.totalIncome,
      positive: true,
      neutral: true,
    },
    {
      label: kpi.grossProfit,
      value: fmt(pnl.gross_profit),
      sub: kpi.margin.replace("{margin}", formatPercentLocale(pnl.gross_margin, locale)),
      positive: nonNegative(pnl.gross_profit),
      margin: pnl.gross_margin,
    },
    {
      label: kpi.ebitda,
      value: fmt(pnl.ebitda),
      sub: kpi.margin.replace("{margin}", formatPercentLocale(pnl.ebitda_margin, locale)),
      positive: nonNegative(pnl.ebitda),
      margin: pnl.ebitda_margin,
    },
    {
      label: kpi.netIncome,
      value: fmt(pnl.net_income),
      sub: kpi.margin.replace("{margin}", formatPercentLocale(pnl.net_margin, locale)),
      positive: nonNegative(pnl.net_income),
      margin: pnl.net_margin,
    },
  ];

  return (
    <>
      {prov && (
        <div className="mb-1.5 flex justify-end">
          <ProvenanceBadge dataSource={prov.data_source} basis={prov.basis} />
        </div>
      )}
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-4">
      {items.map((item) => (
        <div key={item.label} className="bg-card px-4 py-4">
          <p className="text-xs text-muted-foreground">{item.label}</p>
          <p
            className={cn(
              "mt-1 text-base font-semibold tabular-nums tracking-tight",
              item.neutral || item.positive === undefined ? "text-foreground" : item.positive ? "text-emerald-400" : "text-destructive"
            )}
          >
            {item.value}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">{item.sub}</p>
          {item.margin != null && <MarginBar value={item.margin} />}
        </div>
      ))}
      </div>
      <div className="mt-1.5">
        {pnl.base_state !== "ambiguous" && <BaseCurrencyNotice state={pnl.base_state} base={pnl.currency} />}
        <OtherCurrencyLines items={pnl.other_currencies} base={pnl.currency ?? effectiveCurrencyOf(org) ?? ""} ratios />
        <LeftOutNote items={pnl.other_currencies} />
      </div>
    </>
  );
}

// ── OpEx drill-down ───────────────────────────────────────────────────────────

function OpExDrillDown({ pnl }: { pnl: PnLData }) {
  const locale = useOrgLocale();
  const [expanded, setExpanded] = useState(true);
  const fmt = useCurrencyFormat();
  const symbol = useCurrencySymbol();
  const { t } = useI18n();
  const { opex } = t.pnl;

  const entries = Object.entries(pnl.opex)
    .filter(([, v]) => v != null && v !== 0)
    .sort(([, a], [, b]) => (b ?? 0) - (a ?? 0));

  const total = entries.reduce((s, [, v]) => s + (v ?? 0), 0);

  if (!entries.length) return null;

  const data = entries.map(([key, val]) => ({
    name: opex.labels[key] ?? titleCaseKey(key),
    value: val ?? 0,
    pct: total > 0 ? ((val ?? 0) / total) * 100 : 0,
    color: expenseColor(key),
  }));

  return (
    <div className="rounded-lg border border-border bg-card">
      <button
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center gap-2 border-b border-border px-4 py-3 text-left"
        aria-expanded={expanded}
      >
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
        )}
        <div>
          <h2 className="text-sm font-medium">{opex.heading}</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {opex.total
              .replace("{amount}", fmt(total))
              .replace("{count}", String(entries.length))}
          </p>
        </div>
      </button>

      {expanded && (
        <div className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-2">
          {/* Bar chart */}
          <ResponsiveContainer width="100%" height={200}>
            <BarChart
              data={data}
              layout="vertical"
              margin={{ top: 0, right: 8, left: 8, bottom: 0 }}
            >
              <XAxis
                type="number"
                {...axisStyle}
                tickFormatter={(v: number) => formatCompactTick(v, symbol, locale)}
              />
              <YAxis
                type="category"
                dataKey="name"
                {...axisStyle}
                width={80}
                tick={{ fontSize: 10, fill: "var(--muted-foreground)" }}
              />
              <Tooltip
                {...tooltipStyle}
                formatter={(v: number) => [fmt(v), opex.amount]}
              />
              <Bar dataKey="value" radius={[0, 3, 3, 0]} maxBarSize={14}>
                {data.map((d, i) => (
                  <Cell key={i} fill={d.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>

          {/* Row breakdown */}
          <div className="space-y-2">
            {data.map((item) => (
              <div key={item.name} className="flex items-center gap-3">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ background: item.color }}
                  aria-hidden="true"
                />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs text-muted-foreground">{item.name}</span>
                    <span className="shrink-0 tabular-nums text-xs font-medium">
                      {fmt(item.value)}
                    </span>
                  </div>
                  <div className="mt-1 h-1 overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${item.pct}%`,
                        background: item.color,
                      }}
                    />
                  </div>
                </div>
                <span className="w-10 shrink-0 text-right text-xs tabular-nums text-muted-foreground">
                  {formatShare(item.pct / 100, locale, 0)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── P&L statement table ───────────────────────────────────────────────────────

interface RowProps {
  label?: string;
  value?: number | null;
  indent?: boolean;
  bold?: boolean;
  positive?: boolean;
  isPercent?: boolean;
  separator?: boolean;
}

function PnLRow({ label, value, indent, bold, positive, isPercent, separator }: RowProps) {
  const fmt = useCurrencyFormat();
  const locale = useOrgLocale();

  if (separator) {
    return (
      <tr>
        <td colSpan={3} className="px-4 py-1">
          <div className="border-t border-border/50" />
        </td>
      </tr>
    );
  }

  const displayValue =
    value == null ? "—" : isPercent ? formatPercentLocale(value, locale) : fmt(value);

  const valueColor =
    positive === undefined
      ? "text-foreground"
      : positive
      ? "text-emerald-400"
      : "text-destructive";

  return (
    <tr className="transition-colors hover:bg-muted/10">
      <td
        className={cn(
          "py-2 text-sm",
          indent ? "pl-8 pr-4" : "px-4",
          bold ? "font-semibold" : "font-normal text-muted-foreground"
        )}
      >
        {label}
      </td>
      <td className="w-8 px-2 py-2 text-center">
        {value != null && value !== 0 && (
          value > 0
            ? <TrendingUp className="h-3 w-3 text-emerald-400/60 inline" aria-hidden="true" />
            : <TrendingDown className="h-3 w-3 text-destructive/60 inline" aria-hidden="true" />
        )}
      </td>
      <td
        className={cn(
          "px-4 py-2 text-right tabular-nums text-sm",
          bold ? "font-semibold" : "font-normal",
          valueColor
        )}
      >
        {displayValue}
      </td>
    </tr>
  );
}

/** The possible double counts of one direction (the other direction's never appear under it). */
function notesOf(pnl: PnLData, kind: "income" | "expense") {
  return (pnl.double_count ?? [])
    .filter((d) => d.direction === kind)
    .map((d) => ({ direction: d.direction, counterparty: d.counterparty, reason: d.reason, atMost: d.at_most, countedTwice: d.counted_twice }));
}

function PnLStatement({ pnl }: { pnl: PnLData }) {
  const { t } = useI18n();
  const { statement, opex } = t.pnl;

  const opexEntries = Object.entries(pnl.opex).filter(([, v]) => v != null && v !== 0);
  // Nothing was computed: there is no total (a sum of nothing is not "₺0").
  const totalOpex = pnl.computed === false ? null : opexEntries.reduce((s, [, v]) => s + (v ?? 0), 0);

  return (
    <div className="rounded-lg border border-border bg-card">
      <div className="border-b border-border px-4 py-3">
        <h2 className="text-sm font-medium">{statement.heading}</h2>
        <p className="mt-0.5 text-xs text-muted-foreground">{statement.subtitle}</p>
      </div>
      {(pnl.revenue_parts || pnl.expense_parts) && (
        <div className="space-y-1 border-b border-border px-4 py-2">
          <FigureSplit kind="income" currency={pnl.currency ?? null} parts={pnl.revenue_parts} notes={notesOf(pnl, "income")} />
          <FigureSplit kind="expense" currency={pnl.currency ?? null} parts={pnl.expense_parts} notes={notesOf(pnl, "expense")} />
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full" aria-label={statement.aria}>
          <thead>
            <tr className="border-b border-border">
              <th className="px-4 py-2.5 text-left text-xs font-medium text-muted-foreground">
                {statement.colLine}
              </th>
              <th className="w-8" />
              <th className="px-4 py-2.5 text-right text-xs font-medium text-muted-foreground">
                {statement.colAmount}
              </th>
            </tr>
          </thead>
          <tbody>
            <PnLRow label={statement.revenue} value={pnl.revenue} bold positive={nonNegative(pnl.revenue)} />
            <PnLRow label={statement.cogs} value={negate(pnl.cogs)} indent positive={isKnown(pnl.cogs) ? pnl.cogs === 0 : undefined} />
            <PnLRow separator />
            <PnLRow label={statement.grossProfit} value={pnl.gross_profit} bold positive={nonNegative(pnl.gross_profit)} />
            <PnLRow label={statement.grossMargin} value={pnl.gross_margin} indent isPercent positive={nonNegative(pnl.gross_margin)} />
            <PnLRow separator />

            <tr>
              <td className="px-4 pt-3 pb-1 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {statement.operatingExpenses}
              </td>
              <td /><td />
            </tr>
            {opexEntries.map(([key, val]) => (
              <PnLRow
                key={key}
                label={opex.labels[key] ?? titleCaseKey(key)}
                value={-(val ?? 0)}
                indent
              />
            ))}
            <PnLRow label={statement.totalOpex} value={negate(totalOpex)} bold positive={isKnown(totalOpex) ? totalOpex === 0 : undefined} />
            <PnLRow separator />

            <PnLRow label={statement.ebitda} value={pnl.ebitda} bold positive={nonNegative(pnl.ebitda)} />
            <PnLRow label={statement.ebitdaMargin} value={pnl.ebitda_margin} indent isPercent positive={nonNegative(pnl.ebitda_margin)} />
            <PnLRow separator />

            <PnLRow label={statement.netIncome} value={pnl.net_income} bold positive={nonNegative(pnl.net_income)} />
            <PnLRow label={statement.netMargin} value={pnl.net_margin} indent isPercent positive={nonNegative(pnl.net_margin)} />
          </tbody>
        </table>
      </div>

      {pnl.narrative && pnl.computed !== false && (
        <div className="border-t border-border/50 px-4 py-3">
          <p className="mb-1 text-xs font-medium text-primary">{statement.cfoCommentary}</p>
          <p className="text-sm leading-relaxed text-muted-foreground max-w-prose">
            {pnl.narrative}
          </p>
        </div>
      )}
    </div>
  );
}

// ── Running / held / failed ───────────────────────────────────────────────────

/** The results are shown, but they are not the company's until a person approves them. */
function HeldNotice() {
  const { t } = useI18n();
  const copy = t.heldAnalysis.pnl;
  return (
    <output className="block space-y-1 rounded-md border border-warning/40 bg-warning/5 p-3 text-sm">
      <p className="m-0 font-medium">{copy.heldTitle}</p>
      <p className="m-0 text-muted-foreground">{copy.heldBody}</p>
      <Link href="/onay" className="inline-block font-medium underline underline-offset-2">
        {copy.heldCta}
      </Link>
    </output>
  );
}

// ── Empty state ───────────────────────────────────────────────────────────────

function EmptyState() {
  const { t } = useI18n();
  const { empty } = t.pnl;

  return (
    <div className="flex flex-col items-center justify-center py-20 text-center px-6">
      <div className="mb-4 rounded-full bg-muted p-4">
        <Upload className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
      </div>
      <h2 className="text-base font-semibold">{empty.heading}</h2>
      <p className="mt-1.5 max-w-xs text-sm text-muted-foreground leading-relaxed">
        {empty.body}
      </p>
      <a
        href="/baglan"
        className={cn(
          "mt-5 inline-flex items-center gap-1.5 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground",
          "transition-opacity hover:opacity-90",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background"
        )}
      >
        {empty.cta}
      </a>
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

/** The file name of an analysis, when the list of analyses is readable and names it. */
function fileName(jobs: { job_id: string; filename: string }[] | undefined, jobId: string): string | null {
  return jobs?.find((j) => j.job_id === jobId)?.filename || null;
}

export default function PnLPage() {
  const { jobId, loading: jobsLoading } = useAnalysisJob();

  const { data: dashboard, isLoading, running, job, ledgerPending, ledgerStalled } = useDashboard(jobId);
  const ledgerUpdate = ledgerPending ? "guncelleniyor" : ledgerStalled ? "takildi" : null;
  const { t } = useI18n();
  const named = Boolean(useSearchParams()?.get("job"));
  const jobs = useJobs();

  if (!jobId) return jobsLoading ? <OpeningLatest /> : <EmptyState />;
  if (running) return <RunningNotice job={job} jobId={jobId} />;
  if (!isLoading && !dashboard) {
    if (job?.status === "failed") return <FailedNotice job={job} jobId={jobId} />;
    // Held before any figure was computed (every row waits for a person): say that, not "no data".
    if (job?.status === "awaiting_review") return <div className="p-5"><HeldNotice /></div>;
    return (
      <>
        <div className="p-5 pb-0"><LedgerUpdateNotice state={ledgerUpdate} /></div>
        {/* The run's own figures are computed after a person's answers (the continuation): while that is owed, the notice above says so and "no result" is not claimed. */}
        {job?.status === "completed" ? (ledgerUpdate === "guncelleniyor" ? null : <NoResultForJob />) : <EmptyState />}
      </>
    );
  }

  if (isLoading) {
    return (
      <div className="space-y-4 p-5">
        <div className="h-6 w-40 animate-pulse rounded bg-muted" />
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="bg-card px-4 py-4">
              <div className="h-3 w-16 animate-pulse rounded bg-muted" />
              <div className="mt-2 h-5 w-28 animate-pulse rounded bg-muted" />
            </div>
          ))}
        </div>
        <div className="h-72 animate-pulse rounded-lg bg-muted" />
        <div className="h-48 animate-pulse rounded-lg bg-muted" />
      </div>
    );
  }

  const pnl = dashboard!.pnl;

  // Several currencies and none confirmed: no single headline. Each currency stands alone, and the figures
  // below (computed on the dominant one) are labelled with it.
  const ambiguous = pnl.base_state === "ambiguous";
  const dominant = {
    currency: pnl.currency ?? "",
    revenue_cents: isKnown(pnl.revenue) ? Math.round(pnl.revenue * 100) : undefined,
    expense_cents: isKnown(pnl.revenue) && isKnown(pnl.net_income) ? Math.round((pnl.revenue - pnl.net_income) * 100) : undefined,
  };

  return (
    <CurrencyScope currency={pnl.currency}>
    <div className="space-y-4 p-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">{t.pnl.title}</h1>
        <p className="mt-0.5 text-sm text-muted-foreground">
          {t.pnl.subtitle}
        </p>
        {/* No ?job=: the page chose the newest analysis itself, so its figures are one file's, not the company's. */}
        {!named && dashboard!.covered_period?.source !== "ledger" && (
          <p role="note" data-testid="pnl-single-file" className="mt-2 rounded-md border border-border bg-muted/50 px-3 py-2 text-sm font-medium">
            {fileName(jobs.data, jobId)
              ? t.pnl.singleFile.replace("{file}", fileName(jobs.data, jobId)!)
              : t.pnl.singleFileUnnamed}
          </p>
        )}
        <PnLCoverage covered={dashboard!.covered_period} />
      </div>

      {job?.status === "awaiting_review" && <HeldNotice />}

      {/* "Completed" is the analysis; the company ledger is written some seconds later. */}
      <LedgerUpdateNotice state={ledgerUpdate} />

      {/* Rows from this upload that wait for a person are in none of the figures below. */}
      <HeldRowsLink jobId={jobId} />

      {ambiguous && (
        <div className="space-y-1" data-testid="pnl-per-currency">
          <BaseCurrencyNotice state="ambiguous" base={pnl.currency} />
          <OtherCurrencyLines base="" items={[dominant, ...(pnl.other_currencies ?? [])]} />
          <DominantCaption currency={pnl.currency} />
        </div>
      )}
      {pnl.computed === false && <NotComputedNote reason={pnl.not_computed_reason} fallback={t.roleDashboards.cfo.body.pnlNotComputed} />}
      <KPIStrip pnl={pnl} prov={dashboard!.provenance?.pnl} />
      <WaterfallChart pnl={pnl} />
      <OpExDrillDown pnl={pnl} />
      <PnLStatement pnl={pnl} />
      <BenchmarkPanel jobId={jobId} />
    </div>
    </CurrencyScope>
  );
}

// ── Benchmark Panel ───────────────────────────────────────────────────────────

interface BenchmarkMetric {
  benchmark: { metric: string; sector: string; p25: number; p50: number; p75: number };
  /** Null with the two below when the report did not compute the figure. */
  company_value: number | null;
  percentile_position: "bottom_25" | "p25_p50" | "p50_p75" | "top_25" | null;
  vs_median_pct: number | null;
  interpretation: string;
  recommendation: string;
}

interface BenchmarkData {
  sector: string;
  metrics: Record<string, BenchmarkMetric>;
  overall_score: number;
  overall_label: string;
}

/** A high expense ratio is the bad end of the scale; the other compared metrics are margins. */
const LOWER_IS_BETTER = new Set(["opex_to_revenue"]);
const MIRRORED: Record<string, string> = { bottom_25: "top_25", p25_p50: "p50_p75", p50_p75: "p25_p50", top_25: "bottom_25" };

function percentileColor(pos: string | null): { bar: string; badge: string; text: string } {
  switch (pos) {
    case null:       return { bar: "bg-muted", badge: "bg-muted/50 text-muted-foreground border-border", text: "text-muted-foreground" };
    case "top_25":   return { bar: "bg-emerald-500", badge: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30", text: "text-emerald-400" };
    case "p50_p75":  return { bar: "bg-blue-500",    badge: "bg-blue-500/15 text-blue-400 border-blue-500/30",         text: "text-blue-400" };
    case "p25_p50":  return { bar: "bg-amber-500",   badge: "bg-amber-500/15 text-amber-400 border-amber-500/30",     text: "text-amber-400" };
    default:         return { bar: "bg-red-500",     badge: "bg-red-500/15 text-red-400 border-red-500/30",           text: "text-red-400" };
  }
}

function BenchmarkMetricRow({ metricKey, data }: { metricKey: string; data: BenchmarkMetric }) {
  const [expanded, setExpanded] = useState(false);
  const { t, locale } = useI18n();
  const bench = t.pnl.benchmark;

  const lowerIsBetter = LOWER_IS_BETTER.has(metricKey);
  const position = data.percentile_position;
  const colors = percentileColor(position && lowerIsBetter ? MIRRORED[position] : position);
  const label = bench.metrics[metricKey] ?? metricKey;
  const percentileText =
    position === null ? t.analytics.benchmark.noData
    : position === "top_25" ? bench.percentile.top25
    : position === "p50_p75" ? bench.percentile.p50p75
    : position === "p25_p50" ? bench.percentile.p25p50
    : bench.percentile.bottom25;
  const companyPct = formatShare(data.company_value, locale);
  const medianPct  = formatShare(data.benchmark.p50, locale);
  const delta      = data.vs_median_pct;

  // Position on the bar: 0..1 where p25=0.25, p75=0.75
  const range = data.benchmark.p75 - data.benchmark.p25;
  const companyPos = data.company_value === null ? null : range > 0
    ? Math.min(1, Math.max(0, (data.company_value - data.benchmark.p25) / range))
    : 0.5;

  return (
    <div className="border-b border-border last:border-0">
      <div
        className="flex items-center gap-3 px-4 py-3 cursor-pointer hover:bg-muted/30 transition-state"
        onClick={() => setExpanded((v) => !v)}
      >
        {/* Metric name */}
        <div className="w-40 shrink-0">
          <p className="text-sm font-medium">{label}</p>
        </div>

        {/* Company vs benchmark bar */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between text-[10px] text-muted-foreground mb-1">
            <span>P25: {formatShare(data.benchmark.p25, locale, 0)}</span>
            <span>{bench.median}: {medianPct}</span>
            <span>P75: {formatShare(data.benchmark.p75, locale, 0)}</span>
          </div>
          <div className="relative h-2 w-full rounded-full bg-muted/40">
            {/* P25–P75 range bar */}
            <div className="absolute inset-y-0 left-0 right-0 rounded-full overflow-hidden">
              <div className="absolute h-full bg-muted/60 rounded-full"
                style={{
                  left: "25%",
                  width: "50%",
                }}
              />
            </div>
            {/* Median marker */}
            <div className="absolute top-1/2 -translate-y-1/2 w-0.5 h-3.5 bg-muted-foreground/40 rounded-full"
              style={{ left: "50%" }}
            />
            {/* Company marker */}
            {companyPos !== null && (
              <div
                className={cn("absolute top-1/2 -translate-y-1/2 w-2.5 h-2.5 rounded-full ring-2 ring-background shadow-sm", colors.bar)}
                style={{ left: `calc(${companyPos * 100}% - 5px)` }}
                title={`${label}: ${companyPct}`}
              />
            )}
          </div>
        </div>

        {/* Company value */}
        <div className="w-20 text-right shrink-0">
          <p className={cn("text-sm font-bold tabular-nums", colors.text)}>{companyPct}</p>
          {delta !== null && (
            <p className={cn("text-[10px]", (lowerIsBetter ? delta <= 0 : delta >= 0) ? "text-emerald-400" : "text-red-400")}>
              {delta >= 0 ? "+" : ""}{formatShare(delta / 100, locale)} {bench.vsMedian}
            </p>
          )}
        </div>

        {/* Badge */}
        <span className={cn("shrink-0 rounded border px-2 py-0.5 text-[10px] font-semibold", colors.badge)}>
          {percentileText}
        </span>

        {/* Expand (a row without a sentence has nothing to open) */}
        {!data.interpretation ? null : expanded
          ? <ChevronUp className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
          : <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
        }
      </div>

      {expanded && data.interpretation && (
        <div className="border-t border-border/50 bg-muted/10 px-4 py-3 space-y-1.5 animate-slide-down">
          <p className="text-xs text-foreground">{data.interpretation}</p>
          {data.recommendation && (
            <p className="text-xs text-muted-foreground">
              <span className="font-medium text-primary">{bench.recommendation}</span> {data.recommendation}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function BenchmarkPanel({ jobId }: { jobId: string | null }) {
  const [sector, setSector] = useState("default");
  const [open, setOpen] = useState(false);
  const { t } = useI18n();
  const bench = t.pnl.benchmark;

  const { data, isLoading, refetch, isFetching } = useQuery<BenchmarkData>({
    queryKey: ["benchmark", jobId, sector],
    queryFn: async () => {
      const res = await apiClient.get<{ data: BenchmarkData }>(
        `/benchmark/${jobId}?sector=${sector}`
      );
      return res.data.data;
    },
    enabled: !!jobId && open,
    staleTime: 5 * 60_000,
    retry: 1,
  });

  const overallColors = data
    ? data.overall_score >= 3
      ? { badge: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30", text: "text-emerald-400" }
      : data.overall_score >= 2
      ? { badge: "bg-amber-500/15 text-amber-400 border-amber-500/30", text: "text-amber-400" }
      : { badge: "bg-red-500/15 text-red-400 border-red-500/30", text: "text-red-400" }
    : null;

  return (
    <div className="rounded-lg border border-border bg-card overflow-hidden">
      {/* Header — always visible, click to expand */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between gap-3 px-4 py-3.5 hover:bg-muted/30 transition-state text-left"
        aria-expanded={open}
      >
        <div className="flex items-center gap-2.5">
          <BarChart3 className="h-4 w-4 text-primary shrink-0" aria-hidden="true" />
          <div>
            <p className="text-sm font-semibold">{bench.title}</p>
            <p className="text-[11px] text-muted-foreground">
              {bench.subtitle}
            </p>
          </div>
          {/* 1.3: the P25/P50/P75 side of this panel is a sector assumption —
              labelled so it never reads as a company measurement. */}
          <ProvenanceBadge dataSource="benchmark" />
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {data?.overall_label && overallColors && (
            <span className={cn("rounded border px-2 py-0.5 text-[10px] font-semibold", overallColors.badge)}>
              {data.overall_label}
            </span>
          )}
          {open
            ? <ChevronUp className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            : <ChevronDown className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          }
        </div>
      </button>

      {/* Expanded content */}
      {open && (
        <div className="border-t border-border animate-slide-down">
          {/* Sector selector */}
          <div className="flex items-center gap-3 px-4 py-3 border-b border-border bg-muted/10">
            <label htmlFor="sector-select" className="text-xs font-medium text-muted-foreground whitespace-nowrap">
              {bench.sector}
            </label>
            <div className="relative">
              <select
                id="sector-select"
                value={sector}
                onChange={(e) => setSector(e.target.value)}
                className="appearance-none rounded border border-input bg-background pl-3 pr-8 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-ring transition-state"
              >
                {Object.entries(bench.sectors).map(([key, label]) => (
                  <option key={key} value={key}>{label}</option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 h-3 w-3 text-muted-foreground" aria-hidden="true" />
            </div>
            <button
              onClick={() => refetch()}
              disabled={isFetching}
              className="ml-auto flex items-center gap-1.5 rounded border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted transition-state disabled:opacity-50"
            >
              <RefreshCw className={cn("h-3 w-3", isFetching && "animate-spin")} aria-hidden="true" />
              {isFetching ? bench.refreshing : bench.refresh}
            </button>
          </div>

          {/* Loading */}
          {isLoading && (
            <div className="flex items-center gap-2 px-4 py-6 text-sm text-muted-foreground">
              <RefreshCw className="h-4 w-4 animate-spin" aria-hidden="true" />
              {bench.loading}
            </div>
          )}

          {/* Metrics */}
          {data && (
            <div>
              {Object.entries(data.metrics).map(([key, metric]) => (
                <BenchmarkMetricRow key={key} metricKey={key} data={metric} />
              ))}

              {/* Footer */}
              <div className="px-4 py-2.5 bg-muted/10 border-t border-border">
                <p className="text-[10px] text-muted-foreground">
                  {bench.source.replace("{sector}", bench.sectors[data.sector] ?? data.sector)}
                </p>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
