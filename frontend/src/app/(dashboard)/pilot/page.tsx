"use client";

import { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import { APP_HOME } from "@/lib/routes";
import { useSession } from "next-auth/react";
import { Users, Trash2, RefreshCw, AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { useI18n } from "@/hooks/useI18n";
import { usePlatformOperator } from "@/hooks/usePlatformOperator";
import { InviteForm } from "@/components/pilot/invite-form";
import {
  BriefingAnswersSection, NpsGauge, RadarBacktestSection, StarDisplay, StatCard,
} from "@/components/pilot/pilot-sections";
import {
  getBriefingAnswerTotals, getFeedbackSummary, getPilotStatus, getRadarBacktest, listPilotFeedback,
  listPilotInvites, revokePilotInvite,
  type BriefingAnswerTotals, type FeedbackEntry, type FeedbackSummary, type PilotInvite, type PilotStatus,
  type RadarBacktest,
} from "@/lib/api/pilot";

// ── Page ──────────────────────────────────────────────────────────────────────

function PilotAdminContent() {
  const { data: session } = useSession();
  const hasCompany = Boolean(session?.user?.orgId);
  const { t, locale } = useI18n();
  const p = t.pilot;
  const dateTag = locale === "tr" ? "tr-TR" : "en-US";

  const [invites, setInvites] = useState<PilotInvite[]>([]);
  const [feedback, setFeedback] = useState<FeedbackEntry[]>([]);
  const [summary, setSummary] = useState<FeedbackSummary | null>(null);
  const [status, setStatus] = useState<PilotStatus | null>(null);
  const [backtest, setBacktest] = useState<RadarBacktest | null>(null);
  const [answers, setAnswers] = useState<BriefingAnswerTotals | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [inv, fb, sum, st, ans, bt] = await Promise.all([
        listPilotInvites(),
        listPilotFeedback(),
        getFeedbackSummary(),
        getPilotStatus(),
        getBriefingAnswerTotals(),
        // The forecast scorecard is the signed-in person's own company's: an operator with no company has none.
        hasCompany ? getRadarBacktest().catch(() => null) : Promise.resolve(null),
      ]);
      setInvites(inv);
      setFeedback(fb);
      setSummary(sum);
      setStatus(st);
      setAnswers(ans.answered_count > 0 ? ans : null);
      setBacktest(bt);
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : p.loadError);
    } finally {
      setLoading(false);
    }
  }, [hasCompany, p]);

  useEffect(() => { void loadAll(); }, [loadAll]);

  async function revokeInvite(id: string) {
    try {
      await revokePilotInvite(id);
      setInvites((prev) => prev.filter((i) => i.id !== id));
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : p.genericError);
    }
  }

  const unusedInvites = invites.filter((i) => i.state === "valid");
  const usedInvites = invites.filter((i) => i.state === "used");

  return (
    <div className="space-y-6 p-5 max-w-4xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">{p.title}</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {p.subtitle}
          </p>
        </div>
        <button
          onClick={loadAll}
          disabled={loading}
          className="flex h-8 items-center gap-1.5 rounded-md border border-border px-3 text-xs text-muted-foreground transition-colors hover:text-foreground"
        >
          <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
          {p.refresh}
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-md border border-destructive/30 bg-destructive/8 px-3 py-2 text-sm text-destructive">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Status strip */}
      {status && (
        <div className="grid grid-cols-3 gap-3">
          <StatCard label={p.stats.totalUsers} value={status.current_users} />
          <StatCard label={p.stats.pendingInvites} value={unusedInvites.length} />
          <StatCard label={p.stats.usedInvites} value={usedInvites.length} />
        </div>
      )}

      {/* NPS + ratings */}
      {summary && summary.total_responses > 0 && (
        <div className="rounded-lg border border-border bg-card p-4">
          <h2 className="mb-4 text-sm font-medium">
            {p.feedback.summary.replace("{count}", String(summary.total_responses))}
          </h2>
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
            <div>
              <p className="mb-1 text-xs text-muted-foreground">{p.feedback.npsScore}</p>
              <NpsGauge score={summary.nps_score} />
              <div className="mt-2 flex gap-3 text-xs">
                <span className="text-emerald-400">😊 {p.feedback.promoters.replace("{count}", String(summary.promoters))}</span>
                <span className="text-yellow-400">😐 {p.feedback.passives.replace("{count}", String(summary.passives))}</span>
                <span className="text-destructive">😞 {p.feedback.detractors.replace("{count}", String(summary.detractors))}</span>
              </div>
            </div>
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">{p.feedback.analysisQuality}</span>
                <StarDisplay value={summary.avg_analysis_rating} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">{p.feedback.accuracy}</span>
                <StarDisplay value={summary.avg_accuracy_rating} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">{p.feedback.usefulness}</span>
                <StarDisplay value={summary.avg_usefulness_rating} />
              </div>
            </div>
          </div>

          {summary.top_benefits.length > 0 && (
            <div className="mt-4">
              <p className="mb-1.5 text-xs font-medium text-emerald-400">{p.feedback.topBenefits}</p>
              <ul className="space-y-1">
                {summary.top_benefits.slice(0, 5).map((b, i) => (
                  <li key={i} className="text-xs text-muted-foreground">• {b}</li>
                ))}
              </ul>
            </div>
          )}

          {summary.top_gaps.length > 0 && (
            <div className="mt-3">
              <p className="mb-1.5 text-xs font-medium text-orange-400">{p.feedback.topGaps}</p>
              <ul className="space-y-1">
                {summary.top_gaps.slice(0, 5).map((g, i) => (
                  <li key={i} className="text-xs text-muted-foreground">• {g}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Radar Backtesting */}
      {backtest && <RadarBacktestSection data={backtest} />}

      {/* Owners' answers to the Monday briefing */}
      {answers && <BriefingAnswersSection data={answers} />}

      {/* Invite one pilot company */}
      <InviteForm onSent={() => void loadAll()} />

      {/* Invite list */}
      {invites.length > 0 && (
        <div className="rounded-lg border border-border bg-card">
          <div className="border-b border-border px-4 py-3">
            <h2 className="text-sm font-medium">
              {p.invites.heading.replace("{count}", String(invites.length))}
            </h2>
          </div>
          <div className="divide-y divide-border/50">
            {invites.map((inv) => (
              <div key={inv.id} className={cn("flex items-center gap-3 px-4 py-3", inv.state !== "valid" && "opacity-60")}>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{inv.company_name ?? inv.code}</p>
                  {inv.note && <p className="truncate text-xs text-muted-foreground">{inv.note}</p>}
                </div>
                {inv.email && <span className="text-xs text-muted-foreground">{inv.email}</span>}
                {inv.state === "valid" ? (
                  <button
                    onClick={() => void revokeInvite(inv.id)}
                    className="rounded p-1 text-muted-foreground transition-colors hover:text-destructive"
                    aria-label={p.invites.revoke}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                ) : (
                  <span className={cn("text-xs", inv.state === "used" ? "text-emerald-400" : "text-muted-foreground")}>
                    {inv.state === "used" ? p.invites.used : inv.state === "expired" ? p.invites.expired : p.invites.legacy}
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Recent feedback */}
      {feedback.length > 0 && (
        <div className="rounded-lg border border-border bg-card">
          <div className="border-b border-border px-4 py-3">
            <h2 className="text-sm font-medium">
              {p.recent.heading.replace("{count}", String(feedback.length))}
            </h2>
          </div>
          <div className="divide-y divide-border/50">
            {feedback.slice(0, 10).map((f) => (
              <div key={f.id} className="px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  {f.nps_score !== null && (
                    <span className={cn(
                      "rounded px-1.5 py-0.5 text-xs font-medium",
                      f.nps_score >= 9 ? "bg-emerald-950/30 text-emerald-400" :
                      f.nps_score >= 7 ? "bg-blue-950/30 text-blue-400" :
                      "bg-destructive/10 text-destructive"
                    )}>
                      {p.recent.npsBadge.replace("{score}", String(f.nps_score))}
                    </span>
                  )}
                  {f.analysis_rating && <StarDisplay value={f.analysis_rating} />}
                  <span className="text-xs text-muted-foreground">
                    {new Date(f.created_at).toLocaleDateString(dateTag)}
                  </span>
                  {f.page_context && (
                    <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                      {f.page_context}
                    </span>
                  )}
                </div>
                {f.comment && (
                  <p className="mt-1.5 text-xs text-muted-foreground">{f.comment}</p>
                )}
                {f.biggest_gap && (
                  <p className="mt-1 text-xs text-orange-400/80">❌ {f.biggest_gap}</p>
                )}
                {f.biggest_benefit && (
                  <p className="mt-1 text-xs text-emerald-400/80">✅ {f.biggest_benefit}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {!loading && invites.length === 0 && feedback.length === 0 && !backtest && !answers && (
        <div className="rounded-lg border border-border bg-card px-4 py-12 text-center">
          <Users className="mx-auto mb-3 h-8 w-8 text-muted-foreground" />
          <p className="text-sm font-medium">{p.empty.heading}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {p.empty.body}
          </p>
        </div>
      )}
    </div>
  );
}

/** The pilot admin page is for platform operators; anyone else is told so (the API refuses them too). */
export default function PilotAdminPage() {
  const operator = usePlatformOperator();
  const { t } = useI18n();
  if (operator === null) return <div className="p-5" aria-busy="true" />;
  if (!operator) {
    return (
      <div className="mx-auto max-w-md space-y-3 p-8 text-center" data-testid="pilot-not-operator">
        <h1 className="text-lg font-semibold tracking-tight">{t.pilot.notOperatorTitle}</h1>
        <p className="text-sm text-muted-foreground">{t.pilot.notOperatorBody}</p>
        <Link href={APP_HOME} className="inline-block text-sm font-medium text-primary hover:underline">
          {t.pilot.notOperatorLink}
        </Link>
      </div>
    );
  }
  return <PilotAdminContent />;
}
