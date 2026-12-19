"use client";

import { Card } from "@/components/ui/card";
import { Section } from "@/components/bu-hafta/Section";
import { formatDay } from "@/components/radar/basis";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";
import type { CekItem } from "@/lib/api/cek-senet";
import { notInRadar, placedDirections, weekFacts } from "@/lib/cek-senet";
import { formatCurrency } from "@/lib/utils";

/**
 * How the cheques we give meet the cash radar, as two facts side by side per week: what the radar projects at the
 * week's end and what falls due on cheques and notes that week. No new forecast and no verdict.
 */
export function CashLink({ items }: Readonly<{ items: CekItem[] }>) {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const { query, locale } = useBuHaftaRadar();
  const radar = query.data;
  const open = items.filter((i) => i.status !== "matched");
  const facts = radar ? weekFacts(items, radar) : [];
  const missing = radar ? notInRadar(open, radar) : { otherCurrency: 0, noDate: 0, other: 0 };
  const placed = radar ? placedDirections(open, radar) : { receivable: false, payable: false };
  const money = (cents: number) => formatCurrency(cents / 100, radar?.currency ?? null, locale);
  return (
    <Section title={copy.cashTitle} query={query}>
      {radar && (
        <Card className="space-y-3 p-4">
          {placed.receivable && <p className="m-0 text-sm" data-testid="cheque-in-radar">{copy.radarIncluded}</p>}
          {placed.payable && <p className="m-0 text-sm" data-testid="cheque-given-in-radar">{copy.radarIncludedGiven}</p>}
          {([["notInCurrency", missing.otherCurrency], ["notInNoDate", missing.noDate], ["notInOther", missing.other]] as const).map(
            ([key, count]) => count > 0 && <p key={key} className="m-0 text-sm">{copy[key].replace("{count}", String(count))}</p>,
          )}
          {facts.length === 0 ? (
            <p className="m-0 text-sm text-muted-foreground">{copy.noDueSoon}</p>
          ) : (
            <ul className="m-0 list-none space-y-3 p-0">
              {facts.map((f) => (
                <li key={f.week} className="space-y-0.5 text-sm">
                  <p className="m-0 font-medium">{copy.weekFact.replace("{start}", formatDay(f.start, locale)).replace("{end}", formatDay(f.end, locale))}</p>
                  <p className="m-0">
                    {f.week === 1 ? copy.weekDue : copy.weekDueLater}: <span className="tc-mono">{money(f.dueCents)}</span>
                  </p>
                  <p className="m-0">
                    {copy.weekBalance}: <span className="tc-mono">{f.balanceCents === null ? copy.balanceUnknown : money(f.balanceCents)}</span>
                    {f.balanceCents !== null && <> {copy.radarSource}</>}
                  </p>
                  {f.negative && <p className="m-0 font-medium">{copy.negative}</p>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </Section>
  );
}
