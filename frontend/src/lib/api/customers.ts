import { apiClient } from "@/lib/api/client";

// Müşteri kartı (backend app/api/customers.py): one page per customer, built from the receivables the company already
// holds. Money is per currency and never added across currencies; there is no score or rating anywhere in these shapes.
// These routes are not in the generated pilot schema, so the shapes are written here.

export type Money = { currency: string; count: number; amount_cents: number };

export type CustomerListRow = {
  /** The customer's key: the route of its card. */
  key: string;
  name: string;
  /** How many different spellings the records use for this customer (1 when only one). */
  spelling_count: number;
  open_count: number;
  open_totals: Money[];
  /** Days the oldest receivable is past its due date; null when none is past it. */
  oldest_overdue_days: number | null;
  last_promise: { promised_on: string; recorded_on: string } | null;
  last_reminder_prepared: string | null;
  contact_held: boolean;
};

export type CustomerList = { customers: CustomerListRow[]; truncated: boolean };

export type FileRef = { filename: string; uploaded_on: string };
export type BankRef = { filename: string | null; line_date: string };

export type OpenRow = {
  id: string;
  /** The name the record was written under (a merged customer keeps each row's own spelling). */
  counterparty: string | null;
  document_no: string | null;
  issue_date: string;
  due_date: string | null;
  days_overdue: number | null;
  days_remaining: number | null;
  amount_cents: number;
  paid_cents: number;
  remaining_cents: number;
  currency: string;
  payment_note: string | null;
  source: FileRef | null;
};

export type ClosedRow = {
  id: string;
  counterparty: string | null;
  document_no: string | null;
  due_date: string | null;
  /** The day of the last confirmed bank match: the day the money moved. */
  paid_on: string | null;
  /** Days after the due day (negative: before it); null when the document has no due date. */
  delay_days: number | null;
  amount_cents: number;
  currency: string;
  source: FileRef | null;
  bank: BankRef | null;
};

export type Behaviour = {
  period_start: string;
  period_end: string;
  months: number;
  min_closed: number;
  closed_in_period: number;
  measured: number;
  not_measured_no_due_date: number;
  closed_without_match: number;
  enough: boolean;
  on_time: number | null;
  late: number | null;
  median_delay_days: number | null;
  longest_delay_days: number | null;
};

export type PromiseState = "kept" | "paid_after" | "closed_no_match" | "upcoming" | "passed";

export type PromiseRow = {
  open_item_id: string;
  counterparty: string | null;
  document_no: string | null;
  promised_on: string;
  recorded_on: string;
  /** The day of the latest confirmed bank match on or after the day it was said; null when there is none. */
  matched_on: string | null;
  recorded_by: string | null;
  changed_times: number;
  note: string | null;
  state: PromiseState;
  amount_cents: number;
  currency: string;
};

export type Promises = {
  rows: PromiseRow[];
  given: number;
  kept: number;
  paid_after: number;
  passed: number;
  upcoming: number;
  closed_no_match: number;
  chased_without_promise: number;
};

export type ReminderPrepared = {
  id: string;
  on: string;
  tone: "nazik" | "ikinci" | "son";
  action: "copied" | "mail_opened" | "whatsapp_opened";
  item_count: number;
  totals: Money[];
  by: string | null;
};

export type DecisionRow = {
  id: string;
  kind: string;
  outcome: string;
  on: string;
  by: string | null;
  decided_via: string;
  document_no: string | null;
};

export type ContactView = {
  held: boolean;
  email: string | null;
  /** Digits with the country code and no plus: what a wa.me link takes. */
  phone: string | null;
  /** The same number as "+90 532 123 45 67". */
  phone_display: string | null;
  contact_person: string | null;
  note: string | null;
  updated_at: string | null;
  updated_by: string | null;
  /** Other spellings of this customer hold contact details too (the newest is the one shown). */
  other_rows: number;
};

export type SimilarCustomer = { key: string; name: string; spellings: string[]; item_count: number };
export type CustomerLinkRow = { id: string; name_a: string | null; name_b: string | null; on: string; by: string | null };

export type CustomerCard = {
  key: string;
  name: string;
  today: string;
  can_edit: boolean;
  spellings: { name: string; count: number }[];
  links: CustomerLinkRow[];
  similar: SimilarCustomer[];
  open: { rows: OpenRow[]; count: number; totals: Money[]; truncated: boolean };
  collected: { rows: ClosedRow[]; count: number; totals: Money[]; truncated: boolean };
  behaviour: Behaviour;
  promises: Promises;
  reminders: ReminderPrepared[];
  decisions: DecisionRow[];
  contact: ContactView;
  customers_truncated: boolean;
};

export type ContactInput = { email: string; phone: string; contact_person: string; note: string };

interface Envelope<T> {
  data: T;
  error: string | null;
}

export async function getCustomers(): Promise<CustomerList> {
  const res = await apiClient.get<Envelope<CustomerList>>("/ledger/customers");
  return res.data.data;
}

/** `key` is a customer key from the list, or any open item id of the customer. */
export async function getCustomerCard(key: string): Promise<CustomerCard> {
  const res = await apiClient.get<Envelope<CustomerCard>>(`/ledger/customers/${encodeURIComponent(key)}`);
  return res.data.data;
}

export async function saveCustomerContact(key: string, input: ContactInput): Promise<ContactView> {
  const res = await apiClient.put<Envelope<ContactView>>(`/ledger/customers/${encodeURIComponent(key)}/contact`, {
    email: input.email.trim() || null,
    phone: input.phone.trim() || null,
    contact_person: input.contact_person.trim() || null,
    note: input.note.trim() || null,
  });
  return res.data.data;
}

export async function deleteCustomerContact(key: string): Promise<void> {
  await apiClient.delete(`/ledger/customers/${encodeURIComponent(key)}/contact`);
}

/** "These two are the same customer": a view rule the owner can take back; nothing is rewritten. */
export async function linkCustomers(key: string, otherKey: string): Promise<{ id: string; key: string }> {
  const res = await apiClient.post<Envelope<{ id: string; key: string }>>(`/ledger/customers/${encodeURIComponent(key)}/same-as`, {
    other_key: otherKey,
    confirm: true,
  });
  return res.data.data;
}

export async function unlinkCustomers(linkId: string): Promise<void> {
  await apiClient.delete(`/ledger/customers/links/${encodeURIComponent(linkId)}`);
}
