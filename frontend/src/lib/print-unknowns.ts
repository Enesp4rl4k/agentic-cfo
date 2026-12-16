/**
 * What the weekly summary says it does not know, from the radar's own fields: the rows and documents that wait for a
 * person's answer, and the accounts whose last statement is old. Pure functions, no I/O; nothing is estimated.
 */
import { daysBetween } from "@/lib/bu-hafta";
import type { CashRadar } from "@/lib/api/ledger";

export type StaleAccount = { key: string; name: string | null; asOf: string; days: number };

/** The radar's sentences about what waits for an answer (held rows, held documents), as it wrote them. */
export function awaitingLines(radar: CashRadar): string[] {
  const awaiting = radar.awaiting_decision;
  return [awaiting?.rows?.text, awaiting?.documents?.text].filter((line): line is string => !!line);
}

/** Accounts of the opening cash whose last statement is older than the radar's staleness limit (or that lag the others). */
export function staleAccounts(radar: CashRadar): StaleAccount[] {
  const opening = radar.opening_cash;
  if (!opening) return [];
  // Accounts left out of the starting cash because they are too old are the paper's unknowns too.
  const leftOut = (opening.left_out ?? []).map((a, index) => ({
    key: `left-${a.name ?? "hesap"}-${a.as_of}-${index}`, name: a.name ?? null, asOf: a.as_of, days: a.age_days,
  }));
  return [...leftOut, ...(opening.accounts ?? []).flatMap((account, index) => {
    const days = daysBetween(account.as_of, radar.anchor_date);
    if (days === null || (days <= opening.stale_after_days && !account.lagging)) return [];
    return [{ key: `${account.name ?? "hesap"}-${account.as_of}-${index}`, name: account.name ?? null, asOf: account.as_of, days }];
  })];
}
