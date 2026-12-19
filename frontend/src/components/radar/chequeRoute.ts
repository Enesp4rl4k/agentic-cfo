import type { useI18n } from "@/hooks/useI18n";
import type { CashRadar } from "@/lib/api/ledger";

type Copy = ReturnType<typeof useI18n>["t"]["cashRadar"];

/**
 * A cheque the owner entered is not in today's balance; it is in its due week and counts only if collected. Where a
 * headline figure rests on it, the sentence says so (the server decides: `cheque_route`, from the route computed with
 * and without the received cheques). A payload without the block says nothing about cheques.
 */
export function chequeGapNote(radar: CashRadar, copy: Copy, fmt: (v: number) => string): string {
  const route = radar.cheque_route;
  const gap = radar.shortfall;
  if (!route || !gap || !(route.lowest_depends || route.gap_depends)) return "";
  const amount = fmt(route.lowest_cents_without / 100);
  if (route.gap_week_without !== null && route.gap_week_without !== undefined && route.gap_week_without !== gap.week) {
    return ` ${copy.chequeGapWeek.replace("{week}", String(route.gap_week_without)).replace("{amount}", amount)}`;
  }
  return ` ${copy.chequeGapLowest.replace("{amount}", amount)}`;
}

/** The "no gap" sentence when it holds only if a cheque is collected; null when it does not depend on one. */
export function chequeClearText(radar: CashRadar, copy: Copy, missing: string): string | null {
  const route = radar.cheque_route;
  if (!route?.gap_depends || radar.shortfall || !route.gap_week_without) return null;
  const base = copy.chequeClear.replace("{week}", String(route.gap_week_without));
  return missing ? `${base} ${copy.chequeClearMissing.replace("{missing}", missing)}` : base;
}

/** "çek tahsil edilirse" under a headline figure that includes a received cheque; "" otherwise. */
export function chequeFigureNote(radar: CashRadar, copy: Copy, figure: "lowest" | "end"): string {
  const route = radar.cheque_route;
  if (!route) return "";
  const weeks = radar.weeks;
  if (weeks.length === 0) return "";
  if (figure === "end") return route.end_depends ? copy.chequeIfCollected : "";
  const withCheque = Math.min(...weeks.map((w) => w.end_balance_cents));
  const without = Math.min(...weeks.map((w) => w.end_balance_without_cheques_cents));
  return withCheque !== without ? copy.chequeIfCollected : "";
}
