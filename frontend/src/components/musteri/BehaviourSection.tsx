"use client";

import { useI18n } from "@/hooks/useI18n";
import { CardSection } from "@/components/musteri/CardParts";
import { fill } from "@/components/musteri/format";
import { formatDate } from "@/lib/format-date";
import type { Behaviour } from "@/lib/api/customers";

function Facts({ b, locale }: Readonly<{ b: Behaviour; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
  if (!b.enough) {
    return <p className="m-0 text-sm font-medium" data-testid="behaviour-too-few">{fill(copy.behaviourTooFew, { n: b.measured, months: b.months, min: b.min_closed })}</p>;
  }
  const tail = b.late
    ? fill(copy.behaviourMedian, { median: number.format(b.median_delay_days ?? 0), longest: number.format(b.longest_delay_days ?? 0) })
    : copy.behaviourNoLate;
  return (
    <p className="m-0 text-sm font-medium" data-testid="behaviour-facts">
      {fill(copy.behaviourFacts, { n: b.measured, months: b.months, onTime: b.on_time ?? 0, late: b.late ?? 0 })} {tail}
    </p>
  );
}

/**
 * Payment behaviour as counted facts: how many closed receivables were paid on time or late, over a stated period and
 * a stated payment day, with the sample size always shown. No colour, no verdict, no ranking; too few records say so.
 */
export function BehaviourSection({ b, locale }: Readonly<{ b: Behaviour; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  return (
    <CardSection title={copy.sectionBehaviour} testId="card-behaviour">
      <Facts b={b} locale={locale} />
      <p className="m-0 text-xs text-muted-foreground">{fill(copy.behaviourSample, { n: b.measured })}</p>
      <p className="m-0 text-xs text-muted-foreground">
        {fill(copy.behaviourPeriod, { start: formatDate(b.period_start, locale), end: formatDate(b.period_end, locale), months: b.months })}
      </p>
      <p className="m-0 text-xs text-muted-foreground">{copy.behaviourDate}</p>
      {b.not_measured_no_due_date > 0 && <p className="m-0 text-xs text-muted-foreground">{fill(copy.behaviourNoDue, { n: b.not_measured_no_due_date })}</p>}
      {b.closed_without_match > 0 && <p className="m-0 text-xs text-muted-foreground">{fill(copy.behaviourNoMatch, { n: b.closed_without_match })}</p>}
      <p className="m-0 text-xs text-muted-foreground">{copy.behaviourCaveat}</p>
    </CardSection>
  );
}
