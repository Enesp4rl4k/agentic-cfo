/**
 * "Bu hafta": the shaping of the cash radar's answer into the screen's sections.
 *
 * Pure functions, no I/O. Every figure here is a field the radar already carries; nothing is
 * invented and nothing is added across currencies. The radar's weeks and overdue lists are in the
 * base currency; other currencies come as their own per-currency lines and stay that way.
 */
import type { CashRadar, RadarItem } from "@/lib/api/ledger";
import { verdictState } from "@/lib/radar-verdict";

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
  /** The document's own due date (ISO); null when it gives none. */
  dueDate: string | null;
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
    dueDate: item.due_date ?? null,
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
  // The order to call in, one rule the screen states (`overdueOrderRule`): the largest amount first, then the most days late.
  const overdueRows = (radar.overdue_receivables ?? []).map((item) => toRow(item, radar.anchor_date)).sort(
    (a, b) => b.amountCents - a.amountCents || (b.daysLate ?? -1) - (a.daysLate ?? -1),
  );
  return { weekRows, weekTotalCents: sum(weekRows), overdueRows, overdueTotalCents: sum(overdueRows) };
}

export type AgeingBucketId = "late1to30" | "late31to60" | "lateOver60";

export type AgeingBucket = {
  id: AgeingBucketId;
  /** Most days late first. */
  rows: ItemRow[];
  count: number;
  totalCents: number;
};

export type ReceivablesAgeing = {
  /** The currency of every figure below: the radar's own. Other currencies are never in these rows. */
  currency: string;
  /** Always the three, in order; an empty one has count 0. */
  buckets: AgeingBucket[];
  /** Overdue rows whose document gives no due date to count from: never in a bucket. */
  unknownDueRows: ItemRow[];
  /** What the radar says it holds with no due date at all (no rows: it does not list them). */
  undatedTotalCents: number;
  /** `undatedTotalCents` plus the unknown-due rows: the one "vadesi bilinmiyor" figure, in the radar's currency. */
  unknownDueTotalCents: number;
  /** Whether there is anything to show: a late row, or a sum with no due date. */
  hasAny: boolean;
};

/** 1-30, 31-60 and over 60 days past the due date. `days` is a whole number of days late, at least 1. */
export function ageingBucketOf(days: number): AgeingBucketId {
  if (days <= 30) return "late1to30";
  return days <= 60 ? "late31to60" : "lateOver60";
}

/**
 * The overdue receivables grouped by how late they are at the radar's anchor day. Computed here, once: the
 * radar's rows already carry the due date, the customer and the anchor, so a second backend copy would
 * only be the same subtraction twice. An item without a due date is not late by any count; it stays out.
 */
export function receivablesAgeing(radar: CashRadar): ReceivablesAgeing {
  const rows = receivablesThisWeek(radar).overdueRows;
  const ids: AgeingBucketId[] = ["late1to30", "late31to60", "lateOver60"];
  const buckets = ids.map((id) => ({ id, rows: [] as ItemRow[], count: 0, totalCents: 0 }));
  const unknownDueRows: ItemRow[] = [];
  for (const row of rows) {
    if (row.daysLate === null) {
      unknownDueRows.push(row);
      continue;
    }
    const bucket = buckets[ids.indexOf(ageingBucketOf(row.daysLate))];
    bucket.rows.push(row);
    bucket.count += 1;
    bucket.totalCents += row.amountCents;
  }
  const undatedTotalCents = Math.max(0, radar.undated_receivables_cents ?? 0);
  return {
    currency: radar.currency,
    buckets,
    unknownDueRows,
    undatedTotalCents,
    unknownDueTotalCents: undatedTotalCents + sum(unknownDueRows),
    hasAny: rows.length > 0 || undatedTotalCents > 0,
  };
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
    mayClaimNoGap: verdictState(radar) === "clear",
    hasShortfall: verdictState(radar) === "gap",
  };
}

export type ObligationGroupId = "tax" | "cheque" | "recurring" | "invoicesWeek2";

export type ObligationGroup = { id: ObligationGroupId; rows: ItemRow[]; totalCents: number };

const OBLIGATION_GROUP: Record<string, ObligationGroupId> = {
  tax: "tax",
  cheque: "cheque",
  promissory_note: "cheque",
  recurring: "recurring",
};

/**
 * The payables of the radar's first two weeks (today through the thirteenth day) that are not the first week's plain
 * invoices: the tax calendar, cheques and notes, recurring payments, and the second week's invoices. The first week's
 * invoices stay in their own list, so nothing is listed twice. Money is in the radar's currency; groups are never added together.
 */
export function obligationsNext14(radar: CashRadar): ObligationGroup[] {
  const groups = new Map<ObligationGroupId, ItemRow[]>();
  radar.weeks.slice(0, 2).forEach((week, index) => {
    for (const item of week.payables) {
      const id = OBLIGATION_GROUP[item.instrument] ?? (index === 1 ? "invoicesWeek2" : null);
      if (id) groups.set(id, [...(groups.get(id) ?? []), toRow(item, radar.anchor_date)]);
    }
  });
  const order: ObligationGroupId[] = ["tax", "cheque", "recurring", "invoicesWeek2"];
  return order.flatMap((id) => {
    const rows = (groups.get(id) ?? []).sort(byDate);
    return rows.length > 0 ? [{ id, rows, totalCents: sum(rows) }] : [];
  });
}

export type ReceivablesPart = "all" | "week" | "overdue";

/**
 * The radar as the receivables list should read it when only one half is wanted: `week` is the first week's expected
 * receivables, `overdue` the late ones and the sum with no due date. The figures of the half that stays are the radar's own.
 */
export function scopeReceivables(radar: CashRadar, part: ReceivablesPart): CashRadar {
  if (part === "week") return { ...radar, overdue_receivables: [], undated_receivables_cents: 0 };
  if (part === "overdue") return { ...radar, weeks: radar.weeks.map((w, i) => (i === 0 ? { ...w, receivables: [] } : w)) };
  return radar;
}
