"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { Card } from "@/components/ui/card";
import { ChangeRecords, fill } from "@/components/bu-hafta/change/ChangeRecords";
import { useI18n } from "@/hooks/useI18n";
import type {
  BalanceRow,
  ChangeBlock,
  ChangeOrigin,
  ChangeTotal,
  DecisionChanges,
  NewData,
} from "@/lib/api/weekly-change";
import { formatAmountText } from "@/lib/format-amount";
import { formatDate } from "@/lib/format-date";
import { ORIGIN_ORDER, signOf } from "@/lib/weekly-change";

type Props = Readonly<{ locale: string }>;

/** Each currency on its own, side by side: never added together. */
export function amountsText(totals: ChangeTotal[], locale: string): string {
  return totals.map((x) => formatAmountText(x.amount_cents / 100, x.currency, locale)).join(", ") || "—";
}

function RowCard({ title, testId, children }: Readonly<{ title: string; testId: string; children: ReactNode }>) {
  return (
    <Card className="space-y-2 p-4" data-testid={testId}>
      <h3 className="m-0 text-base font-medium">{title}</h3>
      {children}
    </Card>
  );
}

function Line({ children }: Readonly<{ children: ReactNode }>) {
  return <p className="m-0 text-sm">{children}</p>;
}

function Note({ children }: Readonly<{ children: ReactNode }>) {
  return <p className="m-0 text-xs text-muted-foreground">{children}</p>;
}

/** How many of a block's records are which kind of news; only the kinds that occur are said, and none when no record says. */
function OriginCounts({ block }: Readonly<{ block: ChangeBlock }>) {
  const { t } = useI18n();
  const copy = t.degisim;
  const templates: Record<ChangeOrigin, string> = {
    world: copy.originCountWorld,
    new_data: copy.originCountNewData,
    undetermined: copy.originCountUndetermined,
  };
  const parts = ORIGIN_ORDER.filter((o) => block.origins[o] > 0).map((o) => fill(templates[o], { n: block.origins[o] }));
  if (parts.length === 0) return null;
  return <Note>{parts.join("; ")}</Note>;
}

export function BalanceCard({ row, locale }: Props & Readonly<{ row: BalanceRow }>) {
  const { t } = useI18n();
  const copy = t.degisim;
  const side = (value: BalanceRow["then"], template: string, missing: string) =>
    value
      ? fill(template, { amount: formatAmountText(value.balance_cents / 100, row.currency, locale), date: formatDate(value.as_of, locale) })
      : missing;
  return (
    <RowCard title={fill(copy.balanceTitle, { currency: row.currency })} testId={`change-balance-${row.currency}`}>
      <Line>{side(row.then, copy.balanceThen, copy.missingThen)}</Line>
      <Line>{side(row.now, copy.balanceNow, copy.missingNow)}</Line>
      {row.diff_cents !== null && (
        <Line>
          {fill(copy.balanceDiff, { amount: `${signOf(row.diff_cents)}${formatAmountText(Math.abs(row.diff_cents) / 100, row.currency, locale)}` })}
        </Line>
      )}
      {row.origin === "new_data" && <Line>{copy.balanceFromStatement}</Line>}
      {row.origin === "undetermined" && <Line>{copy.balanceUndetermined}</Line>}
      {row.stale && <Line>{fill(copy.balanceStale, { n: row.age_days ?? 0 })}</Line>}
      <ChangeRecords
        records={row.statements.map((s) => ({ id: s.id, label: s.label, amount_cents: s.balance_cents, currency: row.currency, on: s.as_of, path: row.path }))}
        more={0}
        locale={locale}
        href={row.path}
      />
    </RowCard>
  );
}

/** A row that is one block of records: collected, paid, entered. `summary` is the sentence with the count and amounts. */
export function BlockCard({
  title,
  testId,
  summary,
  block,
  locale,
  href,
  children,
}: Props & Readonly<{ title: string; testId: string; summary: string; block: ChangeBlock; href?: string; children?: ReactNode }>) {
  return (
    <RowCard title={title} testId={testId}>
      <Line>{summary}</Line>
      {children}
      <OriginCounts block={block} />
      <ChangeRecords records={block.records} more={block.more} locale={locale} href={href} />
    </RowCard>
  );
}

export function OverdueCard({ receivables, payables, locale }: Props & Readonly<{ receivables: ChangeBlock; payables: ChangeBlock }>) {
  const { t } = useI18n();
  const copy = t.degisim;
  return (
    <RowCard title={copy.overdueTitle} testId="change-overdue">
      <Line>{fill(copy.overdueReceivables, { count: receivables.count, amount: amountsText(receivables.totals, locale) })}</Line>
      <Line>{fill(copy.overduePayables, { count: payables.count, amount: amountsText(payables.totals, locale) })}</Line>
      <OriginCounts block={receivables} />
      <ChangeRecords records={receivables.records} more={receivables.more} locale={locale} />
      <ChangeRecords records={payables.records} more={payables.more} locale={locale} />
    </RowCard>
  );
}

export function PromisesCard({ groups, locale }: Props & Readonly<{ groups: { kept: ChangeBlock; passed: ChangeBlock; new: ChangeBlock } }>) {
  const { t } = useI18n();
  const copy = t.degisim;
  const lines: [string, ChangeBlock][] = [
    [fill(copy.promisesKept, { count: groups.kept.count }), groups.kept],
    [fill(copy.promisesPassed, { count: groups.passed.count }), groups.passed],
    [fill(copy.promisesNew, { count: groups.new.count }), groups.new],
  ];
  return (
    <RowCard title={copy.promisesTitle} testId="change-promises">
      <Note>{copy.promisesNote}</Note>
      {lines.map(([text, block]) => (
        <div key={text} className="space-y-1">
          <Line>{text}</Line>
          <ChangeRecords records={block.records} more={block.more} locale={locale} />
        </div>
      ))}
    </RowCard>
  );
}

export function NewDataCard({ data, locale }: Props & Readonly<{ data: NewData }>) {
  const { t } = useI18n();
  const copy = t.degisim;
  return (
    <RowCard title={copy.newDataTitle} testId="change-new-data">
      <Line>{fill(copy.newDataFiles, { n: data.files.count })}</Line>
      <Line>{fill(copy.newDataRows, { n: data.rows_added })}</Line>
      <Line>
        {fill(copy.newDataWaiting, { n: data.waiting.now, fresh: data.waiting.new_since })}
        {data.waiting.now > 0 && (
          <>
            {" "}
            <Link href={data.waiting.path} className="font-medium text-primary underline-offset-4 hover:underline">{copy.newDataWaitingLink}</Link>
          </>
        )}
      </Line>
      <Note>{copy.newDataNote}</Note>
      <ChangeRecords records={data.files.records} more={data.files.more} locale={locale} href="/upload" />
    </RowCard>
  );
}

export function DecisionsCard({ data, locale }: Props & Readonly<{ data: Extract<DecisionChanges, { restricted: false }> }>) {
  const { t } = useI18n();
  const copy = t.degisim;
  const records = data.records.map((d) => ({ id: d.id, label: d.label, on: d.decided_at.slice(0, 10), path: d.path }));
  return (
    <RowCard title={copy.decisionsTitle} testId="change-decisions">
      <Line>{fill(copy.decisionsSummary, { n: data.count })}</Line>
      <Note>{data.by_kind.map((k) => `${k.label}: ${k.count}`).join("; ")}</Note>
      <ChangeRecords records={records} more={data.more} locale={locale} href={data.path} linkLabel={copy.decisionsLink} />
    </RowCard>
  );
}
