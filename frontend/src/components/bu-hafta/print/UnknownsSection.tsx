"use client";

import { Card } from "@/components/ui/card";
import { Section } from "@/components/bu-hafta/Section";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";
import { formatDate, proseDates } from "@/lib/format-date";
import { awaitingLines, staleAccounts } from "@/lib/print-unknowns";

/**
 * "Bu özette olmayanlar ve bilinmeyenler": always on the paper, so that it is never read as complete. The rows and
 * documents that wait for an answer and the accounts whose statement is old, in the radar's own words and dates.
 */
export function UnknownsSection() {
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  const { query, locale } = useBuHaftaRadar();
  const lines = query.data ? awaitingLines(query.data) : [];
  const stale = query.data ? staleAccounts(query.data) : [];
  return (
    <Section title={copy.unknownsTitle} query={query}>
      <Card className="space-y-2 p-4">
        <p className="m-0 text-sm font-medium">{copy.unknownsLead}</p>
        <ul className="m-0 list-inside list-disc space-y-1 text-sm">
          {query.data?.ledger_update === "guncelleniyor" && <li>{copy.ledgerUpdating}</li>}
          {lines.map((line) => <li key={line}>{proseDates(line, locale)}</li>)}
          {stale.map((a) => (
            <li key={a.key}>
              {copy.staleAccount.replace("{account}", a.name ?? copy.accountUnnamed).replace("{date}", formatDate(a.asOf, locale)).replace("{days}", String(a.days))}
            </li>
          ))}
        </ul>
      </Card>
    </Section>
  );
}
