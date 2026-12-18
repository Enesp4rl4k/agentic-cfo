"use client";

export const dynamic = "force-dynamic";

import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  DollarSign, TrendingUp, TrendingDown, AlertTriangle,
  FileText, Download, Upload, ChevronRight, BarChart2,
  Waves, Activity, ShieldAlert,
} from "lucide-react";
import {
  AreaChart, Area, BarChart, Bar, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine,
} from "recharts";
import { useDashboard, useTopAlerts, useReports, type TopAlert } from "@/hooks/useCFO";
import { FailedNotice, RunningNotice } from "@/components/job-state/JobStateNotice";
import { NotComputedNote } from "@/components/job-state/NotComputedNote";
import { expenseColor } from "@/components/pnl/chart-style";
import { CompanyRunway } from "@/components/radar/CompanyRunway";
import { isKnown, nonNegative } from "@/lib/missing";
import { useActiveCFOJob, useContextRefused } from "@/hooks/useCompanyContext";
import { useI18n } from "@/hooks/useI18n";
import { NoPermissionNotice, RequestFailureNotice } from "@/components/ui/no-permission-notice";
import { formatDateTime } from "@/lib/format-date";
import { formatCompactTick } from "@/lib/format-amount";
import { formatPercentLocale, cn } from "@/lib/utils";
import { plainNarrative } from "@/lib/narrative-text";
import { codeLabel } from "@/lib/i18n/codes";
import { useCurrencyFormat, useCurrencySymbol } from "@/hooks/useCurrencyFormat";
import { downloadReport } from "@/lib/api/cfo";
import type { DashboardData } from "@/types";
import { isHrefAvailable } from "@/lib/legacy-dashboards";

// ── Tooltip / axis shared styles ─────────────────────────────────────────────

const tooltipStyle = {
  contentStyle: {
    background: "var(--card)",
    border: "1px solid var(--border)",
    borderRadius: "8px",
    fontSize: "12px",
    color: "var(--foreground)",
    padding: "8px 12px",
  },
  cursor: { stroke: "var(--border)", strokeWidth: 1 },
};

const axisStyle = {
  tick: { fontSize: 11, fill: "var(--muted-foreground)" },
  axisLine: { stroke: "var(--border)" },
  tickLine: false as const,
};

/** BCP47 tag for the active app locale — used by toLocale*String calls. */
function localeTag(locale: string): string {
  return locale === "tr" ? "tr-TR" : "en-US";
}

/** An axis tick in the reader's locale: `₺60 B` in Turkish, `₺60K` in English. */
function moneyTick(v: number, symbol: string, locale: string): string {
  return formatCompactTick(v, symbol, localeTag(locale));
}

/** `2026-11` as a month name in the reader's locale (`Kas 26`), not the bare month number. */
function monthTick(month: string, locale: string): string {
  const [y, m] = month.split("-").map(Number);
  if (!y || !m) return month;
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString(localeTag(locale), {
    month: "short", year: "2-digit", timeZone: "UTC",
  });
}

// ── KPI metric card ───────────────────────────────────────────────────────────

interface KPICardProps {
  label: string;
  value: string;
  sub?: string;
  positive?: boolean;
  neutral?: boolean;
}

function KPICard({ label, value, sub, positive, neutral }: KPICardProps) {
  const valueColor = neutral || positive === undefined
    ? "text-foreground"
    : positive
    ? "text-success"
    : "text-destructive";

  return (
    <div className="rounded-lg border border-border/80 bg-card px-4 py-4 transition-colors hover:border-primary/30">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className={cn("mt-2 text-xl font-semibold tabular tracking-tight sm:text-2xl", valueColor)}>
        {value}
      </p>
      {sub && <p className="mt-0.5 text-xs text-muted-foreground tabular">{sub}</p>}
    </div>
  );
}

// ── Section header ────────────────────────────────────────────────────────────

function SectionHeader({
  icon: Icon,
  title,
  subtitle,
}: {
  icon: React.ElementType;
  title: string;
  subtitle?: string;
}) {
  return (
    <div className="flex items-center gap-2.5">
      <Icon className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
      <div>
        <h2 className="text-sm font-semibold tracking-tight">{title}</h2>
        {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
      </div>
    </div>
  );
}

/** A backend narrative as paragraphs of plain text (no markdown marks, Turkish numbers and severity words). */
function Narrative({ text, className }: { text: string; className?: string }) {
  const { locale } = useI18n();
  const lines = plainNarrative(text, locale).split("\n").map((l) => l.trim()).filter(Boolean);
  return (
    <div className={cn("space-y-1", className)}>
      {lines.map((line, i) => (
        <p key={i}>{line}</p>
      ))}
    </div>
  );
}

// ── P&L Summary ───────────────────────────────────────────────────────────────

function PnLSummary({ pnl }: { pnl: DashboardData["pnl"] }) {
  const fmt = useCurrencyFormat();
  const { locale, t } = useI18n();
  const pct = (v: number | null) => formatPercentLocale(v, locale);
  const cfo = t.roleDashboards.cfo;
  const netPositive = nonNegative(pnl.net_income);
  const ebitdaPositive = nonNegative(pnl.ebitda);

  return (
    <section aria-label={cfo.sections.pnlSummary}>
      <SectionHeader icon={DollarSign} title={cfo.sections.pnlSummary} subtitle={cfo.body.pnlSubtitle} />
      {pnl.computed === false && <NotComputedNote reason={pnl.not_computed_reason} fallback={cfo.body.pnlNotComputed} />}
      <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <KPICard
          label={cfo.body.revenue}
          value={fmt(pnl.revenue)}
          neutral
        />
        <KPICard
          label={cfo.body.grossProfit}
          value={fmt(pnl.gross_profit)}
          sub={cfo.body.margin.replace("{margin}", pct(pnl.gross_margin))}
          positive={nonNegative(pnl.gross_profit)}
        />
        <KPICard
          label={cfo.body.ebitda}
          value={fmt(pnl.ebitda)}
          sub={cfo.body.margin.replace("{margin}", pct(pnl.ebitda_margin))}
          positive={ebitdaPositive}
        />
        <KPICard
          label={cfo.body.netProfit}
          value={fmt(pnl.net_income)}
          sub={cfo.body.margin.replace("{margin}", pct(pnl.net_margin))}
          positive={netPositive}
        />
        <KPICard
          label={cfo.body.totalCogs}
          value={fmt(pnl.cogs)}
          neutral
        />
      </div>

      {/* CFO narrative */}
      {pnl.narrative && pnl.computed !== false && (
        <div className="mt-3 rounded-lg border border-primary/20 bg-primary/[0.045] px-4 py-3">
          <p className="mb-1 text-xs font-semibold text-primary">{cfo.body.cfoComment}</p>
          <Narrative text={pnl.narrative} className="text-sm leading-relaxed text-muted-foreground max-w-prose" />
        </div>
      )}
    </section>
  );
}

// ── OpEx breakdown chart ──────────────────────────────────────────────────────

function OpExChart({ opex, cogs }: { opex: DashboardData["pnl"]["opex"]; cogs: number | null }) {
  const fmt = useCurrencyFormat();
  const symbol = useCurrencySymbol();
  const { locale, t } = useI18n();
  const cfo = t.roleDashboards.cfo;
  // COGS is an expense too but not in `opex` (the operating categories): added here, or a COGS-only file says "no expense data".
  const rows: [string, number | null | undefined][] = [["cogs", cogs], ...Object.entries(opex)];
  const data = rows
    .filter(([, v]) => v != null && v > 0)
    .map(([k, v]) => ({ name: codeLabel(t, "category", k), value: v ?? 0, color: expenseColor(k) }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 8);

  if (!data.length) {
    return (
      <div className="flex h-[220px] items-center justify-center text-xs text-muted-foreground">
        {cfo.body.noExpenseData}
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
        <XAxis
          type="number"
          {...axisStyle}
          tickFormatter={(v: number) => moneyTick(v, symbol, locale)}
        />
        <YAxis dataKey="name" type="category" {...axisStyle} width={140} tick={{ ...axisStyle.tick, textAnchor: "end" }} />
        <Tooltip {...tooltipStyle} formatter={(v: number) => [fmt(v), cfo.body.amount]} />
        <Bar dataKey="value" radius={[0, 3, 3, 0]} maxBarSize={16}>
          {data.map((d) => (
            <Cell key={d.name} fill={d.color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

// ── Cash flow section ─────────────────────────────────────────────────────────

/** One sentence the backend wrote (an alert, an action) as plain text in the reader's locale. */
function Sentence({ text }: { text: string }) {
  const { locale } = useI18n();
  return <>{plainNarrative(text, locale)}</>;
}

function CashFlowSection({ cashflow }: { cashflow: DashboardData["cashflow"] }) {
  const fmt = useCurrencyFormat();
  const symbol = useCurrencySymbol();
  const { locale, t } = useI18n();
  const cfo = t.roleDashboards.cfo;
  const netPositive = nonNegative(cashflow.net_change);
  const series = cashflow.monthly_series.map((m) => ({
    month: monthTick(m.month, locale),
    in: m.in / 100,
    out: m.out / 100,
    net: m.net / 100,
  }));

  return (
    <section aria-label={cfo.sections.cashFlow}>
      <SectionHeader icon={Waves} title={cfo.sections.cashFlow} subtitle={cfo.body.cashFlowSubtitle} />
      {cashflow.computed === false && <NotComputedNote reason={cashflow.not_computed_reason} fallback={cfo.body.cashflowNotComputed} />}

      <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <KPICard
          label={cfo.body.netChange}
          value={fmt(cashflow.net_change)}
          positive={netPositive}
        />
        <KPICard
          label={cfo.body.operating}
          value={fmt(cashflow.operating)}
          positive={nonNegative(cashflow.operating)}
        />
        <KPICard
          label={cfo.body.investing}
          value={fmt(cashflow.investing)}
          positive={nonNegative(cashflow.investing)}
        />
        <KPICard
          label={cfo.body.financing}
          value={fmt(cashflow.financing)}
          positive={nonNegative(cashflow.financing)}
        />
      </div>

      {series.length > 1 && (
        <div className="mt-4 rounded-xl border border-border/80 bg-card p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm font-medium">{cfo.body.monthlyCashMovement}</p>
            <div className="flex items-center gap-4 text-xs text-muted-foreground" aria-label={cfo.body.chartLegendAria}>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[color:var(--chart-primary)]" aria-hidden="true" />
                {cfo.body.inflow}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[color:var(--chart-secondary)]" aria-hidden="true" />
                {cfo.body.outflow}
              </span>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={200}>
            <AreaChart data={series} margin={{ top: 4, right: 4, left: -16, bottom: 0 }}>
              <defs>
                <linearGradient id="cfo-gIn" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--chart-primary)" stopOpacity={0.22} />
                  <stop offset="100%" stopColor="var(--chart-primary)" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="cfo-gOut" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--chart-secondary)" stopOpacity={0.18} />
                  <stop offset="100%" stopColor="var(--chart-secondary)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
              <XAxis dataKey="month" {...axisStyle} />
              <YAxis {...axisStyle} tickFormatter={(v: number) => moneyTick(v, symbol, locale)} />
              <Tooltip {...tooltipStyle} formatter={(v: number, name: string) => [fmt(v), name]} />
              <ReferenceLine y={0} stroke="var(--muted-foreground)" strokeWidth={1} />
              <Area type="monotone" dataKey="in" name={cfo.body.inflow} stroke="var(--chart-primary)" strokeWidth={2} fill="url(#cfo-gIn)" dot={false} />
              <Area type="monotone" dataKey="out" name={cfo.body.outflow} stroke="var(--chart-secondary)" strokeWidth={2} fill="url(#cfo-gOut)" dot={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Alerts */}
      {(cashflow.alerts ?? []).length > 0 && (
        <div className="mt-3 space-y-1.5">
          {(cashflow.alerts ?? []).map((a, i) => (
            <div
              key={i}
              role="alert"
              className={cn(
                "flex items-start gap-2.5 rounded-md border px-3.5 py-2.5 text-sm",
                a.level === "critical"
                  ? "border-destructive/30 bg-destructive/8 text-destructive"
                  : "border-amber-500/25 bg-amber-500/6 text-amber-400"
              )}
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="leading-snug"><Sentence text={a.message} /></span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

// ── Forecast section ──────────────────────────────────────────────────────────

function ForecastSection({ forecast }: { forecast: DashboardData["forecast"] }) {
  const fmt = useCurrencyFormat();
  const { t } = useI18n();
  const cfo = t.roleDashboards.cfo;
  const scenarios = Object.entries(forecast.scenarios);
  if (!scenarios.length) return null;
  // Nothing projected: said as such, with the reason; an older result's narrative around a zero is not shown.
  const notComputed = scenarios.every(([, s]) => s.computed === false);
  const reason = scenarios.find(([, s]) => s.not_computed_reason)?.[1].not_computed_reason ?? cfo.body.forecastNotComputed;

  const columns = [
    { key: "scenario",   label: cfo.body.colScenario,   right: false },
    { key: "net12",      label: cfo.body.colNet12,      right: true },
    { key: "assumption", label: cfo.body.colAssumption, right: false },
  ];

  return (
    <section aria-label={cfo.sections.forecast}>
      <SectionHeader icon={TrendingUp} title={cfo.sections.forecast} subtitle={cfo.body.forecastSubtitle} />
      <div className="mt-3 rounded-lg border border-border bg-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm" role="table">
            <thead>
              <tr className="border-b border-border">
                {columns.map((h) => (
                  <th key={h.key} className={cn(
                    "px-4 py-2.5 text-xs font-medium text-muted-foreground",
                    h.right ? "text-right" : "text-left"
                  )}>
                    {h.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {scenarios.map(([key, s]) => {
                const isBase = key === "base";
                const net = s.computed !== false ? s.twelve_month_net : null;
                const netPositive = nonNegative(net);
                return (
                  <tr
                    key={key}
                    className={cn(
                      "border-b border-border/50 last:border-0",
                      isBase ? "bg-primary/5" : "hover:bg-muted/30"
                    )}
                  >
                    <td className="px-4 py-3">
                      <span className={cn(
                        "inline-flex items-center gap-1.5 text-xs font-medium",
                        isBase ? "text-primary" : "text-muted-foreground"
                      )}>
                        {isBase && <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />}
                        {s.label}
                      </span>
                    </td>
                    <td className={cn(
                      "px-4 py-3 text-right tabular font-medium text-sm",
                      netPositive === undefined ? "text-muted-foreground" : netPositive ? "text-success" : "text-destructive"
                    )}>
                      {isKnown(net) ? `${net >= 0 ? "+" : ""}${fmt(net)}` : cfo.body.netNotComputed}
                    </td>
                    <td className="px-4 py-3 text-xs text-muted-foreground max-w-[200px] hidden sm:table-cell">
                      {s.description}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {notComputed ? (
          <div className="border-t border-border/50 px-4 py-3" data-testid="forecast-not-computed">
            <p className="text-xs leading-relaxed text-muted-foreground max-w-prose">{reason}</p>
          </div>
        ) : forecast.narrative ? (
          <div className="border-t border-border/50 px-4 py-3">
            <Narrative text={forecast.narrative} className="text-xs leading-relaxed text-muted-foreground max-w-prose" />
          </div>
        ) : null}
      </div>
    </section>
  );
}

// ── Reports section ───────────────────────────────────────────────────────────

function ReportsSection({ jobId }: { jobId: string }) {
  const { data: reports, isLoading, isError, error } = useReports(jobId);
  const { locale, t } = useI18n();
  const cfo = t.roleDashboards.cfo;
  // A report without a title is named by its kind in words ("Tam Finansal Rapor"), never by the code ("full").
  const kinds = t.reports.types as Record<string, { label: string } | undefined>;
  const nameOf = (r: { title?: string | null; report_type: string }) => r.title ?? kinds[r.report_type]?.label ?? r.report_type;

  if (isLoading) {
    return (
      <div className="space-y-2">
        {[...Array(3)].map((_, i) => (
          <div key={i} className="h-12 animate-pulse rounded-lg bg-muted" />
        ))}
      </div>
    );
  }

  // A refused or failed list is not an empty one.
  if (isError) return <RequestFailureNotice error={error} message={t.roleGate.loadFailed} className="py-4" />;

  if (!reports?.length) {
    return (
      <p className="text-sm text-muted-foreground py-4">
        {cfo.body.reportsEmpty}
      </p>
    );
  }

  return (
    <div className="space-y-2">
      {reports.map((r) => (
        <div
          key={r.id}
          className="flex items-center justify-between rounded-lg border border-border bg-card px-4 py-3"
        >
          <div className="flex items-center gap-3 min-w-0">
            <FileText className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <div className="min-w-0">
              <p className="truncate text-sm font-medium">{nameOf(r)}</p>
              <p className="text-xs text-muted-foreground">
                {formatDateTime(r.created_at, localeTag(locale))}
              </p>
            </div>
          </div>
          <button
            type="button"
            // The download needs the session: a button that fetches with it, not a link to nowhere.
            onClick={() => { void downloadReport(r.id, r.report_type); }}
            className={cn(
              "ml-3 flex shrink-0 items-center gap-1.5 rounded-md border border-border",
              "px-3 py-1.5 text-xs font-medium text-muted-foreground",
              "transition-colors hover:border-primary/30 hover:text-primary"
            )}
            aria-label={cfo.body.downloadAria.replace("{title}", nameOf(r))}
          >
            <Download className="h-3 w-3" aria-hidden="true" />
            {cfo.body.download}
          </button>
        </div>
      ))}
    </div>
  );
}

// ── Alerts section ────────────────────────────────────────────────────────────

/**
 * The company's runway: the cash radar's own card (`CompanyRunway`), not a number this page works out. The
 * tables below are one file's own calculation and carry no runway of their own.
 */
function CompanyCashSection() {
  const { t } = useI18n();
  const cfo = t.roleDashboards.cfo;
  return (
    <section aria-label={cfo.body.companyCashTitle} data-testid="company-cash">
      <SectionHeader icon={Waves} title={cfo.body.companyCashTitle} subtitle={cfo.body.companyCashNote} />
      <div className="mt-3 space-y-2">
        <CompanyRunway />
        <Link
          href="/nakit-radari"
          className="flex w-fit items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
        >
          {cfo.body.companyCashLink}
          <ChevronRight className="h-3 w-3" aria-hidden="true" />
        </Link>
      </div>
    </section>
  );
}

function AlertsSection({ alerts, error }: Readonly<{ alerts: TopAlert[]; error?: unknown }>) {
  const { t } = useI18n();
  const cfo = t.roleDashboards.cfo;
  // A failed or refused request is not "no alerts": the section says so instead of vanishing.
  if (error) {
    return (
      <section aria-label={cfo.sections.alerts}>
        <SectionHeader icon={ShieldAlert} title={cfo.sections.alerts} subtitle={cfo.body.alertsSubtitle} />
        <RequestFailureNotice error={error} message={cfo.body.alertsLoadFailed} className="mt-3" />
      </section>
    );
  }
  // The runway alert is the company's and is said in the cash box above, once.
  const shown = alerts.filter((a) => a.source !== "runway");
  if (!shown.length) return null;

  return (
    <section aria-label={cfo.sections.alerts}>
      <SectionHeader
        icon={ShieldAlert}
        title={cfo.sections.alerts}
        subtitle={cfo.body.alertsSubtitle}
      />
      <div className="mt-3 space-y-2">
        {shown.map((alert) => (
          <div
            key={`${alert.source}|${alert.message}`}
            className={cn(
              "rounded-lg border px-3.5 py-3 text-sm",
              alert.level === "critical"
                ? "border-destructive/30 bg-destructive/8"
                : "border-amber-500/25 bg-amber-500/6"
            )}
          >
            <div className="flex items-start gap-2">
              <span
                className={cn(
                  "mt-1 h-1.5 w-1.5 rounded-full shrink-0",
                  alert.level === "critical" ? "bg-destructive" : "bg-amber-400"
                )}
                aria-hidden="true"
              />
              <div className="min-w-0">
                <p className={cn(
                  "font-medium leading-snug",
                  alert.level === "critical" ? "text-destructive" : "text-amber-400"
                )}>
                  <Sentence text={alert.message} />
                </p>
                <p className="mt-0.5 text-xs text-muted-foreground">→ <Sentence text={alert.action} /></p>
              </div>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

// ── Skeleton ──────────────────────────────────────────────────────────────────

function CFOSkeleton() {
  const { t } = useI18n();
  return (
    <div className="mx-auto w-full max-w-[1600px] space-y-6 p-4 sm:p-6 xl:p-8" aria-busy="true" aria-label={t.roleDashboards.cfo.body.loadingAria}>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {[...Array(5)].map((_, i) => (
          <div key={i} className="h-20 animate-pulse rounded-lg bg-muted" />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {[...Array(2)].map((_, i) => (
          <div key={i} className="h-64 animate-pulse rounded-lg bg-muted" />
        ))}
      </div>
    </div>
  );
}

// ── Empty state ───────────────────────────────────────────────────────────────

function CFOEmptyState() {
  const { t } = useI18n();
  const cfo = t.roleDashboards.cfo;
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center px-6">
      <div className="mb-4 rounded-full bg-muted p-4">
        <Upload className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
      </div>
      <h2 className="text-base font-semibold">{cfo.body.emptyHeading}</h2>
      <p className="mt-1.5 max-w-xs text-sm text-muted-foreground leading-relaxed">
        {cfo.body.emptyBody}
      </p>
      <Link
        href="/baglan"
        className={cn(
          "mt-5 flex items-center gap-1.5 rounded-md bg-primary px-4 py-2",
          "text-sm font-medium text-primary-foreground",
          "transition-opacity hover:opacity-90",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background"
        )}
      >
        {cfo.body.uploadData}
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
      </Link>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function CFOPage() {
  const searchParams = useSearchParams();
  const urlJobId = searchParams.get("job");
  const contextJobId = useActiveCFOJob();
  const jobId = urlJobId ?? contextJobId;
  const contextRefused = useContextRefused();
  const { locale, t } = useI18n();
  const cfo = t.roleDashboards.cfo;

  const { data: dashboard, isLoading, isError, error, running, job } = useDashboard(jobId);
  const { data: topAlerts, error: alertsError } = useTopAlerts(jobId);

  if (!jobId && contextRefused) return <NoPermissionNotice className="mx-auto block max-w-4xl p-6" />;  // not "no data yet"
  if (!jobId) return <CFOEmptyState />;
  if (running) return <RunningNotice job={job} jobId={jobId} />;
  if (isLoading) return <CFOSkeleton />;
  if (!dashboard && job?.status === "failed") return <FailedNotice job={job} jobId={jobId} />;
  // 403 is "no permission", any other failure says it failed; neither is "no analysis yet".
  const notFound = (error as { status?: number } | null)?.status === 404;  // "no dashboard yet" is the empty state
  if (!dashboard && isError && !notFound) {
    return <RequestFailureNotice error={error} message={t.roleGate.loadFailed} className="mx-auto block max-w-4xl p-6" />;
  }
  if (!dashboard) return <CFOEmptyState />;

  return (
    <div className="mx-auto w-full max-w-[1600px] space-y-8 p-4 sm:p-6 xl:p-8">

      {/* Page header */}
      <div className="flex flex-col justify-between gap-5 border-b border-border/80 pb-6 sm:flex-row sm:items-end">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight sm:text-[1.75rem]">{cfo.title}</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            {cfo.description}
          </p>
          <p className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
            <span className="tabular-nums">
              {cfo.body.transactionCount.replace("{count}", String(dashboard.transaction_count))}
            </span>
            <span aria-hidden="true" className="text-border">/</span>
            <span>
              {cfo.body.lastAnalysis.replace(
                "{date}",
                new Date(dashboard.generated_at).toLocaleString(localeTag(locale)),
              )}
            </span>
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <Link
            href={`/pnl?job=${jobId}`}
            className="flex min-h-10 items-center gap-2 rounded-md border border-border bg-card/60 px-3.5 text-xs font-medium text-foreground/80 transition-colors hover:border-primary/40 hover:bg-card hover:text-foreground"
          >
            <BarChart2 className="h-3.5 w-3.5" aria-hidden="true" />
            {cfo.body.pnlDetail}
          </Link>
          <Link
            href={`/cashflow?job=${jobId}`}
            className="flex min-h-10 items-center gap-2 rounded-md border border-border bg-card/60 px-3.5 text-xs font-medium text-foreground/80 transition-colors hover:border-primary/40 hover:bg-card hover:text-foreground"
          >
            <Waves className="h-3.5 w-3.5" aria-hidden="true" />
            {cfo.body.cashFlowLink}
          </Link>
        </div>
      </div>

      {/* The company's runway: the radar's own card */}
      <CompanyCashSection />

      {/* Alerts — top priority */}
      <AlertsSection alerts={topAlerts?.top_alerts ?? []} error={alertsError} />

      {/* Everything below is this one file's own calculation, and says so */}
      {job?.filename && (
        <p
          role="note"
          data-testid="cfo-file-scope"
          className="rounded-md border border-border bg-muted/30 px-3.5 py-2.5 text-xs text-muted-foreground"
        >
          {cfo.body.fileScope.replace("{file}", job.filename)}
        </p>
      )}

      {/* P&L Summary */}
      <PnLSummary pnl={dashboard.pnl} />

      {/* Charts — OpEx + trend */}
      <section aria-label={cfo.sections.opex}>
        <SectionHeader icon={Activity} title={cfo.sections.opex} subtitle={cfo.body.opexSubtitle} />
        <div className="mt-3 rounded-lg border border-border bg-card p-4">
          <OpExChart opex={dashboard.pnl.opex} cogs={dashboard.pnl.cogs} />
        </div>
      </section>

      {/* Cash Flow */}
      <CashFlowSection cashflow={dashboard.cashflow} />

      {/* Forecast */}
      {dashboard.forecast?.scenarios && Object.keys(dashboard.forecast.scenarios).length > 0 && (
        <ForecastSection forecast={dashboard.forecast} />
      )}

      {/* Reports */}
      <section aria-label={cfo.sections.reports}>
        <div className="flex items-center justify-between">
          <SectionHeader icon={FileText} title={cfo.sections.reports} subtitle={cfo.body.reportsSubtitle} />
          <Link
            href={`/reports?job=${jobId}`}
            className="flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
          >
            {cfo.body.showAll}
            <ChevronRight className="h-3 w-3" aria-hidden="true" />
          </Link>
        </div>
        <div className="mt-3">
          <ReportsSection jobId={jobId} />
        </div>
      </section>

      {/* Navigation links to related views */}
      <section aria-label={cfo.sections.related}>
        <p className="mb-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">
          {cfo.sections.related}
        </p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {[
            { href: `/forecast?job=${jobId}`,    icon: TrendingUp,   label: cfo.body.related.forecast },
            { href: `/budget?job=${jobId}`,      icon: DollarSign,   label: cfo.body.related.budget },
            { href: `/anomalies?job=${jobId}`,   icon: ShieldAlert,  label: cfo.body.related.anomalies },
            { href: `/tax?job=${jobId}`,         icon: FileText,     label: cfo.body.related.tax },
            { href: `/sensitivity?job=${jobId}`, icon: Activity,     label: cfo.body.related.whatIf },
            { href: `/comparison?job=${jobId}`,  icon: BarChart2,    label: cfo.body.related.comparison },
            { href: `/ceo?job=${jobId}`,         icon: TrendingUp,   label: cfo.body.related.ceo },
            { href: `/risk?job=${jobId}`,        icon: ShieldAlert,  label: cfo.body.related.risk },
          ].filter(({ href }) => isHrefAvailable(href)).map(({ href, icon: Icon, label }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-2.5",
                "text-sm text-muted-foreground transition-colors",
                "hover:border-primary/20 hover:bg-primary/5 hover:text-foreground"
              )}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {label}
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
