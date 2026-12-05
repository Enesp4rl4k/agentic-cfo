import { businessToday } from "@/lib/businessDate";

/**
 * The period a ledger screen asks for: whole months ("YYYY-MM", both ends included), as the backend's
 * `Period` (backend/app/services/ledger_period.py) defines them. "This month" is the company's month
 * (Europe/Istanbul via `businessToday`), never the browser's: between 00:00 and 03:00 in Türkiye the
 * UTC month can still be the previous one.
 *
 * Presets end in the current month ("to date"): a month after it holds future-dated rows only, and
 * those are reported on their own (`period.future_rows`), not folded into a preset silently.
 */
export type PresetId = "thisMonth" | "lastMonth" | "thisQuarter" | "thisYear" | "last12";
export type PeriodChoice =
  | { kind: "preset"; id: PresetId }
  | { kind: "custom"; start: string; end: string };

export const PRESET_IDS: readonly PresetId[] = ["thisMonth", "lastMonth", "thisQuarter", "thisYear", "last12"];
export const DEFAULT_CHOICE: PeriodChoice = { kind: "preset", id: "last12" };

const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;

export function isMonth(value: string | null | undefined): value is string {
  return !!value && MONTH_RE.test(value);
}

/** "2026-01" plus n months (n may be negative); calendar arithmetic, no clock. */
export function addMonths(month: string, n: number): string {
  const index = Number(month.slice(0, 4)) * 12 + Number(month.slice(5, 7)) - 1 + n;
  return `${String(Math.floor(index / 12)).padStart(4, "0")}-${String((index % 12) + 1).padStart(2, "0")}`;
}

/** The business-calendar month of `now`. */
export function currentMonth(now: Date = new Date()): string {
  return businessToday(now).slice(0, 7);
}

export type MonthRange = { start: string; end: string };

/** The months a preset covers. `last12` is the backend default (sent as no parameters). */
export function presetRange(id: PresetId, current: string): MonthRange {
  const year = current.slice(0, 4);
  const month = Number(current.slice(5, 7));
  switch (id) {
    case "thisMonth":
      return { start: current, end: current };
    case "lastMonth": {
      const last = addMonths(current, -1);
      return { start: last, end: last };
    }
    case "thisQuarter": {
      const first = Math.floor((month - 1) / 3) * 3 + 1;
      return { start: `${year}-${String(first).padStart(2, "0")}`, end: current };
    }
    case "thisYear":
      return { start: `${year}-01`, end: current };
    case "last12":
      return { start: addMonths(current, -11), end: current };
  }
}

export type ResolvedPeriod =
  | { state: "default" }                       // no parameters: the backend's own last 12 months of data
  | { state: "range"; start: string; end: string }
  | { state: "invalid" };                      // a custom range that is empty, malformed or reversed

export function resolveChoice(choice: PeriodChoice, now: Date = new Date()): ResolvedPeriod {
  if (choice.kind === "preset") {
    if (choice.id === "last12") return { state: "default" };
    return { state: "range", ...presetRange(choice.id, currentMonth(now)) };
  }
  if (!isMonth(choice.start) || !isMonth(choice.end) || choice.start > choice.end) return { state: "invalid" };
  return { state: "range", start: choice.start, end: choice.end };
}

/** The query parameters of `GET /ledger/summary`; none for the default period. */
export function summaryParams(resolved: ResolvedPeriod): { start: string; end: string } | undefined {
  return resolved.state === "range" ? { start: resolved.start, end: resolved.end } : undefined;
}

// URL: ?donem=bu-ay|gecen-ay|bu-ceyrek|bu-yil|son-12-ay|ozel, and for "ozel" ?bas=YYYY-MM&bit=YYYY-MM.
const SLUG: Record<PresetId, string> = {
  thisMonth: "bu-ay",
  lastMonth: "gecen-ay",
  thisQuarter: "bu-ceyrek",
  thisYear: "bu-yil",
  last12: "son-12-ay",
};
export const PERIOD_QUERY_KEYS = ["donem", "bas", "bit"] as const;

/** Reads the choice from query values; anything unrecognised is the default period. */
export function choiceFromQuery(get: (key: string) => string | null | undefined): PeriodChoice {
  const slug = get("donem");
  if (slug === "ozel") return { kind: "custom", start: get("bas") ?? "", end: get("bit") ?? "" };
  const id = PRESET_IDS.find((p) => SLUG[p] === slug);
  return id ? { kind: "preset", id } : DEFAULT_CHOICE;
}

/** The query values of a choice; the default period adds none. */
export function choiceToQuery(choice: PeriodChoice): Record<string, string> {
  if (choice.kind === "custom") return { donem: "ozel", bas: choice.start, bit: choice.end };
  return choice.id === "last12" ? {} : { donem: SLUG[choice.id] };
}

/** "2026-03" as "Mar 2026" in `locale`; anything else is returned as it came. UTC, so no zone shifts the month. */
export function monthLabel(month: string | null | undefined, locale = "tr-TR"): string {
  if (!isMonth(month)) return month ?? "";
  const at = new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)) - 1, 1));
  return new Intl.DateTimeFormat(locale, { month: "short", year: "numeric", timeZone: "UTC" }).format(at);
}

/** "Oca 2026 – Mar 2026", or one month when both ends are the same. */
export function rangeLabel(start: string | null | undefined, end: string | null | undefined, locale = "tr-TR"): string {
  if (!start || !end) return "";
  return start === end ? monthLabel(start, locale) : `${monthLabel(start, locale)} – ${monthLabel(end, locale)}`;
}
