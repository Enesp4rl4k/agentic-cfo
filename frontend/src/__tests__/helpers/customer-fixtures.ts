import type { CustomerCard, CustomerListRow } from "@/lib/api/customers";

/** A customer card as the server builds it: one TRY and one USD receivable open, three closed ones, a promise, a draft. */
export function cardFixture(over: Partial<CustomerCard> = {}): CustomerCard {
  return {
    key: "n0123456789ab",
    name: "Mavi Tekstil A.Ş.",
    today: "2026-12-15",
    can_edit: true,
    spellings: [{ name: "Mavi Tekstil A.Ş.", count: 3 }, { name: "MAVİ TEKSTİL AS", count: 1 }],
    links: [],
    similar: [],
    open: {
      rows: [
        {
          id: "o1", counterparty: "MAVİ TEKSTİL AS", document_no: "F-1", issue_date: "2026-10-01", due_date: "2026-11-12",
          days_overdue: 33, days_remaining: null, amount_cents: 150_000, paid_cents: 30_000, remaining_cents: 120_000, currency: "TRY",
          payment_note: null, source: { filename: "satis-ekim.xlsx", uploaded_on: "2026-11-02" },
        },
        {
          id: "o2", counterparty: "Mavi Tekstil A.Ş.", document_no: null, issue_date: "2026-12-01", due_date: null, days_overdue: null,
          days_remaining: null, amount_cents: 5_000, paid_cents: 0, remaining_cents: 5_000, currency: "USD", payment_note: null, source: null,
        },
      ],
      count: 2,
      totals: [{ currency: "TRY", count: 1, amount_cents: 120_000 }, { currency: "USD", count: 1, amount_cents: 5_000 }],
      truncated: false,
    },
    collected: {
      rows: [
        {
          id: "c1", counterparty: "Mavi Tekstil A.Ş.", document_no: "F-0", due_date: "2026-09-10", paid_on: "2026-09-22", delay_days: 12,
          amount_cents: 80_000, currency: "TRY", source: { filename: "satis-eylul.xlsx", uploaded_on: "2026-10-01" },
          bank: { filename: "banka-eylul.csv", line_date: "2026-09-22" },
        },
      ],
      count: 1,
      totals: [{ currency: "TRY", count: 1, amount_cents: 80_000 }],
      truncated: false,
    },
    behaviour: {
      period_start: "2025-12-15", period_end: "2026-12-15", months: 12, min_closed: 3, closed_in_period: 14, measured: 14,
      not_measured_no_due_date: 0, closed_without_match: 0, enough: true, on_time: 9, late: 5, median_delay_days: 12, longest_delay_days: 41,
    },
    promises: {
      rows: [
        {
          open_item_id: "o1", counterparty: "MAVİ TEKSTİL AS", document_no: "F-1", promised_on: "2026-12-10", recorded_on: "2026-12-05",
          matched_on: null, recorded_by: "Ayşe Sahip", changed_times: 1, note: null, state: "passed", amount_cents: 120_000, currency: "TRY",
        },
      ],
      given: 1, kept: 0, paid_after: 0, passed: 1, upcoming: 0, closed_no_match: 0, chased_without_promise: 0,
    },
    reminders: [{ id: "r1", on: "2026-12-12", tone: "nazik", action: "copied", item_count: 1, totals: [], by: "Ayşe Sahip" }],
    decisions: [{ id: "d1", kind: "owner_statement", outcome: "chased", on: "2026-12-05", by: "Ayşe Sahip", decided_via: "human", document_no: "F-1" }],
    contact: { held: false, email: null, phone: null, phone_display: null, contact_person: null, note: null, updated_at: null, updated_by: null, other_rows: 0 },
    customers_truncated: false,
    ...over,
  };
}

export function listRowFixture(name: string, key: string, over: Partial<CustomerListRow> = {}): CustomerListRow {
  return {
    key, name, spelling_count: 1, open_count: 1, open_totals: [{ currency: "TRY", count: 1, amount_cents: 120_000 }],
    oldest_overdue_days: 33, last_promise: null, last_reminder_prepared: null, contact_held: false, ...over,
  };
}
