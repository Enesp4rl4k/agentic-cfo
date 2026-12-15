"use client";

import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import { CardSection, EmptyLine } from "@/components/musteri/CardParts";
import { fill, formatMoney } from "@/components/musteri/format";
import { formatDate } from "@/lib/format-date";
import { kindLabel, outcomeLabel } from "@/lib/decision-history";
import type { CustomerCard, DecisionRow, PromiseRow, ReminderPrepared } from "@/lib/api/customers";

type Section = Readonly<{ card: CustomerCard; locale: string }>;

function PromiseLine({ row, locale }: Readonly<{ row: PromiseRow; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const states = copy.promiseState as Record<string, string | undefined>;
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 border-t border-border py-2 first:border-t-0" data-testid="promise-row">
      <span className="min-w-0 break-words text-sm">
        {fill(copy.promiseLine, { date: formatDate(row.promised_on, locale), on: formatDate(row.recorded_on, locale) })}
        <span className="block text-xs text-muted-foreground">
          {row.document_no ? fill(copy.document, { no: row.document_no }) : copy.noDocument} · {states[row.state] ?? row.state}
          {row.matched_on && <> · {fill(copy.promiseMatched, { date: formatDate(row.matched_on, locale) })}</>}
          {row.recorded_by && <> · {fill(copy.promiseBy, { name: row.recorded_by })}</>}
          {row.changed_times > 0 && <> · {fill(copy.promiseChanged, { n: row.changed_times })}</>}
        </span>
        {row.counterparty && <span className="block break-words text-xs text-muted-foreground">{fill(copy.writtenAs, { name: row.counterparty })}</span>}
      </span>
      <span className="tc-mono shrink-0 text-sm">{formatMoney(row.amount_cents, row.currency, locale)}</span>
    </li>
  );
}

/** Promises the owner wrote down (PR #253): given, paid by the promised day, paid after it, passed and still open. */
export function PromisesSection({ card, locale }: Section) {
  const { t } = useI18n();
  const copy = t.customers;
  const p = card.promises;
  return (
    <CardSection title={copy.sectionPromises} note={copy.promisesNote} testId="card-promises">
      {p.given === 0 ? (
        <EmptyLine>{copy.promisesNone}</EmptyLine>
      ) : (
        <>
          <p className="m-0 text-sm font-medium" data-testid="promises-summary">
            {fill(copy.promisesSummary, { given: p.given, kept: p.kept, paidAfter: p.paid_after, passed: p.passed, upcoming: p.upcoming })}
          </p>
          <ul className="m-0 list-none p-0">{p.rows.map((row) => <PromiseLine key={row.open_item_id} row={row} locale={locale} />)}</ul>
        </>
      )}
      {p.chased_without_promise > 0 && <EmptyLine>{fill(copy.promiseWithoutDay, { n: p.chased_without_promise })}</EmptyLine>}
    </CardSection>
  );
}

function ReminderLine({ row, locale }: Readonly<{ row: ReminderPrepared; locale: string }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  return (
    <li className="break-words text-xs" data-testid="reminder-row">
      {t.customers.reminderLine
        .replace("{date}", formatDate(row.on, locale))
        .replace("{tone}", copy.tones[row.tone])
        .replace("{n}", String(row.item_count))
        .replace("{action}", copy.actions[row.action])}
      {row.by && <> · {row.by}</>}
    </li>
  );
}

/** The drafts the owner prepared (PR #262), in words that never say "sent". */
export function RemindersSection({ card, locale }: Section) {
  const { t } = useI18n();
  const copy = t.customers;
  return (
    <CardSection title={copy.sectionReminders} note={copy.remindersNote} testId="card-reminders">
      {card.reminders.length === 0 ? (
        <EmptyLine>{copy.remindersEmpty}</EmptyLine>
      ) : (
        <ul className="m-0 list-none space-y-0.5 p-0">{card.reminders.map((row) => <ReminderLine key={row.id} row={row} locale={locale} />)}</ul>
      )}
    </CardSection>
  );
}

function DecisionLine({ row, locale }: Readonly<{ row: DecisionRow; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const log = t.decisionLog;
  return (
    <li className="break-words text-xs" data-testid="decision-row">
      {fill(copy.decisionLine, { date: formatDate(row.on, locale), kind: kindLabel(log, row.kind), outcome: outcomeLabel(log, row.outcome) })}
      {row.document_no && <> · {fill(copy.decisionDocument, { no: row.document_no })}</>}
      {row.by && <> · {row.by}</>}
    </li>
  );
}

/** The decisions on record about this customer's receivables (PR #255), read from the same decision record. */
export function DecisionsSection({ card, locale }: Section) {
  const { t } = useI18n();
  const copy = t.customers;
  return (
    <CardSection title={copy.sectionDecisions} note={copy.decisionsNote} testId="card-decisions">
      {card.decisions.length === 0 ? (
        <EmptyLine>{copy.decisionsEmpty}</EmptyLine>
      ) : (
        <ul className="m-0 list-none space-y-0.5 p-0">{card.decisions.map((row) => <DecisionLine key={row.id} row={row} locale={locale} />)}</ul>
      )}
      <Link href="/kararlar" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">{copy.decisionsLink}</Link>
    </CardSection>
  );
}
