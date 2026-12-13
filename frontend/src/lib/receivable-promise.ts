/**
 * What the owner was told about a receivable, set against the calendar and the bank: pure functions, no I/O.
 * Only the owner's own statement and confirmed bank matches are read; nothing here says whether a customer will pay.
 */
import { daysBetween } from "@/lib/bu-hafta";
import type { ChaseMark, CustomerDelay } from "@/lib/api/receivable-chase";

export type PromiseState =
  | { kind: "none" }
  /** The customer named a day and it has not come yet (or is today). */
  | { kind: "waiting" }
  /** A confirmed bank match came in on or after the day the statement was made. */
  | { kind: "matched"; on: string }
  /** The named day is past and no confirmed match has closed it. */
  | { kind: "passed"; daysAgo: number };

/** The state of a promised day at `anchor` (the radar's own "today"). A confirmed match wins over a passed day. */
export function promiseState(mark: ChaseMark | undefined, anchor: string): PromiseState {
  if (!mark?.promised_on) return { kind: "none" };
  if (mark.matched_on) return { kind: "matched", on: mark.matched_on };
  const past = daysBetween(mark.promised_on, anchor);
  return past !== null && past > 0 ? { kind: "passed", daysAgo: past } : { kind: "waiting" };
}

/** Rows whose promised day has passed come first; everything else keeps its order. */
export function promisePassedFirst<T extends { id: string }>(rows: T[], marks: ChaseMark[], anchor: string): T[] {
  const byId = new Map(marks.map((m) => [m.open_item_id, m]));
  const passed = (row: T) => promiseState(byId.get(row.id), anchor).kind === "passed";
  return [...rows.filter(passed), ...rows.filter((r) => !passed(r))];
}

/** The history entry for a customer, matched on the ledger's own name for them, exactly. */
export function delayFor(delays: CustomerDelay[] | undefined, who: string | null): CustomerDelay | undefined {
  return who ? delays?.find((d) => d.counterparty === who) : undefined;
}
