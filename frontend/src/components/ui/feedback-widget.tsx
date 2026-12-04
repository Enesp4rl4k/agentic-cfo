"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useSession } from "next-auth/react";
import { Star, X, Send, Loader2, CheckCircle, MessageSquare } from "lucide-react";
import { cn } from "@/lib/utils";
import { useI18n } from "@/hooks/useI18n";
import { FEEDBACK_OPEN_EVENT, type FeedbackPrefill } from "@/lib/feedback-bus";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
// Backend FeedbackRequest limits (backend/app/api/pilot.py)
const COMMENT_MAX = 2000;
const GAP_MAX = 1000;
const CONTEXT_MAX = 100;

const FOCUSABLE = 'button:not([disabled]), textarea, [href], input, select, [tabindex]:not([tabindex="-1"])';

interface FeedbackWidgetProps {
  jobId?: string | null;
}

function StarRating({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  const { t } = useI18n();
  return (
    <div className="flex items-center gap-3" role="group" aria-label={label}>
      <span className="w-28 shrink-0 text-xs text-muted-foreground">{label}</span>
      <div className="flex gap-0.5">
        {[1, 2, 3, 4, 5].map((star) => (
          <button
            key={star}
            type="button"
            onClick={() => onChange(value === star ? 0 : star)}
            aria-pressed={value === star}
            aria-label={t.feedback.starAria.replace("{label}", label).replace("{n}", String(star))}
            className="rounded p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Star className={cn("h-5 w-5", value >= star ? "fill-amber-400 text-amber-400" : "text-muted-foreground")} />
          </button>
        ))}
      </div>
    </div>
  );
}

export function FeedbackWidget({ jobId }: FeedbackWidgetProps) {
  const { t } = useI18n();
  const pathname = usePathname() || "/";
  const { data: session } = useSession();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken;

  const [open, setOpen] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nps, setNps] = useState<number | null>(null);
  const [ratings, setRatings] = useState({ analysis: 0, accuracy: 0, usefulness: 0, speed: 0 });
  const [comment, setComment] = useState("");
  const [gap, setGap] = useState("");

  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const commentRef = useRef<HTMLTextAreaElement>(null);

  const close = useCallback(() => {
    setOpen(false);
    triggerRef.current?.focus();
  }, []);

  // The error page opens the form with a short summary in the comment box.
  useEffect(() => {
    function onOpen(e: Event) {
      const prefill = (e as CustomEvent<FeedbackPrefill>).detail;
      setSubmitted(false);
      setError(null);
      if (prefill?.comment) setComment(prefill.comment.slice(0, COMMENT_MAX));
      setOpen(true);
    }
    window.addEventListener(FEEDBACK_OPEN_EVENT, onOpen);
    return () => window.removeEventListener(FEEDBACK_OPEN_EVENT, onOpen);
  }, []);

  useEffect(() => {
    if (open) commentRef.current?.focus();
  }, [open]);

  // Focus leaves the removed submit button on success; keep it in the dialog.
  useEffect(() => {
    if (submitted) panelRef.current?.focus();
  }, [submitted]);

  // Escape closes from anywhere while open (focus may be on the page behind or nowhere).
  useEffect(() => {
    if (!open) return;
    function onEsc(e: KeyboardEvent) {
      if (e.key === "Escape") close();
    }
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [open, close]);

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key !== "Tab" || !panelRef.current) return;
    const items = Array.from(panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  const hasInput =
    nps !== null || Object.values(ratings).some((v) => v > 0) || comment.trim() !== "" || gap.trim() !== "";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!hasInput || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/pilot/feedback`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        },
        body: JSON.stringify({
          job_id: jobId ?? null,
          nps_score: nps,
          analysis_rating: ratings.analysis || null,
          accuracy_rating: ratings.accuracy || null,
          usefulness_rating: ratings.usefulness || null,
          speed_rating: ratings.speed || null,
          comment: comment.trim() || null,
          biggest_benefit: null,
          biggest_gap: gap.trim() || null,
          page_context: pathname.slice(0, CONTEXT_MAX),
        }),
      });
      if (!res.ok) {
        setError(res.status === 401 || res.status === 403 ? t.feedback.errorSession : res.status === 422 ? t.feedback.errorInvalid : t.feedback.errorGeneric);
        return;
      }
      setSubmitted(true);
      setNps(null);
      setRatings({ analysis: 0, accuracy: 0, usefulness: 0, speed: 0 });
      setComment("");
      setGap("");
    } catch {
      setError(t.feedback.errorGeneric);
    } finally {
      setLoading(false);
    }
  }

  const textarea = cn(
    "w-full rounded-md border border-border bg-background px-3 py-2 text-sm resize-none",
    "placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
  );

  return (
    <>
      {/* In the top bar: never floats over a page's own actions, at any width. */}
      <button
        ref={triggerRef}
        type="button"
        onClick={() => {
          setSubmitted(false);
          setError(null);
          setOpen(true);
        }}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={t.feedback.open}
        data-testid="feedback-open"
        className="inline-flex items-center gap-1.5 rounded-md p-1.5 text-xs text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:px-2"
      >
        <MessageSquare className="h-4 w-4" aria-hidden="true" />
        <span className="hidden sm:inline">{t.feedback.open}</span>
      </button>

      {open && (
        <div className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-4" onKeyDown={onKeyDown}>
          <div className="absolute inset-0 bg-background/80 backdrop-blur-sm" aria-hidden="true" onClick={close} />
          <div
            ref={panelRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="feedback-title"
            tabIndex={-1}
            className="relative max-h-[90vh] w-full overflow-auto rounded-t-xl border border-border bg-card p-4 shadow-lg focus:outline-none sm:max-w-md sm:rounded-xl"
          >
            <div className="mb-3 flex items-start justify-between gap-3">
              <div>
                <h2 id="feedback-title" className="text-sm font-semibold">{t.feedback.title}</h2>
                <p className="mt-0.5 text-xs text-muted-foreground">{t.feedback.subtitle}</p>
              </div>
              <button
                type="button"
                onClick={close}
                aria-label={t.feedback.close}
                className="rounded-md p-1 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            {submitted ? (
              <div role="status" className="rounded-lg border border-emerald-500/20 bg-emerald-950/10 p-3">
                <div className="flex items-start gap-2">
                  <CheckCircle className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-medium">{t.feedback.successTitle}</p>
                    <p className="mt-0.5 text-xs text-muted-foreground">{t.feedback.successBody}</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={close}
                  className="mt-3 rounded-md border border-border px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {t.feedback.close}
                </button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="space-y-1">
                  <StarRating label={t.feedback.ratingAnalysis} value={ratings.analysis} onChange={(v) => setRatings((r) => ({ ...r, analysis: v }))} />
                  <StarRating label={t.feedback.ratingAccuracy} value={ratings.accuracy} onChange={(v) => setRatings((r) => ({ ...r, accuracy: v }))} />
                  <StarRating label={t.feedback.ratingUsefulness} value={ratings.usefulness} onChange={(v) => setRatings((r) => ({ ...r, usefulness: v }))} />
                  <StarRating label={t.feedback.ratingSpeed} value={ratings.speed} onChange={(v) => setRatings((r) => ({ ...r, speed: v }))} />
                </div>

                <div role="group" aria-label={t.feedback.npsQuestion}>
                  <p className="mb-2 text-xs text-muted-foreground">{t.feedback.npsQuestion}</p>
                  <div className="flex flex-wrap gap-1">
                    {Array.from({ length: 11 }, (_, n) => (
                      <button
                        key={n}
                        type="button"
                        onClick={() => setNps(nps === n ? null : n)}
                        aria-pressed={nps === n}
                        aria-label={t.feedback.npsAria.replace("{n}", String(n))}
                        className={cn(
                          "flex h-8 w-8 items-center justify-center rounded text-xs font-medium transition-colors",
                          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                          nps === n ? "bg-primary text-primary-foreground" : "border border-border text-muted-foreground hover:text-foreground",
                        )}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                  <div className="mt-1 flex justify-between text-[10px] text-muted-foreground">
                    <span>{t.feedback.npsLow}</span>
                    <span>{t.feedback.npsHigh}</span>
                  </div>
                </div>

                <div className="space-y-2">
                  <textarea
                    ref={commentRef}
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    maxLength={COMMENT_MAX}
                    placeholder={t.feedback.commentPlaceholder}
                    aria-label={t.feedback.commentPlaceholder}
                    rows={3}
                    className={textarea}
                  />
                  <textarea
                    value={gap}
                    onChange={(e) => setGap(e.target.value)}
                    maxLength={GAP_MAX}
                    placeholder={t.feedback.gapPlaceholder}
                    aria-label={t.feedback.gapPlaceholder}
                    rows={2}
                    className={textarea}
                  />
                </div>

                {error && (
                  <p role="alert" className="text-xs text-destructive">{error}</p>
                )}
                {!hasInput && <p className="text-xs text-muted-foreground">{t.feedback.needInput}</p>}

                <div className="flex items-center gap-2">
                  <button
                    type="submit"
                    disabled={loading || !hasInput}
                    className={cn(
                      "flex items-center gap-1.5 rounded-md bg-primary px-4 py-2 text-xs font-medium text-primary-foreground",
                      "transition-opacity hover:opacity-90 disabled:pointer-events-none disabled:opacity-50",
                      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    )}
                  >
                    {loading ? <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" /> : <Send className="h-3 w-3" aria-hidden="true" />}
                    {loading ? t.feedback.sending : t.feedback.submit}
                  </button>
                  <button
                    type="button"
                    onClick={close}
                    className="rounded-md px-2 py-2 text-xs text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {t.feedback.later}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </>
  );
}
