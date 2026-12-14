import type { MessageTree } from "@/lib/i18n";
import { MISSING } from "@/lib/missing";

// What the bank data later shows about a weekly-briefing decision (backend app/api/decision_outcomes.py).
// Pure formatting: it states what was expected, what matched and what the owner said. It never says why a payment
// came, and it never calls an outcome good or bad.

export type OutcomeStatus = "confirmed" | "partial" | "not_yet" | "unknown";
export type DeferralState = "paid_on_or_after_new_date" | "paid_before_new_date" | "not_yet" | "unknown";

export interface CurrencyOutcome {
  currency: string;
  expected_cents: number | null;
  matched_cents: number | null;
  matched_on: string | null;
  status: OutcomeStatus;
  due_on: string | null;
  overdue_days: number | null;
  before_response: boolean;
}

export interface Deferral {
  state: DeferralState;
  original_due_date: string | null;
  new_date: string | null;
  paid_on: string | null;
}

export interface OutcomeBody {
  status: OutcomeStatus;
  kind: string | null;
  unknown_reason: string | null;
  currencies: CurrencyOutcome[];
  missing_item_count: number;
  deferral: Deferral | null;
}

export interface OwnerStatement {
  label: string;
  response: string | null;
  response_label: string | null;
  responded_at: string | null;
  note: string | null;
  verified: boolean;
}

export interface DecisionOutcomeRow {
  decision_id: string;
  topic: string | null;
  created_at: string;
  action_type: string | null;
  briefing_id: string | null;
  expected_amount_cents: number | null;
  /** The briefing text the owner was shown when they answered, frozen then; null on a record that did not keep it. */
  shown_text: string | null;
  /** First day of the week the briefing covers (YYYY-MM-DD); null on a record that did not keep it. */
  week_start: string | null;
  owner_statement: OwnerStatement;
  outcome: OutcomeBody;
}

export type OutcomeMessages = MessageTree["decisionOutcome"];

export const OUTCOMES_PAGE_SIZE = 20;

/** `2026-12-12` or a full timestamp, as the reader's locale writes the day; unreadable or missing is "—". */
export function formatDay(value: string | null | undefined, locale: string): string {
  if (!value) return MISSING;
  const day = /^\d{4}-\d{2}-\d{2}/.test(value) ? `${value.slice(0, 10)}T00:00:00Z` : value;
  const d = new Date(day);
  if (Number.isNaN(d.getTime())) return MISSING;
  const utc = /^\d{4}-\d{2}-\d{2}/.test(value) && value.length === 10;
  return new Intl.DateTimeFormat(locale, {
    day: "numeric", month: "long", year: "numeric", ...(utc ? { timeZone: "UTC" } : {}),
  }).format(d);
}

const fill = (template: string, values: Record<string, string | number>): string =>
  template.replace(/\{(\w+)\}/g, (_, k: string) => String(values[k] ?? MISSING));

export interface LineContext {
  m: OutcomeMessages;
  locale: string;
  /** cents -> money in this line's currency ("—" for a missing figure) */
  money: (cents: number | null | undefined) => string;
}

/** One currency's "Beklenen / Gerçekleşen" sentence, and the neutral notes that go with it. */
export function currencyLine(c: CurrencyOutcome, { m, locale, money }: LineContext): { text: string; notes: string[] } {
  const expected = money(c.expected_cents);
  const matched = money(c.matched_cents);
  const on = formatDay(c.matched_on, locale);
  const overdue = c.status !== "confirmed" && (c.overdue_days ?? 0) > 0 ? fill(m.overdue, { n: c.overdue_days ?? 0 }) : "";
  let text: string;
  switch (c.status) {
    case "confirmed":
      text = c.matched_on
        ? fill(m.line.confirmed, { expected, matched, date: on })
        : fill(m.line.confirmedNoDate, { expected, matched });
      break;
    case "partial":
      text = c.matched_on
        ? fill(m.line.partialOn, { expected, matched, date: on })
        : fill(m.line.partial, { expected, matched });
      break;
    case "not_yet":
      text = fill(m.line.notYet, { expected });
      break;
    default:
      text = fill(m.line.unknownCurrency, { expected });
  }
  return { text: `${text}${overdue}`, notes: c.before_response ? [m.beforeResponse] : [] };
}

/** The sentence for a decision whose outcome is unknown as a whole (no currency lines), else null. */
export function unknownSentence(o: OutcomeBody, m: OutcomeMessages): string | null {
  if (o.currencies.length > 0) return null;
  if (o.unknown_reason === "items_missing") return m.unknown.itemsMissing;
  if (o.unknown_reason === "no_item_ids") return m.unknown.noItems;
  return m.unknown.generic;
}

/** "N of the saved invoices no longer exist", only when some do not. */
export function missingItemsSentence(o: OutcomeBody, m: OutcomeMessages): string | null {
  return o.currencies.length > 0 && o.missing_item_count > 0 ? fill(m.missingItems, { n: o.missing_item_count }) : null;
}

/** A deferral in plain words; null for a decision that is not one. */
export function deferralSentences(d: Deferral | null, m: OutcomeMessages, locale: string): string[] {
  if (!d) return [];
  const paid = formatDay(d.paid_on, locale);
  const next = formatDay(d.new_date, locale);
  const out: string[] = [];
  if (d.state === "paid_on_or_after_new_date") out.push(fill(m.deferral.paidOnOrAfter, { paid, new: next }));
  else if (d.state === "paid_before_new_date") out.push(fill(m.deferral.paidBefore, { paid, new: next }));
  else if (d.state === "not_yet") out.push(fill(m.deferral.notYet, { new: next }));
  else out.push(m.deferral.unknown);
  if (d.original_due_date) out.push(fill(m.deferral.originalDue, { date: formatDay(d.original_due_date, locale) }));
  return out;
}

/** "Yaptım · 12 Aralık 2026": the owner's answer and its date; a missing part is "—". */
export function statementText(s: OwnerStatement, m: OutcomeMessages, locale: string): string {
  const known = s.response ? (m.responses as Record<string, string>)[s.response] : undefined;
  const answer = known ?? s.response_label ?? MISSING;
  return fill(m.statementLine, { answer, date: formatDay(s.responded_at, locale) });
}

/** What was proposed: the briefing's own title. */
export function proposedText(row: DecisionOutcomeRow): string {
  return (row.topic ?? "").replace(/^[^:]*:\s*/, "").trim() || MISSING;
}
