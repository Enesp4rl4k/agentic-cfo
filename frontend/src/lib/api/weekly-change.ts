import { apiClient } from "@/lib/api/client";

// "Geçen haftadan bu yana ne değişti" (backend app/api/weekly_change.py, app/services/weekly_change.py). This route is
// not in the generated pilot schema, so the shapes are written here. Amounts are kuruş, each in its own currency.

/** Where a difference comes from: the world moved, we only learned more, or the records cannot say. */
export type ChangeOrigin = "world" | "new_data" | "undetermined";

export type ChangeRecord = {
  id: string;
  label: string | null;
  amount_cents?: number | null;
  currency?: string;
  origin?: ChangeOrigin;
  due_date?: string | null;
  promised_on?: string | null;
  matched_on?: string | null;
  paid_on?: string | null;
  /** A plain date of its own (a statement's date, the day a decision was taken). */
  on?: string | null;
  days_overdue?: number;
  instrument?: string | null;
  still_open?: boolean;
  status?: string;
  rows_added?: number;
  path?: string;
};

export type ChangeTotal = { currency: string; count: number; amount_cents: number };

export type ChangeBlock = {
  count: number;
  is_empty: boolean;
  totals: ChangeTotal[];
  origins: Record<ChangeOrigin, number>;
  records: ChangeRecord[];
  more: number;
  /** Collected only: how many had a promised date; null when the caller may not read the owner's statements. */
  with_promise?: number | null;
};

export type BalanceSide = { balance_cents: number; as_of: string };

export type BalanceRow = {
  currency: string;
  then: BalanceSide | null;
  now: BalanceSide | null;
  diff_cents: number | null;
  origin: ChangeOrigin | null;
  age_days: number | null;
  stale: boolean;
  statements: { id: string; label: string | null; as_of: string; balance_cents: number }[];
  path: string;
};

export type PromiseChanges =
  | { restricted: true }
  | { restricted: false; kept: ChangeBlock; passed: ChangeBlock; new: ChangeBlock };

export type NewData = {
  is_empty: boolean;
  files: { count: number; records: ChangeRecord[]; more: number };
  rows_added: number;
  rows_without_file: number;
  waiting: { now: number; new_since: number; resolved_since: number; path: string };
};

export type DecisionChanges =
  | { restricted: true }
  | {
      restricted: false;
      count: number;
      by_kind: { kind: string; label: string; count: number }[];
      records: { id: string; kind: string; label: string; outcome: string; decided_at: string; path: string }[];
      more: number;
      path: string;
    };

export type WeeklyChangeRows = {
  balances: { rows: BalanceRow[] };
  collected: ChangeBlock;
  payables_paid: ChangeBlock;
  overdue_receivables: ChangeBlock;
  overdue_payables: ChangeBlock;
  entered_window: ChangeBlock;
  promises: PromiseChanges;
  new_data: NewData;
  decisions: DecisionChanges;
};

export type WeeklyChange = {
  week_start: string;
  as_of: string;
  previous:
    | { available: false; sentence: string }
    | { available: true; anchor_date: string; recorded_at: string; days_apart: number; snapshot_id: string };
  rows: WeeklyChangeRows | null;
};

export async function getWeeklyChange(): Promise<WeeklyChange> {
  const res = await apiClient.get<{ data: WeeklyChange; error: string | null }>("/briefing/weekly-change");
  return res.data.data;
}
