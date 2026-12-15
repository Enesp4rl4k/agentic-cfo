"use client";

import { useI18n } from "@/hooks/useI18n";
import type { BulkFields, BulkStatus } from "@/lib/api/cek-senet-toplu";
import { canTick, type EditableRow } from "@/lib/cek-senet-toplu";

const cell = "min-h-[40px] w-full min-w-0 rounded-md border border-border bg-background px-2 text-sm text-foreground";
const COLUMNS: (keyof BulkFields)[] = ["instrument", "direction", "counterparty", "amount", "currency", "due", "bank", "number"];

function statusClass(status: BulkStatus): string {
  if (status === "ok") return "";
  return status === "possible_duplicate" ? "text-foreground" : "text-destructive";
}

/**
 * The rows as they were read, one line each, with their status in words and the reason. Every cell can be fixed;
 * a row that is not whole cannot be ticked. A possible duplicate starts unticked: the owner lets it through.
 */
export function BulkPreview({ rows, onEdit, onTick }: Readonly<{
  rows: EditableRow[];
  onEdit: (rowNo: number, field: keyof BulkFields, value: string) => void;
  onTick: (rowNo: number, ticked: boolean) => void;
}>) {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const heading: Record<keyof BulkFields, string> = {
    instrument: copy.fType, direction: copy.fDirection, counterparty: copy.fCounterparty, amount: copy.fAmount,
    currency: copy.fCurrency, due: copy.fDue, bank: copy.bulkColBank, number: copy.bulkColNumber,
  };
  const statusText: Record<BulkStatus, string> = {
    ok: copy.bulkStatusOk, missing: copy.bulkStatusMissing, unreadable: copy.bulkStatusUnreadable, possible_duplicate: copy.bulkStatusDuplicate,
  };
  return (
    <ul className="m-0 min-w-0 list-none space-y-3 p-0">
      {rows.map((row) => (
        <li key={row.row_no} className="min-w-0 rounded-md border border-border p-3" data-status={row.status}>
          <div className="flex items-start gap-3">
            <input
              type="checkbox"
              className="mt-0.5 h-5 w-5 shrink-0"
              checked={row.ticked}
              disabled={!canTick(row.status)}
              aria-label={copy.bulkRowTick.replace("{n}", String(row.row_no))}
              onChange={(e) => onTick(row.row_no, e.target.checked)}
            />
            <div className="min-w-0 flex-1 text-xs">
              <span className="tabular-nums text-muted-foreground">{copy.bulkColNo} {row.row_no}</span>
              <span className="mx-2 text-muted-foreground" aria-hidden="true">·</span>
              <span className={`font-medium ${statusClass(row.status)}`}>{statusText[row.status]}</span>
              {row.status !== "ok" && row.messages.map((m) => <span key={m} className="block break-words text-muted-foreground">{m}</span>)}
            </div>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {COLUMNS.map((c) => (
              <label key={c} className={`flex min-w-0 flex-col gap-1 text-xs text-muted-foreground ${c === "counterparty" ? "col-span-2" : ""}`}>
                {heading[c]}
                <input
                  type="text"
                  className={cell}
                  value={row.fields[c]}
                  aria-label={`${heading[c]} (${row.row_no})`}
                  onChange={(e) => onEdit(row.row_no, c, e.target.value)}
                />
              </label>
            ))}
          </div>
        </li>
      ))}
    </ul>
  );
}
