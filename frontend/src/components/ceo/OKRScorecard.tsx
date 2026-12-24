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

export function OKRWeightedScorecard({ objectives, companyScore }: OKRScorecardProps) {
  const { t, locale } = useI18n();
  return (
    <div className="rounded-lg border border-border bg-card p-6">
      <div className="mb-6 flex items-end justify-between">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          <Target className="h-4 w-4" aria-hidden="true" />
          OKR Ağırlıklı Puan Kartı
        </h3>
        <div className="text-right">
          <p className="mb-1 text-xs text-muted-foreground">Şirket Puanı</p>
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
                    <span>Ağırlık: {formatPercentLocale(obj.weight, locale)}</span>
                    <span>Puan: {measured ? formatShare(obj.score, locale, 0) : t.analytics.benchmark.noData}</span>
                    <span className="font-semibold">
                      Ağ. Puan: {measured ? formatShare(weightedScore, locale, 0) : t.analytics.benchmark.noData}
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
            <p className="mb-1 text-xs text-muted-foreground">Ortalama Puan</p>
            <p className="text-lg font-bold">
              {formatShare(
                objectives.reduce((sum, o) => sum + o.score, 0) / objectives.length,
                locale,
                0
              )}
            </p>
          </div>
          <div className="rounded bg-muted/30 p-2">
            <p className="mb-1 text-xs text-muted-foreground">Ağırlıklı Ortalama</p>
            <p className="text-lg font-bold">{formatShare(companyScore, locale, 0)}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
