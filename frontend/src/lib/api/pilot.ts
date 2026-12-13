import { apiClient } from "@/lib/api/client";

interface Envelope<T> {
  data: T;
  error: string | null;
}

export interface RadarBacktest {
  org_id: string;
  target_date: string;
  lookback_weeks: number;
  projected_end_balance_cents: number | null;
  actual_proven_balance_cents: number | null;
  actual_proven_balance_as_of: string | null;
  variance_cents: number | null;
  variance_pct: number | null;
  accuracy_tier: "HIGH" | "MODERATE" | "LOW" | "NO_ACTUAL" | "NO_FORECAST_SNAPSHOT" | "ZERO_ACTUAL";
  summary: string;
}

/** The owners' answers to the Monday briefing's action, all companies together (operator only; counts, no company). */
export interface BriefingAnswerTotals {
  answered_count: number;
  organisations_answering: number;
  adopted_count: number;
  deferred_count: number;
  dismissed_count: number;
  /** null until there is an answer. */
  adoption_rate_pct: number | null;
  dismissal_rate_pct: number | null;
}

export interface PilotInvite {
  id: string;
  code: string;
  email: string | null;
  company_name: string | null;
  note: string | null;
  state: "valid" | "used" | "expired" | "unknown";
  used: boolean;
  expires_at: string | null;
  created_at: string;
}

export interface FeedbackEntry {
  id: string;
  user_id: string | null;
  job_id: string | null;
  nps_score: number | null;
  analysis_rating: number | null;
  accuracy_rating: number | null;
  usefulness_rating: number | null;
  comment: string | null;
  biggest_benefit: string | null;
  biggest_gap: string | null;
  page_context: string | null;
  created_at: string;
}

export interface FeedbackSummary {
  total_responses: number;
  nps_score: number | null;
  avg_analysis_rating: number | null;
  avg_accuracy_rating: number | null;
  avg_usefulness_rating: number | null;
  avg_speed_rating: number | null;
  promoters: number;
  passives: number;
  detractors: number;
  top_benefits: string[];
  top_gaps: string[];
}

export interface PilotStatus {
  registration_mode?: string;
  current_users: number;
  available_invites?: number;
}

export interface InviteSent {
  email: string;
  company_name: string;
  mail_notice: string | null;
}

export async function getRadarBacktest(
  anchorDate?: string,
  lookbackWeeks: number = 4,
): Promise<RadarBacktest> {
  const params: Record<string, string | number> = { lookback_weeks: lookbackWeeks };
  if (anchorDate) params.anchor_date = anchorDate;
  const res = await apiClient.get<Envelope<RadarBacktest>>("/pilot/radar-backtest", { params });
  return res.data.data;
}

// The operator page's calls. All go through `apiClient`: it signs them in, and a lapsed session sends the person to
// the login page instead of leaving a bare 401 behind.

export async function getBriefingAnswerTotals(): Promise<BriefingAnswerTotals> {
  const res = await apiClient.get<Envelope<BriefingAnswerTotals>>("/pilot/decision-metrics");
  return res.data.data;
}

export async function getPilotStatus(): Promise<PilotStatus> {
  return (await apiClient.get<Envelope<PilotStatus>>("/pilot/status")).data.data;
}

export async function listPilotInvites(): Promise<PilotInvite[]> {
  return (await apiClient.get<Envelope<PilotInvite[]>>("/pilot/invites")).data.data ?? [];
}

export async function listPilotFeedback(limit = 50): Promise<FeedbackEntry[]> {
  const res = await apiClient.get<Envelope<{ entries: FeedbackEntry[] }>>("/pilot/feedback", { params: { limit } });
  return res.data.data?.entries ?? [];
}

export async function getFeedbackSummary(): Promise<FeedbackSummary | null> {
  return (await apiClient.get<Envelope<FeedbackSummary>>("/pilot/feedback/summary")).data.data ?? null;
}

/** The company name is its own field; the note is optional. The link goes to the address by e-mail. */
export async function sendPilotInvite(input: { email: string; companyName: string; note: string }): Promise<InviteSent> {
  const note = input.note.trim();
  const res = await apiClient.post<Envelope<InviteSent>>("/pilot/invite/generate", {
    email: input.email.trim(),
    company_name: input.companyName.trim(),
    ...(note ? { note } : {}),
  });
  return res.data.data;
}

export async function revokePilotInvite(id: string): Promise<void> {
  await apiClient.delete(`/pilot/invite/${id}`);
}
