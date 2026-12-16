"use client";

export const dynamic = "force-dynamic";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertTriangle, Zap, RefreshCw } from "lucide-react";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { isForbidden } from "@/lib/forbidden";
import { useI18n } from "@/hooks/useI18n";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { BaselineSourceBadge } from "@/components/ui/baseline-source-badge";
import { SemanticMetricsPanel } from "@/components/ui/semantic-metrics-panel";
import {
  getSemanticMe,
  getLiveDataStatus,
  type LiveDataStatus,
  type MetricPoint,
} from "@/lib/api/semantic";

// ── Main Intelligence Page ────────────────────────────────────────────────────

export default function IntelligencePage() {
  const [semanticError, setSemanticError] = useState<unknown>(null);
  const [semanticMetrics, setSemanticMetrics] = useState<MetricPoint[]>([]);
  const [semanticPeriod, setSemanticPeriod] = useState<string | undefined>();
  const [liveStatus, setLiveStatus] = useState<LiveDataStatus | null>(null);
  const [semanticLoading, setSemanticLoading] = useState(true);
  const { t } = useI18n();
  const intel = t.intelligence;

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const [semantic, live] = await Promise.all([
          getSemanticMe(),
          getLiveDataStatus().catch(() => null),
        ]);
        if (cancelled) return;
        setSemanticMetrics(semantic.snapshot?.metrics ?? []);
        setSemanticPeriod(semantic.period_key);
        setLiveStatus(live);
      } catch (e) {
        if (!cancelled) {
          setSemanticMetrics([]);
          setLiveStatus(null);
          setSemanticError(e);
        }
      } finally {
        if (!cancelled) setSemanticLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const hasSemantic = semanticMetrics.length > 0;
  const baselineSource = liveStatus?.baseline_source ?? (hasSemantic ? "semantic" : "none");

  return (
    <main className="mx-auto max-w-screen-xl space-y-6 p-4 sm:p-6 lg:p-8">
      {/* Header */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Zap className="h-6 w-6 text-primary" />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold">{intel.title}</h1>
              {!isForbidden(semanticError) && <BaselineSourceBadge source={baselineSource} />}
            </div>
            <p className="text-sm text-muted-foreground">
              {intel.subtitle}
            </p>
            {liveStatus?.golden_path_ready && (
              <p className="text-xs text-emerald-400 mt-1">
                {intel.goldenPath}
              </p>
            )}
          </div>
        </div>
        <Button variant="outline" size="sm" onClick={() => window.location.reload()}>
          <RefreshCw className="h-4 w-4 mr-1" />
          {intel.refresh}
        </Button>
      </div>

      {/* Error */}
      {isForbidden(semanticError) && <NoPermissionNotice />}
      {semanticError !== null && !isForbidden(semanticError) && (
        <div role="alert" className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/8 p-4">
          <AlertTriangle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
          <p className="text-sm text-destructive">{t.roleGate.loadFailed}</p>
        </div>
      )}
      {/* Semantic metrics — available without CFO job when live sync / brief exists */}
      {hasSemantic && (
        <Card className="p-4">
          <SemanticMetricsPanel
            metrics={semanticMetrics}
            periodKey={semanticPeriod}
          />
        </Card>
      )}

      {/* Empty state */}
      {!semanticLoading && !hasSemantic && semanticError === null && (
        <Card className="flex flex-col items-center justify-center py-16 text-center">
          <Zap className="h-12 w-12 text-muted-foreground/40 mb-3" />
          <p className="font-medium">{intel.empty.heading}</p>
          <p className="text-sm text-muted-foreground max-w-sm mt-1">
            {intel.empty.bodyLong}
          </p>
          <Link
            href="/command-center"
            className="mt-4 text-sm text-primary hover:underline"
          >
            {intel.empty.ctaCommand}
          </Link>
        </Card>
      )}
    </main>
  );
}
