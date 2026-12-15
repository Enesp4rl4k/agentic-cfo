/**
 * One helper per kind of date text, used wherever a date reaches a sentence or a label: the reader's own words
 * ("22 Aralık 2026"), never `2026-12-22`. A date is a calendar day with no clock: it is read as that day in UTC
 * (the day the server meant), so no time zone moves it. Times of day are `formatDateTime`, in the company's zone.
 */
import { BUSINESS_TIMEZONE } from "@/lib/businessDate";

const ISO_DAY = /^\d{4}-\d{2}-\d{2}/;
const ISO_IN_TEXT = /(\d{4}-\d{2}-\d{2})(?:\s*[–-]\s*(\d{4}-\d{2}-\d{2}))?/g;

function day(iso: string): Date {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`);
}

/** "22 Aralık 2026". A value that is not a day is returned as it came: nothing is invented. */
export function formatDate(iso: string | null | undefined, locale: string): string {
  if (!iso || !ISO_DAY.test(iso)) return iso ?? "";
  return day(iso).toLocaleDateString(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

/** "22–28 Aralık 2026"; across months "29 Aralık 2026 – 4 Ocak 2027"; a one-day range is that day. */
export function formatDateRange(start: string, end: string, locale: string): string {
  if (!ISO_DAY.test(start) || !ISO_DAY.test(end)) return `${start} – ${end}`;
  if (start.slice(0, 10) === end.slice(0, 10)) return formatDate(start, locale);
  // The range separator Intl writes is a thin-spaced dash; plain spaces keep the text copyable and matchable.
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .formatRange(day(start), day(end))
    .replace(/\u2009/g, " ");
}

/** "15 Aralık 2026 05:36": a moment, in the company's time zone (not the browser's, not UTC). */
export function formatDateTime(
  value: string | null | undefined,
  locale: string,
  timeZone: string = BUSINESS_TIMEZONE,
  month: "long" | "short" = "long",
): string {
  if (!value) return "";
  // A server timestamp without an offset is UTC (the API stores UTC).
  const stamp = /(?:Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}Z`;
  const when = new Date(stamp);
  if (Number.isNaN(when.getTime())) return value;
  return new Intl.DateTimeFormat(locale, {
    day: "numeric", month, year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone,
  }).format(when);
}

/** "15 Aralık 2026 18:06 (GMT+3)": the same moment as `formatDateTime`, with the zone it is in said. */
export function formatMoment(
  value: string | null | undefined,
  locale: string,
  timeZone: string = BUSINESS_TIMEZONE,
): string {
  const text = formatDateTime(value, locale, timeZone);
  if (!text || !value) return text;
  const stamp = /(?:Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}Z`;
  const when = new Date(stamp);
  if (Number.isNaN(when.getTime())) return text;
  const zone = new Intl.DateTimeFormat(locale, { timeZone, timeZoneName: "short" })
    .formatToParts(when)
    .find((p) => p.type === "timeZoneName")?.value;
  return zone ? `${text} (${zone})` : text;
}

/** Server prose with its ISO days written out: "vadeli 2026-12-16" -> "vadeli 16 Aralık 2026"; a day range likewise. */
export function proseDates(text: string, locale: string): string {
  return text.replace(ISO_IN_TEXT, (_all, a: string, b?: string) => (b ? formatDateRange(a, b, locale) : formatDate(a, locale)));
}
