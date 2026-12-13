import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { orMissing } from "@/lib/missing";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Format a number as currency in the given currency and locale.
 * Money screens pass the currency the data is in (see useCurrencyFormat). `null` (no currency is known)
 * formats the bare number: a symbol is a claim, and there is no default currency to fall back on.
 */
export function formatCurrency(
  value: number,
  currency: string | null,
  locale = "tr-TR",
  unknownLabel = "para birimi bilinmiyor",
): string {
  const bare = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 });
  if (currency === null) return bare.format(value);
  const code = currency.trim();
  if (/^[A-Za-z]{3}$/.test(code)) {
    try {
      return new Intl.NumberFormat(locale, {
        style: "currency",
        currency: code,
        minimumFractionDigits: 0,
        maximumFractionDigits: 0,
      }).format(value);
    } catch {
      // fall through: a code Intl rejects is as unknown as no code
    }
  }
  // A string that is not a currency code (the backend sends "?" for rows that name none): the number and
  // an explicit label, never a symbol. Guessing dollars or lira would put a wrong unit on a real amount.
  return `${bare.format(value)} (${unknownLabel})`;
}

/** A ratio as a percentage; one that was never computed (null) is "—", not 0%. */
export function formatPercent(value: number | null | undefined): string {
  return orMissing(value, (n) => `${(n * 100).toFixed(1)}%`);
}

/** A ratio as the reader's locale writes it: `%60,0` in Turkish, `60.0%` in English; null is "—". */
export function formatPercentLocale(value: number | null | undefined, locale: string): string {
  return orMissing(value, (ratio) => {
    const n = (ratio * 100).toFixed(1);
    return locale === "tr" || locale.startsWith("tr-") ? `%${n.replace(".", ",")}` : `${n}%`;
  });
}

export function formatMonths(value: number | null | undefined): string {
  if (value == null) return "Stable";
  return `${value} mo`;
}
