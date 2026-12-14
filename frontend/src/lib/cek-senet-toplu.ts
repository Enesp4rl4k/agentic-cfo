import type { BulkFields, BulkRow, BulkRowIn, BulkStatus } from "@/lib/api/cek-senet-toplu";

/** A row the server could not read as a whole row cannot be ticked; a ready one, or a possible duplicate, can. */
export const canTick = (status: BulkStatus): boolean => status === "ok" || status === "possible_duplicate";

export type EditableRow = BulkRow & { ticked: boolean };

/** The server's rows with their starting ticks (ready rows ticked, possible duplicates not). */
export function startRows(rows: BulkRow[]): EditableRow[] {
  return rows.map((r) => ({ ...r, ticked: r.selected }));
}

/**
 * The rows after a re-check: the owner's tick on a row that was tickable stays as they left it (while the row is still
 * tickable); a row that was not whole and now is gets the server's suggestion (ready: ticked, possible duplicate: not).
 */
export function recheckedRows(before: EditableRow[], after: BulkRow[]): EditableRow[] {
  const was = new Map(before.map((r) => [r.row_no, r]));
  return after.map((r) => {
    const earlier = was.get(r.row_no);
    const kept = earlier && canTick(earlier.status) ? earlier.ticked : r.selected;
    return { ...r, ticked: canTick(r.status) && kept };
  });
}

export function toRowIn(row: EditableRow): BulkRowIn {
  return { row_no: row.row_no, ...row.fields, allow_duplicate: row.status === "possible_duplicate" && row.ticked };
}

export function setField(rows: EditableRow[], rowNo: number, field: keyof BulkFields, value: string): EditableRow[] {
  return rows.map((r) => (r.row_no === rowNo ? { ...r, fields: { ...r.fields, [field]: value } } : r));
}

export function counts(rows: EditableRow[]) {
  return {
    ticked: rows.filter((r) => r.ticked).length,
    problems: rows.filter((r) => r.status === "missing" || r.status === "unreadable").length,
    duplicates: rows.filter((r) => r.status === "possible_duplicate").length,
  };
}
