import { apiClient } from "@/lib/api/client";

// The owner's "Aradım / hatırlattım" mark on an overdue receivable (backend app/api/receivable_chase.py).
// It is the owner's statement, kept in the decision record; it changes no amount and no expected day.
// These routes are not in the generated pilot schema, so the shapes are written here.

export type ChaseMark = {
  open_item_id: string;
  /** The day the owner said it (ISO, the company's calendar). */
  chased_on: string;
  note: string | null;
  /** The day the customer said they would pay (ISO), when the owner wrote one down. */
  promised_on: string | null;
  /** The latest confirmed bank match on or after the day it was said; null when there is none. */
  matched_on: string | null;
  /** Every statement about this receivable, oldest first. */
  history: ChaseHistoryEntry[];
};

export type ChaseHistoryEntry = {
  kind: "chased" | "chase_withdrawn";
  on: string;
  promised_on: string | null;
  note: string | null;
};

/** How late a customer has paid before, from confirmed bank matches (history, not a forecast). Days may be negative. */
export type CustomerDelay = {
  counterparty: string;
  closed_count: number;
  average_delay_days: number;
  earliest_delay_days: number;
  latest_delay_days: number;
};

export type ReceivableChases = {
  /** Whether this person may make or take back a mark (writers); others see none. */
  can_mark: boolean;
  marks: ChaseMark[];
  customer_delays: CustomerDelay[];
};

interface Envelope<T> {
  data: T;
  error: string | null;
}

export async function getReceivableChases(): Promise<ReceivableChases> {
  const res = await apiClient.get<Envelope<ReceivableChases>>("/ledger/receivable-chases");
  return res.data.data;
}

export async function markReceivableChased(openItemId: string, note: string, promisedOn: string | null): Promise<ChaseMark> {
  const res = await apiClient.put<Envelope<ChaseMark>>(`/ledger/open-items/${openItemId}/chase`, {
    note: note.trim() || null,
    promised_on: promisedOn || null,
  });
  return res.data.data;
}

export async function undoReceivableChase(openItemId: string): Promise<void> {
  await apiClient.delete(`/ledger/open-items/${openItemId}/chase`);
}
