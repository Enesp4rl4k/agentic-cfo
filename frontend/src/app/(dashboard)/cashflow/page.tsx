"use client";

import { useAnalysisJob } from "@/hooks/useAnalysisJob";
import { OpeningLatest } from "@/components/job-state/OpeningLatest";
import { NoResultForJob } from "@/components/job-state/NoResultForJob";
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import { AlertTriangle, Upload } from "lucide-react";
import { useDashboard } from "@/hooks/useCFO";
import { FailedNotice, RunningNotice } from "@/components/job-state/JobStateNotice";
import { HeldRowsLink } from "@/components/held-rows/HeldRowsLink";
import { NotComputedNote } from "@/components/job-state/NotComputedNote";
import { isKnown, nonNegative } from "@/lib/missing";
import { useI18n } from "@/hooks/useI18n";
import { CurrencyScope, useCurrencyFormat, useCurrencySymbol } from "@/hooks/useCurrencyFormat";
import { cn } from "@/lib/utils";
import { BaseCurrencyNotice, DominantCaption, OtherCurrencyLines } from "@/components/ui/other-currency-lines";
import type { Alert, MonthlyEntry } from "@/types";

// ── Chart styles (matches dashboard.tsx) ─────────────────────────────────────

const tooltipStyle = {
  contentStyle: {
    background: "var(--card)",
    border: "1px solid var(--border)",
    borderRadius: "6px",
    fontSize: "12px",
    color: "var(--foreground)",
    padding: "8px 12px",
  },
  cursor: { stroke: "var(--tc-line-strong)", strokeWidth: 1 },
};

const axisStyle = {
  tick: { fontSize: 11, fill: "var(--muted-foreground)" },
  axisLine: { stroke: "var(--border)" },
  tickLine: false as const,
};

// ── Summary metric strip ──────────────────────────────────────────────────────

interface MetricItem {
  label: string;
  value: string;
  positive?: boolean;
  neutral?: boolean;
}

function MetricStrip({ metrics }: { metrics: MetricItem[] }) {
  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-4">
      {metrics.map((m) => (
        <div key={m.label} className="bg-card px-4 py-4">
          <p className="text-xs text-muted-foreground">{m.label}</p>
          <p
            className={cn(
              "mt-1 text-lg font-semibold tabular-nums tracking-tight",
              m.neutral
                ? "text-foreground"
                : m.positive
                ? "text-emerald-400"
                : "text-destructive"
            )}
          >
            {m.value}
          </p>
        </div>
      ))}
    </div>
  );
}

// ── Alert strip ───────────────────────────────────────────────────────────────

function AlertStrip({ alerts }: { alerts: Alert[] }) {
  if (!alerts.length) return null;
  return (
    <div className="space-y-1.5">
      {alerts.map((a, i) => (
        <div
          key={i}
          role="alert"
          className={cn(
            "flex items-start gap-2.5 rounded-md border px-3.5 py-2.5 text-sm",
            a.level === "critical"
              ? "border-destructive/30 bg-destructive/8 text-destructive"
              : "border-yellow-600/25 bg-yellow-950/20 text-yellow-400"
          )}
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="leading-snug">{a.message}</span>
        </div>
      ))}
    </div>
  );
}

// ── Monthly cash flow chart ───────────────────────────────────────────────────

function MonthlyCashFlowChart({ series }: { series: MonthlyEntry[] }) {
  const fmt = useCurrencyFormat();
  const symbol = useCurrencySymbol();
  const { t } = useI18n();
  const { monthly } = t.cashflow;

  const data = series.map((m) => ({
    month: m.month.slice(5),
    in: m.in / 100,
    out: m.out / 100,
    net: m.net / 100,
  }));

  if (!data.length) {
    return (
      <div className="flex h-[260px] items-center justify-center text-xs text-muted-foreground">
        {monthly.empty}
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={data} margin={{ top: 4, right: 4, left: -16, bottom: 0 }}>
        <defs>
          <linearGradient id="gIn" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--tc-ember)" stopOpacity={0.25} />
            <stop offset="100%" stopColor="var(--tc-ember)" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="gOut" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--destructive)" stopOpacity={0.2} />
            <stop offset="100%" stopColor="var(--destructive)" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
        <XAxis dataKey="month" {...axisStyle} />
        <YAxis
          {...axisStyle}
          tickFormatter={(v: number) =>
            `${symbol}${Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(0)}k` : v}`
          }
        />
        <Tooltip
          {...tooltipStyle}
          formatter={(v: number, name: string) => [fmt(v), name]}
        />
        <ReferenceLine y={0} stroke="var(--tc-line-strong)" strokeWidth={1} />
        <Area
          type="monotone"
          dataKey="in"
          name={monthly.seriesIn}
          stroke="var(--tc-ember)"
          strokeWidth={1.5}
          fill="url(#gIn)"
          dot={false}
        />
        <Area
          type="monotone"
          dataKey="out"
          name={monthly.seriesOut}
          stroke="var(--destructive)"
          strokeWidth={1.5}
          fill="url(#gOut)"
          dot={false}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

// ── Net cash flow bar chart ───────────────────────────────────────────────────

function NetCashFlowBar({ series }: { series: MonthlyEntry[] }) {
  const fmt = useCurrencyFormat();
  const symbol = useCurrencySymbol();
  const { t } = useI18n();
  const { net } = t.cashflow;

  const data = series.map((m) => ({
    month: m.month.slice(5),
    net: m.net / 100,
  }));

  if (!data.length) return null;

  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <h2 className="mb-0.5 text-sm font-medium">{net.heading}</h2>
      <p className="mb-4 text-xs text-muted-foreground">{net.subtitle}</p>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={data} margin={{ top: 4, right: 4, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
          <XAxis dataKey="month" {...axisStyle} />
          <YAxis
            {...axisStyle}
            tickFormatter={(v: number) =>
              `${symbol}${Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(0)}k` : v}`
            }
          />
          <Tooltip
            {...tooltipStyle}
            formatter={(v: number) => [fmt(v), net.series]}
          />
          <ReferenceLine y={0} stroke="var(--tc-line-strong)" strokeWidth={1} />
          <Bar dataKey="net" radius={[3, 3, 0, 0]} maxBarSize={28}>
            {data.map((entry, i) => (
              <Cell
                key={i}
                fill={
                  entry.net >= 0
                    ? "var(--success)"   // emerald — surplus
                    : "var(--destructive)"    // red — deficit
                }
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// ── Monthly table ─────────────────────────────────────────────────────────────

function NetBar({ net, maxAbs }: { net: number; maxAbs: number }) {
  if (maxAbs === 0) return null;
  const pct = Math.min((Math.abs(net) / maxAbs) * 100, 100);
  const positive = net >= 0;
  return (
    <div className="flex items-center gap-1.5">
      {/* Negative side */}
      <div className="flex h-1.5 w-12 justify-end overflow-hidden rounded-l-full bg-muted">
        {!positive && (
          <div
            className="h-full rounded-l-full bg-destructive/70"
            style={{ width: `${pct}%` }}
          />
        )}
      </div>
      {/* Center divider */}
      <div className="h-3 w-px bg-border" />
      {/* Positive side */}
      <div className="h-1.5 w-12 overflow-hidden rounded-r-full bg-muted">
        {positive && (
          <div
            className="h-full rounded-r-full bg-emerald-400/70"
            style={{ width: `${pct}%` }}
          />
        )}
      </div>
    </div>
  );
}

function MonthlyTable({ series }: { series: MonthlyEntry[] }) {
  const fmt = useCurrencyFormat();
  const { t } = useI18n();
  const { table } = t.cashflow;

  if (!series.length) return null;

  // Compute running balance and max abs net for bar scaling
  const maxAbsNet = Math.max(...series.map((r) => Math.abs(r.net)));
  let balance = 0;
  const rows = series.map((row) => {
    balance += row.net;
    return { ...row, runningBalance: balance };
  });

  // Totals
  const totalIn  = series.reduce((s, r) => s + r.in,  0);
  const totalOut = series.reduce((s, r) => s + r.out, 0);
  const totalNet = series.reduce((s, r) => s + r.net, 0);

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" role="table" aria-label={table.aria}>
        <thead>
          <tr className="border-b border-border">
            <th className="px-4 py-2.5 text-left text-xs font-medium text-muted-foreground">
              {table.colMonth}
            </th>
            <th className="px-4 py-2.5 text-right text-xs font-medium text-muted-foreground">
              {table.colIn}
            </th>
            <th className="px-4 py-2.5 text-right text-xs font-medium text-muted-foreground">
              {table.colOut}
            </th>
            <th className="px-4 py-2.5 text-right text-xs font-medium text-muted-foreground">
              {table.colNet}
            </th>
            <th className="hidden px-4 py-2.5 text-center text-xs font-medium text-muted-foreground sm:table-cell">
              {table.colFlow}
            </th>
            <th className="hidden px-4 py-2.5 text-right text-xs font-medium text-muted-foreground lg:table-cell">
              {table.colBalance}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => {
            const netPositive = row.net >= 0;
            const isNegativeStreak =
              !netPositive &&
              i > 0 &&
              rows[i - 1].net < 0;
            return (
              <tr
                key={i}
                className={cn(
                  "border-b border-border/40 last:border-0 transition-colors hover:bg-muted/20",
                  isNegativeStreak && "bg-destructive/4"
                )}
              >
                <td className="px-4 py-2.5 text-xs tabular-nums text-muted-foreground">
                  {row.month}
                  {row.projected && (
                    <span className="ml-1 rounded bg-muted px-1 py-0.5 text-[10px] text-muted-foreground">
                      {table.projected}
                    </span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-right tabular-nums text-sm text-emerald-400">
                  {fmt(row.in / 100)}
                </td>
                <td className="px-4 py-2.5 text-right tabular-nums text-sm text-muted-foreground">
                  {fmt(row.out / 100)}
                </td>
                <td
                  className={cn(
                    "px-4 py-2.5 text-right tabular-nums text-sm font-medium",
                    netPositive ? "text-emerald-400" : "text-destructive"
                  )}
                >
                  {netPositive ? "+" : "−"}
                  {fmt(Math.abs(row.net / 100))}
                </td>
                <td className="hidden px-4 py-2.5 sm:table-cell">
                  <div className="flex justify-center">
                    <NetBar net={row.net} maxAbs={maxAbsNet} />
                  </div>
                </td>
                <td
                  className={cn(
                    "hidden px-4 py-2.5 text-right tabular-nums text-xs lg:table-cell",
                    row.runningBalance >= 0 ? "text-muted-foreground" : "text-destructive"
                  )}
                >
                  {row.runningBalance >= 0 ? "" : "−"}
                  {fmt(Math.abs(row.runningBalance / 100))}
                </td>
              </tr>
            );
          })}
        </tbody>
        {/* Summary footer */}
        <tfoot>
          <tr className="border-t border-border bg-muted/20">
            <td className="px-4 py-2.5 text-xs font-semibold text-muted-foreground">
              {table.total}
            </td>
            <td className="px-4 py-2.5 text-right tabular-nums text-xs font-semibold text-emerald-400">
              {fmt(totalIn / 100)}
            </td>
            <td className="px-4 py-2.5 text-right tabular-nums text-xs font-semibold text-muted-foreground">
              {fmt(totalOut / 100)}
            </td>
            <td
              className={cn(
                "px-4 py-2.5 text-right tabular-nums text-xs font-semibold",
                totalNet >= 0 ? "text-emerald-400" : "text-destructive"
              )}
            >
              {totalNet >= 0 ? "+" : "−"}
              {fmt(Math.abs(totalNet / 100))}
            </td>
            <td className="hidden sm:table-cell" />
            <td className="hidden lg:table-cell" />
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

// ── Empty state ───────────────────────────────────────────────────────────────

function EmptyState() {
  const { t } = useI18n();
  const { empty } = t.cashflow;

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

export default function CashflowPage() {
  const { jobId, loading: jobsLoading } = useAnalysisJob();

  const { data: dashboard, isLoading, running, job } = useDashboard(jobId);
  const fmt = useCurrencyFormat(dashboard?.cashflow?.currency);
  const { t } = useI18n();

  if (running) return <RunningNotice job={job} jobId={jobId} />;
  if (jobId && !isLoading && !dashboard && job?.status === "failed") return <FailedNotice job={job} jobId={jobId} />;
  if (!jobId && jobsLoading) return <OpeningLatest />;
  if (jobId && !isLoading && !dashboard && job?.status === "completed") return <NoResultForJob />;
  if (!jobId || (!isLoading && !dashboard)) return <EmptyState />;

  if (isLoading) {
    return (
      <div className="space-y-4 p-5">
        <div className="h-6 w-40 animate-pulse rounded bg-muted" />
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="bg-card px-4 py-4">
              <div className="h-3 w-16 animate-pulse rounded bg-muted" />
              <div className="mt-2 h-5 w-24 animate-pulse rounded bg-muted" />
            </div>
          ))}
        </div>
        <div className="h-72 animate-pulse rounded-lg bg-muted" />
      </div>
    );
  }

  const cf = dashboard!.cashflow;
  // A figure that was not computed is "—" and has no colour (neither a gain nor a loss).
  const metrics: MetricItem[] = [
    { label: t.cashflow.metrics.operating, value: fmt(cf.operating), positive: nonNegative(cf.operating), neutral: !isKnown(cf.operating) },
    { label: t.cashflow.metrics.investing, value: fmt(cf.investing), neutral: true },
    { label: t.cashflow.metrics.financing, value: fmt(cf.financing), neutral: true },
    { label: t.cashflow.metrics.netChange, value: fmt(cf.net_change), positive: nonNegative(cf.net_change), neutral: !isKnown(cf.net_change) },
  ];

  const ambiguous = cf.base_state === "ambiguous";
  const sum = (key: "in" | "out") => cf.monthly_series.reduce((total, r) => total + r[key], 0);
  const dominant = { currency: cf.currency ?? "", cash_in_cents: sum("in"), cash_out_cents: sum("out") };

  return (
    <CurrencyScope currency={cf.currency}>
    <div className="space-y-4 p-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">{t.cashflow.title}</h1>
        {cf.computed === false && <NotComputedNote reason={cf.not_computed_reason} fallback={t.roleDashboards.cfo.body.cashflowNotComputed} />}
        {cf.narrative && cf.computed !== false && (
          <p className="mt-1 text-sm text-muted-foreground max-w-prose leading-relaxed">
            {cf.narrative}
          </p>
        )}
      </div>

      {/* Rows from this upload that wait for a person are in none of the figures below. */}
      <HeldRowsLink jobId={jobId} incomplete />

      {/* Alerts */}
      {cf.alerts?.length > 0 && <AlertStrip alerts={cf.alerts} />}

      {/* Summary metrics */}
      <MetricStrip metrics={metrics} />
      <BaseCurrencyNotice state={cf.base_state} base={cf.currency} />
      {ambiguous ? (
        <>
          <OtherCurrencyLines base="" kind="cash" items={[dominant, ...(cf.other_currencies ?? [])]} />
          <DominantCaption currency={cf.currency} />
        </>
      ) : (
        <OtherCurrencyLines items={cf.other_currencies} base={cf.currency ?? ""} kind="cash" ratios />
      )}

      {/* Monthly in/out area chart */}
      <div className="rounded-lg border border-border bg-card p-4">
        <h2 className="mb-0.5 text-sm font-medium">{t.cashflow.monthly.heading}</h2>
        <p className="mb-4 text-xs text-muted-foreground">{t.cashflow.monthly.subtitle}</p>
        <MonthlyCashFlowChart series={cf.monthly_series} />
      </div>

      {/* Net cash flow bar chart */}
      {cf.monthly_series.length > 0 && (
        <NetCashFlowBar series={cf.monthly_series} />
      )}

      {/* Monthly table */}
      {cf.monthly_series.length > 0 && (
        <div className="rounded-lg border border-border bg-card">
          <div className="border-b border-border px-4 py-3">
            <h2 className="text-sm font-medium">{t.cashflow.table.breakdown}</h2>
          </div>
          <MonthlyTable series={cf.monthly_series} />
        </div>
      )}
    </div>
    </CurrencyScope>
  );
}
