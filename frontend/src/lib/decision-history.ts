import type { MessageTree } from "@/lib/i18n/messages/en";
import type { ChainEntry, HistoryFact, HistoryRow } from "@/lib/api/decisionHistory";
import { formatDay } from "@/lib/decision-outcome";
import { MISSING } from "@/lib/missing";
import { formatCurrency } from "@/lib/utils";

type Log = MessageTree["decisionLog"];

/** member user id -> display name. */
export type MemberNames = Record<string, string>;

/** Integer cents in the currency it is in; a missing amount or currency is "—", never a guessed one. */
export function moneyText(cents: number | null | undefined, currency: string | null | undefined, locale: string): string {
  if (cents === null || cents === undefined || !currency) return MISSING;
  return formatCurrency(cents / 100, currency, locale);
}

const UNDOABLE: Record<string, readonly string[]> = {
  account_identity: ["same", "different"],
  held_row_resolution: ["released", "corrected_released", "rejected"],
  duplicate_resolution: ["kept_separate", "same_document"],
};

/** A standing answer that can be taken back from the history: an account, a held row's or a "same row?" answer. */
export function canUndo(row: Pick<HistoryRow, "kind" | "outcome" | "superseded_by_id">): boolean {
  return !row.superseded_by_id && (UNDOABLE[row.kind] ?? []).includes(row.outcome);
}

/** A snapshot in words: the server's own lines , never the record's raw keys. */
export function snapshotText(lines: readonly string[] | null | undefined): string {
  return (lines ?? []).join("; ");
}

/** Before and after side by side; either may be missing, and both missing is the empty string. */
export function changeText(row: Pick<HistoryRow, "before_lines" | "after_lines">): { before: string; after: string } {
  return { before: snapshotText(row.before_lines), after: snapshotText(row.after_lines) };
}

/** A decision kind or outcome in words; a code with no word is a neutral phrase, never the code itself. */
export function kindLabel(d: Log, kind: string): string {
  return (d.kinds as Record<string, string>)[kind] ?? d.unknownKind;
}

export function outcomeLabel(d: Log, outcome: string): string {
  return (d.outcomes as Record<string, string>)[outcome] ?? d.unknownOutcome;
}

export function whoText(
  row: Pick<HistoryRow | ChainEntry, "decided_via" | "decided_by"> & { rule_id?: string | null },
  names: MemberNames,
  d: Log,
): string {
  if (row.decided_via === "rule") return `${d.viaRule}: ${row.rule_id ?? ""}`;
  if (row.decided_via === "system") return d.viaSystem;
  return (row.decided_by && names[row.decided_by]) || d.unknownPerson;
}

/** One later fact as a plain line: "12 Kasım 2026 · Banka hareketi eşleşti · ₺1.250,00 · tarih: …". No verdict. */
export function factText(f: HistoryFact, d: Log, locale: string): string {
  const parts = [formatDay(f.on, locale), d.facts[f.type] ?? f.type];
  if (f.amount_cents !== null) parts.push(moneyText(f.amount_cents, f.currency, locale));
  if (f.to_date) {
    const key = f.type === "chase_marked" ? d.history.promisedOn : d.history.newDate;
    parts.push(key.replace("{date}", formatDay(f.to_date, locale)));
  }
  return parts.join(" · ");
}

export function stateLabel(state: string, d: Log): string {
  if (state === "known") return d.history.badgeKnown;
  if (state === "not_tracked") return d.history.badgeNotTracked;
  return d.history.badgeUndetermined;
}

/** `2026-12` of the reader's own calendar month. */
export function currentMonth(now: Date): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}
