"use client";

import type { ReactNode } from "react";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import { moneyList } from "@/components/musteri/format";
import type { Money } from "@/lib/api/customers";

/** One titled block of the card. The title is a heading so a screen reader can jump between blocks. */
export function CardSection({ title, note, testId, children }: Readonly<{ title: string; note?: string; testId: string; children: ReactNode }>) {
  return (
    <section className="space-y-2" data-testid={testId}>
      <h2 className="tc-display m-0 text-[24px] leading-tight">{title}</h2>
      {note && <p className="m-0 text-xs text-muted-foreground">{note}</p>}
      <Card className="space-y-2 p-4">{children}</Card>
    </section>
  );
}

/** Totals per currency, one line each; they are never added together (the note says so). */
export function TotalsLines({ totals, locale }: Readonly<{ totals: Money[]; locale: string }>) {
  const { t } = useI18n();
  const lines = moneyList(totals, locale);
  return (
    <div className="space-y-0.5 border-t border-border pt-2" data-testid="totals">
      <ul className="m-0 list-none p-0">
        {totals.map((row, n) => (
          <li key={row.currency} className="tc-mono text-sm">
            {t.customers.totalLine.replace("{amount}", lines[n] ?? "").replace("{n}", String(row.count))}
          </li>
        ))}
      </ul>
      {totals.length > 1 && <p className="m-0 text-xs text-muted-foreground">{t.customers.totalsNote}</p>}
    </div>
  );
}

export function EmptyLine({ children }: Readonly<{ children: ReactNode }>) {
  return <p className="m-0 text-sm text-muted-foreground">{children}</p>;
}
