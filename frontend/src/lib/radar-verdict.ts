import type { CashRadar } from "@/lib/api/ledger";

/**
 * What the radar may say about this week's cash. The server decides (`radar.verdict`, backend
 * `services/radar_verdict.py`): a route from a balance older than the staleness limit has no verdict, so
 * "gap" and "clear" are only said for a current balance. Every screen that states the verdict reads it here.
 * The fallback derives the same four states from the radar's own facts for a payload without the field.
 */
export type VerdictState = "no_balance" | "stale" | "gap" | "clear";

/** What the verdict is derived from: the full radar, or the few fields a smaller consumer carries. */
export type VerdictInput = {
  starting_cash_cents: number | null;
  opening_cash?: { stale: boolean } | null;
  shortfall?: unknown;
  verdict?: { state?: string };
};

export function verdictState(radar: VerdictInput): VerdictState {
  const given = radar.verdict?.state as VerdictState | undefined;
  if (given) return given;
  if (radar.starting_cash_cents === null) return "no_balance";
  if (radar.opening_cash?.stale) return "stale";
  return radar.shortfall ? "gap" : "clear";
}

/** The freshest statement is too old for any verdict: no headline, no gap, no balance route. */
export function isStaleVerdict(radar: VerdictInput): boolean {
  return verdictState(radar) === "stale";
}

/**
 * The route's closing value per week as the screen may print it: the balance when it is current, the cumulative
 * movement (the balance minus the starting cash) when the balance is too old to net against.
 */
export function routeWeeks(radar: CashRadar): CashRadar["weeks"] {
  if (!isStaleVerdict(radar) || radar.starting_cash_cents === null) return radar.weeks;
  const start = radar.starting_cash_cents;
  return radar.weeks.map((w) => ({ ...w, end_balance_cents: w.end_balance_cents - start }));
}
