import type { ChangeBlock, ChangeOrigin, PromiseChanges, WeeklyChangeRows } from "@/lib/api/weekly-change";

/** The sign of a difference, written plainly: no colour and no arrow says whether it is good or bad. */
export function signOf(cents: number): string {
  if (cents > 0) return "+";
  if (cents < 0) return "−";
  return "";
}

/** A block with nothing in it. A row that has two sides is hidden only when both are. */
export const blockEmpty = (b: ChangeBlock): boolean => b.is_empty;

/** The promise groups when the caller may read them and at least one has a record; otherwise null. */
function promiseGroups(promises: PromiseChanges) {
  if (promises.restricted) return null;
  return [promises.kept, promises.passed, promises.new].every(blockEmpty) ? null : promises;
}

/** Which rows have something to say. A row hides itself only when both of its sides are truly empty. */
export function visibleRows(rows: WeeklyChangeRows) {
  return {
    balances: rows.balances.rows.length > 0,
    collected: !blockEmpty(rows.collected),
    overdue: !(blockEmpty(rows.overdue_receivables) && blockEmpty(rows.overdue_payables)),
    promises: promiseGroups(rows.promises),
    paid: !blockEmpty(rows.payables_paid),
    entered: !blockEmpty(rows.entered_window),
    newData: !rows.new_data.is_empty,
    decisions: !rows.decisions.restricted && rows.decisions.count > 0,
  };
}

/** The origins a block carries, in the order they are said. */
export const ORIGIN_ORDER: ChangeOrigin[] = ["world", "new_data", "undetermined"];
