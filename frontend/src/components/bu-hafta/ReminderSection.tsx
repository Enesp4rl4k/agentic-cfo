"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card } from "@/components/ui/card";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { CHASES_KEY } from "@/components/bu-hafta/ChaseMark";
import { ReminderDialog, type ReminderTarget } from "@/components/bu-hafta/ReminderDialog";
import { REMINDER_CUSTOMERS_KEY } from "@/components/bu-hafta/ReminderDraftPanel";
import { useMoney } from "@/components/bu-hafta/ReminderBasis";
import { CustomerLink } from "@/components/musteri/CustomerLink";
import { HeldInvoicesNote } from "@/components/radar/HeldInvoicesNote";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { Section } from "@/components/bu-hafta/Section";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { getReceivableChases } from "@/lib/api/receivable-chase";
import { getReminderCustomers, type ReminderCustomer } from "@/lib/api/reminder-drafts";
import { formatDate } from "@/lib/format-date";

const buttonClass =
  "inline-flex min-h-[44px] items-center justify-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-accent disabled:opacity-50";

function Row({ row, checked, onCheck, onOpen, locale }: Readonly<{ row: ReminderCustomer; checked: boolean; onCheck: () => void; onOpen: () => void; locale: string }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  const money = useMoney(locale);
  const last = row.last_prepared;
  return (
    <li className="grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 border-t border-border py-2 first:border-t-0">
      <label className="flex min-h-[44px] min-w-[44px] items-center justify-center">
        <input type="checkbox" checked={checked} onChange={onCheck} aria-label={copy.selectCustomer.replace("{name}", row.customer)} className="h-5 w-5" />
      </label>
      <div className="min-w-0 space-y-0.5">
        <p className="m-0 break-words text-sm font-medium"><CustomerLink itemId={row.open_item_id} name={row.customer} /></p>
        <p className="m-0 flex flex-wrap gap-x-3 text-xs text-muted-foreground">
          <span>{copy.itemCount.replace("{n}", String(row.item_count))}</span>
          <span>{copy.maxLate.replace("{n}", String(row.max_days_overdue))}</span>
          {row.totals.map((total) => <span key={total.currency} className="tc-mono text-foreground">{money(total.amount_cents, total.currency)}</span>)}
        </p>
        {!row.promise.suggested && <p className="m-0 text-xs text-muted-foreground">{copy.notSuggestedShort}</p>}
        {last && <p className="m-0 text-xs text-muted-foreground">{copy.lastPrepared.replace("{date}", formatDate(last.on, locale)).replace("{tone}", copy.tones[last.tone])}</p>}
        <button type="button" className={buttonClass} onClick={onOpen}>{copy.openOne}</button>
      </div>
    </li>
  );
}

/**
 * "Tahsilat hatırlatması taslakları": customers with receivables past their due date, each with a draft the owner copies
 * and sends themselves. Several can be ticked and stepped through one by one; there is no mass send. A role that may not
 * prepare drafts is told so, not shown an empty list.
 */
export function ReminderSection() {
  const { t } = useI18n();
  const copy = t.reminder;
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  // Who may prepare drafts is read from the owner-statement route a read-only member is allowed to ask: a refused
  // person is told so without a request that would only come back 403.
  const chases = useQuery({ queryKey: CHASES_KEY, queryFn: getReceivableChases });
  const allowed = chases.data?.can_mark === true;
  const list = useQuery({ queryKey: REMINDER_CUSTOMERS_KEY, queryFn: getReminderCustomers, enabled: allowed, retry: false });
  const [picked, setPicked] = useState<string[]>([]);
  const [queue, setQueue] = useState<ReminderTarget[]>([]);
  const rows = list.data ?? [];
  const toggle = (id: string) => setPicked((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  const target = (row: ReminderCustomer): ReminderTarget => ({ itemId: row.open_item_id, name: row.customer });
  const refused = chases.isSuccess && !allowed;
  const loader = allowed ? list : chases;
  const query = refused ? { isLoading: false, isError: false, refetch: chases.refetch } : loader;
  const held = useBuHaftaRadar().query.data?.held_open_invoices ?? null;
  // Invoices that wait for their direction answer are not "no customer to call": said as waiting, with the question.
  const empty = list.isSuccess && rows.length === 0 && !held ? copy.empty : null;
  return (
    <Section title={copy.sectionTitle} query={query} empty={empty}>
      {refused && <NoPermissionNotice />}
      {list.isSuccess && rows.length === 0 && <HeldInvoicesNote held={held} />}
      {list.isSuccess && rows.length > 0 && (
        <Card className="space-y-2 p-4" data-testid="reminder-customers">
          <p className="m-0 text-xs text-muted-foreground">{copy.sectionNote}</p>
          <ul className="m-0 list-none p-0">
            {rows.map((row) => (
              <Row key={row.open_item_id} row={row} locale={locale} checked={picked.includes(row.open_item_id)} onCheck={() => toggle(row.open_item_id)} onOpen={() => setQueue([target(row)])} />
            ))}
          </ul>
          {picked.length > 0 && (
            <div className="flex flex-wrap items-center gap-3 border-t border-border pt-2">
              <span className="text-xs text-muted-foreground">{copy.selectedCount.replace("{n}", String(picked.length))}</span>
              <button type="button" className={buttonClass} onClick={() => setQueue(rows.filter((r) => picked.includes(r.open_item_id)).map(target))}>
                {copy.openSelected}
              </button>
            </div>
          )}
        </Card>
      )}
      {queue.length > 0 && <ReminderDialog queue={queue} onClose={() => setQueue([])} />}
    </Section>
  );
}
