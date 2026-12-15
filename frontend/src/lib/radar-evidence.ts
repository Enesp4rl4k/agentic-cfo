import type { CashRadar } from "@/lib/api/ledger";

/**
 * The evidence level behind the radar's starting balance, read from ONE place (`opening_cash.basis`, the server's
 * word): "assumed" means the balance rests on thin proof (a statement with one or two balance steps, an uncertain
 * account, or an old statement). Every "verified" claim and every "weak evidence" sentence on a screen reads this,
 * so the two cannot be said next to each other.
 */
export function openingEvidenceIsWeak(radar: CashRadar | null | undefined): boolean {
  return radar?.opening_cash?.basis === "assumed";
}

/** A "verified against the ledger" badge may be shown only when the radar is loaded and its evidence level is not weak. */
export function mayShowVerifiedBadge(radar: CashRadar | null | undefined): boolean {
  return !!radar && !openingEvidenceIsWeak(radar);
}
