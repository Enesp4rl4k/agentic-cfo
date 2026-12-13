"use client";

import { Minus, TrendingDown, TrendingUp } from "lucide-react";
import { useI18n } from "@/hooks/useI18n";
import { useCurrencyFormat } from "@/hooks/useCurrencyFormat";
import { runwayKnown } from "@/lib/forecast-runway";
import { diffKnown, isKnown, nonNegative } from "@/lib/missing";
import { cn } from "@/lib/utils";
import type { ForecastScenario, RunwayBlock } from "@/types";

function KPICard({ label, value, sub, positive }: { label: string; value: string; sub?: string; positive?: boolean }) {
  // positive undefined: the figure is missing ("—"), neither a gain nor a loss.
  const TrendIcon = positive === undefined ? Minus : positive ? TrendingUp : TrendingDown;
  const colorCls = positive === undefined ? "text-muted-foreground" : positive ? "text-emerald-400" : "text-destructive";
  return (
    <div className="rounded-lg border border-border bg-card px-4 py-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <div className="mt-1 flex items-end gap-1.5">
        <p className={cn("text-lg font-semibold tabular-nums leading-none", colorCls)}>{value}</p>
        <TrendIcon className={cn("mb-0.5 h-3.5 w-3.5", colorCls)} aria-hidden="true" />
      </div>
      {sub && <p className="mt-0.5 text-xs text-muted-foreground">{sub}</p>}
    </div>
  );
}

/** The three headline scenario figures. A scenario that was not projected has no figure, so no delta either. */
export function ScenarioKpis({ base, opt, pes, cashGoneText, runwayStatus }: {
  base?: ForecastScenario;
  opt?: ForecastScenario;
  pes?: ForecastScenario;
  cashGoneText: string | null;
  runwayStatus?: RunwayBlock["status"];
}) {
  const fmt = useCurrencyFormat();
  const { t } = useI18n();
  const { kpi } = t.forecast;
  if (!base && !opt && !pes) return null;

  const net = (s?: ForecastScenario) => (s && s.computed !== false ? s.twelve_month_net : null);
  // Against the base when there is one; the delta of a missing figure is missing.
  const against = (s?: ForecastScenario) => (base ? diffKnown(net(s), net(base)) : net(s));
  const runway = (s: ForecastScenario) =>
    s.runway_months != null
      ? cashGoneText ?? (s.runway_months < 1 ? t.forecast.runway.underMonth : kpi.runway.replace("{count}", String(s.runway_months)))
      : runwayKnown(runwayStatus) ? kpi.runwayStable : kpi.runwayUnknown;
  const optDelta = against(opt);
  const pesDelta = against(pes);

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      {base && <KPICard label={kpi.baseNet} value={fmt(net(base))} sub={runway(base)} positive={nonNegative(net(base))} />}
      {opt && (
        <KPICard
          label={kpi.optimisticUpside}
          value={base && isKnown(optDelta) ? `+${fmt(optDelta)}` : fmt(optDelta)}
          sub={kpi.vsBase}
          positive={isKnown(optDelta) ? true : undefined}
        />
      )}
      {pes && (
        <KPICard label={kpi.pessimisticDownside} value={fmt(pesDelta)} sub={kpi.vsBase} positive={isKnown(pesDelta) ? false : undefined} />
      )}
    </div>
  );
}
