import { apiClient } from "@/lib/api/client";

// ── Cascade Simulator & Multi-Domain Counterfactual Types ─────────────────────

export type TriggerType =
  | "cash_crisis"
  | "revenue_drop"
  | "key_person_loss"
  | "market_shock";

export type RoleType = "cto" | "cfo" | "ceo" | "cmo" | "chro";
export type ActionRoleType = "engineer" | "sales" | "ops" | "general";
export type ImpactLevel = "none" | "low" | "medium" | "high" | "critical";

export interface DomainImpact {
  domain: string;
  impact_level: ImpactLevel;
  impact_score: number;
  triggered_by: string;
  delay_months: number;
  description: string;
  quantified_impact: Record<string, number | string>;
  mitigations: string[];
  secondary_triggers: string[];
}

export interface CascadeScenario {
  name: string;
  multiplier: number;
  overall_risk_score: number;
  total_financial_impact_try: number;
  recovery_months: number;
  cascade_chain: string[];
  domain_impacts: DomainImpact[];
}

export interface CascadeResult {
  trigger_type: string;
  trigger_description: string;
  trigger_params: Record<string, unknown>;
  scenarios: CascadeScenario[];
  affected_domains: string[];
  critical_path: string[];
  immediate_actions: string[];
  executive_summary: string;
  simulation_confidence: number;
}

export interface DomainEffect {
  domain: string;
  label: string;
  impact_score: number;
  /** null = this domain describes money the finance line already holds; it is not added a second time. */
  financial_impact_try: number | null;
  financial_note?: string | null;
  key_metrics: Record<string, number | string | null>;
  risks: string[];
  opportunities: string[];
  timeline_months: number;
}

export interface MultidomainScenario {
  name: string;
  multiplier: number | null;
  /** null = not computed (no assumption was entered for this side); `not_computed_reason` says why. */
  net_financial_impact_try: number | null;
  overall_score: number | null;
  recommendation: string | null;
  not_computed_reason?: string | null;
  domain_effects: DomainEffect[];
}

export interface MultidomainCFResult {
  action_type: string;
  action_description: string;
  action_params: Record<string, unknown>;
  scenarios: MultidomainScenario[];
  executive_summary: string;
  confidence: number;
  baseline_source?: string;
}

function unwrapCfResult(raw: unknown): MultidomainCFResult {
  if (raw && typeof raw === "object" && "data" in raw && (raw as { data?: unknown }).data) {
    return (raw as { data: MultidomainCFResult }).data;
  }
  return raw as MultidomainCFResult;
}

// ── Cascade Simulator ─────────────────────────────────────────────────────────

export interface CascadeSimulateRequest {
  trigger: TriggerType;
  job_id?: string;
  org_id?: string;
  cash_crisis?: { runway_months: number };
  revenue_drop?: { drop_pct: number };
  key_person_loss?: { role: RoleType };
  market_shock?: { usd_try_increase_pct: number; inflation_pct: number };
}

export async function simulateCascade(
  req: CascadeSimulateRequest
): Promise<CascadeResult> {
  const res = await apiClient.post<CascadeResult>("/cascade/simulate", req);
  return res.data;
}

export interface CascadeTrigger {
  type: string;
  label: string;
  description: string;
  params: Array<{
    name: string;
    type: string;
    label: string;
    default?: number | string;
    options?: string[];
  }>;
}

export async function getCascadeTriggers(): Promise<{
  triggers: CascadeTrigger[];
}> {
  const res = await apiClient.get<{ triggers: CascadeTrigger[] }>(
    "/cascade/triggers"
  );
  return res.data;
}

// ── Multi-Domain Counterfactual ───────────────────────────────────────────────

export interface HeadcountMDRequest {
  delta: number;
  avg_monthly_salary_try?: number;
  productivity_gain_pct?: number;
  onboarding_months?: number;
  horizon_months?: number;
  role_type?: ActionRoleType;
  job_id?: string;
  org_id?: string;
}

export interface MarketingMDRequest {
  monthly_increase_try: number;
  expected_roas?: number;
  horizon_months?: number;
  job_id?: string;
  org_id?: string;
}

export interface TechInvestMDRequest {
  one_time_invest_try: number;
  monthly_ops_increase_try?: number;
  velocity_gain_pct?: number;
  horizon_months?: number;
  job_id?: string;
  org_id?: string;
}

export async function analyzeHeadcount(
  req: HeadcountMDRequest
): Promise<MultidomainCFResult> {
  const res = await apiClient.post<MultidomainCFResult>(
    "/multidomain-cf/headcount",
    req
  );
  return unwrapCfResult(res.data);
}

export async function analyzeMarketing(
  req: MarketingMDRequest
): Promise<MultidomainCFResult> {
  const res = await apiClient.post<MultidomainCFResult>(
    "/multidomain-cf/marketing",
    req
  );
  return unwrapCfResult(res.data);
}

export async function analyzeTech(
  req: TechInvestMDRequest
): Promise<MultidomainCFResult> {
  const res = await apiClient.post<MultidomainCFResult>(
    "/multidomain-cf/tech",
    req
  );
  return unwrapCfResult(res.data);
}

export async function getMultidomainActions(): Promise<{
  actions: Array<{
    type: string;
    label: string;
    endpoint: string;
    description: string;
    domains: string[];
    params: Array<{
      name: string;
      type: string;
      label: string;
      default?: number | string;
      options?: string[];
      optional?: boolean;
    }>;
  }>;
}> {
  const res = await apiClient.get("/multidomain-cf/actions");
  return res.data as Awaited<ReturnType<typeof getMultidomainActions>>;
}

// ── Plan v12 Faz 3: Nakit Radarı What-If Monte Carlo Simülasyonu ───────────────

interface Envelope<T> {
  data: T;
  error: string | null;
}

export interface ScenarioItem {
  scenario_type: "hire_headcount" | "defer_payable" | "revenue_shock" | "capex_investment";
  headcount?: number;
  net_monthly_salary_cents?: number;
  start_week?: number;
  amount_cents?: number;
  from_week?: number;
  to_week?: number;
  percentage_change?: number;
  delay_days?: number;
  target_week?: number;
}

export interface SimulatedWeek {
  week: number;
  baseline_cents: number;
  p10_cents: number;
  p50_cents: number;
  p90_cents: number;
  deficit_prob_pct: number;
}

export interface MonteCarloResult {
  iterations: number;
  cash_deficit_probability_pct: number;
  var_95_cents: number;
  expected_lowest_balance_cents: number;
  weeks: SimulatedWeek[];
  insights: string[];
}

export interface SimulationResponse {
  starting_cash_cents: number | null;
  simulated: MonteCarloResult;
  scenarios: ScenarioItem[];
}

export async function simulateWhatIf(
  scenarios: ScenarioItem[],
  iterations = 5000
): Promise<SimulationResponse> {
  const res = await apiClient.post<Envelope<SimulationResponse>>("/simulation/what-if", {
    scenarios,
    iterations,
  });
  return res.data.data;
}
