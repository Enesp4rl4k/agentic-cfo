"use client";
/**
 * CrossAgentIntelligence — "Tüm agentlar birlikte ne söylüyor?"
 *
 * Reads CompanyContext and surfaces cross-domain correlations:
 *   - CFO cash crisis + CHRO high attrition + CTO low velocity = "talent-cash cascade"
 *   - CMO rising CAC + CFO shrinking margins = "growth efficiency crisis"
 *   - Risk open items + Audit coverage gaps = "regulatory exposure"
 *
 * Shown in Command Center and optionally on any page.
 */

import { useMemo } from "react";
import { AlertTriangle, TrendingDown, Users, Cpu, Megaphone, DollarSign, Shield, Zap, MessageSquare } from "lucide-react";
import { cn } from "@/lib/utils";
import { useI18n } from "@/hooks/useI18n";
import { metricChipLabel } from "@/lib/metric-label";
import type { ContextSummary } from "@/lib/api/context";
import type { CompanyContext } from "@/lib/api/context";
import { formatShare } from "@/lib/format-amount";
import { periodOpex } from "@/lib/period-opex";
import { techRisk } from "@/lib/tech-risk";
import { isRecord, num } from "@/lib/wire";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface CrossInsight {
  id: string;
  severity: "critical" | "high" | "medium" | "info";
  title: string;
  description: string;
  domains: string[];
  recommendation: string;
  chatPrompt: string;  // Pre-filled question for agent chat
  metric_ids?: string[];
}

function numMetric(metrics: Record<string, number> | undefined, id: string): number | null {
  if (!metrics || metrics[id] == null) return null;
  const v = Number(metrics[id]);
  return Number.isFinite(v) ? v : null;
}

function detectCrossInsights(
  ctx: CompanyContext,
  semanticMetrics?: Record<string, number>,
): CrossInsight[] {
  const insights: CrossInsight[] = [];

  const cfo  = ctx.last_cfo_result as Record<string, unknown> | null;
  const chro = ctx.last_chro_result as Record<string, unknown> | null;
  const cto  = ctx.last_cto_result  as Record<string, unknown> | null;
  const cmo  = ctx.last_cmo_result  as Record<string, unknown> | null;
  const risk = ctx.last_risk_result as Record<string, unknown> | null;

  const pnl      = (cfo?.pnl      as Record<string, number> | null) ?? null;
  const cashflow = (cfo?.cashflow  as Record<string, number> | null) ?? null;
  const forecast = (cfo?.forecast  as Record<string, unknown> | null) ?? null;

  // ── 1. Talent-Cash Cascade ────────────────────────────────────────────────
  // CFO low cash + CHRO high attrition + CTO low velocity
  // The runway's class is the server's (`forecast.runway.level`: critical only for a known, current balance). This
  // component has no threshold of its own: an unknown or unmeasured runway fires none of the rules below.
  const runwayBlock = (forecast as Record<string, unknown> | null)?.runway as
    | { status?: string; level?: "critical" | "warning" | null; watch?: boolean; runway_months?: number | null }
    | null
    | undefined;
  const runwayClass = runwayBlock?.status === "computed" ? (runwayBlock.level ?? null) : null;
  const runwayMonths = runwayBlock?.runway_months ?? null;
  // The low-key band above the warning class (server flag): the burn and hiring insights keep showing there, as
  // "medium" and never as an alert; the talent-cash cascade needs a class.
  const runwayWatch = runwayBlock?.status === "computed" && runwayBlock.watch === true;
  const attrition = chro?.attrition as Record<string, number> | null;
  const attritionRate =
    numMetric(semanticMetrics, "people.attrition_rate") ??
    // Only a yearly rate is an attrition rate: the share of leavers who left within 6 months is a different figure.
    // Missing metrics must read as 0, not NaN.
    (attrition?.annualized_attrition_rate ?? 0);
  const roas = numMetric(semanticMetrics, "growth.overall_roas");
  // The CTO score counts problems (higher = worse). Null (not measured, or of unknown scale) fires nothing.
  const technologyRisk = techRisk(cto?.cto_summary);

  if (runwayClass && runwayMonths !== null && attritionRate > 0.20 && technologyRisk !== null && technologyRisk > 0.4) {
    insights.push({
      id: "talent-cash-cascade",
      severity: runwayClass === "critical" ? "critical" : "high",
      title: "Yetenek-Nakit Kaskadı",
      description: `Nakit ${runwayMonths.toFixed(1)} aylık runway, ${formatShare(attritionRate, "tr-TR", 0)} attrition ve düşük mühendislik hızı aynı anda gerçekleşiyor. Üçünün bir arada olması öncelikli ele alınması gereken bir durum.`,
      domains: ["CFO", "CHRO", "CTO"],
      recommendation: "Üç sinyal aynı anda var: nakit baskısı, kilit çalışan kaybı riski ve teslim hızında düşüş. Maliyet, çalışanı elde tutma ve hız alanları ayrı ayrı karara bağlanabilir; sırayı siz belirlersiniz.",
      chatPrompt: "Nakit sıkışması, yüksek attrition ve düşük mühendislik hızı aynı anda yaşanıyor. Hangi önlemi önce almalıyım?",
      metric_ids: ["finance.runway_months", "people.attrition_rate", "tech.health_score"].filter(
        (id) => semanticMetrics && id in semanticMetrics
      ),
    });
  }

  // ── 2. Growth Efficiency Crisis ───────────────────────────────────────────
  const grossMargin =
    numMetric(semanticMetrics, "finance.gross_margin") ?? pnl?.gross_margin ?? null;   // null: not computed, no card
  const netMargin =
    numMetric(semanticMetrics, "finance.net_margin") ?? pnl?.net_margin ?? null;
  // The marketing score counts problems too: 0 best, 10 worst (`cmo/orchestrator`). Null (not measured) fires nothing.
  const marketingRisk = isRecord(cmo?.cmo_summary) ? num(cmo.cmo_summary.overall_marketing_score) : null;

  if (roas != null && roas < 1.5 && grossMargin !== null && grossMargin < 0.25) {
    insights.push({
      id: "semantic-roas-pressure",
      severity: "high",
      title: "ROAS Under Pressure (semantic)",
      description: `Blended ROAS ${roas.toFixed(2)}x with gross margin ${(grossMargin * 100).toFixed(1)}% — marketing efficiency needs reallocation.`,
      domains: ["CFO", "CMO"],
      recommendation: "Spend by cohort and channels below 1.5x ROAS are what pull the blended return down; how the budget is split is the owner's decision.",
      chatPrompt: "ROAS is below 1.5x while margins are thin. Which channel should I cut first?",
      metric_ids: ["growth.overall_roas", "finance.gross_margin"],
    });
  }

  if (grossMargin !== null && grossMargin < 0.20 && marketingRisk !== null && marketingRisk > 5) {
    insights.push({
      id: "growth-efficiency-crisis",
      severity: "high",
      title: "Büyüme Verimliliği Krizi",
      description: `Brüt marj ${formatShare(grossMargin, "tr-TR")} ile düşük seyrederken pazarlama verimliliği de kritik seviyede. Müşteri kazanımı pahalılaşıyor, marjlar eriyiyor.`,
      domains: ["CFO", "CMO"],
      recommendation: "Pazarlama getirisi kanallar arasında farklı; en yüksek getirili kanalla diğerleri arasındaki fark bütçe dağılımı kararının dayanağıdır.",
      chatPrompt: "Düşük brüt marj ve zayıf pazarlama verimliliği aynı anda var. Büyümeyi nasıl kârlı hale getirebilirim?",
    });
  }

  // ── 3. Regulatory Exposure ────────────────────────────────────────────────
  // Risk + Audit both flagging issues
  // The risk pipeline emits `enterprise_risk_score` on 0–10 (higher = worse),
  // null when nothing was measured. This read `overall_risk_score` on 0–100 —
  // a key that never existed — so the insight could never fire.
  const enterpriseRisk = (risk?.risk_summary as Record<string, number | null> | null)
    ?.enterprise_risk_score;
  const riskScore = typeof enterpriseRisk === "number" ? Math.round(enterpriseRisk * 10) : null;

  if (riskScore !== null && riskScore >= 70 && risk) {
    insights.push({
      id: "regulatory-exposure",
      severity: "high",
      title: "Yüksek Risk Yoğunlaşması",
      description: `Risk skoru ${riskScore}/100 ile kritik eşiğin üzerinde. Bu seviyede açık risk kalemleri, denetim ve uyum maliyetleri dramatik artabilir.`,
      domains: ["Risk"],
      recommendation: "Skoru en yüksek öncelikli 3 risk kalemi belirliyor; bunların ne zaman kapatılacağı ve hukuk danışmanlığı gereksinimi sizin kararınızdır.",
      chatPrompt: "Risk skorum 70'in üzerinde. En önce hangi risk kalemini kapatmalıyım ve nasıl?",
    });
  }

  // ── 4. Cash Burn Warning ──────────────────────────────────────────────────
  const operatingCF = cashflow?.operating ?? 0;
  if (operatingCF < 0 && (runwayClass || runwayWatch) && runwayMonths !== null) {
    insights.push({
      id: "cash-burn-warning",
      severity: runwayClass === "critical" ? "critical" : runwayClass ? "high" : "medium",
      title: "Nakit Yakma Uyarısı",
      description: `İşletme nakit akışı negatif ve ${runwayMonths.toFixed(1)} aylık runway kaldı. Mevcut hızda büyük bir düzeltme gerekiyor.`,
      domains: ["CFO"],
      recommendation: "Nakit çıkışını en büyük 3 gider kalemi, geciktirilebilir ödemeler ve alacakların tahsil hızı belirliyor.",
      chatPrompt: `Nakit ${runwayMonths.toFixed(1)} ayda bitiyor ve nakit akışım negatif. Hemen ne yapmalıyım?`,
    });
  }

  // ── 5. Hiring Freeze Risk ─────────────────────────────────────────────────
  // CFO tight cash + CHRO headcount growth
  const headcount = (chro?.headcount as Record<string, number> | null)?.total_headcount ?? 0;
  if ((runwayClass || runwayWatch) && runwayMonths !== null && headcount > 0 && chro) {
    insights.push({
      id: "hiring-freeze-signal",
      severity: "medium",
      title: "İşe Alım Dondurma Sinyali",
      description: `${runwayMonths.toFixed(1)} aylık nakit runway ile planlanan işe alımlar riske girebilir. CHRO ve CFO'nun işbirliği gerekiyor.`,
      domains: ["CFO", "CHRO"],
      recommendation: "Kritik olmayan işe alımların zamanlaması nakit süresini doğrudan etkiler.",
      chatPrompt: "Nakit kısıtlı olduğunda hangi pozisyonlara işe almaya devam etmeli, hangilerini durdurmalıyım?",
    });
  }

  // ── 6. Low Margin + High Opex ─────────────────────────────────────────────
  const opex = periodOpex(pnl);
  const opexRatio = opex !== null && pnl && pnl.revenue > 0 ? opex / pnl.revenue : null;
  if (netMargin !== null && netMargin < 0.02 && opexRatio !== null && opexRatio > 0.40) {
    insights.push({
      id: "opex-margin-squeeze",
      severity: "high",
      title: "Faaliyet Gideri Baskısı",
      description: `Net marj ${formatShare(netMargin, "tr-TR")} iken faaliyet giderleri cironun ${formatShare(opexRatio, "tr-TR", 0)}'unu oluşturuyor. Kârlılık tehdit altında.`,
      domains: ["CFO"],
      recommendation: "Net marj, en büyük 3 gider kalemindeki değişime duyarlıdır; bu kalemlerin her biri faaliyet giderlerinin belirleyicisidir.",
      chatPrompt: "Net marjım çok düşük, faaliyet giderlerim yüksek. Hangi gider kalemini önce kısmalıyım?",
    });
  }

  // Sort by severity
  const order = { critical: 0, high: 1, medium: 2, info: 3 };
  return insights.sort((a, b) => order[a.severity] - order[b.severity]);
}

// ── Severity styles ───────────────────────────────────────────────────────────

function severityStyle(sev: CrossInsight["severity"]) {
  switch (sev) {
    case "critical": return {
      card: "border-red-700/40 bg-red-950/20",
      badge: "bg-red-500/15 text-red-400 border-red-500/25",
      icon: "text-red-400",
      label: "Kritik",
    };
    case "high": return {
      card: "border-orange-700/30 bg-orange-950/15",
      badge: "bg-orange-500/15 text-orange-400 border-orange-500/25",
      icon: "text-orange-400",
      label: "Yüksek",
    };
    case "medium": return {
      card: "border-amber-700/25 bg-amber-950/10",
      badge: "bg-amber-500/15 text-amber-400 border-amber-500/25",
      icon: "text-amber-400",
      label: "Orta",
    };
    default: return {
      card: "border-blue-700/20 bg-blue-950/10",
      badge: "bg-blue-500/15 text-blue-400 border-blue-500/25",
      icon: "text-blue-400",
      label: "Bilgi",
    };
  }
}

const DOMAIN_ICONS: Record<string, typeof DollarSign> = {
  CFO: DollarSign,
  CHRO: Users,
  CTO: Cpu,
  CMO: Megaphone,
  Risk: Shield,
};

// ── Main component ────────────────────────────────────────────────────────────

interface CrossAgentIntelligenceProps {
  context: CompanyContext;
  semanticMetrics?: Record<string, number>;
  onAskChat?: (prompt: string) => void;
  className?: string;
}

export function CrossAgentIntelligence({
  context,
  semanticMetrics,
  onAskChat,
  className,
}: CrossAgentIntelligenceProps) {
  const { t } = useI18n();
  const insights = useMemo(
    () => detectCrossInsights(context, semanticMetrics),
    [context, semanticMetrics]
  );

  if (insights.length === 0) {
    return (
      <div className={cn("rounded-lg border border-dashed border-border bg-muted/10 px-4 py-6 text-center", className)}>
        <Zap className="mx-auto mb-2 h-6 w-6 text-muted-foreground/30" aria-hidden="true" />
        <p className="text-sm text-muted-foreground">{t.ccLeftovers.crossEmptyTitle}</p>
        <p className="mt-0.5 text-xs text-muted-foreground">{t.ccLeftovers.crossEmptyBody}</p>
      </div>
    );
  }

  const criticalCount = insights.filter((i) => i.severity === "critical").length;
  const highCount     = insights.filter((i) => i.severity === "high").length;

  return (
    <div className={cn("space-y-4", className)}>
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="flex h-6 w-6 items-center justify-center rounded-full bg-primary/15">
            <Zap className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          </div>
          <h3 className="text-sm font-semibold">{t.ccLeftovers.crossTitle}</h3>
          {criticalCount > 0 && (
            <span className="animate-bounce-subtle rounded-full bg-red-500/15 px-2 py-0.5 text-[10px] font-semibold text-red-400">
              {criticalCount} kritik
            </span>
          )}
        </div>
        <span className="text-xs text-muted-foreground">{t.ccLeftovers.crossCount.replace("{n}", String(insights.length))}</span>
      </div>

      {/* Insight cards */}
      <div className="space-y-3">
        {insights.map((insight, i) => {
          const style = severityStyle(insight.severity);

          return (
            <div
              key={insight.id}
              className={cn(
                "rounded-lg border p-4 space-y-3",
                style.card,
                "animate-slide-up"
              )}
              style={{ animationDelay: `${i * 50}ms` }}
            >
              {/* Header row */}
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-2.5 flex-1 min-w-0">
                  <AlertTriangle className={cn("mt-0.5 h-4 w-4 shrink-0", style.icon)} aria-hidden="true" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap mb-1">
                      <span className="text-sm font-semibold">{insight.title}</span>
                      <span className={cn("rounded border px-1.5 py-0.5 text-[10px] font-semibold", style.badge)}>
                        {style.label}
                      </span>
                    </div>
                    <p className="text-xs text-muted-foreground leading-relaxed">{insight.description}</p>
                  </div>
                </div>
              </div>

              {/* Domain badges */}
              <div className="flex flex-wrap gap-1.5">
                {insight.domains.map((domain) => {
                  const Icon = DOMAIN_ICONS[domain];
                  return (
                    <span
                      key={domain}
                      className="flex items-center gap-1 rounded-md bg-muted/50 px-2 py-0.5 text-[10px] font-medium text-muted-foreground"
                    >
                      {Icon && <Icon className="h-3 w-3" aria-hidden="true" />}
                      {domain}
                    </span>
                  );
                })}
                {(insight.metric_ids ?? []).flatMap((mid) => {
                  const label = metricChipLabel(t.ccLeftovers.metrics, mid);
                  return label
                    ? [
                        <span
                          key={mid}
                          className="rounded-md bg-primary/10 px-2 py-0.5 text-[10px] text-primary"
                        >
                          {label}
                        </span>,
                      ]
                    : [];
                })}
              </div>

              {/* Recommendation */}
              <div className="rounded-md bg-muted/20 px-3 py-2">
                <p className="text-xs text-foreground">
                  <span className="font-semibold text-primary">→ Öneri: </span>
                  {insight.recommendation}
                </p>
              </div>

              {/* Ask AI */}
              {onAskChat && (
                <button
                  onClick={() => onAskChat(insight.chatPrompt)}
                  className={cn(
                    "flex items-center gap-1.5 text-[11px] text-muted-foreground",
                    "hover:text-primary transition-state"
                  )}
                >
                  <MessageSquare className="h-3 w-3" aria-hidden="true" />
                  AI ile bu konuyu derinlemesine incele
                </button>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
