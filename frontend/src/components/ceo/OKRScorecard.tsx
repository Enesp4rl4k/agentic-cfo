"use client";

import { TrendingUp, Target } from "lucide-react";
import { formatShare } from "@/lib/format-amount";
import { formatPercentLocale } from "@/lib/utils";
import { type OKRObjective } from "./types";
import { useI18n } from "@/hooks/useI18n";
import type { MessageTree } from "@/lib/i18n";

interface OKRScorecardProps {
  objectives: OKRObjective[];
  companyScore: number;
  /** Every objective of the company, when `objectives` holds only the measured ones. */
  totalObjectives?: number;
}

function getMomentumIcon(momentum: string, t: MessageTree) {
  switch (momentum) {
    case "up":
      return <TrendingUp className="h-4 w-4 text-green-400" aria-label={t.sweepMisc.trendingUp} />;
    case "down":
      return (
        <TrendingUp
          className="h-4 w-4 rotate-180 text-red-400"
          aria-label={t.sweepMisc.trendingDown}
        />
      );
    default:
      return <span className="h-4 w-4 text-yellow-400" aria-label={t.sweepMisc.stable}>—</span>;
  }
}

// Possessive suffix of a number as read aloud in Turkish: 1'i, 2'si, 3'ü, 10'u, 20'si.
const ONES_SUFFIX = ["", "i", "si", "ü", "ü", "i", "sı", "si", "i", "u"];
const TENS_SUFFIX = ["", "u", "si", "u", "ı", "si", "ı", "i", "i", "ı"];

function turkishSuffix(n: number): string {
  return n % 10 ? ONES_SUFFIX[n % 10] : TENS_SUFFIX[(n / 10) % 10];
}

export function OKRWeightedScorecard({
  objectives,
  companyScore,
  totalObjectives = objectives.length,
}: OKRScorecardProps) {
  const { t, locale } = useI18n();
  const labels = t.roleDashboards.ceo.body.okrScorecard;
  // An objective with no measured key result arrives with score 0; that is missing, not zero.
  const scored = objectives.filter((o) => o.key_results.length > 0);
  const average = scored.reduce((sum, o) => sum + o.score, 0) / scored.length;
  return (
    <div className="rounded-lg border border-border bg-card p-6">
      <div className="mb-6 flex items-end justify-between">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          <Target className="h-4 w-4" aria-hidden="true" />
          {labels.title}
        </h3>
        <div className="text-right">
          <p className="mb-1 text-xs text-muted-foreground">{labels.companyScore}</p>
          <p className="text-3xl font-bold">{formatShare(companyScore, locale, 0)}</p>
        </div>
      </div>

      <div className="space-y-4">
        {objectives.map((obj) => {
          const weightedScore = obj.score * obj.weight;
          const measured = obj.key_results.length > 0;
          return (
            <div
              key={obj.objective_id}
              className="rounded border border-border bg-muted/20 p-4"
            >
              <div className="mb-2 flex items-start justify-between">
                <div className="flex-1">
                  <div className="mb-1 flex items-center gap-2">
                    <h4 className="text-sm font-medium">{obj.name}</h4>
                    {getMomentumIcon(obj.momentum, t)}
                  </div>
                  <div className="flex gap-2 text-xs text-muted-foreground">
                    <span>{labels.weight}: {formatPercentLocale(obj.weight, locale)}</span>
                    <span>{labels.score}: {measured ? formatShare(obj.score, locale, 0) : t.analytics.benchmark.noData}</span>
                    <span className="font-semibold">
                      {labels.weightedScore}: {measured ? formatShare(weightedScore, locale, 0) : t.analytics.benchmark.noData}
                    </span>
                  </div>
                </div>
              </div>

              {/* Progress bar */}
              <div
                className="mb-2 h-2 w-full overflow-hidden rounded bg-muted"
                role="progressbar"
                aria-valuenow={Math.round(obj.score * 100)}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="h-full rounded bg-gradient-to-r from-brass-500 to-copper-600"
                  style={{ width: `${obj.score * 100}%` }}
                />
              </div>

              {/* Key Results */}
              <div className="space-y-1">
                {obj.key_results.map((kr, idx) => (
                  <div key={idx} className="flex items-center justify-between text-xs">
                    <span className="text-muted-foreground">{kr.name}</span>
                    <span className="font-medium">{formatShare(kr.progress, locale)}</span>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {/* Summary */}
      <div className="mt-6 border-t border-border pt-4">
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded bg-muted/30 p-2">
            <p className="mb-1 text-xs text-muted-foreground">{labels.averageScore}</p>
            <p className="text-lg font-bold">
              {scored.length > 0 ? formatShare(average, locale, 0) : t.analytics.benchmark.noData}
            </p>
            {scored.length > 0 && (
              <p className="text-xs text-muted-foreground">
                {labels.measuredCount
                  .replace("{total}", String(totalObjectives))
                  .replace(
                    "{measured}",
                    locale.startsWith("tr") ? `${scored.length}'${turkishSuffix(scored.length)}` : String(scored.length),
                  )}
              </p>
            )}
          </div>
          <div className="rounded bg-muted/30 p-2">
            <p className="mb-1 text-xs text-muted-foreground">{labels.weightedAverage}</p>
            <p className="text-lg font-bold">{formatShare(companyScore, locale, 0)}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
