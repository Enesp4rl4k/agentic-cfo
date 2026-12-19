"use client";

import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BulkPreview } from "@/components/cek-senet/BulkPreview";
import { CEK_KEY } from "@/hooks/useCekSenet";
import { invalidateLedgerReaders } from "@/hooks/useLedgerRefresh";
import { useI18n } from "@/hooks/useI18n";
import { apiErrorMessage } from "@/lib/api/client";
import {
  downloadBulkTemplate, previewBulkFile, previewBulkRows, previewBulkText, writeBulk, type BulkRow,
} from "@/lib/api/cek-senet-toplu";
import { counts, recheckedRows, setField, startRows, toRowIn, type EditableRow } from "@/lib/cek-senet-toplu";

const MAX_ROWS = 500;
const button =
  "inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent disabled:opacity-50";

/**
 * "Toplu ekle": paste from Excel or choose a file, see every row with its status, fix or untick, then add the
 * ticked ones in one step. Nothing is written before the last button; the entries are the owner's statement.
 */
export function BulkAdd() {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const client = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [rows, setRows] = useState<EditableRow[] | null>(null);
  const [dirty, setDirty] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [done, setDone] = useState<number | null>(null);

  const reset = () => { setRows(null); setDirty(false); setNotice(null); setDone(null); };
  const read = useMutation({
    mutationFn: async () => {
      const file = fileInput.current?.files?.[0];
      if (file) return previewBulkFile(file);
      if (text.trim()) return previewBulkText(text);
      throw new Error(copy.bulkNothing);
    },
    onSuccess: (p) => { setRows(startRows(p.rows)); setDirty(false); setNotice(null); },
  });
  const recheck = useMutation({
    mutationFn: () => previewBulkRows((rows ?? []).map(toRowIn)),
    onSuccess: (p) => { setRows((before) => recheckedRows(before ?? [], p.rows as BulkRow[])); setDirty(false); },
  });
  const add = useMutation({
    mutationFn: () => writeBulk((rows ?? []).filter((r) => r.ticked).map(toRowIn)),
    onSuccess: async (r) => {
      await Promise.all([client.invalidateQueries({ queryKey: CEK_KEY }), invalidateLedgerReaders(client)]);
      setDone(r.count);
      setRows(null);
      setText("");
      if (fileInput.current) fileInput.current.value = "";
    },
  });
  const template = useMutation({ mutationFn: (f: "xlsx" | "csv") => downloadBulkTemplate(f) });

  if (!open) return <button type="button" className={`${button} print:hidden`} onClick={() => setOpen(true)}>{copy.bulkOpen}</button>;
  const n = rows ? counts(rows) : null;
  return (
    <section aria-label={copy.bulkTitle} className="w-full min-w-0 space-y-3 rounded-md border border-border p-4">
      <h3 className="m-0 text-base font-semibold">{copy.bulkTitle}</h3>
      {done !== null && <p role="status" className="m-0 text-sm">{copy.bulkDone.replace("{n}", String(done))}</p>}
      {!rows && (
        <div className="space-y-3">
          <p className="m-0 text-xs text-muted-foreground">{copy.bulkIntro.replace("{max}", String(MAX_ROWS))}</p>
          <label className="flex flex-col gap-1 text-xs text-muted-foreground">
            {copy.bulkPasteLabel}
            <textarea rows={6} value={text} onChange={(e) => setText(e.target.value)} className="rounded-md border border-border bg-background p-2 font-mono text-sm text-foreground" />
          </label>
          <label className="flex flex-col gap-1 text-xs text-muted-foreground">
            {copy.bulkFileLabel}
            <input ref={fileInput} type="file" accept=".xlsx,.csv,.txt" className="text-sm" />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={button} disabled={read.isPending} onClick={() => read.mutate()}>{read.isPending ? copy.bulkReading : copy.bulkPreview}</button>
            <button type="button" className={button} disabled={template.isPending} onClick={() => template.mutate("xlsx")}>{copy.bulkTemplateXlsx}</button>
            <button type="button" className={button} disabled={template.isPending} onClick={() => template.mutate("csv")}>{copy.bulkTemplateCsv}</button>
            <button type="button" className={button} onClick={() => { reset(); setOpen(false); }}>{copy.bulkClose}</button>
          </div>
          {read.isError && <p role="alert" className="m-0 text-xs text-destructive">{apiErrorMessage(read.error)}</p>}
          {template.isError && <p role="alert" className="m-0 text-xs text-destructive">{copy.bulkTemplateFailed}</p>}
        </div>
      )}
      {rows && n && (
        <div className="space-y-3">
          <p className="m-0 text-sm" aria-live="polite">{copy.bulkSummary.replace("{ticked}", String(n.ticked)).replace("{problems}", String(n.problems)).replace("{duplicates}", String(n.duplicates))}</p>
          {n.duplicates > 0 && <p className="m-0 text-xs text-muted-foreground">{copy.bulkDuplicateNote}</p>}
          <BulkPreview
            rows={rows}
            onEdit={(no, field, value) => { setRows((r) => setField(r ?? [], no, field, value)); setDirty(true); }}
            onTick={(no, ticked) => setRows((r) => (r ?? []).map((x) => (x.row_no === no ? { ...x, ticked } : x)))}
          />
          {dirty && <p role="status" className="m-0 text-xs text-muted-foreground">{copy.bulkDirty}</p>}
          <p className="m-0 text-xs text-muted-foreground">{copy.bulkAllOrNone}</p>
          <div className="flex flex-wrap gap-2">
            {dirty && <button type="button" className={button} disabled={recheck.isPending} onClick={() => recheck.mutate()}>{recheck.isPending ? copy.bulkRechecking : copy.bulkRecheck}</button>}
            <button type="button" className={button} disabled={dirty || n.ticked === 0 || add.isPending} onClick={() => add.mutate()}>
              {add.isPending ? copy.bulkAdding : copy.bulkConfirm.replace("{n}", String(n.ticked))}
            </button>
            <button type="button" className={button} disabled={add.isPending} onClick={reset}>{copy.bulkBack}</button>
          </div>
          {(recheck.isError || add.isError) && <p role="alert" className="m-0 text-xs text-destructive">{apiErrorMessage(add.error ?? recheck.error)}</p>}
        </div>
      )}
    </section>
  );
}
