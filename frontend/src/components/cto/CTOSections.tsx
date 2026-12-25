"use client";

import { Server, TrendingDown, TrendingUp, Minus, GitBranch, AlertTriangle, Zap } from "lucide-react";
import { SectionCard, SeverityBadge } from "./SectionCard";
import { healthColor, type InfraData, type TechDebtData, type IncidentData, type VelocityData } from "./types";
import { useCurrencyFormat } from "@/hooks/useCurrencyFormat";
import { useI18n } from "@/hooks/useI18n";
import { formatShare } from "@/lib/format-amount";

// ── Trend icon ─────────────────────────────────────────────────────────────────

function TrendIcon({ trend }: { trend: string }) {
  const { t } = useI18n();
  if (trend === "up")   return <TrendingUp  className="h-4 w-4 text-emerald-400" aria-label={t.roleDashboards.cto.body.trendingUp} />;
  if (trend === "down") return <TrendingDown className="h-4 w-4 text-destructive" aria-label={t.roleDashboards.cto.body.trendingDown} />;
  return <Minus className="h-4 w-4 text-muted-foreground" aria-label={t.roleDashboards.cto.body.stable} />;
}

// ── Infrastructure Cost ────────────────────────────────────────────────────────

export function InfraSection({ data }: { data: InfraData }) {
  const { t, locale } = useI18n();
  const fmtCurrency = useCurrencyFormat();
  const fmtCents = (cents: number) => fmtCurrency(cents / 100);
  let momChange = "N/A";
  if (data.mom_change_pct !== null) {
    const sign = data.mom_change_pct > 0 ? "+" : "";
    // "|| 0": a minus zero is written "0.0", without a sign.
    momChange = sign + formatShare(data.mom_change_pct / 100 || 0, locale);
  }
  return (
    <SectionCard title={t.roleDashboards.cto.sections.infrastructureCost} icon={<Server className="h-4 w-4 text-primary" aria-hidden="true" />}>
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: t.roleDashboards.cto.body.totalSpend, value: fmtCents(data.total_cost_cents) },
          { label: t.roleDashboards.cto.body.estWaste,  value: fmtCents(data.waste_estimate_cents), warning: data.waste_estimate_cents > 500000 },
          { label: t.roleDashboards.cto.body.momChange,  value: momChange },
          { label: t.roleDashboards.cto.body.drivers,     value: `${data.top_cost_drivers.length} ${t.roleDashboards.cto.body.services}` },
        ].map((m) => (
          <div key={m.label} className="rounded-md bg-muted/40 p-3">
            <p className="text-[10px] uppercase text-muted-foreground">{m.label}</p>
            <p className={`mt-1 text-lg font-bold tabular-nums ${m.warning ? "text-orange-400" : "text-foreground"}`}>
              {m.value}
            </p>
          </div>
        ))}
      </div>
      {data.waste_estimate_cents > 0 && (
        <p className="mb-3 text-xs text-muted-foreground">{t.roleDashboards.cto.body.wasteAssumption}</p>
      )}

      <div className="mb-3">
        <p className="mb-2 text-xs font-medium text-muted-foreground">{t.roleDashboards.cto.body.topCostDrivers}</p>
        <div className="space-y-1.5">
          {data.top_cost_drivers.slice(0, 5).map((d) => (
            <div key={d.service} className="flex items-center gap-2">
              <div className="h-5 flex-1 overflow-hidden rounded-sm bg-muted/30">
                <div className="h-full rounded-sm bg-primary/30" style={{ width: `${d.pct}%` }} />
              </div>
              <span className="w-32 truncate text-right text-xs text-muted-foreground">{d.service}</span>
              <span className="w-20 text-right font-mono text-xs text-foreground">{fmtCents(d.cost_cents)}</span>
              <span className="w-10 text-right text-xs text-muted-foreground">{formatShare(d.pct / 100, locale, Number.isInteger(d.pct) ? 0 : 1)}</span>
            </div>
          ))}
        </div>
      </div>

      {data.alerts.length > 0 && (
        <div className="space-y-1">
          {data.alerts.map((a, i) => (
            <p
              key={i}
              className={`rounded p-2 text-xs ${
                a.level === "critical" ? "bg-destructive/10 text-destructive" : "bg-orange-500/10 text-orange-400"
              }`}
            >
              {a.message}
            </p>
          ))}
        </div>
      )}

      <p className="mt-3 text-xs italic text-muted-foreground">{data.narrative}</p>
    </SectionCard>
  );
}

// ── Technical Debt ─────────────────────────────────────────────────────────────

export function TechDebtSection({ data }: { data: TechDebtData }) {
  const { t, locale } = useI18n();
  const scoreColor = healthColor(data.debt_score);
  return (
    <SectionCard title={t.roleDashboards.cto.sections.technicalDebt} icon={<GitBranch className="h-4 w-4 text-accent" aria-hidden="true" />}>
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: t.roleDashboards.cto.body.debtScore,   value: `${data.debt_score.toFixed(1)}/10`, cls: scoreColor },
          { label: t.roleDashboards.cto.body.commits,      value: data.total_commits.toString() },
          { label: t.roleDashboards.cto.body.contributors, value: data.active_contributors.toString() },
          { label: t.roleDashboards.cto.body.churnRate,   value: formatShare(data.churn_rate, locale) },
        ].map((m) => (
          <div key={m.label} className="rounded-md bg-muted/40 p-3">
            <p className="text-[10px] uppercase text-muted-foreground">{m.label}</p>
            <p className={`mt-1 text-lg font-bold tabular-nums ${m.cls ?? "text-foreground"}`}>{m.value}</p>
          </div>
        ))}
      </div>

      {data.hotspot_files.length > 0 && (
        <div className="mb-3">
          <p className="mb-2 text-xs font-medium text-muted-foreground">{t.roleDashboards.cto.body.hotspotFiles}</p>
          <div className="space-y-1">
            {data.hotspot_files.slice(0, 5).map((f) => (
              <div key={f.file} className="flex items-center justify-between text-xs">
                <span className="flex-1 truncate font-mono text-foreground">{f.file}</span>
                <span className="ml-3 text-muted-foreground">{f.changes} {t.roleDashboards.cto.body.changes}</span>
                {f.bus_factor_risk && (
                  <span className="ml-2 text-destructive" role="img" aria-label={t.roleDashboards.cto.body.busFactorRisk}>⚠ {t.sweepMisc.busFactor}</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <p className="text-xs italic text-muted-foreground">{data.narrative}</p>
    </SectionCard>
  );
}

// ── Incident & Reliability ─────────────────────────────────────────────────────

export function IncidentSection({ data }: { data: IncidentData }) {
  const { t, locale } = useI18n();
  return (
    <SectionCard title={t.roleDashboards.cto.sections.incidentReliability} icon={<AlertTriangle className="h-4 w-4 text-yellow-400" aria-hidden="true" />}>
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: t.roleDashboards.cto.body.total,        value: data.total_incidents.toString() },
          { label: "MTTR",         value: data.mttr_hours !== null ? `${data.mttr_hours.toFixed(1)}h` : "N/A", warning: (data.mttr_hours ?? 0) > 4 },
          { label: t.roleDashboards.cto.body.slaBreaches, value: data.sla_breach_pct === null ? "N/A" : `${data.sla_breach_count} (${formatShare(Number(data.sla_breach_pct.toFixed(0)) / 100, locale, 0)})`, warning: (data.sla_breach_pct ?? 0) > 20 },
          { label: t.roleDashboards.cto.body.trend,        value: data.trend.charAt(0).toUpperCase() + data.trend.slice(1) },
        ].map((m) => (
          <div key={m.label} className="rounded-md bg-muted/40 p-3">
            <p className="text-[10px] uppercase text-muted-foreground">{m.label}</p>
            <p className={`mt-1 text-lg font-bold tabular-nums ${m.warning ? "text-orange-400" : "text-foreground"}`}>
              {m.value}
            </p>
          </div>
        ))}
      </div>

      <div className="mb-3 flex flex-wrap gap-2">
        {Object.entries(data.by_severity).map(([sev, cnt]) => (
          <div key={sev} className="flex items-center gap-1.5">
            <SeverityBadge severity={sev} />
            <span className="text-xs text-muted-foreground">{cnt as number}</span>
          </div>
        ))}
      </div>

      <p className="text-xs italic text-muted-foreground">{data.narrative}</p>
    </SectionCard>
  );
}

// ── Engineering Velocity ───────────────────────────────────────────────────────

/** The fewest sprints a trend is computed from (`velocity_agent.MIN_TREND_SPRINTS`). */
const MIN_TREND_SPRINTS = 6;

export function VelocitySection({ data }: { data: VelocityData }) {
  const { t, locale } = useI18n();
  // A report stored before the server stopped answering "flat" for too few sprints is caught by the count.
  const tooFew = data.sprints_analyzed > 0 && data.sprints_analyzed < MIN_TREND_SPRINTS;
  const trend = tooFew ? "" : data.velocity_trend;
  const trendText = tooFew
    ? t.roleDashboards.cto.body.notEnoughSprints
        .replace("{count}", String(data.sprints_analyzed))
        .replace("{min}", String(MIN_TREND_SPRINTS))
    : trend
      ? trend.charAt(0).toUpperCase() + trend.slice(1)
      : t.roleDashboards.cto.body.trendNoData;
  return (
    <SectionCard title={t.roleDashboards.cto.sections.engineeringVelocity} icon={<Zap className="h-4 w-4 text-yellow-400" aria-hidden="true" />}>
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: t.roleDashboards.cto.body.avgVelocity,   value: `${data.avg_velocity} ${t.roleDashboards.cto.body.pts}` },
          { label: t.roleDashboards.cto.body.trend,          value: trendText, icon: trend ? <TrendIcon trend={trend} /> : null },
          { label: t.roleDashboards.cto.body.predictability, value: formatShare(data.predictability_score, locale, 0), warning: data.predictability_score < 0.70 },
          { label: t.roleDashboards.cto.body.carryover,      value: formatShare(data.carryover_ratio, locale, 0), warning: data.carryover_ratio > 0.20 },
        ].map((m) => (
          <div key={m.label} className="rounded-md bg-muted/40 p-3">
            <p className="text-[10px] uppercase text-muted-foreground">{m.label}</p>
            <div className="mt-1 flex items-center gap-1">
              {m.icon}
              <p className={`text-lg font-bold tabular-nums ${m.warning ? "text-orange-400" : "text-foreground"}`}>
                {m.value}
              </p>
            </div>
          </div>
        ))}
      </div>

      {data.sprint_series.length > 0 && (
        <div className="mb-3">
          <p className="mb-2 text-xs font-medium text-muted-foreground">{t.roleDashboards.cto.body.sprintCompletionRate}</p>
          <div className="space-y-1.5">
            {data.sprint_series.slice(-6).map((s) => (
              <div key={s.sprint} className="flex items-center gap-2">
                <span className="w-24 truncate text-xs text-muted-foreground">{s.sprint}</span>
                <div className="h-4 flex-1 overflow-hidden rounded-sm bg-muted/30">
                  <div
                    className={`h-full rounded-sm ${
                      s.completion_rate_pct >= 80
                        ? "bg-emerald-500/50"
                        : s.completion_rate_pct >= 60
                        ? "bg-yellow-500/50"
                        : "bg-destructive/50"
                    }`}
                    style={{ width: `${Math.min(100, s.completion_rate_pct)}%` }}
                    role="progressbar"
                    aria-valuenow={Math.round(s.completion_rate_pct)}
                    aria-valuemin={0}
                    aria-valuemax={100}
                  />
                </div>
                <span className="w-10 text-right font-mono text-xs tabular-nums text-muted-foreground">
                  {formatShare(Number(s.completion_rate_pct.toFixed(0)) / 100, locale, 0)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      <p className="text-xs italic text-muted-foreground">{data.narrative}</p>
    </SectionCard>
  );
}
