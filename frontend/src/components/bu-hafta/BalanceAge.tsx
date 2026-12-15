"use client";

import { useI18n } from "@/hooks/useI18n";
import { daysBetween } from "@/lib/bu-hafta";

/**
 * How old a statement's date is at the radar's anchor day, and "eski ekstre" when that is past the radar's own
 * staleness limit. Nothing when the age cannot be counted: an age is never guessed.
 */
export function BalanceAge({ asOf, anchor, staleAfterDays }: Readonly<{ asOf: string; anchor: string; staleAfterDays?: number | null }>) {
  const { t } = useI18n();
  const days = daysBetween(asOf, anchor);
  if (days === null || days < 0) return null;
  const stale = typeof staleAfterDays === "number" && days > staleAfterDays;
  return (
    <>
      {" · "}
      {t.haftalikOzet.balanceAge.replace("{days}", String(days))}
      {stale && <strong> · {t.haftalikOzet.balanceStale}</strong>}
    </>
  );
}
