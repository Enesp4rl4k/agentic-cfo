import { apiClient } from "@/lib/api/client";

// Rows the system would not book alone (backend app/api/held_rows.py). Nothing here decides for the
// person: it lists what waits and sends the answer, which the server records as a decision.

export type HeldReason =
  | "confidence_unknown"
  | "confidence_low"
  | "currency_unknown"
  | "currency_unreadable"
  | "direction_unknown"
  | "direction_file_unknown"
  | "balance_mismatch"
  | "balance_outside_chain"
  | "balance_chain_start"
  | "summary_suspect"
  | "opening_or_deposit"
  | "opening_or_withdrawal"
  | "opening_or_movement"
  | "line_unreadable"
  | "amount_uncertain"
  | "amount_zero"
  | "malformed_row"
  | "amount_unreadable"
  | "date_unreadable"
  | "date_ambiguous"
  | "sheet_conflict"
  | "due_date_unreadable"
  | "document_held_together";

export interface HeldRow {
  id: string;
  job_id: string;
  source: { job_id: string; filename: string | null; document_id: string | null };
  reasons: HeldReason[];
  reason_labels: string[];
  /** Why the row looks like a total: its name, or the rows its amount adds up. Absent when the reader itself held it. */
  summary_evidence?: { code: string; count: number } | null;
  /** null = unknown. Never shown as a percentage. */
  confidence: number | null;
  amount_cents: number | null;
  currency: string | null;
  type: "income" | "expense" | null;
  /** The document did not state the currency: the confirmed company currency was assumed. */
  currency_assumed: boolean;
  /** Set when the row waits as part of a file whose direction is one question (see FileQuestion). */
  direction_file: string | null;
  description: string | null;
  vendor: string | null;
  transaction_date: string | null;
  document_id: string | null;
}

export interface HeldCorrection {
  type?: "income" | "expense";
  currency?: string;
  transaction_date?: string;
  amount_cents?: number;
}

export interface HeldAction {
  ids?: string[];
  job_id?: string;
  reason?: HeldReason;
  document_id?: string;
  corrections?: Record<string, HeldCorrection>;
}

export interface BaseCurrency {
  currency: string | null;
  confirmed: boolean;
  waiting_for_currency: number;
  /** Only when asked with `to`: what choosing that currency would do to figures already in the ledger. */
  change?: { from: string | null; to: string; rows_left_out: number; needs_confirmation: boolean; from_confirmed?: boolean };
}

interface Envelope<T> {
  data: T;
  error: string | null;
}

export async function listHeldRows(jobId?: string): Promise<HeldRow[]> {
  const res = await apiClient.get<Envelope<{ count: number; rows: HeldRow[] }>>("/held-rows", {
    params: jobId ? { job_id: jobId } : undefined,
  });
  return res.data.data.rows;
}

export async function releaseHeldRows(action: HeldAction): Promise<void> {
  await apiClient.post("/held-rows/release", action);
}

export async function rejectHeldRows(action: HeldAction): Promise<void> {
  await apiClient.post("/held-rows/reject", action);
}

export async function getBaseCurrency(to?: string): Promise<BaseCurrency> {
  const res = await apiClient.get<Envelope<BaseCurrency>>("/org/base-currency", { params: to ? { to } : undefined });
  return res.data.data;
}

export async function confirmBaseCurrency(currency: string, acknowledgeChange = false): Promise<void> {
  await apiClient.post("/org/base-currency", { currency, acknowledge_change: acknowledgeChange });
}

// A statement file whose direction nobody could place: ONE question for the file, answered once and
// applied to every row (backend app/services/held_direction.py).

export type FileAnswer = "only_income" | "only_expense" | "as_read" | "balance" | "inverted" | "sign_correct" | "sign_inverted" | "mixed";

export type FileReason = "no_signal" | "balance_contradicts" | "convention_unverified" | "balance_inconclusive" | "sign_unconfirmed";

export interface FileQuestion {
  job_id: string;
  file_key: string;
  reason: FileReason;
  /** Whether the file names its bank account: without that an answer cannot be remembered for it. */
  identity: boolean;
  rows: number;
  options: FileAnswer[];
  previous?: PreviousAnswer | null;
  question: {
    columns: Array<{ name: string; role: string | null }>;
    samples: Array<Record<string, string>>;
    note?: string;
    /** The first row whose balance does not follow from the row above (`note` says so in words); the whole file waits for it. */
    chain_break?: { index: number; date: string; description: string };
    /** For a debit/credit reading nobody could verify: what each word was read as. */
    mapping?: Array<{ label: string; means: "income" | "expense" }>;
    /** For a sign question: what each reading would book, in kuruş, and whether the file has one sign only. */
    previous?: PreviousAnswer | null;
    /** One balance step supports this reading: a suggestion, pre-selected, never a proof. */
    suggested?: { answer: FileAnswer; reason: string } | null;
    /** One entry per currency ("" = the rows name none): lira and dollars are never added into one number. */
    totals_by_currency?: Array<{
      currency: string;
      as_read: { income: number; expense: number };
      inverted: { income: number; expense: number };
    }>;
    uniform?: boolean;
    /** "open_items": the file is a list of invoices (cari / vade listesi), not a bank statement; asked in its own words. */
    document_kind?: "open_items";
  } | null;
}

/** The earlier answer for a file with the same header words that is NOT evidenced as the same source: shown, never applied. */
export interface PreviousAnswer {
  answer: FileAnswer;
  columns: string;
  /** The earlier source's account, masked ("IBAN ****1326"), when its header stated one. */
  account: string | null;
  same_account: boolean;
  created_at: string | null;
}

export interface DirectionMapping {
  id: string;
  signature: string;
  reason: FileReason;
  answer: FileAnswer;
  columns: string;
  created_at: string | null;
  account?: string | null;
  /** An explicit standing rule for files with these headers and no account named. */
  standing?: boolean;
  /** A verifying balance chain overrode this memory: when, and what was recorded. */
  flagged_at?: string | null;
  flagged_note?: string | null;
}

/** `canRemember`: only an owner, admin or the accountant may make an answer a standing rule for a format. */
export async function listFileQuestions(): Promise<{ files: FileQuestion[]; canRemember: boolean }> {
  const res = await apiClient.get<Envelope<{ files: FileQuestion[]; can_remember: boolean }>>("/held-rows/file-questions");
  return { files: res.data.data.files, canRemember: res.data.data.can_remember };
}

export async function answerFileDirection(body: {
  job_id: string;
  file_key: string;
  answer: FileAnswer;
  remember: boolean;
  standing?: boolean;
}): Promise<void> {
  await apiClient.post("/held-rows/file-direction", body);
}

export async function listDirectionMappings(): Promise<DirectionMapping[]> {
  const res = await apiClient.get<Envelope<{ mappings: DirectionMapping[] }>>("/held-rows/direction-mappings");
  return res.data.data.mappings;
}

export async function revokeDirectionMapping(id: string): Promise<void> {
  await apiClient.delete(`/held-rows/direction-mappings/${id}`);
}

// A file whose rows have no currency of their own: ONE question for the file, "Bu dosyadaki 27 satır TRY mi?"
// (backend app/services/held_currency_file.py). The answer releases the rows together; each is a recorded decision.

export interface CurrencyQuestion {
  job_id: string;
  filename: string | null;
  rows: number;
  /** Currencies the sheet itself mentions. Two or more: no single answer exists, the rows are corrected one by one. */
  mentioned: string[];
  answerable: boolean;
  /** What to offer: the one the sheet names, else the confirmed company currency, else nothing. */
  suggested: string | null;
  /** The sheet names the currency: no other can be chosen against it. */
  fixed: boolean;
}

export async function listCurrencyQuestions(): Promise<CurrencyQuestion[]> {
  const res = await apiClient.get<Envelope<{ files: CurrencyQuestion[] }>>("/held-rows/currency-questions");
  return res.data.data.files;
}

export async function answerFileCurrency(jobId: string, currency: string): Promise<void> {
  await apiClient.post("/held-rows/file-currency", { job_id: jobId, currency });
}

// A text PDF that shows several accounts and names no currency for its rows: ONE choice per account block (or one for the
// whole file when the blocks cannot be told apart). The person chooses; nothing is suggested or applied before that
// (backend app/services/held_currency_blocks.py). Every row is a recorded decision; the answer can be taken back.

export interface CurrencyGroup {
  /** The block's number in file order; 0 = the whole file. */
  no: number;
  title: string | null;
  rows: number;
  first_date: string | null;
  last_date: string | null;
  samples: string[];
  /** Do the rows' balances hold together as one account? "unchecked": the file prints no balance for them; "broken": the group stays held. */
  chain: { state: "ok" | "unchecked" | "broken"; reason: string | null };
}

export interface CurrencyGroupFile {
  job_id: string;
  filename: string | null;
  whole_file: boolean;
  groups: CurrencyGroup[];
}

export interface CurrencyGroupResult {
  resolved: number;
  currency: string;
  decision_ids: string[];
  /** Rows of the same file still waiting for an answer (this block's rows are already released). */
  still_waiting_in_file: number;
  /** Did the ledger take the file in? Only then do the figures move; until then the choice is recorded and nothing else. */
  figures_updated: boolean;
}

export async function listCurrencyGroups(): Promise<CurrencyGroupFile[]> {
  const res = await apiClient.get<Envelope<{ files: CurrencyGroupFile[] }>>("/held-rows/currency-groups");
  return res.data.data.files;
}

export async function answerCurrencyGroup(jobId: string, groupNo: number, currency: string): Promise<CurrencyGroupResult> {
  const res = await apiClient.post<Envelope<CurrencyGroupResult>>("/held-rows/currency-groups/answer", {
    job_id: jobId,
    group_no: groupNo,
    currency,
  });
  return res.data.data;
}

export async function undoCurrencyGroup(decisionIds: string[]): Promise<void> {
  await apiClient.post("/held-rows/currency-groups/undo", { decision_ids: decisionIds });
}
