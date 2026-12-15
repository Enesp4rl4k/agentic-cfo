"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import type { ChangeOrigin, ChangeRecord } from "@/lib/api/weekly-change";
import { formatAmountText } from "@/lib/format-amount";
import { formatDate } from "@/lib/format-date";

type Copy = ReturnType<typeof useI18n>["t"]["degisim"];

const fill = (template: string, values: Record<string, string | number>) =>
  Object.entries(values).reduce((text, [key, value]) => text.replace(`{${key}}`, String(value)), template);

function originLabel(origin: ChangeOrigin, copy: Copy): string {
  if (origin === "world") return copy.originWorld;
  if (origin === "new_data") return copy.originNewData;
  return copy.originUndetermined;
}

function instrumentLabel(instrument: string | null | undefined, copy: Copy): string | null {
  const names: Record<string, string> = {
    tax: copy.instrumentTax,
    cheque: copy.instrumentCheque,
    promissory_note: copy.instrumentNote,
    recurring: copy.instrumentRecurring,
  };
  return instrument ? (names[instrument] ?? null) : null;
}

function dateNotes(r: ChangeRecord, copy: Copy, locale: string): string[] {
  const dates: [string | null | undefined, string][] = [
    [r.due_date, copy.dueOn],
    [r.promised_on, copy.promisedOn],
    [r.paid_on, copy.paidOn],
    [r.on, copy.onDate],
  ];
  return dates.filter(([day]) => Boolean(day)).map(([day, template]) => fill(template, { date: formatDate(day, locale) }));
}

function stateNotes(r: ChangeRecord, copy: Copy): string[] {
  const notes = [instrumentLabel(r.instrument, copy)];
  if (r.days_overdue !== undefined) notes.push(fill(copy.daysOverdue, { n: r.days_overdue }));
  if (r.still_open) notes.push(copy.stillOpen);
  if (r.rows_added) notes.push(fill(copy.rowsAdded, { n: r.rows_added }));
  if (r.status) notes.push(fill(copy.fileStatus, { status: r.status }));
  return notes.filter((n): n is string => Boolean(n));
}

/**
 * The records behind a row, opened on a click: each is a line with its own amount, dates and, where the records can
 * say, whether it is the world that moved or only what we learned since. `href` goes to the screen that holds them.
 */
export function ChangeRecords({
  records,
  more,
  locale,
  href,
  linkLabel,
}: Readonly<{ records: ChangeRecord[]; more: number; locale: string; href?: string; linkLabel?: string }>) {
  const { t } = useI18n();
  const copy = t.degisim;
  const [open, setOpen] = useState(false);
  const listId = useId();
  const total = records.length + more;
  if (total === 0) return null;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-4">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={listId}
          onClick={() => setOpen((v) => !v)}
          className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {fill(open ? copy.hideRecords : copy.showRecords, { n: total })}
        </button>
        {href && (
          <Link href={href} className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
            {linkLabel ?? copy.openList}
          </Link>
        )}
      </div>
      {open && (
        <ul id={listId} className="m-0 list-none p-0">
          {records.map((r) => (
            <li key={r.id} data-testid={`record-${r.id}`} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 border-t border-border py-2">
              <span className="min-w-0 break-words text-sm">
                {r.path ? (
                  <Link href={r.path} className="text-primary underline-offset-4 hover:underline">{r.label || copy.noName}</Link>
                ) : (
                  (r.label || copy.noName)
                )}
                <span className="block text-xs text-muted-foreground">
                  {[...dateNotes(r, copy, locale), ...stateNotes(r, copy), ...(r.origin ? [originLabel(r.origin, copy)] : [])].join(" · ")}
                </span>
              </span>
              {typeof r.amount_cents === "number" && r.currency && (
                <span className="tc-mono shrink-0 text-sm">{formatAmountText(r.amount_cents / 100, r.currency, locale)}</span>
              )}
            </li>
          ))}
          {more > 0 && <li className="border-t border-border py-2 text-xs text-muted-foreground">{fill(copy.moreRecords, { n: more })}</li>}
        </ul>
      )}
    </div>
  );
}

export { fill, originLabel };
