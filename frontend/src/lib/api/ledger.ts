import { apiClient } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/pilot-schema";
import type { OtherCurrency } from "@/components/ui/other-currency-lines";

// The company ledger (backend app/services/ledger.py): one record of the money,
// whichever files brought it. Amounts are kuruş.

export interface CentsParts {
  total_cents: number;
  cash_cents: number;
  open_cents: number;
  book_cents: number;
  unknown_cents?: number;
}

export interface DoubleCountNote {
  direction: string;
  counterparty: string;
  reason: string;
  open_cents: number;
  bank_cents: number;
  at_most_cents: number;
  counted_twice: boolean;
}

export interface CurrencyParts {
  income: CentsParts;
  expense: CentsParts;
  double_count: DoubleCountNote[];
  at_most: Record<string, number>;
  may_be_paid: Record<string, number>;
}

export interface LedgerSummary {
  /** What the newest analysis added. */
  last_upload: { filename: string; new: number; already: number; possible_duplicate: number } | null;
  open_items: { receivable_cents: number; payable_cents: number; no_due_date: number; other_currency: number };
  rows: number;
  /** "guncelleniyor" while an upload's rows are still being written to the ledger, "takildi" when that is stuck, else null. */
  ledger_update?: string | null;
  /** The organisation's base currency: `revenue_cents`, `expense_cents` and the monthly cash are in it. */
  /** The headline currency; null when several are present and none is confirmed (no single headline). */
  currency: string | null;
  base_state: "confirmed" | "single_unconfirmed" | "ambiguous" | "no_data";
  base_confirmed: boolean;
  confirm_path: string;
  revenue_cents: number;
  expense_cents: number;
  /** What each currency's revenue and expense are made of, and where a sale may count twice (`revenue_split`). */
  parts?: Record<string, CurrencyParts>;
  /** Every other currency, summed on its own and not converted (no exchange-rate source). */
  other_currencies: OtherCurrency[];
  /** Every currency, headline included. */
  currency_totals: OtherCurrency[];
  possible_duplicates: number;
  /** The period these figures cover: the last 12 months of data unless one was asked for. */
  period: {
    start: string | null;
    end: string | null;
    months: number;
    label: string | null;
    is_default: boolean;
    available_start: string | null;
    available_end: string | null;
    available_months: number;
    /** Rows dated after the current month: outside the default period, in any explicit one. */
    future_rows: number;
    future_latest: string | null;
  };
}

export interface LedgerRow {
  id: string;
  transaction_date: string;
  amount_cents: number;
  /** The row's own currency: its amount is never shown in another. */
  currency?: string;
  direction: string;
  description: string | null;
  matches?: LedgerRow[];
  /** Why a row is held (`HOLD_REASONS_TR` keys); "account_not_stated" is answered once per file. */
  reason?: string;
  account_question?: { job_id: string; this_file: string | null; other_file: string | null; this_states_account: boolean } | null;
}

interface Envelope<T> {
  data: T;
  error: string | null;
}

/** `period`: whole months "YYYY-MM", both included; none asks for the last 12 months of data. */
export async function getLedgerSummary(period?: { start: string; end: string }): Promise<LedgerSummary> {
  const res = period
    ? await apiClient.get<Envelope<LedgerSummary>>("/ledger/summary", { params: { start: period.start, end: period.end } })
    : await apiClient.get<Envelope<LedgerSummary>>("/ledger/summary");
  return res.data.data;
}

export async function getPossibleDuplicates(): Promise<LedgerRow[]> {
  const res = await apiClient.get<Envelope<LedgerRow[]>>("/ledger/possible-duplicates");
  return res.data.data;
}

export async function resolveDuplicate(rowId: string, action: "keep" | "exclude"): Promise<void> {
  await apiClient.post(`/ledger/rows/${rowId}/resolve`, { action });
}

/** One answer for several rows (a file's "same account" / "other account"): one decision, one undo, all rows or none. */
export async function resolveDuplicatesTogether(rowIds: string[], action: "keep" | "exclude"): Promise<void> {
  await apiClient.post("/ledger/rows/resolve-group", { action, row_ids: rowIds });
}

export interface SettlementItem {
  counterparty: string | null;
  description: string | null;
  amount_cents: number;
  due_date: string | null;
}

export interface ProposedSettlement {
  id: string;
  amount_cents: number;
  row: LedgerRow;
  item: SettlementItem;
  /** One transfer may pay several invoices of one customer; the answer covers all of them. */
  items: SettlementItem[];
}

export async function getProposedSettlements(): Promise<ProposedSettlement[]> {
  const res = await apiClient.get<Envelope<ProposedSettlement[]>>("/ledger/settlements/proposed");
  return res.data.data;
}

/** An invoice a built-in rule counted as paid with no person's answer (`/ledger/settlements/assumed`). */
export interface AssumedSettlement {
  id: string;
  open_item_id: string;
  counterparty: string | null;
  document_id: string | null;
  direction: "receivable" | "payable";
  amount_cents: number;
  currency: string;
  due_date: string | null;
  matched_on: string;
  basis: string;
  bank_description: string | null;
  settles_fully: boolean;
  decided_by_person: boolean;
}

export async function getAssumedSettlements(): Promise<AssumedSettlement[]> {
  const res = await apiClient.get<Envelope<AssumedSettlement[]>>("/ledger/settlements/assumed");
  return res.data.data;
}

export async function undoSettlement(matchId: string): Promise<void> {
  await apiClient.post(`/ledger/settlements/${matchId}/undo`);
}

export async function resolveSettlement(matchId: string, action: "confirm" | "reject"): Promise<void> {
  await apiClient.post(`/ledger/settlements/${matchId}/resolve`, { action });
}

// The radar's shape is generated from the backend's schema (pilot-schema.ts);
// a field the backend adds or renames is a type error here, not a blank on screen.
type Schemas = components["schemas"];
export type RadarItem = Schemas["RadarItemOut"];
export type RadarWeek = Schemas["RadarWeekOut"];
export type RadarAction = Schemas["RadarActionOut"];
export type CashRadar = Schemas["CashRadarOut"];

export async function getCashRadar(): Promise<CashRadar> {
  const res = await apiClient.get<Envelope<CashRadar>>("/ledger/cash-radar");
  return res.data.data;
}

// The Monday briefing has one client: lib/api/briefing.ts. A second copy here
// was written by hand, lacked the fingerprint, and answered with a 422.
export { getMondayBriefing, respondToMondayBriefing } from "@/lib/api/briefing";
export type { MondayBriefing } from "@/lib/api/briefing";
