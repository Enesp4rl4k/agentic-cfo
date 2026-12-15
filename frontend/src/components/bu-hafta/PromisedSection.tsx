"use client";

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card } from "@/components/ui/card";
import { ChaseMark, CHASES_KEY } from "@/components/bu-hafta/ChaseMark";
import { BRIEFING_KEY } from "@/components/bu-hafta/DecisionSections";
import { ReminderButton } from "@/components/bu-hafta/ReminderButton";
import { CustomerLink } from "@/components/musteri/CustomerLink";
import { Section } from "@/components/bu-hafta/Section";
import { formatDay } from "@/components/radar/basis";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";
import { getMondayBriefing } from "@/lib/api/briefing";
import { getReceivableChases } from "@/lib/api/receivable-chase";
import { promisedCollections, type PromisedGroup, type PromisedItem } from "@/lib/promised-collections";
import { formatCurrency } from "@/lib/utils";

type GroupId = "this_week" | "broken" | "kept";

/**
 * "Söz verilen tahsilatlar": what customers promised and what the calendar and the bank say now, as plain dates.
 * Nothing here says one thing caused another. Totals are per currency. A line is the item itself with its chase
 * action (`#soz-<id>` is where the Monday e-mail's links land); a read-only member gets no section at all.
 */
export function PromisedSection() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const { query: radar, locale } = useBuHaftaRadar();
  const query = useQuery({ queryKey: BRIEFING_KEY, queryFn: getMondayBriefing });
  const chases = useQuery({ queryKey: CHASES_KEY, queryFn: getReceivableChases });
  const section = promisedCollections(query.data);
  const anchor = radar.data?.anchor_date ?? section?.week_start ?? "";
  const money = (cents: number, code: string) => formatCurrency(cents / 100, code, locale, t.otherCurrency.unknown);

  useEffect(() => {
    // The e-mail links to #soz-<id>; the line exists only once the briefing has loaded.
    const id = typeof window === "undefined" ? "" : window.location.hash.slice(1);
    if (section && id.startsWith("soz-")) document.getElementById(id)?.scrollIntoView?.({ block: "center" });
  }, [section]);

  if (!query.isLoading && !query.isError && !section) return null; // read-only member (or an older server): nothing drawn
  const groups: { id: GroupId; title: string; note?: string }[] = [
    { id: "this_week", title: copy.promisesThisWeek },
    { id: "broken", title: copy.promisesBroken, note: copy.promisesBrokenNote },
    { id: "kept", title: copy.promisesKept, note: copy.promisesKeptNote },
  ];
  const line = (id: GroupId, row: PromisedItem) => (
    <li key={row.open_item_id} id={`soz-${row.open_item_id}`} className="grid scroll-mt-24 grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 border-t border-border py-2 first:border-t-0">
      <span className="min-w-0 break-words text-sm">
        {row.counterparty ? <CustomerLink itemId={row.open_item_id} name={row.counterparty} /> : copy.noName}
        <span className="block text-xs text-muted-foreground">
          {copy.promisesPromisedOn.replace("{date}", formatDay(row.promised_on, locale))}
          {id === "broken" && row.days_since_promise !== null && <> · {copy.promisesDaysSince.replace("{n}", String(row.days_since_promise))}</>}
          {id === "kept" && row.matched_on && <> · {copy.promisesMatchedOn.replace("{date}", formatDay(row.matched_on, locale))}</>}
          {row.moved > 0 && <> · {copy.promisesMoved.replace("{n}", String(row.moved))}</>}
          {row.recorded_by && id !== "kept" && <> · {copy.promisesRecordedBy.replace("{name}", row.recorded_by)}</>}
        </span>
      </span>
      <span className="tc-mono shrink-0 text-sm">{money(row.amount_cents, row.currency)}</span>
      {id !== "kept" && (
        <div className="col-span-2 min-w-0">
          <ChaseMark itemId={row.open_item_id} chases={chases} locale={locale} anchor={anchor} />
          {id === "broken" && chases.data?.can_mark && <ReminderButton itemId={row.open_item_id} name={row.counterparty} />}
        </div>
      )}
    </li>
  );
  const card = (g: { id: GroupId; title: string; note?: string }, group: PromisedGroup) => (
    <Card key={g.id} className="space-y-1 p-4" data-testid={`promised-${g.id}`}>
      <p className="m-0 text-xs font-medium text-muted-foreground">{g.title}</p>
      {g.note && <p className="m-0 text-xs text-muted-foreground">{g.note}</p>}
      <ul className="m-0 list-none p-0">{group.items.map((row) => line(g.id, row))}</ul>
      <p className="m-0 flex flex-wrap gap-x-3 border-t border-border pt-2 text-xs text-muted-foreground">
        <span>{copy.promisesTotal}</span>
        {group.totals.map((total) => <span key={total.currency} className="tc-mono text-foreground">{money(total.amount_cents, total.currency)}</span>)}
      </p>
    </Card>
  );
  return (
    <Section title={copy.promisesTitle} query={query} empty={section?.is_empty ? copy.promisesEmpty : null}>
      {section && (
        <div className="space-y-3">
          {chases.isError && <p role="alert" className="m-0 text-xs text-destructive">{copy.chasesFailed}</p>}
          {groups.filter((g) => section[g.id].items.length > 0).map((g) => card(g, section[g.id]))}
        </div>
      )}
    </Section>
  );
}
