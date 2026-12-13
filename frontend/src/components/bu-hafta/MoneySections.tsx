"use client";

import type { ReactNode } from "react";
import { Card } from "@/components/ui/card";
import { ItemList } from "@/components/bu-hafta/ItemList";
import { Section } from "@/components/bu-hafta/Section";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";
import { payablesThisWeek, receivablesThisWeek, type ItemRow } from "@/lib/bu-hafta";

function Group({ title, rows, totalCents, fmt, locale, children }: Readonly<{
  title: string;
  rows: ItemRow[];
  totalCents: number;
  fmt: (value: number) => string;
  locale: string;
  children?: ReactNode;
}>) {
  return (
    <Card className="space-y-1 p-4">
      <p className="m-0 flex items-baseline justify-between gap-3 text-xs font-medium text-muted-foreground">
        <span>{title}</span>
        <span className="tc-mono text-sm text-foreground">{fmt(totalCents / 100)}</span>
      </p>
      {children}
      <ItemList rows={rows} fmt={fmt} locale={locale} />
    </Card>
  );
}

/** Week 1's payables (overdue ones are inside it already); the way to propose a new date is the payment calendar. */
export function PayablesSection() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const { query, fmt, locale } = useBuHaftaRadar();
  const view = query.data ? payablesThisWeek(query.data) : null;
  return (
    <Section title={copy.payablesTitle} link={{ href: "/takvim", label: copy.proposeDate }} query={query} empty={view && view.rows.length === 0 ? copy.payablesEmpty : null}>
      {view && (
        <Group title={copy.payablesTotal} rows={view.rows} totalCents={view.totalCents} fmt={fmt} locale={locale}>
          {view.overdueCents > 0 && (
            <p className="m-0 text-xs text-muted-foreground">{copy.payablesOverdue.replace("{amount}", fmt(view.overdueCents / 100))}</p>
          )}
        </Group>
      )}
    </Section>
  );
}

/** Week 1's receivables and the overdue ones the radar keeps outside the weeks. Read-only: nothing here marks a chase. */
export function ReceivablesSection() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const { query, fmt, locale } = useBuHaftaRadar();
  const view = query.data ? receivablesThisWeek(query.data) : null;
  const none = view && view.weekRows.length === 0 && view.overdueRows.length === 0;
  return (
    <Section title={copy.receivablesTitle} query={query} empty={none ? copy.receivablesEmpty : null}>
      {view && (
        <div className="space-y-3">
          {view.overdueRows.length > 0 && (
            <Group title={copy.receivablesOverdue} rows={view.overdueRows} totalCents={view.overdueTotalCents} fmt={fmt} locale={locale} />
          )}
          {view.weekRows.length > 0 && (
            <Group title={copy.receivablesWeek} rows={view.weekRows} totalCents={view.weekTotalCents} fmt={fmt} locale={locale} />
          )}
        </div>
      )}
    </Section>
  );
}
