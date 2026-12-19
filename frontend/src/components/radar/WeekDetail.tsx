"use client";

import { formatDateRange } from "@/lib/format-date";
import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import type { RadarItem, RadarWeek } from "@/lib/api/ledger";
import { BasisTag, hasUnverifiedTax, TaxRulesNote } from "@/components/radar/basis";

type Copy = ReturnType<typeof useI18n>["t"]["cashRadar"];

function Group({ label, items, copy, fmt, locale }: { label: string; items: RadarItem[]; copy: Copy; fmt: (v: number) => string; locale: string }) {
  if (items.length === 0) return null;
  const total = items.reduce((sum, item) => sum + item.amount_cents, 0);
  return (
    <div className="flex flex-col text-[13.5px]">
      <span className="pb-1 text-xs text-muted-foreground">
        {label} · <span className="tc-mono">{fmt(total / 100)}</span>
      </span>
      <ul>
        {[...items]
          .sort((a, b) => b.amount_cents - a.amount_cents)
          .map((item) => (
            <li key={item.id} className="flex justify-between gap-3 border-t border-border py-1.5">
              <span>
                {item.counterparty || item.description || copy.weekDetailItem}
                {item.is_overdue && <span className="text-muted-foreground"> · {copy.weekDetailLate}</span>}
                <BasisTag item={item} copy={copy} fmt={fmt} locale={locale} />
                {item.sources && item.sources.length > 1 && (
                  <span className="block text-xs text-muted-foreground" data-testid="merged-sources">
                    {copy.sourcesLabel.replace("{sources}", item.sources.join(" + "))}
                  </span>
                )}
                {item.duplicate_note && (
                  <span className="block text-xs font-medium" role="note" data-testid="possible-duplicate">
                    {item.duplicate_note}
                  </span>
                )}
              </span>
              <span className="tc-mono shrink-0">{fmt(item.amount_cents / 100)}</span>
            </li>
          ))}
      </ul>
    </div>
  );
}

/** What the chosen week is made of, item by item, with the way to the source documents. */
export function WeekDetail({ week, copy, fmt, locale }: { week: RadarWeek; copy: Copy; fmt: (v: number) => string; locale: string }) {
  const empty = week.payables.length === 0 && week.receivables.length === 0;
  // Cheques and notes a person entered are listed apart: they are not bank-proven money and count only if collected.
  const isCheque = (i: RadarItem) => i.instrument === "cheque" || i.instrument === "promissory_note";
  const rest = (items: RadarItem[]) => items.filter((i) => !isCheque(i));
  const cheques = (items: RadarItem[]) => items.filter(isCheque);
  return (
    <section
      aria-label={copy.weekDetailTitle}
      className="flex flex-col gap-3 self-start rounded-xl border-[1.5px] bg-card p-5"
      style={{ borderColor: "var(--tc-ember)" }}
    >
      <span className="tc-eyebrow font-semibold" style={{ color: "var(--tc-ember-text)" }}>
        {copy.weekDetailEyebrow
          .replace("{week}", String(week.week))
          .replace("{start} – {end}", formatDateRange(week.start_date, week.end_date, locale))}
      </span>
      <h2 className="tc-display m-0 text-[26px] leading-[1.1]">{copy.weekDetailTitle}</h2>
      {empty ? (
        <p className="text-sm text-muted-foreground">{copy.weekDetailEmpty}</p>
      ) : (
        <>
          <Group label={copy.weekDetailPayments} items={rest(week.payables)} copy={copy} fmt={fmt} locale={locale} />
          <Group label={copy.weekDetailChequeOut} items={cheques(week.payables)} copy={copy} fmt={fmt} locale={locale} />
          <Group label={copy.weekDetailCollections} items={rest(week.receivables)} copy={copy} fmt={fmt} locale={locale} />
          <Group label={copy.weekDetailChequeIn} items={cheques(week.receivables)} copy={copy} fmt={fmt} locale={locale} />
          {hasUnverifiedTax(week.payables) && <TaxRulesNote copy={copy} />}
        </>
      )}
      <Link href="/baglan" className="inline-flex min-h-[44px] items-center text-sm font-medium underline-offset-4 hover:underline" style={{ color: "var(--tc-ember-text)" }}>
        {copy.openSources}
      </Link>
    </section>
  );
}
