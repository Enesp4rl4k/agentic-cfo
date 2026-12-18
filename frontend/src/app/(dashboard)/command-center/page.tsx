"use client";

import Link from "next/link";
import { useSession } from "next-auth/react";
import { useQuery } from "@tanstack/react-query";
import { baslangicDurumu } from "@/lib/api/baslangic";
import { hasRoleClass } from "@/lib/roles";
import { Activity, RefreshCw, AlertCircle, Building2 } from "lucide-react";
import { FileDown, Loader2 as Loader } from "lucide-react";
import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";
import { useI18n } from "@/hooks/useI18n";
import { useContextSummary, useActiveCFOJob, useFullContext } from "@/hooks/useCompanyContext";
import { apiClient } from "@/lib/api/client";
import { CrossAgentIntelligence } from "@/components/ui/cross-agent-intelligence";
import { DecisionBriefPanel } from "@/components/ui/decision-brief-panel";
import { getDecisionBrief, getSemanticHistory, getLiveDataStatus, getSemanticMe, rebuildSemantic, approveDecisionBrief, type DecisionBrief, type SemanticPeriodSummary, type LiveDataStatus } from "@/lib/api/semantic";
import { ConflictCard } from "@/components/command-center/ConflictCard";
import { LedgerCard } from "@/components/command-center/LedgerCard";
import { ReviewQueueCard } from "@/components/command-center/ReviewQueueCard";
import { DecisionLogPanel } from "@/components/ui/decision-log-panel";
import { MacroStressTestCard } from "@/components/macro/MacroStressTestCard";
import { NoPermissionNotice, RequestFailureNotice } from "@/components/ui/no-permission-notice";
import { isForbidden } from "@/lib/forbidden";
import { shouldRetryQuery } from "@/lib/query-retry";
import { brand } from "@/lib/branding";
import { businessToday } from "@/lib/businessDate";

// ── Components ────────────────────────────────────────────────────────────────

function CompanyHealthGauge({ avgScore, subtitle }: { avgScore: number; subtitle?: string }) {
  const { t } = useI18n();
  const color = avgScore >= 75 ? "text-emerald-400" : avgScore >= 60 ? "text-yellow-400" : "text-red-400";
  const r = 50;
  const circ = 2 * Math.PI * r;
  const dash = (avgScore / 100) * circ;

  return (
    <div className="flex flex-col items-center gap-2">
      <svg width="140" height="140" viewBox="0 0 140 140" aria-hidden="true">
        <circle cx="70" cy="70" r={r} fill="none" stroke="currentColor"
          className="text-muted/20" strokeWidth="12" />
        <circle cx="70" cy="70" r={r} fill="none" stroke="currentColor"
          className={color} strokeWidth="12"
          strokeDasharray={`${dash} ${circ}`}
          strokeLinecap="round"
          transform="rotate(-90 70 70)" />
        <text x="70" y="75" textAnchor="middle" fontSize="28" fontWeight="bold"
          fill="currentColor" className={color}>
          {avgScore.toFixed(0)}
        </text>
      </svg>
      <div className="text-center">
        <p className="text-sm font-semibold">{t.ccPage.companyHealth}</p>
        <p className="text-xs text-muted-foreground">{subtitle ?? t.ccPage.nineAgentAvg}</p>
      </div>
    </div>
  );
}

// ── Skeleton ──────────────────────────────────────────────────────────────────

function CommandCenterSkeleton() {
  const { t } = useI18n();
  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8" aria-busy="true" aria-label={t.ccPage.loadingAria}>
      <div className="h-8 w-64 animate-pulse rounded bg-muted" />
      <div className="rounded-lg border border-border bg-card p-6">
        <div className="flex flex-wrap items-center gap-8">
          <div className="h-36 w-36 animate-pulse rounded-full bg-muted" />
          <div className="flex-1 grid grid-cols-4 gap-4">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-12 animate-pulse rounded bg-muted" />
            ))}
          </div>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {[...Array(9)].map((_, i) => (
          <div key={i} className="h-48 animate-pulse rounded-lg bg-muted" />
        ))}
      </div>
    </div>
  );
}

// ── Generate Board Deck (the CEO synthesis the deck is built from) ───────────

function GenerateDeckButton() {
  const { t } = useI18n();
  const activeCfoJobId = useActiveCFOJob();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function generateDeck() {
    if (!activeCfoJobId) {
      setMsg(t.commandCenter.deckNoJob);
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const res = await apiClient.post(`/ceo/analyze-from-job/${activeCfoJobId}`, {});
      const data = (res.data as { data?: { board_deck?: unknown }; board_deck?: unknown })?.data ?? res.data;
      setMsg((data as { board_deck?: unknown })?.board_deck ? t.commandCenter.deckGenerated : t.commandCenter.deckSynthesis);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : t.commandCenter.deckFailed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        disabled={busy || !activeCfoJobId}
        onClick={() => void generateDeck()}
        className="inline-flex items-center gap-1.5 rounded-md border border-primary/40 bg-primary/10 px-3 py-1.5 text-xs font-medium text-primary hover:bg-primary/20 disabled:opacity-50"
      >
        {busy ? <Loader className="h-3 w-3 animate-spin" aria-hidden="true" /> : <FileDown className="h-3 w-3" aria-hidden="true" />}
        {t.ccPage.generateDeck}
      </button>
      {msg && <p className="max-w-[220px] text-right text-[10px] text-muted-foreground">{msg}</p>}
    </div>
  );
}

// ── Download Board Deck Button ────────────────────────────────────────────────

function DownloadBoardDeckButton() {
  const { t } = useI18n();
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDownload() {
    setDownloading(true);
    setError(null);
    try {
      const res = await apiClient.get("/reports/unified/pdf", {
        responseType: "blob",
      });
      const url = URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `yonetim-raporu-${businessToday()}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(t.commandCenter.pdfError);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        onClick={handleDownload}
        disabled={downloading}
        aria-label={t.commandCenter.pdfAria}
        className={cn(
          "flex shrink-0 items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground",
          "hover:opacity-90 transition-state press-feedback disabled:opacity-50"
        )}
      >
        {downloading
          ? <><Loader className="h-3 w-3 animate-spin" aria-hidden="true" />{t.commandCenter.pdfDownloading}…</>
          : <><FileDown className="h-3 w-3" aria-hidden="true" />{t.commandCenter.pdfDownload}</>
        }
      </button>
      {error && (
        <p className="text-[10px] text-destructive max-w-[160px] text-right">{error}</p>
      )}
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

/** The command centre could not be read. A role the server refuses (a viewer) is told so; it is not an analysis that failed. */
function CommandCenterYuklenemedi({ error, onRetry }: Readonly<{ error: unknown; onRetry: () => void }>) {
  const { t } = useI18n();
  if (isForbidden(error)) return <NoPermissionNotice className="p-6" />;
  return (
    <div className="flex flex-col items-center justify-center py-20 px-6 text-center">
      <div className="mb-4 rounded-full bg-destructive/10 p-4">
        <AlertCircle className="h-8 w-8 text-destructive" aria-hidden="true" />
      </div>
      <h2 className="text-base font-semibold">{t.ccPage.analysisFailed}</h2>
      <p className="mt-1.5 max-w-xs text-sm text-muted-foreground">
        {t.ccPage.loadFailedBody}
      </p>
      <button
        onClick={onRetry}
        className="mt-5 flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90"
      >
        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
        {t.ccPage.retry}
      </button>
    </div>
  );
}

export default function CommandCenterPage() {
  const { t, locale } = useI18n();
  // Context summary — which agents have run, company name
  const { data: ctxSummary } = useContextSummary();

  // Full context — for cross-agent intelligence
  const { data: fullCtx } = useFullContext();

  // Has the company any finished analysis? The first-steps endpoint says so from the company's own data; the page
  // sends no analysis request of its own (an analysis needs inputs it does not have).
  const durum = useQuery({ queryKey: ["baslangic-durum"], queryFn: baslangicDurumu, staleTime: 60_000, retry: shouldRetryQuery });
  const { data: session } = useSession();
  const canUpload = hasRoleClass(session?.user?.role, "contributor");
  const [briefTried, setBriefTried] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const [brief, setBrief] = useState<DecisionBrief | null>(null);
  // A brief that could not be read (403 or a failure) is not "no brief yet": the panel's empty text would say that.
  const [briefError, setBriefError] = useState<unknown>(null);
  const [periodHistory, setPeriodHistory] = useState<SemanticPeriodSummary[]>([]);
  const [selectedPeriod, setSelectedPeriod] = useState<string | undefined>();
  const [rebuildingBrief, setRebuildingBrief] = useState(false);
  const [approvingBrief, setApprovingBrief] = useState(false);
  const [liveStatus, setLiveStatus] = useState<LiveDataStatus | null>(null);
  const [semanticMetrics, setSemanticMetrics] = useState<Record<string, number>>({});

  const loadBrief = async (periodKey?: string) => {
    try {
      const res = await getDecisionBrief(periodKey);
      setBrief(res.brief);
      setBriefError(null);
      if (!selectedPeriod) setSelectedPeriod(res.period_key);
    } catch (e) {
      setBrief(null);
      setBriefError(e);
    } finally {
      setBriefTried(true);
    }
  };

  useEffect(() => {
    let cancelled = false;
    // The brief is what the page waits for: it is asked for at once, not after the side reads.
    void loadBrief(selectedPeriod);
    void (async () => {
      try {
        const periods = await getSemanticHistory(12);
        if (!cancelled) setPeriodHistory(periods);
        const live = await getLiveDataStatus();
        if (!cancelled) setLiveStatus(live);
        const sem = await getSemanticMe();
        if (!cancelled && sem.snapshot?.metrics) {
          const map: Record<string, number> = {};
          for (const m of sem.snapshot.metrics) {
            if (typeof m.value === "number") map[m.metric_id] = m.value;
          }
          setSemanticMetrics(map);
        }
      } catch {
        if (!cancelled) setPeriodHistory([]);
      }
    })();
    return () => {
      cancelled = true;
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- refresh when context or the chosen period changes
  }, [fullCtx?.updated_at, ctxSummary?.company_name, selectedPeriod]);

  async function handleRefresh() {
    setRefreshing(true);
    try {
      await Promise.all([durum.refetch(), loadBrief(selectedPeriod)]);
    } finally {
      setRefreshing(false);
    }
  }

  async function handleApproveBrief() {
    setApprovingBrief(true);
    try {
      const res = await approveDecisionBrief(selectedPeriod);
      setBrief(res.brief);
    } finally {
      setApprovingBrief(false);
    }
  }

  async function handleRebuildBrief() {
    setRebuildingBrief(true);
    try {
      await rebuildSemantic();
      const periods = await getSemanticHistory(12);
      setPeriodHistory(periods);
      await loadBrief(selectedPeriod);
    } finally {
      setRebuildingBrief(false);
    }
  }

  if (!brief && (durum.isLoading || !briefTried)) return <CommandCenterSkeleton />;

  // The first-steps endpoint says whether the company has any finished analysis.
  const hasNoData = durum.data ? durum.data.tamamlanan_analiz === 0 : false;

  if (!brief && hasNoData) {
    return (
      <div className="flex flex-col items-center justify-center px-6 py-20 text-center" data-testid="cc-no-data">
        <div className="mb-4 rounded-full bg-muted p-4">
          <Activity className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
        </div>
        <h2 className="text-base font-semibold">{t.ccPage.noDataTitle}</h2>
        <p className="mt-1.5 max-w-xs text-sm text-muted-foreground">{t.ccPage.noDataBody}</p>
        <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
          {canUpload && (
            <Link
              href="/baglan"
              className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              {t.ccPage.noDataUpload}
            </Link>
          )}
          <Link href="/baslangic" className="text-sm font-medium text-primary hover:underline">
            {t.ccPage.noDataGuide}
          </Link>
        </div>
      </div>
    );
  }

  if (durum.isError && !brief) return <CommandCenterYuklenemedi error={durum.error} onRetry={() => void handleRefresh()} />;

  return (
    <main className="mx-auto max-w-screen-2xl space-y-6 p-4 sm:p-6 lg:p-8">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-center gap-3">
          <Activity className="h-6 w-6 text-primary" aria-hidden="true" />
          <div>
            <h1 className="text-xl font-bold">{t.ccPage.heading}</h1>
            <p className="text-sm text-muted-foreground">
              {ctxSummary?.company_name
                ? <><Building2 className="inline h-3.5 w-3.5 mr-1 opacity-60" aria-hidden="true" />{ctxSummary.company_name} · </>
                : null}
              {brand.name}
              {liveStatus?.live_sync_enabled && (
                <span className="ml-1 rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-medium text-emerald-400">
                  {t.ccPage.liveSync} · {liveStatus.baseline_source}
                </span>
              )}
            </p>
          </div>
        </div>
        <button
          onClick={() => void handleRefresh()}
          disabled={refreshing}
          aria-label={t.ccPage.refreshAria}
          className="flex shrink-0 items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted disabled:opacity-50 transition-colors"
        >
          <RefreshCw className={cn("h-3 w-3", refreshing && "animate-spin")} aria-hidden="true" />
          {refreshing ? t.ccPage.refreshing : t.ccPage.refresh}
        </button>

        {/* Unified PDF Export */}
        <GenerateDeckButton />
        <DownloadBoardDeckButton />
      </div>

      {briefError && !brief ? (
        <RequestFailureNotice error={briefError} message={t.roleGate.loadFailed} />
      ) : (
      <DecisionBriefPanel
        brief={brief}
        periodOptions={periodHistory}
        selectedPeriod={selectedPeriod}
        onPeriodChange={(pk) => setSelectedPeriod(pk)}
        onRebuild={() => void handleRebuildBrief()}
        rebuilding={rebuildingBrief}
        onApprove={() => void handleApproveBrief()}
        approving={approvingBrief}
      />
      )}

      {brief && brief.health_score != null && (
        <div className="rounded-lg border border-border bg-card p-6">
          <CompanyHealthGauge avgScore={brief.health_score} subtitle={t.ccPage.semanticBrief} />
        </div>
      )}

      {/* Cross-agent conflict surface */}
      <ReviewQueueCard />
      <LedgerCard />
      <ConflictCard />

      {/* Karar Defteri — decided → expected → measured, newest first. */}
      <DecisionLogPanel />

      {/* TCMB Live Macro Stress Testing & FX/Rate Shock Simulator */}
      <MacroStressTestCard />

      {/* Cross-Agent Intelligence — rule-based, instant, no LLM cost */}
      {fullCtx && (
        <CrossAgentIntelligence
          context={fullCtx}
          semanticMetrics={semanticMetrics}
          className="rounded-lg border border-border bg-card p-5"
        />
      )}

      {/* Footer note */}
      <div className="rounded-lg border border-border bg-muted/30 p-4 text-center">
        <p className="text-xs text-muted-foreground">
          {brief?.generated_at
            ? t.ccPage.lastUpdated.replace("{when}", new Date(brief.generated_at).toLocaleString(locale === "tr" ? "tr-TR" : "en-US"))
            : t.ccPage.footerHint}
        </p>
      </div>
    </main>
  );
}
