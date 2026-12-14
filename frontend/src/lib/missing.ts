/**
 * A figure the analysis never computed is missing, not zero (resilience audit P1).
 *
 * The API sends `null` for it (`computed: false` on the section says why). Everything shown, summed or compared on
 * the client goes through these helpers, so a null never becomes "₺0", "NaN" or a zero-height bar.
 */

/** What a missing figure looks like on a screen. */
export const MISSING = "—";

export type Maybe = number | null | undefined;

export function isKnown(value: Maybe): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

/** `format(value)`, or "—" when there is no figure. A real 0 is formatted like any other number. */
export function orMissing(value: Maybe, format: (n: number) => string): string {
  return isKnown(value) ? format(value) : MISSING;
}

/** The sum of the figures, or null when any of them is missing (a total over a missing part is not a total). */
export function sumKnown(...values: Maybe[]): number | null {
  let total = 0;
  for (const v of values) {
    if (!isKnown(v)) return null;
    total += v;
  }
  return total;
}

/** `a - b`, or null when either is missing. */
export function diffKnown(a: Maybe, b: Maybe): number | null {
  return isKnown(a) && isKnown(b) ? a - b : null;
}

/** `part / whole` (a ratio), or null when either is missing or there is no whole to be a share of. */
export function shareOf(part: Maybe, whole: Maybe): number | null {
  return isKnown(part) && isKnown(whole) && whole !== 0 ? part / whole : null;
}

/** Sign of a figure for colouring: a missing figure is neither a gain nor a loss. */
export function tone(value: Maybe): "positive" | "negative" | "neutral" {
  if (!isKnown(value)) return "neutral";
  return value >= 0 ? "positive" : "negative";
}

/** `value >= 0` for colouring a figure: undefined (no colour) when it is missing. */
export function nonNegative(value: Maybe): boolean | undefined {
  return isKnown(value) ? value >= 0 : undefined;
}

/** Kuruş as lira for a chart point; a missing point stays null, so the chart draws a gap, not a zero bar. */
export function centsToLira(cents: Maybe): number | null {
  return isKnown(cents) ? cents / 100 : null;
}

/** `-value`, or null when the figure is missing (a statement shows costs as negatives; zero stays +0). */
export function negate(value: Maybe): number | null {
  return isKnown(value) ? 0 - value : null; // 0 - 0 is +0: unary minus would give -0, which prints as "-₺0"
}
