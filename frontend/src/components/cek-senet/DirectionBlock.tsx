"use client";

import { useI18n } from "@/hooks/useI18n";
import type { CekItem, CekTotal } from "@/lib/api/cek-senet";
import { groupItems } from "@/lib/cek-senet";
import { CekRow } from "@/components/cek-senet/CekRow";

/** One side (we pay, or we collect): totals per currency, never added across currencies, then the groups by due day. */
export function DirectionBlock({ title, items, totals, canEdit, locale, fmt }: Readonly<{
  title: string;
  items: CekItem[];
  totals: CekTotal[];
  canEdit: boolean;
  locale: string;
  fmt: (cents: number, currency: string) => string;
}>) {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const names = {
    overdue: copy.groupOverdue, this_week: copy.groupThisWeek, next_30_days: copy.groupNext30,
    later: copy.groupLater, undated: copy.groupUndated, matched: copy.groupMatched,
  };
  return (
    <section className="space-y-3" aria-label={title}>
      <h3 className="m-0 text-lg font-semibold">{title}</h3>
      {items.length === 0 ? (
        <p className="m-0 text-sm text-muted-foreground">{copy.noneInDirection}</p>
      ) : (
        <>
          {totals.length > 0 && (
            <div className="text-sm">
              <p className="m-0 text-xs text-muted-foreground">{copy.totalsHeading}</p>
              <ul className="m-0 list-none p-0">
                {totals.map((tot) => (
                  <li key={tot.currency} className="tc-mono">
                    {copy.totalLine.replace("{count}", String(tot.count)).replace("{amount}", fmt(tot.amount_cents, tot.currency))}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {groupItems(items).map(({ group, items: rows }) => (
            <div key={group}>
              <h4 className="m-0 text-sm font-medium">{names[group]}</h4>
              <ul className="m-0 list-none divide-y divide-border p-0">
                {rows.map((item) => <CekRow key={item.id} item={item} canEdit={canEdit} locale={locale} fmt={fmt} />)}
              </ul>
            </div>
          ))}
        </>
      )}
    </section>
  );
}
