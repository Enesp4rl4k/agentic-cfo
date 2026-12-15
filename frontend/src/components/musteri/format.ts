import { formatAmountText } from "@/lib/format-amount";
import type { Money } from "@/lib/api/customers";

/** An amount with its kuruş in the reader's locale, always with its own currency: nothing here is ever converted. */
export function formatMoney(cents: number, currency: string, locale: string): string {
  return formatAmountText(cents / 100, currency, locale);
}

/** The totals line of a list of per-currency sums, each with its own currency. */
export function moneyList(totals: Money[], locale: string): string[] {
  return totals.map((row) => formatMoney(row.amount_cents, row.currency, locale));
}

/** "{a}" placeholders of a message filled from a map; a value that is missing stays visible as its placeholder. */
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (whole, key: string) => (key in values ? String(values[key]) : whole));
}

/** Turkish-aware, case-insensitive text for searching names: İ/I/ı/i meet. */
export function fold(text: string): string {
  return text.replace(/İ/g, "i").replace(/I/g, "ı").toLocaleLowerCase("tr-TR").replace(/ı/g, "i");
}
