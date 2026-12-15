import { apiClient } from "@/lib/api/client";

// Tahsilat hatırlatması taslağı (backend app/api/reminder_drafts.py). The text is built on the server from the
// company's own records; nothing is sent. These routes are not in the generated pilot schema, so the shapes are here.

export type ReminderTone = "nazik" | "ikinci" | "son";
export type ReminderAction = "copied" | "mail_opened" | "whatsapp_opened";
export type PromiseState = "none" | "upcoming" | "passed" | "several";

export type ReminderTotal = { currency: string; count: number; amount_cents: number };
export type ReminderPromise = { state: PromiseState; dates: string[]; suggested: boolean };

export type ReminderCustomer = {
  customer: string;
  /** Any open item of this customer: the key the draft routes take. */
  open_item_id: string;
  item_count: number;
  totals: ReminderTotal[];
  max_days_overdue: number;
  promise: ReminderPromise;
  last_prepared: { on: string; tone: ReminderTone; action: ReminderAction } | null;
};

export type ReminderBasisRow = {
  id: string;
  /** Null when the record holds no invoice number (only an ETTN, or nothing). */
  document_no: string | null;
  issue_date: string;
  due_date: string;
  days_overdue: number;
  amount_cents: number;
  paid_cents: number;
  currency: string;
  description: string | null;
  payment_note: string | null;
  in_message: boolean;
};

export type ReminderUnknown = { code: string; count: number };

export type ReminderHistoryRow = {
  id: string;
  on: string;
  tone: ReminderTone;
  action: ReminderAction;
  item_count: number;
  totals: ReminderTotal[];
  by: string | null;
};

export type ReminderContact = {
  email: string | null;
  /** Digits with the country code and no plus: what a wa.me link takes. */
  phone: string | null;
  /** The same number as "+90 532 123 45 67". */
  phone_display?: string | null;
  contact_person?: string | null;
  /** The details come from the customer card. */
  from_card?: boolean;
};

export type ReminderDraft = {
  customer: string;
  open_item_id: string;
  company: string;
  tone: ReminderTone;
  /** Null when the customer has no item past its due date: there is no text. */
  subject: string | null;
  body: string | null;
  full_table: string | null;
  listed: number;
  hidden: number;
  item_count: number;
  totals: ReminderTotal[];
  basis: ReminderBasisRow[];
  basis_truncated: boolean;
  promise: ReminderPromise;
  unknowns: ReminderUnknown[];
  /** What the owner typed on the customer card; all null when nothing is held (nothing is pre-filled or guessed). */
  contact: ReminderContact;
  history: ReminderHistoryRow[];
};

interface Envelope<T> {
  data: T;
  error: string | null;
}

export async function getReminderCustomers(): Promise<ReminderCustomer[]> {
  const res = await apiClient.get<Envelope<ReminderCustomer[]>>("/ledger/reminder-drafts/customers");
  return res.data.data;
}

export async function getReminderDraft(openItemId: string, tone: ReminderTone): Promise<ReminderDraft> {
  const res = await apiClient.get<Envelope<ReminderDraft>>(`/ledger/open-items/${openItemId}/reminder-draft`, { params: { tone } });
  return res.data.data;
}

/** "I copied the draft / opened it in my own app": one statement of the owner, never proof that anything was sent. */
export async function recordReminderPrepared(openItemId: string, tone: ReminderTone, action: ReminderAction): Promise<void> {
  await apiClient.post(`/ledger/open-items/${openItemId}/reminder-draft/prepared`, { tone, action });
}
