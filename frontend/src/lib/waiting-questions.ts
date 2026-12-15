import type { HeldRow } from "@/lib/api/heldRows";
import type { HeldAnalysis } from "@/lib/api/heldAnalyses";

/**
 * How many QUESTIONS a person is being asked, as opposed to how many rows carry them. A statement of 16 rows
 * whose only problem is that the company currency is not confirmed asks one thing, once; a file whose direction
 * nobody could place asks one thing for the whole file. Anything else is its own question.
 */
export type RowQuestions = {
  /** Distinct questions among the waiting rows. */
  questions: number;
  /** Rows the currency question holds. */
  currencyRows: number;
};

const CURRENCY_ONLY = (row: HeldRow) => (row.reasons ?? []).length > 0 && row.reasons.every((r) => r === "currency_unknown");

export function rowQuestions(rows: readonly HeldRow[]): RowQuestions {
  const currencyRows = rows.filter(CURRENCY_ONLY).length;
  const files = new Set(rows.filter((r) => !CURRENCY_ONLY(r) && r.direction_file).map((r) => r.direction_file));
  const single = rows.filter((r) => !CURRENCY_ONLY(r) && !r.direction_file).length;
  return { questions: (currencyRows > 0 ? 1 : 0) + files.size + single, currencyRows };
}

/** An analysis whose only reason is that every row of it waits: its answer is the rows' answer, not a second question. */
export function followsItsRows(analysis: Pick<HeldAnalysis, "reasons">): boolean {
  const reasons = analysis.reasons ?? [];
  return reasons.length > 0 && reasons.every((r) => r.code === "rows_waiting" && r.all_rows === true);
}
