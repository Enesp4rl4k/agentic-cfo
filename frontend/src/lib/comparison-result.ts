/**
 * `POST /comparison/multi-period` as the server writes it (`ComparisonReport.to_dict`,
 * backend/app/services/multi_period_comparison.py) → what the page draws. A key the server
 * does not send stays null ("—"), never 0.
 */
import { isRecord, num, records, strOrNull } from "@/lib/wire";

export interface PeriodMetrics {
  job_id: string;
  period: string;
  revenue: number | null;
  /** The server sends no per-period gross profit (only its change between periods). */
  gross_profit: number | null;
  gross_margin: number | null; // ratio
  ebitda: number | null;
  ebitda_margin: number | null; // ratio
  net_income: number | null;
  net_margin: number | null; // ratio
  opex: number | null;
  cash_flow: number | null; // operating cash flow
}

export interface MetricChangeView {
  key: string;
  label: string;
  /** Money, except margins (ratio) and anomaly_count (a count). */
  period1_value: number | null;
  period2_value: number | null;
  change_amount: number | null;
  /** Already a percentage: 15 = 15%. */
  change_percent: number | null;
  direction: "up" | "down" | "neutral";
  tone: "positive" | "negative" | "neutral";
}

export interface ComparisonView {
  /** The currency the reports state (the server compares one currency only); undefined when the payload does not say. */
  currency: string | null | undefined;
  periods: PeriodMetrics[];
  changes: MetricChangeView[];
  narrative: string;
}

/** Period margins arrive as percentages (45.0); the screen's formatter takes ratios. */
function ratio(percent: unknown): number | null {
  const n = num(percent);
  return n === null ? null : n / 100;
}

export function normalizeComparison(raw: unknown): ComparisonView | null {
  if (!isRecord(raw)) return null;
  const stated = records(raw.periods).map((p) => p.currency);
  return {
    currency: stated.every((c) => c === undefined) ? undefined : (stated.map(strOrNull).find(Boolean) ?? null),
    periods: records(raw.periods).map((p) => ({
      job_id: strOrNull(p.job_id) ?? "",
      period: strOrNull(p.label) ?? "—",
      revenue: num(p.revenue),
      gross_profit: num(p.gross_profit),
      gross_margin: ratio(p.gross_margin),
      ebitda: num(p.ebitda),
      ebitda_margin: ratio(p.ebitda_margin),
      net_income: num(p.net_income),
      net_margin: ratio(p.net_margin),
      opex: num(p.opex_total),
      cash_flow: num(p.operating_cf),
    })),
    changes: records(raw.changes).map((c) => ({
      key: strOrNull(c.metric) ?? "",
      label: strOrNull(c.label) ?? strOrNull(c.metric) ?? "—",
      period1_value: num(c.period_a),
      period2_value: num(c.period_b),
      change_amount: num(c.absolute_change),
      change_percent: num(c.pct_change),
      direction: c.direction === "up" || c.direction === "down" ? c.direction : "neutral",
      tone: c.color_class === "positive" || c.color_class === "negative" ? c.color_class : "neutral",
    })),
    narrative: strOrNull(raw.narrative) ?? "",
  };
}
