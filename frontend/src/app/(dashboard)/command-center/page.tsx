"use client";

import { type ElementType } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import { useQuery } from "@tanstack/react-query";
import { baslangicDurumu } from "@/lib/api/baslangic";
import { hasRoleClass } from "@/lib/roles";
import {
  Crown, DollarSign, Cpu, Megaphone, Layers, Users,
  ShieldCheck, AlertTriangle, FileSearch, Activity,
  TrendingUp, TrendingDown, Minus, Zap, Shield, RefreshCw, AlertCircle,
  Building2,
} from "lucide-react";
import { FileDown, Loader2 as Loader } from "lucide-react";
import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";
import { useCommandCenter } from "@/hooks/useCFO";
import { useI18n } from "@/hooks/useI18n";
import type { MessageTree } from "@/lib/i18n";
import { useContextSummary, useActiveCFOJob, useFullContext } from "@/hooks/useCompanyContext";
import { apiClient } from "@/lib/api/client";
import { CrossAgentIntelligence } from "@/components/ui/cross-agent-intelligence";
import { DecisionBriefPanel } from "@/components/ui/decision-brief-panel";
import { getDecisionBrief, getSemanticHistory, getLiveDataStatus, getSemanticMe, rebuildSemantic, approveDecisionBrief, type DecisionBrief, type SemanticPeriodSummary, type LiveDataStatus } from "@/lib/api/semantic";
import { ConflictCard } from "@/components/command-center/ConflictCard";
import { LedgerCard } from "@/components/command-center/LedgerCard";
import { CSuiteLedgerCard } from "@/components/command-center/CSuiteLedgerCard";
import { ReviewQueueCard } from "@/components/command-center/ReviewQueueCard";
import { DecisionLogPanel } from "@/components/ui/decision-log-panel";
import { MacroStressTestCard } from "@/components/macro/MacroStressTestCard";
import type { AgentHealthItem, CrossRiskItem, QuickWinItem } from "@/lib/api/cfo";
import { brand } from "@/lib/branding";
import { businessToday } from "@/lib/businessDate";
import { codeLabel } from "@/lib/i18n/codes";

function agentName(t: MessageTree, name: string): string {
  return (t.codesAgent as Record<string, string>)[name] ?? name;
}

// ── Types (re-use API types, add icon/color locally) ──────────────────────────

type AgentHealth = AgentHealthItem & {
  icon: ElementType;
  color: string;
};

// Map agent names → icons (monochrome institutional terminal)
const AGENT_META: Record<string, { icon: ElementType; color: string }> = {
  CFO:             { icon: DollarSign,  color: "text-foreground" },
  CEO:             { icon: Crown,       color: "text-foreground" },
  CTO:             { icon: Cpu,         color: "text-foreground" },
  CMO:             { icon: Megaphone,   color: "text-foreground" },
  COO:             { icon: Layers,      color: "text-foreground" },
  CHRO:            { icon: Users,       color: "text-foreground" },
  Compliance:      { icon: ShieldCheck, color: "text-foreground" },
  Risk:            { icon: Shield,      color: "text-foreground" },
  "Internal Audit":{ icon: FileSearch,  color: "text-foreground" },
};

const DEFAULT_META = { icon: Activity, color: "text-muted-foreground" };

function enrichAgent(a: AgentHealthItem): AgentHealth {
  const meta = AGENT_META[a.agent] ?? DEFAULT_META;
  return { ...a, ...meta };
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function getStatusColor(status: AgentHealth["status"]): string {
  switch (status) {
    case "excellent": return "bg-emerald-500/10 text-emerald-500 border-emerald-500/20";
    case "good":      return "bg-blue-500/10 text-blue-500 border-blue-500/20";
    case "warning":   return "bg-amber-500/10 text-amber-500 border-amber-500/20";
    case "critical":  return "bg-red-500/10 text-red-500 border-red-500/20";
  }
}

function getSeverityStyle(severity: CrossRiskItem["severity"]): string {
  switch (severity) {
    case "critical": return "bg-red-500/10 text-red-400 border-red-500/30";
    case "high":     return "bg-orange-500/10 text-orange-400 border-orange-500/30";
    case "medium":   return "bg-yellow-500/10 text-yellow-400 border-yellow-500/30";
    case "low":      return "bg-blue-500/10 text-blue-400 border-blue-500/30";
    default:         return "bg-muted text-muted-foreground border-border";
  }
}

function getEffortStyle(effort: QuickWinItem["effort"]): string {
  switch (effort) {
    case "low":    return "bg-emerald-500/20 text-emerald-400";
    case "medium": return "bg-yellow-500/20 text-yellow-400";
    case "high":   return "bg-red-500/20 text-red-400";
    default:       return "bg-muted text-muted-foreground";
  }
}

function TrendIcon({ trend }: { trend?: "up" | "down" | "stable" }) {
  if (trend === "up")     return <TrendingUp   className="h-3 w-3 text-emerald-400" aria-hidden="true" />;
  if (trend === "down")   return <TrendingDown className="h-3 w-3 text-red-400" aria-hidden="true" />;
  if (trend === "stable") return <Minus        className="h-3 w-3 text-muted-foreground" aria-hidden="true" />;
  return null;
}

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

function AgentCard({ agent }: { agent: AgentHealth }) {
  const { t } = useI18n();
  const Icon = agent.icon;
  const healthColor = agent.health_score >= 75 ? "text-emerald-400" : agent.health_score >= 60 ? "text-yellow-400" : "text-red-400";

  return (
    <div className="rounded-lg border border-border bg-card p-4 hover:border-primary/40 transition-colors">
      {/* Header */}
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Icon className={cn("h-5 w-5", agent.color)} aria-hidden="true" />
          <span className="font-semibold text-sm">{agentName(t, agent.agent)}</span>
        </div>
        <span className={cn("text-xl font-bold tabular-nums", healthColor)}>
          {agent.health_score}
        </span>
      </div>

      {/* Status badge */}
      <div className={cn("mb-3 rounded border px-2 py-1 text-xs font-medium", getStatusColor(agent.status))}>
        {codeLabel(t, "health", agent.status)}
      </div>

      {/* Top alert */}
      {agent.top_alert && (
        <div className="mb-3 flex items-start gap-2 rounded bg-muted/40 px-2 py-1.5">
          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-amber-400" aria-hidden="true" />
          <p className="text-xs text-muted-foreground">{agent.top_alert}</p>
        </div>
      )}

      {/* KPIs */}
      <div className="space-y-1.5">
        {agent.kpis.map((kpi, i) => (
          <div key={i} className="flex items-center justify-between text-xs">
            <span className="text-muted-foreground">{kpi.label}</span>
            <div className="flex items-center gap-1">
              <span className="font-medium tabular-nums">{kpi.value}</span>
              <TrendIcon trend={kpi.trend} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function CrossRiskCard({ risk }: { risk: CrossRiskItem }) {
  const { t } = useI18n();
  return (
    <div className={cn("rounded-lg border p-4", getSeverityStyle(risk.severity))}>
      <div className="mb-2 flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <span className="font-semibold text-sm">{risk.title}</span>
            <span className={cn("rounded-full px-2 py-0.5 text-[10px] font-semibold border", getSeverityStyle(risk.severity))}>
              {codeLabel(t, "severity", risk.severity)}
            </span>
          </div>
          <p className="text-xs opacity-80">{risk.impact}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-1 mt-2">
        {risk.domains.map((d) => (
          <span key={d} className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
            {agentName(t, d)}
          </span>
        ))}
      </div>
    </div>
  );
}

function QuickWinCard({ win }: { win: QuickWinItem }) {
  const { t } = useI18n();
  return (
    <div className="rounded-lg border border-border bg-muted/20 p-4">
      <div className="mb-2 flex items-start justify-between gap-2">
        <span className="flex-1 font-medium text-sm">{win.action}</span>
        <span className={cn("shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium uppercase", getEffortStyle(win.effort))}>
          {win.effort}
        </span>
      </div>
      <p className="mb-1 text-xs text-muted-foreground">{win.estimated_impact}</p>
      <p className="text-xs text-muted-foreground">{t.ccPage.owner.replace("{owner}", win.owner)}</p>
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

export default function CommandCenterPage() {
  const { t, locale } = useI18n();
  const searchParams = useSearchParams();
  const urlJobId = searchParams.get("job");

  // Use context job ID as fallback when URL param is absent
  const contextJobId = useActiveCFOJob();
  const jobId = urlJobId ?? contextJobId;

  // Context summary — which agents have run, company name
  const { data: ctxSummary } = useContextSummary();

  // Full context — for cross-agent intelligence
  const { data: fullCtx } = useFullContext();

  const { data, isLoading, isError, error, refetch, isFetching } = useCommandCenter(jobId);
  // Has the company any finished analysis? The page's own agent call answers 400 whenever it is sent no inputs,
  // so it cannot tell "no data" from "has data"; the first-steps endpoint can.
  const durum = useQuery({ queryKey: ["baslangic-durum"], queryFn: baslangicDurumu, staleTime: 60_000, retry: 1 });
  const { data: session } = useSession();
  const canUpload = hasRoleClass(session?.user?.role, "contributor");
  const [briefTried, setBriefTried] = useState(false);

  const [brief, setBrief] = useState<DecisionBrief | null>(null);
  const [periodHistory, setPeriodHistory] = useState<SemanticPeriodSummary[]>([]);
  const [selectedPeriod, setSelectedPeriod] = useState<string | undefined>();
  const [rebuildingBrief, setRebuildingBrief] = useState(false);
  const [approvingBrief, setApprovingBrief] = useState(false);
  const [showAgentHealth, setShowAgentHealth] = useState(false);
  const [liveStatus, setLiveStatus] = useState<LiveDataStatus | null>(null);
  const [semanticMetrics, setSemanticMetrics] = useState<Record<string, number>>({});

  const loadBrief = async (periodKey?: string) => {
    try {
      const res = await getDecisionBrief(periodKey);
      setBrief(res.brief);
      if (!selectedPeriod) setSelectedPeriod(res.period_key);
    } catch {
      setBrief(null);
    } finally {
      setBriefTried(true);
    }
  };

  useEffect(() => {
    let cancelled = false;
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
      await loadBrief(selectedPeriod);
    })();
    return () => {
      cancelled = true;
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- refresh when context or fetch cycle updates
  }, [fullCtx?.updated_at, ctxSummary?.company_name, isFetching, selectedPeriod]);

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

  // Enrich API agents with icons/colors
  const agents: AgentHealth[] = (data?.agents ?? []).map(enrichAgent);
  const crossRisks: CrossRiskItem[] = data?.cross_risks ?? [];
  const quickWins: QuickWinItem[] = data?.quick_wins ?? [];

  const avgScore = brief?.health_score
    ?? (agents.length
      ? agents.reduce((sum, a) => sum + a.health_score, 0) / agents.length
      : 0);
  const criticalCount = agents.filter(a => a.status === "critical").length;
  const warningCount = agents.filter(a => a.status === "warning").length;
  const criticalRisks = crossRisks.filter(r => r.severity === "critical" || r.severity === "high").length;

  if (!brief && (isLoading || durum.isLoading || !briefTried)) return <CommandCenterSkeleton />;

  // The server's own code says "nothing to analyse"; a status alone does not (a 400 can be many things).
  const noInput = isError && (error as { code?: string } | null)?.code === "no_input";
  const hasNoData = durum.data ? durum.data.tamamlanan_analiz === 0 : noInput;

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
              href="/upload"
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

  if (isError && !noInput && !brief) {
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
          onClick={() => refetch()}
          className="mt-5 flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          {t.ccPage.retry}
        </button>
      </div>
    );
  }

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
          onClick={() => refetch()}
          disabled={isFetching}
          aria-label={t.ccPage.refreshAria}
          className="flex shrink-0 items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted disabled:opacity-50 transition-colors"
        >
          <RefreshCw className={cn("h-3 w-3", isFetching && "animate-spin")} aria-hidden="true" />
          {isFetching ? t.ccPage.refreshing : t.ccPage.refresh}
        </button>

        {/* Unified PDF Export */}
        <GenerateDeckButton />
        <DownloadBoardDeckButton />
      </div>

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

      {/* Company health summary — secondary when brief exists */}
      <div className="rounded-lg border border-border bg-card p-6">
        <div className="flex flex-wrap items-center gap-8">
          <CompanyHealthGauge
            avgScore={avgScore}
            subtitle={brief ? t.ccPage.semanticBrief : t.ccPage.nineAgentAvg}
          />

          {agents.length > 0 && (
          <div className="flex-1 grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="text-center">
              <p className="text-2xl font-bold text-emerald-400">
                {agents.filter(a => a.status === "excellent").length}
              </p>
              <p className="text-xs text-muted-foreground">{t.codes.health.excellent}</p>
            </div>
            <div className="text-center">
              <p className="text-2xl font-bold text-blue-400">
                {agents.filter(a => a.status === "good").length}
              </p>
              <p className="text-xs text-muted-foreground">{t.codes.health.good}</p>
            </div>
            <div className="text-center">
              <p className={cn("text-2xl font-bold", warningCount > 0 ? "text-amber-400" : "text-muted-foreground")}>
                {warningCount}
              </p>
              <p className="text-xs text-muted-foreground">{t.codes.health.warning}</p>
            </div>
            <div className="text-center">
              <p className={cn("text-2xl font-bold", criticalCount > 0 ? "text-red-400" : "text-muted-foreground")}>
                {criticalCount}
              </p>
              <p className="text-xs text-muted-foreground">{t.codes.health.critical}</p>
            </div>
          </div>
          )}
        </div>

        {(criticalCount > 0 || criticalRisks > 0) && (
          <div className="mt-4 flex items-start gap-2 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
            <p className="text-sm text-amber-400">
              {criticalCount > 0 && t.ccPage.agentsNeedAttention.replace("{n}", String(criticalCount))}
              {criticalCount > 0 && criticalRisks > 0 && " · "}
              {criticalRisks > 0 && t.ccPage.highRisks.replace("{n}", String(criticalRisks))}
            </p>
          </div>
        )}
      </div>

      {/* Cross-agent conflict surface */}
      <ReviewQueueCard />
      <LedgerCard />
      <CSuiteLedgerCard />
      <ConflictCard />

      {/* Agent grid — collapsed when semantic brief is primary */}
      {agents.length > 0 && (
      <div>
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">{t.ccPage.agentHealthStatus}</h2>
          {brief && (
            <button
              type="button"
              onClick={() => setShowAgentHealth((v) => !v)}
              className="text-xs text-muted-foreground hover:text-foreground"
            >
              {showAgentHealth ? t.ccPage.hideDetails : t.ccPage.showAgentHealth}
            </button>
          )}
        </div>
        {(!brief || showAgentHealth) && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {agents.map((agent) => (
              <AgentCard key={agent.agent} agent={agent} />
            ))}
          </div>
        )}
        {brief && !showAgentHealth && agents.length > 0 && (
          <p className="text-xs text-muted-foreground">
            {t.ccPage.agentsTracked.replace("{n}", String(agents.length))}
          </p>
        )}
      </div>
      )}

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

      {/* Cross-domain risks */}
      {crossRisks.length > 0 && (
        <div className="rounded-lg border border-border bg-card p-5">
          <div className="mb-4 flex items-center gap-2">
            <Shield className="h-4 w-4 text-red-400" aria-hidden="true" />
            <h2 className="text-sm font-semibold">{t.ccPage.crossDomainRisks}</h2>
            <span className="rounded-full bg-red-500/10 px-2 py-0.5 text-xs font-medium text-red-400">
              {crossRisks.length}
            </span>
          </div>
          <div className="space-y-3">
            {crossRisks.map((risk) => (
              <CrossRiskCard key={risk.id} risk={risk} />
            ))}
          </div>
        </div>
      )}

      {/* Quick wins */}
      {quickWins.length > 0 && (
        <div className="rounded-lg border border-border bg-card p-5">
          <div className="mb-4 flex items-center gap-2">
            <Zap className="h-4 w-4 text-primary" aria-hidden="true" />
            <h2 className="text-sm font-semibold">{t.ccPage.quickWins}</h2>
            <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-[color:var(--tc-ember-text)]">
              {quickWins.length}
            </span>
          </div>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {quickWins.map((win, i) => (
              <QuickWinCard key={i} win={win} />
            ))}
          </div>
        </div>
      )}

      {/* Footer note */}
      <div className="rounded-lg border border-border bg-muted/30 p-4 text-center">
        <p className="text-xs text-muted-foreground">
          {data?.generated_at
            ? t.ccPage.lastUpdated.replace("{when}", new Date(data.generated_at).toLocaleString(locale === "tr" ? "tr-TR" : "en-US"))
            : t.ccPage.footerHint}
        </p>
      </div>
    </main>
  );
}
