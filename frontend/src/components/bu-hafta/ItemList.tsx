"use client";

import type { ReactNode } from "react";
import { useI18n } from "@/hooks/useI18n";
import type { ItemRow } from "@/lib/bu-hafta";
import { BasisTag, formatDay } from "@/components/radar/basis";
import { CustomerLink } from "@/components/musteri/CustomerLink";

type Fmt = (value: number) => string;

/** Who, how much, which day: one line per radar item. A late item says how many days past its due date, when the document has one. */
export function ItemList({ rows, fmt, locale, showDue, extra, customerLinks }: Readonly<{
  rows: ItemRow[];
  fmt: Fmt;
  locale: string;
  /** Say the document's own due date instead of the expected day (the ageing rows). */
  showDue?: boolean;
  /** Something under a row, such as the owner's reminder mark. */
  extra?: (row: ItemRow) => ReactNode;
  /** The rows are receivables: each name opens the customer's card. */
  customerLinks?: boolean;
}>) {
  const { t } = useI18n();
  const copy = t.buHafta;
  return (
    <ul className="m-0 list-none p-0">
      {rows.map((row) => (
        <li key={row.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 border-t border-border py-2 first:border-t-0">
          <span className="min-w-0 break-words text-sm">
            {customerLinks && row.who ? <CustomerLink itemId={row.id} name={row.who} /> : row.who || row.description || copy.noName}
            <BasisTag item={row.item} copy={t.cashRadar} fmt={fmt} locale={locale} />
            <span className="block text-xs text-muted-foreground">
              {showDue && row.dueDate ? (
                <>{copy.dueDate} {formatDay(row.dueDate, locale)}</>
              ) : (
                <>{copy.dueOn} {formatDay(row.date, locale)}</>
              )}
              {/* The tag beside the name is a button and buttons are not printed: on paper the word stands by the date. */}
              {row.item.basis !== "known" && (
                <span className="hidden" data-paper-only> · {row.item.basis === "assumed" ? t.cashRadar.tagAssumed : t.cashRadar.tagEstimated}</span>
              )}
              {row.daysLate !== null && <> · {copy.daysLate.replace("{n}", String(row.daysLate))}</>}
              {row.overdue && row.daysLate === null && <> · {copy.overdueTag}</>}
            </span>
          </span>
          <span className="tc-mono shrink-0 text-sm">{fmt(row.amountCents / 100)}</span>
          {/* Under the name and amount, full width: the reminder mark's buttons must not push the amount off the first line. */}
          {extra && <div className="col-span-2 min-w-0" data-testid="item-extra">{extra(row)}</div>}
        </li>
      ))}
    </ul>
  );
}
