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
  return formatMoney(value, currency, locale, unknownLabel, 0);
}

/**
 * An amount the owner typed, as typed: whole lira stay whole ("₺35.000"), kuruş are kept when there are any
 * ("₺12.500,75", never "₺12.501"). For records the owner entered one by one (cheques and notes); the aggregated
 * figures of the radar and the weekly summary follow `formatCurrency`'s whole-lira rule.
 */
export function formatCurrencyExact(
  value: number,
  currency: string | null,
  locale = "tr-TR",
  unknownLabel = "para birimi bilinmiyor",
): string {
  return formatMoney(value, currency, locale, unknownLabel, 2);
}

/**
 * One written form of a negative amount for the screen and the paper: a real minus sign (U+2212, which does not
 * break from its number the way a hyphen does) and no ordinary space between the number and its mark. A hyphen-minus
 * let "-" sit alone at the end of one line and "₺25.748" start the next.
 */
export function unbreakable(text: string): string {
  return text.replace(/^-/, "\u2212").replace(/ /g, "\u00a0");
}

function formatMoney(value: number, currency: string | null, locale: string, unknownLabel: string, maxFraction: 0 | 2): string {
  // With kuruş the amount always shows both digits ("61.500,50", never "61.500,5"); whole amounts stay whole.
  const minFraction = maxFraction === 2 && Math.abs(value * 100 - Math.round(value * 100)) < 1e-6 && Math.round(value * 100) % 100 !== 0 ? 2 : 0;
  const bare = new Intl.NumberFormat(locale, { minimumFractionDigits: minFraction, maximumFractionDigits: maxFraction });
  if (currency === null) return unbreakable(bare.format(value));
  const code = currency.trim();
  if (/^[A-Za-z]{3}$/.test(code)) {
    try {
      return unbreakable(
        new Intl.NumberFormat(locale, {
          style: "currency",
          currency: code,
          minimumFractionDigits: minFraction,
          maximumFractionDigits: maxFraction,
        }).format(value),
      );
    } catch {
      // fall through: a code Intl rejects is as unknown as no code
    }
  }
  // A string that is not a currency code (the backend sends "?" for rows that name none): the number and
  // an explicit label, never a symbol. Guessing dollars or lira would put a wrong unit on a real amount.
  return `${unbreakable(bare.format(value))} (${unknownLabel})`;
}

/** A ratio as a percentage; one that was never computed (null) is "—", not 0%. */
export function formatPercent(value: number | null | undefined): string {
  return orMissing(value, (n) => `${(n * 100).toFixed(1)}%`);
}

/** A ratio as the reader's locale writes it: `%60,0` in Turkish, `60.0%` in English; null is "—". */
export function formatPercentLocale(value: number | null | undefined, locale: string): string {
  return orMissing(value, (ratio) => {
    const n = (ratio * 100).toFixed(1);
    if (locale !== "tr" && !locale.startsWith("tr-")) return `${n}%`;
    const body = n.replace(".", ",");
    return body.startsWith("-") ? `-%${body.slice(1)}` : `%${body}`;
  });
}

export function formatMonths(value: number | null | undefined): string {
  if (value == null) return "Stable";
  return `${value} mo`;
}
