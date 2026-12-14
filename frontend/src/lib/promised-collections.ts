/**
 * The customers' promised payment days as the Monday briefing carries them (backend `services/briefing_promises.py`).
 * The generated schema types the section as a free-form object, so its shape is read here, once. Amounts are kuruş in
 * each item's own currency; totals are per currency and never across.
 */
import type { MondayBriefing } from "@/lib/api/briefing";

export interface PromisedItem {
  open_item_id: string;
  counterparty: string | null;
  amount_cents: number;
  currency: string;
  promised_on: string;
  recorded_on: string;
  recorded_by: string | null;
  moved: number;
  matched_on: string | null;
  days_since_promise: number | null;
  path: string;
}

export interface PromisedGroup {
  items: PromisedItem[];
  totals: { currency: string; count: number; amount_cents: number }[];
}

export interface PromisedCollections {
  week_start: string;
  week_end: string;
  previous_week_start: string;
  this_week: PromisedGroup;
  broken: PromisedGroup;
  kept: PromisedGroup;
  is_empty: boolean;
}

/** The section, or null when the briefing carries none (a read-only member is not shown it; an older server has none). */
export function promisedCollections(briefing: MondayBriefing | undefined): PromisedCollections | null {
  const raw = briefing?.promises as Partial<PromisedCollections> | null | undefined;
  if (!raw || !raw.this_week || !raw.broken || !raw.kept) return null;
  return raw as PromisedCollections;
}
