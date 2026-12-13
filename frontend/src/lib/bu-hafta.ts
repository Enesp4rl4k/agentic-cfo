/**
 * "Bu hafta": the shaping of the cash radar's answer into the screen's sections.
 *
 * Pure functions, no I/O. Every figure here is a field the radar already carries; nothing is
 * invented and nothing is added across currencies. The radar's weeks and overdue lists are in the
 * base currency; other currencies come as their own per-currency lines and stay that way.
 */
import type { CashRadar, RadarItem } from "@/lib/api/ledger";

const DAY_MS = 86_400_000;

/** Whole days between two ISO dates (`to` minus `from`), read as calendar days. NaN-safe: null when either is not a date. */
export function daysBetween(from: string, to: string): number | null {
  const a = Date.parse(`${from.slice(0, 10)}T00:00:00Z`);
  const b = Date.parse(`${to.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(a) || Number.isNaN(b)) return null;
  return Math.round((b - a) / DAY_MS);
}

/**
 * How many days an invoice is past its own due date, counted at the radar's anchor day.
 * Only the document's due date counts: no due date, or one that has not passed, is null, not 0.
 */
export function daysLate(anchorDate: string, dueDate: string | null | undefined): number | null {
  if (!dueDate) return null;
  const days = daysBetween(dueDate, anchorDate);
  return days !== null && days > 0 ? days : null;
}

export type ItemRow = {
  id: string;
  who: string | null;
  description: string | null;
  amountCents: number;
  /** The day the radar expects the money to move (ISO). */
  date: string;
  /** Past its expected day at the anchor: the radar marks it. */
  overdue: boolean;
  /** Days past the document's own due date; null when there is no due date to count from. */
  daysLate: number | null;
  item: RadarItem;
};

function toRow(item: RadarItem, anchorDate: string): ItemRow {
  return {
    id: item.id,
    who: item.counterparty,
    description: item.description,
    amountCents: item.amount_cents,
    date: item.expected_date,
    overdue: item.is_overdue,
    daysLate: item.is_overdue ? daysLate(anchorDate, item.due_date) : null,
    item,
  };
}

const sum = (rows: ItemRow[]) => rows.reduce((total, row) => total + row.amountCents, 0);

/** Soonest first; the same day, the larger amount first. */
const byDate = (a: ItemRow, b: ItemRow) => a.date.localeCompare(b.date) || b.amountCents - a.amountCents;

export type PayablesView = {
  rows: ItemRow[];
  /** What the week's payables add up to (overdue ones included: the radar places them in week 1). */
  totalCents: number;
  /** The radar's own total of payables already past due: a part of `totalCents`, never added to it. */
  overdueCents: number;
};

/** Week 1's payables as the radar lists them. Overdue payables are already inside week 1. */
export function payablesThisWeek(radar: CashRadar): PayablesView {
  const rows = (radar.weeks[0]?.payables ?? []).map((item) => toRow(item, radar.anchor_date)).sort(byDate);
  return { rows, totalCents: sum(rows), overdueCents: radar.overdue_payables_cents ?? 0 };
}

export type ReceivablesView = {
  weekRows: ItemRow[];
  weekTotalCents: number;
  /** Receivables past their expected day, most days late first (those without a due date last). */
  overdueRows: ItemRow[];
  overdueTotalCents: number;
};

/** Week 1's receivables, and the overdue receivables the radar keeps outside the weeks. */
export function receivablesThisWeek(radar: CashRadar): ReceivablesView {
  const weekRows = (radar.weeks[0]?.receivables ?? []).map((item) => toRow(item, radar.anchor_date)).sort(byDate);
  const overdueRows = (radar.overdue_receivables ?? []).map((item) => toRow(item, radar.anchor_date)).sort(
    (a, b) => (b.daysLate ?? -1) - (a.daysLate ?? -1) || b.amountCents - a.amountCents,
  );
  return { weekRows, weekTotalCents: sum(weekRows), overdueRows, overdueTotalCents: sum(overdueRows) };
}

export type OtherCurrencyLine = {
  currency: string;
  receivableCents: number;
  payableCents: number;
  recurringPayableCents: number;
  taxPayableCents: number;
  count: number;
};

export type OtherCurrencyBalance = { currency: string; balanceCents: number; asOf: string; accounts: number };

export type NotIncludedView = {
  /** The radar's own sentences about what it leaves out, minus the two that the "waiting for you" section carries. */
  lines: string[];
  undatedReceivablesCents: number;
  undatedPayablesCents: number;
  beyondHorizonCents: number;
  /** One line per currency; they are never converted or added together. */
  otherCurrencies: OtherCurrencyLine[];
  otherCurrencyBalances: OtherCurrencyBalance[];
  /** How many open items are in other currencies (the radar's count). */
  otherCurrencyItems: number;
  isEmpty: boolean;
};

/** What the radar did not count, exactly as it reports it. */
export function notIncluded(radar: CashRadar): NotIncludedView {
  const awaiting = radar.awaiting_decision;
  const carried = new Set([awaiting?.rows?.text, awaiting?.documents?.text]);
  const lines = (radar.not_included ?? []).filter((line) => !carried.has(line));
  const otherCurrencies = (radar.other_currency_totals ?? []).map((o) => ({
    currency: o.currency,
    receivableCents: o.receivable_cents,
    payableCents: o.payable_cents,
    recurringPayableCents: o.recurring_payable_cents ?? 0,
    taxPayableCents: o.tax_payable_cents ?? 0,
    count: o.count,
  }));
  const otherCurrencyBalances = (radar.other_currency_balances ?? []).map((o) => ({
    currency: o.currency,
    balanceCents: o.balance_cents,
    asOf: o.as_of,
    accounts: o.accounts,
  }));
  const view = {
    lines,
    undatedReceivablesCents: radar.undated_receivables_cents,
    undatedPayablesCents: radar.undated_payables_cents,
    beyondHorizonCents: radar.beyond_horizon_cents,
    otherCurrencies,
    otherCurrencyBalances,
    otherCurrencyItems: radar.other_currency_items,
  };
  const isEmpty =
    lines.length === 0 &&
    view.undatedReceivablesCents <= 0 &&
    view.undatedPayablesCents <= 0 &&
    view.beyondHorizonCents <= 0 &&
    otherCurrencies.length === 0 &&
    otherCurrencyBalances.length === 0 &&
    view.otherCurrencyItems <= 0;
  return { ...view, isEmpty };
}

export type CashView = {
  /** The proven balance, or null: an unproven balance is never shown as zero. */
  balanceKnown: boolean;
  /** Statements the radar could not prove a balance from, with its own reason. */
  unproven: { filename: string | null; reason: string }[];
  /** "No gap" is only a claim when a balance was proven. */
  mayClaimNoGap: boolean;
  hasShortfall: boolean;
};

export function cashView(radar: CashRadar): CashView {
  const balanceKnown = radar.starting_cash_cents !== null;
  return {
    balanceKnown,
    unproven: (radar.unproven_statements ?? []).map((s) => ({ filename: s.filename ?? null, reason: s.reason })),
    mayClaimNoGap: balanceKnown && radar.shortfall === null,
    hasShortfall: radar.shortfall !== null,
  };
}
