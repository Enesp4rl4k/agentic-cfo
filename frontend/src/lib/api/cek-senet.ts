import { apiClient } from "@/lib/api/client";

// Çek ve senetler (backend app/api/cek_senet.py). Entries are the owner's statement; the status is derived from
// data only. These routes are not in the generated pilot schema, so the shapes are written here.

export type Instrument = "cheque" | "promissory_note";
export type Direction = "receivable" | "payable";
export type CekGroup = "overdue" | "this_week" | "next_30_days" | "later" | "undated" | "matched";
export type CekStatus = "not_due" | "due_today" | "overdue_unmatched" | "matched" | "no_due_date";

export type CekItem = {
  id: string;
  instrument: Instrument | string;
  direction: Direction | string;
  counterparty: string | null;
  description: string | null;
  amount_cents: number;
  currency: string;
  due_date: string | null;
  status: CekStatus;
  group: CekGroup;
  /** The day a CONFIRMED bank movement closed it; null otherwise. */
  matched_on: string | null;
  /** A bank movement was proposed (not confirmed) for it. */
  has_proposed_match: boolean;
  /** Entered by the owner here (their statement), not read from a document. */
  owner_stated: boolean;
  cancellable: boolean;
};

export type CekTotal = { direction: string; currency: string; count: number; amount_cents: number };

export type CekSenet = {
  today: string;
  can_edit: boolean;
  items: CekItem[];
  totals: CekTotal[];
};

export type CekEntry = {
  instrument: Instrument;
  direction: Direction;
  counterparty: string;
  amount_cents: number;
  currency: string;
  due_date: string;
  bank?: string | null;
  number?: string | null;
  note?: string | null;
};

interface Envelope<T> {
  data: T;
  error: string | null;
}

export async function getCekSenet(): Promise<CekSenet> {
  const res = await apiClient.get<Envelope<CekSenet>>("/cek-senet");
  return res.data.data;
}

export async function addCekSenet(entry: CekEntry): Promise<{ id: string }> {
  const res = await apiClient.post<Envelope<{ id: string }>>("/cek-senet", entry);
  return res.data.data;
}

export async function cancelCekSenet(id: string, reason: string): Promise<void> {
  await apiClient.post(`/cek-senet/${id}/iptal`, { reason: reason.trim() });
}
