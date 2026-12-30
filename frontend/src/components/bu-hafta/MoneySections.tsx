"use client";

import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card } from "@/components/ui/card";
import { ChaseMark, CHASES_KEY } from "@/components/bu-hafta/ChaseMark";
import { CustomerDelayLine } from "@/components/bu-hafta/PromiseLines";
import { ReminderButton } from "@/components/bu-hafta/ReminderButton";
import { HeldInvoicesNote } from "@/components/radar/HeldInvoicesNote";
import { ItemList } from "@/components/bu-hafta/ItemList";
import { Section } from "@/components/bu-hafta/Section";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useCan } from "@/hooks/useCan";
import { useI18n } from "@/hooks/useI18n";
import { getReceivableChases } from "@/lib/api/receivable-chase";
import { delayFor, promisePassedFirst } from "@/lib/receivable-promise";
import { payablesThisWeek, receivablesAgeing, receivablesThisWeek, scopeReceivables, type AgeingBucket, type ItemRow, type ReceivablesPart } from "@/lib/bu-hafta";

export function Group({ title, rows, totalCents, fmt, locale, children, showDue, extra, customerLinks }: Readonly<{
  title: string;
  rows: ItemRow[];
  totalCents: number;
  fmt: (value: number) => string;
  locale: string;
  children?: ReactNode;
  showDue?: boolean;
  extra?: (row: ItemRow) => ReactNode;
  customerLinks?: boolean;
}>) {
  const { t } = useI18n();
  // An estimated amount is said as one in the total too: all of it, or how much of it. An invoice placed by the customer's
  // average delay has an estimated day, not an estimated amount: its own line says so, the total does not.
  const estimated = rows.reduce((s, r) => s + (r.item.basis === "estimated" && r.item.basis_reason !== "customer_average_delay" ? r.amountCents : 0), 0);
  const whole = estimated > 0 && estimated === totalCents;
  return (
    <Card className="space-y-1 p-4">
      <p className="m-0 flex items-baseline justify-between gap-3 text-xs font-medium text-muted-foreground">
        <span>{title}</span>
        <span className="tc-mono text-sm text-foreground" data-testid="group-total">
          {whole && `${t.cashRadar.tagEstimated} · `}
          {fmt(totalCents / 100)}
          {!whole && estimated > 0 && ` (${t.buHafta.partlyEstimated.replace("{amount}", fmt(estimated / 100))})`}
        </span>
      </p>
      {children}
      <ItemList rows={rows} fmt={fmt} locale={locale} showDue={showDue} extra={extra} customerLinks={customerLinks} />
    </Card>
  );
}

/**
 * Week 1's payables as the radar holds them: the ones that really fall due this week, and apart from them the ones whose
 * day has already passed (the radar places those in week 1 because nothing says when they will be paid; they are not
 * "this week's" and are not presented as such). The way to propose a new date is the payment calendar.
 */
export function PayablesSection() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const { query, fmt, locale } = useBuHaftaRadar();
  const canPropose = useCan("propose").allowed; // proposing a date is a company decision: not offered to a read-only member
  const view = query.data ? payablesThisWeek(query.data) : null;
  const late = view ? view.rows.filter((r) => r.overdue) : [];
  const due = view ? view.rows.filter((r) => !r.overdue) : [];
  const total = (rows: ItemRow[]) => rows.reduce((s, r) => s + r.amountCents, 0);
  return (
    <Section title={copy.payablesTitle} link={canPropose ? { href: "/takvim", label: copy.proposeDate } : undefined} query={query} empty={view && view.rows.length === 0 ? copy.payablesEmpty : null}>
      {view && (
        <div className="space-y-3">
          {due.length > 0 && <Group title={copy.payablesDue} rows={due} totalCents={total(due)} fmt={fmt} locale={locale} />}
          {late.length > 0 && (
            <Group title={copy.payablesLate} rows={late} totalCents={total(late)} fmt={fmt} locale={locale} showDue>
              <p className="m-0 text-xs text-muted-foreground">{copy.payablesLateNote}</p>
            </Group>
          )}
        </div>
      )}
    </Section>
  );
}

/** Week 1's receivables, and the overdue ones grouped by how late they are. The owner may mark one as chased; that moves no figure. */
export function ReceivablesSection({ part = "all", title }: Readonly<{ part?: ReceivablesPart; title?: string }>) {
  const { t } = useI18n();
  const copy = t.buHafta;
  const { query, fmt, locale } = useBuHaftaRadar();
  const chases = useQuery({ queryKey: CHASES_KEY, queryFn: getReceivableChases });
  const scoped = query.data ? scopeReceivables(query.data, part) : null; // the print view asks for one half at a time
  const view = scoped ? receivablesThisWeek(scoped) : null;
  const ageing = scoped ? receivablesAgeing(scoped) : null;
  const held = query.data?.held_open_invoices ?? null; // uploaded, waiting for their direction: not "no open invoices"
  const none = view && ageing && view.weekRows.length === 0 && !ageing.hasAny && !held;
  const overdueScope = part === "week" ? null : (query.data?.inflow_scope?.overdue_line ?? null);
  const bucketTitle = { late1to30: copy.ageing1, late31to60: copy.ageing2, lateOver60: copy.ageing3 };
  const countText = (b: AgeingBucket) => (b.count === 1 ? copy.ageingCountOne : copy.ageingCount.replace("{n}", String(b.count)));
  const anchor = query.data?.anchor_date ?? "";
  const [passedFirst, setPassedFirst] = useState(false);
  const marks = chases.data?.marks ?? [];
  const sorted = (rows: ItemRow[]) => (passedFirst ? promisePassedFirst(rows, marks, anchor) : rows);
  const chaseMark = (row: ItemRow) => (
    <>
      <ChaseMark itemId={row.id} chases={chases} locale={locale} anchor={anchor} />
      <CustomerDelayLine delay={delayFor(chases.data?.customer_delays, row.who)} />
      {chases.data?.can_mark && <ReminderButton itemId={row.id} name={row.who} />}
    </>
  );
  return (
    <Section title={title ?? copy.receivablesTitle} query={query} empty={none ? copy.receivablesEmpty : null}>
      {view && ageing && (
        <div className="space-y-3">
          {chases.isError && <p role="alert" className="m-0 text-xs text-destructive">{copy.chasesFailed}</p>}
          <HeldInvoicesNote held={held} />
          {overdueScope && <p className="m-0 text-xs text-muted-foreground" data-testid="overdue-scope">{overdueScope}</p>}
          {ageing.buckets.some((b) => b.count > 0) && (
            <p className="m-0 text-xs text-muted-foreground" data-testid="overdue-order-rule">{copy.overdueOrderRule}</p>
          )}
          {ageing.hasAny && marks.some((m) => m.promised_on) && (
            <button
              type="button"
              aria-pressed={passedFirst}
              onClick={() => setPassedFirst((v) => !v)}
              className="inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-accent aria-pressed:bg-accent"
            >
              {copy.sortPromisePassed}
            </button>
          )}
          {ageing.buckets.filter((b) => b.count > 0).map((b) => (
            <Group key={b.id} title={`${bucketTitle[b.id]} · ${countText(b)}`} rows={sorted(b.rows)} totalCents={b.totalCents} fmt={fmt} locale={locale} showDue extra={chaseMark} customerLinks />
          ))}
          {(ageing.unknownDueRows.length > 0 || ageing.undatedTotalCents > 0) && (
            <Group title={copy.ageingUnknown} rows={sorted(ageing.unknownDueRows)} totalCents={ageing.unknownDueTotalCents} fmt={fmt} locale={locale} extra={chaseMark} customerLinks>
              <p className="m-0 text-xs text-muted-foreground">{copy.ageingUnknownNote}</p>
            </Group>
          )}
          {view.weekRows.length > 0 && (
            <Group title={copy.receivablesWeek} rows={view.weekRows} totalCents={view.weekTotalCents} fmt={fmt} locale={locale} customerLinks />
          )}
        </div>
      )}
    </Section>
  );
}
