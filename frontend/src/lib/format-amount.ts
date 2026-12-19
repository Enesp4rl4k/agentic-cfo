/**
 * Amounts that reach a sentence, written as the reader's locale writes them ("₺10.000,00", never "10000.00"),
 * and a share the same way ("%100,0" in Turkish, "100.0%" in English). `formatCurrency` (utils) is the whole-lira
 * figure of cards and charts; a balance check needs the kuruş, so these keep two decimals.
 */
import { unbreakable } from "@/lib/utils";

/** A decimal string or number as an amount with two decimals; nothing (null, "", not a number) is "—", not 0. */
export function formatAmountText(
  raw: string | number | null | undefined,
  currency: string | null | undefined,
  locale: string,
): string {
  if (raw === null || raw === undefined || raw === "") return "—";
  const value = Number(raw);
  if (!Number.isFinite(value)) return String(raw);
  const code = (currency ?? "").trim();
  if (/^[A-Za-z]{3}$/.test(code)) {
    try {
      return unbreakable(new Intl.NumberFormat(locale, { style: "currency", currency: code, minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value));
    } catch {
      // a code Intl rejects is as unknown as none: the number, then the code as the server wrote it
    }
  }
  const bare = new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);
  return code ? `${unbreakable(bare)} ${code}` : unbreakable(bare);
}

/** A ratio (0.6 = 60 %) as the locale writes a percentage with one decimal. null is "—". */
export function formatShare(ratio: number | null | undefined, locale: string): string {
  if (ratio === null || ratio === undefined || !Number.isFinite(ratio)) return "—";
  const body = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(ratio * 100);
  return locale.toLowerCase().startsWith("tr") ? `%${body}` : `${body}%`;
}

/** An axis tick: one compact form for every chart ("₺15 B" in Turkish, "₺15K" in English), not "k" on one page and "B" on another. */
export function formatCompactTick(value: number, symbol: string, locale: string): string {
  return `${symbol}${new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 0 }).format(value)}`;
}
