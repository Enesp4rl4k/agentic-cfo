"use client";

import { useI18n } from "@/hooks/useI18n";
import type { BulkFields, BulkStatus } from "@/lib/api/cek-senet-toplu";
import { canTick, type EditableRow } from "@/lib/cek-senet-toplu";

const cell = "min-h-[36px] w-full min-w-[5rem] rounded-md border border-border bg-background px-2 text-sm text-foreground";
const COLUMNS: (keyof BulkFields)[] = ["instrument", "direction", "counterparty", "amount", "currency", "due", "bank", "number"];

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
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr className="text-xs text-muted-foreground">
            <th className="p-1">{copy.bulkColTick}</th>
            <th className="p-1">{copy.bulkColNo}</th>
            {COLUMNS.map((c) => <th key={c} className="p-1">{heading[c]}</th>)}
            <th className="p-1">{copy.bulkColStatus}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.row_no} className="border-t border-border align-top" data-status={row.status}>
              <td className="p-1">
                <input
                  type="checkbox"
                  className="h-5 w-5"
                  checked={row.ticked}
                  disabled={!canTick(row.status)}
                  aria-label={copy.bulkRowTick.replace("{n}", String(row.row_no))}
                  onChange={(e) => onTick(row.row_no, e.target.checked)}
                />
              </td>
              <td className="p-1 tabular-nums">{row.row_no}</td>
              {COLUMNS.map((c) => (
                <td key={c} className="p-1">
                  <input
                    type="text"
                    className={cell}
                    value={row.fields[c]}
                    aria-label={`${heading[c]} (${row.row_no})`}
                    onChange={(e) => onEdit(row.row_no, c, e.target.value)}
                  />
                </td>
              ))}
              <td className="min-w-[12rem] p-1 text-xs">
                <span className={`font-medium ${row.status === "ok" ? "" : row.status === "possible_duplicate" ? "text-foreground" : "text-destructive"}`}>
                  {statusText[row.status]}
                </span>
                {row.status !== "ok" && row.messages.map((m) => <span key={m} className="block break-words text-muted-foreground">{m}</span>)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
