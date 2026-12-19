import { apiClient } from "@/lib/api/client";

// Karar geçmişi (backend app/api/decision_history.py): the decision record joined with what the briefing froze and
// the facts the records show afterwards. Read-only; owner, admin, cfo, smmm and analyst (a viewer gets 403).

export interface HistorySubject {
  item_id: string | null;
  counterparty: string | null;
  title: string | null;
  direction: "receivable" | "payable" | string | null;
  amount_cents: number | null;
  currency: string | null;
  amount_kind: string | null;
}

export interface HistoryFact {
  type: string;
  at: string;
  on: string; // business day, YYYY-MM-DD
  amount_cents: number | null;
  currency: string | null;
  to_date: string | null;
  by: string | null;
}

export type HistoryState = "known" | "undetermined" | "not_tracked";

export interface HistoryRow {
  id: string;
  decided_at: string;
  decided_by: string | null;
  decided_via: "human" | "rule" | "system" | string;
  rule_id: string | null;
  kind: string;
  outcome: string;
  target_type: string;
  target_id: string;
  subject: HistorySubject;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  /** The snapshots in plain Turkish, one "Alan: değer" per entry: what the screen shows (the raw ones are not). */
  before_lines?: string[];
  after_lines?: string[];
  shown_text: string | null;
  shown_week_start: string | null;
  /** What was asked and what was chosen, in words (server-made); null for a kind that asks nothing. */
  /** The badge word when the stored outcome is not the person's choice ("Devir bakiyesi" for a row answered as an opening balance). */
  outcome_text?: string | null;
  question?: string | null;
  answer?: string | null;
  state: HistoryState | string;
  facts: HistoryFact[];
  supersedes_id: string | null;
  superseded_by_id: string | null;
}

export interface ChainEntry {
  id: string;
  decided_at: string;
  decided_by: string | null;
  decided_via: string;
  outcome: string;
  reason: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  before_lines?: string[];
  after_lines?: string[];
  current: boolean;
}

export interface HistoryDetail extends HistoryRow {
  reason: string | null;
  chain: ChainEntry[];
}

export interface DigestKind {
  kind: string;
  count: number;
  known: number;
}

export interface DigestAmount {
  currency: string;
  direction: string;
  amount_cents: number;
  item_count: number;
}

export interface Digest {
  month: string;
  total: number;
  known: number;
  by_kind: DigestKind[];
  amounts: DigestAmount[];
  truncated: boolean;
}

export interface HistoryFilters {
  kind?: string;
  decidedBy?: string;
  since?: string; // YYYY-MM-DD, start of that day
  until?: string; // YYYY-MM-DD, inclusive: sent as the next day, the API's bound is exclusive
  q?: string;
  currency?: string;
  state?: "known" | "undetermined";
}

export const HISTORY_PAGE_SIZE = 25;
export const SCAN_LIMIT = 1000; // backend decision_history.SCAN_LIMIT: the search and the export look at this many

function nextDay(day: string): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

export function filterParams(filters: HistoryFilters): Record<string, string> {
  const params: Record<string, string> = {};
  if (filters.kind) params.kind = filters.kind;
  if (filters.decidedBy) params.decided_by = filters.decidedBy;
  if (filters.since) params.since = filters.since;
  if (filters.until) params.until = nextDay(filters.until);
  if (filters.q?.trim()) params.q = filters.q.trim();
  if (filters.currency) params.currency = filters.currency;
  if (filters.state) params.state = filters.state;
  return params;
}

export async function listHistory(
  filters: HistoryFilters,
  page: number,
): Promise<{ rows: HistoryRow[]; total: number; truncated: boolean }> {
  const res = await apiClient.get<{ data: HistoryRow[]; meta: { total: number; truncated: boolean } }>("/decision-history", {
    params: { ...filterParams(filters), limit: HISTORY_PAGE_SIZE, offset: page * HISTORY_PAGE_SIZE },
  });
  return { rows: res.data.data, total: res.data.meta.total, truncated: res.data.meta.truncated };
}

export async function getHistoryDetail(id: string): Promise<HistoryDetail> {
  const res = await apiClient.get<{ data: HistoryDetail }>(`/decision-history/${encodeURIComponent(id)}`);
  return res.data.data;
}

export async function getDigest(month: string): Promise<Digest> {
  const res = await apiClient.get<{ data: Digest }>("/decision-history/digest", { params: { month } });
  return res.data.data;
}

/** The filtered list as a file the browser saves; the name comes from the server's Content-Disposition. */
export async function downloadHistory(filters: HistoryFilters, format: "csv" | "xlsx"): Promise<void> {
  const res = await apiClient.get<Blob>("/decision-history/export", {
    params: { ...filterParams(filters), format },
    responseType: "blob",
  });
  const url = URL.createObjectURL(res.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = `karar-gecmisi.${format}`;
  link.click();
  URL.revokeObjectURL(url);
}
