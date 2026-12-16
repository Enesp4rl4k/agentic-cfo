"use client";

import { Card } from "@/components/ui/card";
import { PageHead } from "@/components/brand-app/PageHead";
import { ReadOnlyNotice } from "@/components/ui/read-only-notice";
import { Section } from "@/components/bu-hafta/Section";
import { AddForm } from "@/components/cek-senet/AddForm";
import { BulkAdd } from "@/components/cek-senet/BulkAdd";
import { CashLink } from "@/components/cek-senet/CashLink";
import { DirectionBlock } from "@/components/cek-senet/DirectionBlock";
import { useCekSenet } from "@/hooks/useCekSenet";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { formatCurrencyExact } from "@/lib/utils";

/**
 * Çek ve senetler: what the owner says they gave and received, by due day, with what the data says about each.
 * The owner's entries are labelled as their statement; a bank match shows only when it is confirmed.
 */
export default function CekSenetPage() {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const query = useCekSenet();
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  const fmt = (cents: number, currency: string) => formatCurrencyExact(cents / 100, currency, locale);
  const data = query.data;
  const items = data?.items ?? [];
  const side = (direction: string) => ({
    items: items.filter((i) => i.direction === direction),
    totals: (data?.totals ?? []).filter((x) => x.direction === direction),
  });
  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 sm:p-8">
      <PageHead step={1} title={copy.title} subtitle={copy.subtitle} />
      <ReadOnlyNotice />
      {data?.can_edit && (
        <div className="flex flex-wrap items-start gap-3">
          <AddForm />
          <BulkAdd />
        </div>
      )}
      <Section title={copy.title} query={query} empty={data && items.length === 0 ? (data.can_edit ? copy.empty : copy.emptyReadOnly) : null}>
        {data && (
          <Card className="space-y-8 p-4">
            <DirectionBlock title={copy.payableTitle} {...side("payable")} canEdit={data.can_edit} locale={locale} fmt={fmt} />
            <DirectionBlock title={copy.receivableTitle} {...side("receivable")} canEdit={data.can_edit} locale={locale} fmt={fmt} />
          </Card>
        )}
      </Section>
      {data && items.length > 0 && <CashLink items={items} />}
    </div>
  );
}
