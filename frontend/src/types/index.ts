import type { OtherCurrency } from "@/components/ui/other-currency-lines";
// Global TypeScript types for AI CFO frontend

export interface KPI {
  label: string;
  value: number | null;
  format: "currency" | "percent" | "months" | "number" | "count";
  trend: number | null;
  // Optional anomaly-specific fields
  critical?: number;
  high?: number;
}

export interface MonthlyEntry {
  month: string;
  in: number;
  out: number;
  net: number;
  projected?: boolean;
}

export interface OpEx {
  salary?: number;
  rent?: number;
  utilities?: number;
  marketing?: number;
  technology?: number;
  other_expense?: number;
  [key: string]: number | null | undefined;
}

// 1.3 (U7): how a number was produced — mirrors backend
// app/platform/provenance.py `provenance_block`.
export interface ProvenanceBlock {
  data_source: string;
  confidence: number | null;
  synthetic: boolean;
  basis: string;
}

/**
 * A figure the analysis never computed is `null`, not 0 (and a margin with no revenue to be a share of is null
 * too). `computed: false` says the whole section was not computed, with `not_computed_reason`; absent on older
 * results (computed). Show null as "—" (`lib/missing.ts`).
 */
export interface PnLData {
  computed?: boolean;
  not_computed_reason?: string | null;
  revenue: number | null;
  cogs: number | null;
  gross_profit: number | null;
  gross_margin: number | null;
  ebitda: number | null;
  ebitda_margin: number | null;
  net_income: number | null;
  net_margin: number | null;
  opex: OpEx;
  narrative: string;
  /** The currency the figures above are in; amounts in any other are in `other_currencies`. */
  currency?: string;
  base_state?: string;
  currency_note?: string | null;
  /** Other currencies, summed on their own and never converted (no exchange-rate source). */
  other_currencies?: OtherCurrency[];
  /** What revenue / expense are made of, in major units (company view only; `revenue_split`). */
  revenue_parts?: { total: number; cash: number; open: number; book: number; unknown?: number } | null;
  expense_parts?: { total: number; cash: number; open: number; book: number; unknown?: number } | null;
  double_count?: {
    direction: string;
    counterparty: string;
    reason: string;
    open: number;
    bank: number;
    at_most: number;
    counted_twice: boolean;
  }[];
}

export interface CashFlowData {
  computed?: boolean;
  not_computed_reason?: string | null;
  operating: number | null;
  investing: number | null;
  financing: number | null;
  net_change: number | null;
  monthly_series: MonthlyEntry[];
  narrative: string;
  alerts: Alert[];
  currency?: string;
  base_state?: string;
  currency_note?: string | null;
  other_currencies?: OtherCurrency[];
}

/** Cash runway from the balance a bank statement proves (backend `app.services.runway`). */
export interface RunwayBlock {
  status: "computed" | "not_burning" | "no_balance" | "stale_balance" | "insufficient_history" | "not_cash_basis" | "coverage_unknown";
  opening_cash_cents: number | null;
  as_of: string | null;
  age_days: number | null;
  stale: boolean | null;
  source_filename: string | null;
  months_needed: number;
  months_used: number;
  /** "assumed" when a month counted as whole on the edge tolerance (named in `message`), else "known". */
  basis?: "known" | "assumed" | null;
  assumptions?: { month: string; edge: "start" | "end"; days: number }[];
  /** The complete months the burn averaged, with each month's net (kuruş). */
  months?: { month: string; net_cents: number }[];
  avg_monthly_net_cents: number | null;
  runway_months: number | null;
  beyond_horizon: boolean;
  level: "critical" | "warning" | null;
  /** The balance is already at or below zero: said as "cash has run out", never as a month count. */
  cash_gone?: boolean;
  /** 6 < months <= 12: shown neutrally ("izlemede"), never an alert. */
  watch?: boolean;
  /** The sentence the backend writes: the balance and its date, the burn, or why there is no runway. */
  message: string;
}

export interface ForecastScenario {
  label: string;
  description: string;
  runway_months: number | null;
  /** How the scenario's runway is known: absent on older results. */
  runway_basis?: RunwayBlock["status"];
  /** Null when nothing was projected (`computed: false`). */
  twelve_month_net: number | null;
  /** False: nothing was projected and `twelve_month_net` is not a figure. Absent on older results (computed). */
  computed?: boolean;
  not_computed_reason?: string | null;
  months: MonthlyEntry[];
}

export interface ForecastData {
  scenarios: {
    optimistic: ForecastScenario;
    base: ForecastScenario;
    pessimistic: ForecastScenario;
  };
  narrative: string;
  alerts: Alert[];
  runway?: RunwayBlock;
}

export type AlertLevel = "warning" | "critical" | "info";

export interface Alert {
  level: AlertLevel;
  message: string;
}

export interface Transaction {
  id?: string;
  amount_cents: number;
  currency: string;
  type: "income" | "expense";
  category: string;
  description: string;
  vendor: string | null;
  transaction_date: string | null;
  confidence: number | null;
  /** "user_rule": the org's standing correction decided the category;
   *  "user_edit": a person changed this row; absent: built-in heuristics. */
  category_source?: "user_rule" | "user_edit" | null;
  /** The source had no readable date; `transaction_date` is a placeholder. */
  date_is_estimated?: boolean;
  /**
   * Tax as the source document stated it (e-Fatura, e-Müstahsil, e-SMM), in
   * kuruş. Null means the source said nothing — a bank line — which is not
   * the same as zero (stated exempt).
   */
  kdv_cents?: number | null;
  stopaj_cents?: number | null;
  /** What the parser noted: direction, stopaj, why no entry was produced. */
  raw_text?: string | null;
}

export interface AnomalyItem {
  id?: string;
  anomaly_type: string;
  severity: "low" | "medium" | "high" | "critical";
  title: string;
  description: string;
  transaction_ids: string[] | null;
  confidence: number | null;
  acknowledged?: boolean;
}

/** The months a stored result's rows fall in (backend `services/report_period.py`); it cannot be re-cut by a period. */
export interface CoveredPeriod {
  start: string | null;
  end: string | null;
  /** Months with a non-zero row total. */
  months_with_data: number;
  /** Months a proven bank statement covers that hold no movement (a real zero). The rest of the span is missing. */
  months_no_movement: number;
  span_months: number;
  source: "file" | "ledger" | null;
  /** The last month is the current one: the figures are to date. */
  incomplete: boolean;
  selectable: false;
}

export interface DashboardData {
  generated_at: string;
  /** Which months the stored figures cover; absent on a payload that did not come from GET /dashboard. */
  covered_period?: CoveredPeriod;
  kpis: KPI[];
  pnl: PnLData;
  cashflow: CashFlowData;
  forecast: ForecastData;
  alerts: Alert[];
  recent_transactions: Transaction[];
  transaction_count: number;
  /** Rows in other currencies that the lists and totals above were computed without. */
  currency_scope?: { currency: string | null; base_state: string | null; left_out_rows: number; by_currency: OtherCurrency[]; note: string | null };
  // Anomaly data — present when anomaly agent ran
  anomalies?: AnomalyItem[];
  anomaly_narrative?: string;
  // Budget agent output — present when budget_input was provided
  budget?: Record<string, unknown> | null;
  // Tax agent output — present when tax agent ran
  tax?: Record<string, unknown> | null;
  // Multi-period comparison — present when 2+ months of data
  multi_period?: Record<string, unknown> | null;
  // Per-section provenance stamped by GET /dashboard at read time (1.3) —
  // stored reports including demo replays carry it; typed optional because
  // other dashboard-ish payloads (context shortcuts) may not.
  provenance?: Record<string, ProvenanceBlock>;
}

export type JobStatus =
  | "pending"
  | "ingesting"
  | "analyzing"
  | "awaiting_review"
  | "completed"
  | "failed";

export interface StepLog {
  step: string;
  ok: boolean;
  detail: string | null;
  confidence: number | null;
}

export interface Unreadable {
  code: string;
  headers: string[];
  rows?: number;
  expected?: string[];
}

export interface AnalysisJob {
  job_id: string;
  status: JobStatus;
  filename: string;
  awaiting_review: boolean;
  min_confidence: number | null;
  logs: StepLog[];
  error: string | null;
  /** A file nothing could be read from: a code, the headers found, the kinds expected (the page words it; `error` is never shown). */
  unreadable?: Unreadable | null;
  created_at: string;
  completed_at: string | null;
  /** Where every row of the upload went: read, saved, waiting, skipped (null until the run read it). */
  ingest?: import("@/components/held-rows/IngestCounts").IngestSummary | null;
  /** True from "completed" until the upload's rows are in the company ledger; missing on an older backend (= false). */
  ledger_pending?: boolean;
  /** The run saved no report and none is coming until a person answers: the dashboard is not requested. */
  no_dashboard_yet?: boolean;
  /** The ledger write is owed but stuck (failed or lost): not "updating", the system keeps retrying. */
  ledger_stalled?: boolean;
}

export interface ReportMeta {
  id: string;
  job_id: string;
  report_type: string;
  title?: string | null;
  report_format: string;
  has_file: boolean;
  created_at: string;
}

export interface ApiResponse<T> {
  data: T;
  error: string | null;
}
