import { apiClient } from "@/lib/api/client";

// ── Decision Packet ───────────────────────────────────────────────────────────
// GET /analysis/{id}/decision-packet — the review moment in one response:
// situation, options with computed consequences, real data freshness,
// precedent. Backend is deterministic (no LLM) and read-only.

export type FreshnessState = "fresh" | "aging" | "stale" | "never" | "unknown";

export interface FreshnessItem {
  source: string;
  label: string;
  /** ISO timestamp the source itself maintains — null = never synced. */
  as_of: string | null;
  age_days: number | null;
  state: FreshnessState;
  detail: string | null;
}

export interface PacketOption {
  id: string;
  label: string;
  description: string;
  baseline: boolean;
  /** False when the company's data cannot answer this option; `unavailable_reason` says why. */
  available?: boolean;
  unavailable_reason?: string | null;
  /** 12-month net effect in kuruş (0 for the baseline by definition; null when unavailable). */
  base_net_impact: number | null;
  breakeven_months: number | null;
  cashflow_risk: string | null;
  /** Only the baseline carries a runway figure — the engine never guesses one. */
  runway_after: number | null;
  assumptions: string[];
  recommendation: string | null;
  engine: "forecast" | "counterfactual";
  scenarios: {
    name: string;
    /** Lira (engine `_try` convention) — unlike `base_net_impact`, not rendered. */
    net_impact_try: number | null; // null = no assumption was entered for this side
    cashflow_impact_monthly: number | null;
    breakeven_months: number | null;
  }[];
}

export interface PacketSituation {
  /** The currency every amount below is in (the report's own); never assumed to be the lira. */
  currency?: string | null;
  /** The report's own sentence about what the figures leave out (other currencies, an unconfirmed currency). */
  currency_note?: string | null;
  /** What the records cover ("YYYY-MM"); the figures are for these months. */
  period_months?: number | null;
  period_from?: string | null;
  period_to?: string | null;
  /** Revenue of the covered months when they are not exactly twelve; `revenue_12m` is only set with twelve. */
  revenue_period?: number | null;
  /** Money fields are kuruş, straight from the report. */
  /** null = the report holds no revenue figure: shown as unknown, never as 0. */
  revenue_12m: number | null;
  net_margin: number | null;
  net_change_12m: number | null;
  top_opex_category: string | null;
  top_opex_amount: number | null;
  runway_months: number | null;
  /** "known" | "assumed" | null; the note carries the runway's own assumption sentence when not known. */
  runway_basis?: string | null;
  runway_note?: string | null;
  forecast_12m_net: number | null;
  /** null = the anomaly scan did not run (no report). */
  anomaly_count: number | null;
  min_confidence: number | null;
}

export interface PacketDecision {
  id: string;
  topic: string;
  final_decision: string;
  resolution_status: string;
  /** The boardroom memory scores confidence; the decision ledger does
   *  not compute one and honestly sends null. */
  confidence_score: number | null;
  created_at: string;
}

/**
 * P3 · "Tahminleriniz tuttu mu?" — org-wide forecast backtest.
 * `status: "ok"` only once ≥3 forecast windows closed; until then the
 * honest answer, and the metric fields are absent — never a number
 * computed on noise.
 */
export interface Calibration {
  status: string;
  pairs: number;
  /** All money fields are kuruş; percentages are already in percent. */
  mae_kurus?: number | null;
  smape_pct?: number | null;
  coverage_pct?: number | null;
  bias_kurus?: number | null;
}

export interface DecisionPacket {
  job_id: string;
  status: string;
  awaiting_review: boolean;
  generated_at: string;
  gate: {
    held_for_review: boolean;
    min_confidence: number | null;
    reason: string | null;
  };
  situation: PacketSituation;
  options: PacketOption[];
  freshness: FreshnessItem[];
  precedent: { decisions: PacketDecision[]; pending_actions: number };
  calibration: Calibration;
  evidence: string;
}

export async function getDecisionPacket(jobId: string): Promise<DecisionPacket> {
  const res = await apiClient.get<{ data: DecisionPacket; error: null }>(
    `/analysis/${jobId}/decision-packet`
  );
  return res.data.data;
}
