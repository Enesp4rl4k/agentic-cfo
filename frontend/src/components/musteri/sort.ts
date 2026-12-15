import type { CustomerListRow } from "@/lib/api/customers";

export type SortKey = "name" | "overdue" | "promise" | "reminder";
export const SORT_KEYS: SortKey[] = ["name", "overdue", "promise", "reminder"];

/** The value a row is ordered by; null (nothing recorded) always sorts last, in either direction. */
function sortValue(row: CustomerListRow, key: SortKey): string | number | null {
  // "name" has no value of its own: names are ordered by the Turkish alphabet below, the tie-break of every key.
  if (key === "overdue") return row.oldest_overdue_days;
  if (key === "promise") return row.last_promise?.recorded_on ?? null;
  if (key === "reminder") return row.last_reminder_prepared;
  return null;
}

function order(x: string | number, y: string | number): number {
  if (x === y) return 0;
  return x < y ? -1 : 1;
}

/** Rows ordered by one of the facts shown, then by name so the order is stable. There is no score to sort by. */
export function sortRows(rows: CustomerListRow[], key: SortKey, ascending: boolean): CustomerListRow[] {
  const sign = ascending ? 1 : -1;
  const byName = (a: CustomerListRow, b: CustomerListRow) => a.name.localeCompare(b.name, "tr");
  if (key === "name") return [...rows].sort((a, b) => byName(a, b) * sign);
  return [...rows].sort((a, b) => {
    const x = sortValue(a, key);
    const y = sortValue(b, key);
    if (x === null && y === null) return byName(a, b);
    if (x === null) return 1;
    if (y === null) return -1;
    return order(x, y) * sign || byName(a, b);
  });
}
