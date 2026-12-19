import type { CekGroup, CekItem } from "@/lib/api/cek-senet";
import { verdictState, type VerdictInput } from "@/lib/radar-verdict";
import type { CashRadar } from "@/lib/api/ledger";

/** The order the groups are shown in. Past due first: it is the one that needs a look today. */
export const GROUP_ORDER: readonly CekGroup[] = ["overdue", "this_week", "next_30_days", "later", "undated", "matched"];

/** Items by group, in the order the server sent them (due date). Empty groups are left out. */
export function groupItems(items: readonly CekItem[]): { group: CekGroup; items: CekItem[] }[] {
  return GROUP_ORDER.map((group) => ({ group, items: items.filter((i) => i.group === group) })).filter((g) => g.items.length > 0);
}

/**
 * "12.500,75" -> 1250075 (kuruş). Turkish writing only: "." groups thousands in threes, "," starts the decimals
 * (at most two). Anything else ("12500.75", "12,5,5", "") is not guessed at: it returns null.
 */
export function parseAmountToCents(text: string): number | null {
  const s = text.trim();
  const m = /^(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?$/.exec(s);
  if (!m) return null;
  const whole = Number(m[1].replaceAll(".", ""));
  const frac = Number((m[2] ?? "").padEnd(2, "0") || "0");
  const cents = whole * 100 + frac;
  return Number.isSafeInteger(cents) && cents > 0 ? cents : null;
}

type Week = CashRadar["weeks"][number];

export type WeekFact = {
  week: number;
  start: string;
  end: string;
  /** The radar's own projected balance at the end of that week; null when the radar has no proven bank balance. */
  balanceCents: number | null;
  /** Cheques and notes we give that fall due that week, in the radar's currency. */
  dueCents: number;
  /** The radar's projected balance at that week's end is below zero. */
  negative: boolean;
};

const DAY = 86_400_000;
const days = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) / DAY;

/**
 * The next 30 days, week by week: what we must pay on cheques and notes that week, and the radar's own projected
 * balance at the week's end (which already has them subtracted). The two are not compared; nothing is forecast here. Only weeks with something due are returned.
 * Items in another currency than the radar's, matched ones and those without a due date are not in the figure.
 */
export function weekFacts(items: readonly CekItem[], radar: Pick<CashRadar, "weeks" | "currency" | "starting_cash_cents" | "anchor_date"> & VerdictInput): WeekFact[] {
  const anchor = days(radar.anchor_date);
  return radar.weeks
    .filter((w: Week) => days(w.start_date) - anchor <= 29)
    .map((w: Week) => {
      const start = days(w.start_date);
      const end = days(w.end_date);
      const dueCents = items
        .filter((i) => i.direction === "payable" && i.status !== "matched" && i.due_date && i.currency.toUpperCase() === radar.currency.toUpperCase())
        .filter((i) => {
          const d = days(i.due_date as string);
          return d >= start && d <= end;
        })
        .reduce((sum, i) => sum + i.amount_cents, 0);
      // No balance is printed against an old statement (the radar's one verdict rule): it reads "unknown", not a figure.
      const balanceCents = radar.starting_cash_cents == null || verdictState(radar) === "stale" ? null : w.end_balance_cents;
      return {
        week: w.week, start: w.start_date, end: w.end_date, balanceCents, dueCents,
        negative: balanceCents !== null && balanceCents < 0,
      };
    })
    .filter((f) => f.dueCents > 0);
}

export type NotInRadar = { otherCurrency: number; noDate: number; other: number };

/**
 * The open items the radar does not hold, by why: another currency, no due date, or (a due date, its currency, yet
 * not placed) beyond the 13-week horizon or an overdue receivable. The radar's weeks name every item it counts.
 */
export function notInRadar(items: readonly CekItem[], radar: Pick<CashRadar, "weeks" | "currency">): NotInRadar {
  const held = new Set<string>(radar.weeks.flatMap((w: Week) => [...w.receivables, ...w.payables].map((r) => r.id)));
  const out: NotInRadar = { otherCurrency: 0, noDate: 0, other: 0 };
  for (const i of items) {
    if (i.status === "matched" || held.has(i.id)) continue;
    if (i.currency.toUpperCase() !== radar.currency.toUpperCase()) out.otherCurrency += 1;
    else if (!i.due_date) out.noDate += 1;
    else out.other += 1;
  }
  return out;
}

/** "12 Kasım 2026": a due day written out, so a cheque due next year cannot be misread. */
export function formatFullDay(iso: string, locale: string): string {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

/** Which directions the radar actually holds an open cheque or note of: the page says what the radar does with each. */
export function placedDirections(items: readonly CekItem[], radar: Pick<CashRadar, "weeks">): { receivable: boolean; payable: boolean } {
  const held = new Set<string>(radar.weeks.flatMap((w: Week) => [...w.receivables, ...w.payables].map((r) => r.id)));
  const open = items.filter((i) => i.status !== "matched" && held.has(i.id));
  return { receivable: open.some((i) => i.direction === "receivable"), payable: open.some((i) => i.direction === "payable") };
}
