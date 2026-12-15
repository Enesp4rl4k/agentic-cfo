"use client";

import { proseDates } from "@/lib/format-date";
import { Card } from "@/components/ui/card";
import { BalanceAge } from "@/components/bu-hafta/BalanceAge";
import { Section } from "@/components/bu-hafta/Section";
import { formatDay } from "@/components/radar/basis";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";
import { notIncluded } from "@/lib/bu-hafta";
import { formatCurrency } from "@/lib/utils";

/** What the radar leaves out, as it reports it. Other currencies are listed one by one: never converted, never added. */
export function NotIncludedSection() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const radarCopy = t.cashRadar;
  const { query, fmt, locale } = useBuHaftaRadar();
  const view = query.data ? notIncluded(query.data) : null;
  const money = (cents: number, code: string) => formatCurrency(cents / 100, code, locale, t.otherCurrency.unknown);
  const amounts: [string, number][] = view
    ? [
        [radarCopy.undatedReceivables, view.undatedReceivablesCents],
        [radarCopy.undatedPayables, view.undatedPayablesCents],
        [radarCopy.beyondHorizon, view.beyondHorizonCents],
      ]
    : [];
  return (
    <Section title={copy.notIncludedTitle} query={query} empty={view?.isEmpty ? copy.notIncludedEmpty : null}>
      {view && (
        <Card className="space-y-3 p-4">
          {view.lines.length > 0 && (
            <ul className="m-0 list-inside list-disc space-y-1 text-sm text-muted-foreground">
              {view.lines.map((line) => <li key={line}>{proseDates(line, locale)}</li>)}
            </ul>
          )}
          <dl className="m-0 space-y-1 text-sm">
            {amounts.filter(([, cents]) => cents > 0).map(([label, cents]) => (
              <div key={label} className="flex justify-between gap-3">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="tc-mono m-0">{fmt(cents / 100)}</dd>
              </div>
            ))}
          </dl>
          {(view.otherCurrencies.length > 0 || view.otherCurrencyItems > 0) && (
            <div className="space-y-1">
              <p className="m-0 text-sm font-semibold">{copy.otherCurrencyTitle}</p>
              {view.otherCurrencies.length === 0 ? (
                <p className="m-0 text-sm text-muted-foreground">{copy.othersWithoutAmount.replace("{n}", String(view.otherCurrencyItems))}</p>
              ) : (
                <ul className="m-0 list-none space-y-1 p-0 text-sm">
                  {view.otherCurrencies.map((o) => (
                    <li key={o.currency} className="flex flex-wrap gap-x-3">
                      <span className="tc-mono">{o.currency}</span>
                      {([
                        [copy.otherReceivable, o.receivableCents],
                        [copy.otherPayable, o.payableCents],
                        [copy.otherRecurring, o.recurringPayableCents],
                        [copy.otherTax, o.taxPayableCents],
                      ] as [string, number][]).filter(([, cents]) => cents > 0).map(([label, cents]) => (
                        <span key={label}>{label}: <span className="tc-mono">{money(cents, o.currency)}</span></span>
                      ))}
                      <span className="text-muted-foreground">({copy.otherCount.replace("{n}", String(o.count))})</span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="m-0 text-xs text-muted-foreground">{copy.otherCurrencyNote}</p>
            </div>
          )}
          {view.otherCurrencyBalances.length > 0 && (
            <div className="space-y-1">
              <p className="m-0 text-sm font-semibold">{copy.otherBalances}</p>
              <ul className="m-0 list-none space-y-0.5 p-0 text-sm">
                {view.otherCurrencyBalances.map((o) => (
                  <li key={o.currency}>
                    <span className="tc-mono">{money(o.balanceCents, o.currency)}</span> · {formatDay(o.asOf, locale)}
                    <BalanceAge asOf={o.asOf} anchor={query.data?.anchor_date ?? ""} staleAfterDays={query.data?.opening_cash?.stale_after_days} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      )}
    </Section>
  );
}
