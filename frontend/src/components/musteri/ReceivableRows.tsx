"use client";

import { useI18n } from "@/hooks/useI18n";
import { CardSection, EmptyLine, TotalsLines } from "@/components/musteri/CardParts";
import { fill, formatMoney } from "@/components/musteri/format";
import { formatDate } from "@/lib/format-date";
import type { ClosedRow, CustomerCard, FileRef, OpenRow } from "@/lib/api/customers";

type Section = Readonly<{ card: CustomerCard; locale: string }>;

function Source({ source, locale }: Readonly<{ source: FileRef | null; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  // A row with no recorded file says nothing of its own: the section says it once (`withoutSource`).
  if (!source) return null;
  return (
    <span className="block break-words text-xs text-muted-foreground">
      {fill(copy.source, { file: source.filename, date: formatDate(source.uploaded_on, locale) })}
    </span>
  );
}

/** The note a section carries when some of its rows have no recorded file: once, with how many. */
function withoutSource(rows: readonly { source: FileRef | null }[], base: string | undefined, line: string): string | undefined {
  const n = rows.filter((r) => !r.source).length;
  if (n === 0) return base;
  const said = line.replace("{n}", String(n));
  return base ? `${base} ${said}` : said;
}

function DueText({ row, locale }: Readonly<{ row: OpenRow; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  if (!row.due_date) return <>{copy.noDue}</>;
  let when = copy.dueToday;
  if (row.days_overdue !== null) when = fill(copy.overdueDays, { n: row.days_overdue });
  else if (row.days_remaining) when = fill(copy.remainingDays, { n: row.days_remaining });
  return <>{fill(copy.due, { date: formatDate(row.due_date, locale) })} · {when}</>;
}

function OpenLine({ row, locale }: Readonly<{ row: OpenRow; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 border-t border-border py-2 first:border-t-0" data-testid="open-row">
      <span className="min-w-0 break-words text-sm">
        {row.document_no ? fill(copy.document, { no: row.document_no }) : copy.noDocument}
        <span className="block text-xs text-muted-foreground"><DueText row={row} locale={locale} /> · {fill(copy.issued, { date: formatDate(row.issue_date, locale) })}</span>
        {row.counterparty && <span className="block break-words text-xs text-muted-foreground">{fill(copy.writtenAs, { name: row.counterparty })}</span>}
        {row.paid_cents > 0 && (
          <span className="block text-xs text-muted-foreground">
            {fill(copy.partlyPaid, { total: formatMoney(row.amount_cents, row.currency, locale), paid: formatMoney(row.paid_cents, row.currency, locale) })}
          </span>
        )}
        {row.payment_note && <span className="block break-words text-xs text-muted-foreground">{row.payment_note}</span>}
        <Source source={row.source} locale={locale} />
      </span>
      <span className="tc-mono shrink-0 text-sm">{formatMoney(row.remaining_cents, row.currency, locale)}</span>
    </li>
  );
}

/** "Açık alacaklar": document, due day, days past or left, what is still owed, and the file each came from. */
export function OpenSection({ card, locale }: Section) {
  const { t } = useI18n();
  const copy = t.customers;
  const open = card.open;
  return (
    <CardSection title={copy.sectionOpen} testId="card-open" note={withoutSource(open.rows, open.count > 0 ? copy.sourceNote : undefined, copy.noSourceNote)}>
      {open.count === 0 ? (
        <EmptyLine>{copy.openEmpty}</EmptyLine>
      ) : (
        <>
          <ul className="m-0 list-none p-0">{open.rows.map((row) => <OpenLine key={row.id} row={row} locale={locale} />)}</ul>
          {open.truncated && <EmptyLine>{fill(copy.rowsTruncated, { n: open.rows.length })}</EmptyLine>}
          <TotalsLines totals={open.totals} locale={locale} />
        </>
      )}
    </CardSection>
  );
}

function PaidText({ row, locale }: Readonly<{ row: ClosedRow; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const days = row.delay_days;
  let delay = copy.noDelay;
  if (days !== null) {
    if (days > 0) delay = fill(copy.lateBy, { n: days });
    else delay = days === 0 ? copy.onTimeSame : fill(copy.onTimeBy, { n: -days });
  }
  return <>{fill(copy.paidOn, { date: formatDate(row.paid_on, locale) })} · {delay}</>;
}

function ClosedLine({ row, locale }: Readonly<{ row: ClosedRow; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 border-t border-border py-2 first:border-t-0" data-testid="closed-row">
      <span className="min-w-0 break-words text-sm">
        {row.document_no ? fill(copy.document, { no: row.document_no }) : copy.noDocument}
        <span className="block text-xs text-muted-foreground">
          <PaidText row={row} locale={locale} />
          {row.due_date && <> · {fill(copy.due, { date: formatDate(row.due_date, locale) })}</>}
        </span>
        {row.counterparty && <span className="block break-words text-xs text-muted-foreground">{fill(copy.writtenAs, { name: row.counterparty })}</span>}
        <Source source={row.source} locale={locale} />
        {row.bank && (
          <span className="block break-words text-xs text-muted-foreground">
            {fill(copy.bankLine, { date: formatDate(row.bank.line_date, locale) })}
            {row.bank.filename && <> · {fill(copy.bankFile, { file: row.bank.filename })}</>}
          </span>
        )}
      </span>
      <span className="tc-mono shrink-0 text-sm">{formatMoney(row.amount_cents, row.currency, locale)}</span>
    </li>
  );
}

/** "Son 12 ayda tahsil edilenler": each with its payment day (the last confirmed bank match) and the files behind it. */
export function CollectedSection({ card, locale }: Section) {
  const { t } = useI18n();
  const copy = t.customers;
  const done = card.collected;
  return (
    <CardSection title={copy.sectionCollected} note={withoutSource(done.rows, copy.collectedNote, copy.noSourceNote)} testId="card-collected">
      {done.count === 0 ? (
        <EmptyLine>{copy.collectedEmpty}</EmptyLine>
      ) : (
        <>
          <ul className="m-0 list-none p-0">{done.rows.map((row) => <ClosedLine key={row.id} row={row} locale={locale} />)}</ul>
          {done.truncated && <EmptyLine>{fill(copy.rowsTruncated, { n: done.rows.length })}</EmptyLine>}
          <TotalsLines totals={done.totals} locale={locale} />
        </>
      )}
    </CardSection>
  );
}
