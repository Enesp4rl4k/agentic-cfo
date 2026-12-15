"use client";

import { useSession } from "next-auth/react";
import { Card } from "@/components/ui/card";
import { Section } from "@/components/bu-hafta/Section";
import {
  BalanceCard,
  BlockCard,
  DecisionsCard,
  NewDataCard,
  OverdueCard,
  PromisesCard,
  amountsText,
} from "@/components/bu-hafta/change/ChangeRows";
import { fill } from "@/components/bu-hafta/change/ChangeRecords";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { useWeeklyChange } from "@/hooks/useWeeklyChange";
import type { ChangeBlock, WeeklyChangeRows } from "@/lib/api/weekly-change";
import { formatDate } from "@/lib/format-date";
import { isReadOnlyViewer } from "@/lib/roles";
import { visibleRows } from "@/lib/weekly-change";

type RowsProps = Readonly<{ rows: WeeklyChangeRows; locale: string }>;

const summarise = (template: string, block: ChangeBlock, locale: string) =>
  fill(template, { count: block.count, amount: amountsText(block.totals, locale) });

/** Rows come in the order the owner reads the week: cash, what came in, what fell due, promises, what went out, data, decisions. */
function CashRows({ rows, locale }: RowsProps) {
  const { t } = useI18n();
  const copy = t.degisim;
  const { collected } = rows;
  const promised = typeof collected.with_promise === "number" ? collected.with_promise : 0;
  return (
    <>
      {rows.balances.rows.map((row) => <BalanceCard key={row.currency} row={row} locale={locale} />)}
      {!collected.is_empty && (
        <BlockCard testId="change-collected" title={copy.collectedTitle} block={collected} locale={locale} summary={summarise(copy.collectedSummary, collected, locale)}>
          {promised > 0 && <p className="m-0 text-sm">{fill(copy.withPromise, { n: promised })}</p>}
        </BlockCard>
      )}
    </>
  );
}

function DueRows({ rows, locale }: RowsProps) {
  const show = visibleRows(rows);
  return (
    <>
      {show.overdue && <OverdueCard receivables={rows.overdue_receivables} payables={rows.overdue_payables} locale={locale} />}
      {show.promises && <PromisesCard groups={show.promises} locale={locale} />}
    </>
  );
}

function PaymentRows({ rows, locale }: RowsProps) {
  const { t } = useI18n();
  const copy = t.degisim;
  const { payables_paid: paid, entered_window: entered } = rows;
  return (
    <>
      {!paid.is_empty && <BlockCard testId="change-paid" title={copy.paidTitle} block={paid} locale={locale} summary={summarise(copy.paidSummary, paid, locale)} />}
      {!entered.is_empty && (
        <BlockCard testId="change-entered" title={copy.enteredTitle} block={entered} locale={locale} href="/nakit-radari" summary={summarise(copy.enteredSummary, entered, locale)} />
      )}
    </>
  );
}

function DataRows({ rows, locale }: RowsProps) {
  const show = visibleRows(rows);
  return (
    <>
      {show.newData && <NewDataCard data={rows.new_data} locale={locale} />}
      {show.decisions && !rows.decisions.restricted && <DecisionsCard data={rows.decisions} locale={locale} />}
    </>
  );
}

function Rows({ rows, locale }: RowsProps) {
  const { t } = useI18n();
  const show = visibleRows(rows);
  const anything = Object.values(show).some(Boolean);
  if (!anything) return <Card className="p-4"><p className="m-0 text-sm text-muted-foreground">{t.degisim.nothingListed}</p></Card>;
  return (
    <div className="space-y-3">
      <CashRows rows={rows} locale={locale} />
      <DueRows rows={rows} locale={locale} />
      <PaymentRows rows={rows} locale={locale} />
      <DataRows rows={rows} locale={locale} />
    </div>
  );
}

/**
 * "Geçen haftadan bu yana ne değişti": this week's picture beside the one the owner was last shown. Neutral on
 * purpose: no verdict, no colour for better or worse. Each row says whether a difference is the world moving or only
 * new data, and says "ayırt edilemiyor" where the records cannot tell. With no picture of last week it says that
 * and shows nothing else.
 */
export function WeeklyChangeSection() {
  const { t } = useI18n();
  const copy = t.degisim;
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  const { data: session } = useSession();
  const readOnly = isReadOnlyViewer(session?.user?.role); // the route is closed to a read-only member: nothing is asked, nothing drawn
  const query = useWeeklyChange(!readOnly);
  const data = query.data;
  const previous = data?.previous;
  const empty = previous && !previous.available ? copy.noPrevious : null;
  if (readOnly) return null;
  return (
    <div id="degisim" className="scroll-mt-24">
      <Section title={copy.title} query={query} empty={empty} failedText={copy.failed}>
        {data?.rows && previous?.available && (
          <div className="space-y-3">
            <p className="m-0 text-sm text-muted-foreground">{copy.subtitle}</p>
            <p className="m-0 text-sm">{fill(copy.compared, { date: formatDate(previous.anchor_date, locale), days: previous.days_apart })}</p>
            <Rows rows={data.rows} locale={locale} />
          </div>
        )}
      </Section>
    </div>
  );
}
