"use client";

import { Group } from "@/components/bu-hafta/MoneySections";
import { Section } from "@/components/bu-hafta/Section";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";
import { obligationsNext14 } from "@/lib/bu-hafta";

/** The tax calendar, cheques and notes, recurring payments and the second week's invoices of the next 14 days, in the radar's currency. */
export function ObligationsSection() {
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  const { query, fmt, locale } = useBuHaftaRadar();
  const groups = query.data ? obligationsNext14(query.data) : null;
  const titles = { tax: copy.groupTax, cheque: copy.groupCheque, recurring: copy.groupRecurring, invoicesWeek2: copy.groupInvoicesWeek2 };
  return (
    <Section title={copy.obligationsTitle} query={query} empty={groups && groups.length === 0 ? copy.obligationsEmpty : null}>
      {groups && (
        <div className="space-y-3">
          <p className="m-0 text-xs text-muted-foreground">{copy.obligationsNote}</p>
          {groups.map((g) => (
            <Group key={g.id} title={titles[g.id]} rows={g.rows} totalCents={g.totalCents} fmt={fmt} locale={locale} showDue />
          ))}
        </div>
      )}
    </Section>
  );
}
