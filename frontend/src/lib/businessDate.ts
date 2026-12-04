/**
 * The company's calendar day, never the browser's or UTC's.
 *
 * The backend decides "today", "this month" and every period boundary in Europe/Istanbul
 * (`backend/app/core/clock.py`, `BUSINESS_TIMEZONE`). `new Date().toISOString().slice(0, 10)` is the UTC date: between
 * 00:00 and 03:00 in Türkiye it is still yesterday, so a download named "today", or a default date range ending
 * "today", disagreed with the API. `NEXT_PUBLIC_BUSINESS_TIMEZONE` follows the backend's setting when the deployment
 * changes it (read by its full name, so Next inlines it into the browser bundle).
 */
export const BUSINESS_TIMEZONE = (process.env.NEXT_PUBLIC_BUSINESS_TIMEZONE || "").trim() || "Europe/Istanbul";

/** `YYYY-MM-DD` of `now` on the business calendar. */
export function businessToday(now: Date = new Date(), timeZone: string = BUSINESS_TIMEZONE): string {
  // en-CA formats a date as YYYY-MM-DD.
  return new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

/** `YYYY-MM-DD`, `days` calendar days before the business today (calendar arithmetic: no clock, no DST). */
export function businessDaysAgo(days: number, now: Date = new Date(), timeZone: string = BUSINESS_TIMEZONE): string {
  const [y, m, d] = businessToday(now, timeZone).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d - days)).toISOString().slice(0, 10);
}
