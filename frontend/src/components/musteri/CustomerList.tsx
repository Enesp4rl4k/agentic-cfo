"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { PageHead } from "@/components/brand-app/PageHead";
import { Card } from "@/components/ui/card";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { CHASES_KEY } from "@/components/bu-hafta/ChaseMark";
import { LIST_KEY } from "@/components/musteri/ContactSection";
import { fill, fold, moneyList } from "@/components/musteri/format";
import { SORT_KEYS, sortRows, type SortKey } from "@/components/musteri/sort";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { HeldInvoicesNote } from "@/components/radar/HeldInvoicesNote";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { getCustomers, type CustomerListRow } from "@/lib/api/customers";
import { getReceivableChases } from "@/lib/api/receivable-chase";
import { isForbidden } from "@/lib/forbidden";
import { formatDate } from "@/lib/format-date";

const fieldClass = "min-h-[44px] rounded-md border border-border bg-background px-3 text-sm text-foreground";
const buttonClass =
  "inline-flex min-h-[44px] items-center justify-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent";

function Cell({ label, children }: Readonly<{ label: string; children: React.ReactNode }>) {
  return <td data-label={label} className="block px-1 py-0.5 before:mr-2 before:text-xs before:text-muted-foreground before:content-[attr(data-label)] sm:table-cell sm:py-2 sm:before:content-none">{children}</td>;
}

function Row({ row, locale }: Readonly<{ row: CustomerListRow; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const totals = moneyList(row.open_totals, locale);
  return (
    <tr className="block border-t border-border py-2 sm:table-row sm:py-0" data-testid="customer-row">
      <Cell label={copy.colName}>
        <Link href={`/musteriler/${row.key}`} className="break-words font-medium text-primary underline-offset-2 hover:underline max-md:inline-block max-md:py-3" title={fill(copy.linkTitle, { name: row.name })}>{row.name}</Link>
        {row.spelling_count > 1 && <span className="block text-xs text-muted-foreground">{fill(copy.spellingsMerged, { n: row.spelling_count })}</span>}
        {row.contact_held && <span className="block text-xs text-muted-foreground">{copy.contactHeld}</span>}
      </Cell>
      <Cell label={copy.colOpen}>
        {row.open_count === 0 ? copy.noOpen : (
          <>
            {totals.map((line, n) => <span key={row.open_totals[n]?.currency ?? line} className="tc-mono block">{line}</span>)}
            <span className="block text-xs text-muted-foreground">{fill(copy.openCount, { n: row.open_count })}</span>
          </>
        )}
      </Cell>
      <Cell label={copy.colOverdue}>{row.oldest_overdue_days === null ? copy.noOverdue : fill(copy.daysLate, { n: row.oldest_overdue_days })}</Cell>
      <Cell label={copy.colPromise}>
        {row.last_promise ? fill(copy.promiseLine, { date: formatDate(row.last_promise.promised_on, locale), on: formatDate(row.last_promise.recorded_on, locale) }) : copy.noPromise}
      </Cell>
      <Cell label={copy.colReminder}>{row.last_reminder_prepared ? formatDate(row.last_reminder_prepared, locale) : copy.noReminder}</Cell>
    </tr>
  );
}

function Table({ rows, locale }: Readonly<{ rows: CustomerListRow[]; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  return (
    <table className="w-full text-left text-sm" data-testid="customers-table">
      <thead className="hidden sm:table-header-group">
        <tr className="text-xs text-muted-foreground">
          {[copy.colName, copy.colOpen, copy.colOverdue, copy.colPromise, copy.colReminder].map((label) => <th key={label} scope="col" className="px-1 py-2 font-medium">{label}</th>)}
        </tr>
      </thead>
      <tbody>{rows.map((row) => <Row key={row.key} row={row} locale={locale} />)}</tbody>
    </table>
  );
}

function Controls(props: Readonly<{ search: string; onSearch: (v: string) => void; sort: SortKey; onSort: (v: SortKey) => void; ascending: boolean; onDirection: () => void }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const labels: Record<SortKey, string> = { name: copy.sortName, overdue: copy.sortOverdue, promise: copy.sortPromise, reminder: copy.sortReminder };
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex min-w-[200px] flex-1 flex-col gap-1 text-xs text-muted-foreground">{copy.searchLabel}
        <input type="search" value={props.search} onChange={(e) => props.onSearch(e.target.value)} placeholder={copy.searchPlaceholder} className={fieldClass} />
      </label>
      <label className="flex flex-col gap-1 text-xs text-muted-foreground">{copy.sortLabel}
        <select value={props.sort} onChange={(e) => props.onSort(e.target.value as SortKey)} className={fieldClass}>
          {SORT_KEYS.map((id) => <option key={id} value={id}>{labels[id]}</option>)}
        </select>
      </label>
      <button type="button" className={buttonClass} aria-pressed={props.ascending} onClick={props.onDirection}>{props.ascending ? copy.sortAsc : copy.sortDesc}</button>
    </div>
  );
}

/** "Müşteriler": one line per customer, searchable by name and sortable by the facts shown. No score, no ranking. */
export function CustomerList() {
  const { t } = useI18n();
  const copy = t.customers;
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  const chases = useQuery({ queryKey: CHASES_KEY, queryFn: getReceivableChases });
  const allowed = chases.data?.can_mark === true;
  const list = useQuery({ queryKey: LIST_KEY, queryFn: getCustomers, enabled: allowed, retry: false });
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortKey>("name");
  const [ascending, setAscending] = useState(true);
  const rows = useMemo(() => {
    const needle = fold(search.trim());
    const found = (list.data?.customers ?? []).filter((r) => !needle || fold(r.name).includes(needle));
    return sortRows(found, sort, ascending);
  }, [list.data, search, sort, ascending]);
  const refused = (chases.isSuccess && !allowed) || isForbidden(list.error);
  const all = list.data?.customers ?? [];
  let note: string | null = null;
  const held = useBuHaftaRadar().query.data?.held_open_invoices ?? null; // waiting invoices are not "no customer"
  if (list.isSuccess && all.length === 0) note = held ? null : copy.empty;
  else if (list.isSuccess && rows.length === 0) note = copy.noMatch;
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4 sm:p-8">
      <PageHead step={1} title={copy.listTitle} subtitle={copy.listSubtitle} />
      {refused && <NoPermissionNotice />}
      {!refused && (chases.isLoading || list.isLoading) && <p role="status" className="m-0 text-sm text-muted-foreground">{copy.loading}</p>}
      {!refused && (chases.isError || list.isError) && (
        <Card className="space-y-2 p-4" role="alert">
          <p className="m-0 text-sm font-medium text-destructive">{copy.failed}</p>
          <button type="button" className={buttonClass} onClick={() => void (chases.isError ? chases.refetch() : list.refetch())}>{copy.retry}</button>
        </Card>
      )}
      {list.isSuccess && all.length > 0 && (
        <>
          <Controls search={search} onSearch={setSearch} sort={sort} onSort={setSort} ascending={ascending} onDirection={() => setAscending(!ascending)} />
          <p className="m-0 text-xs text-muted-foreground">{copy.sortNote} · {fill(copy.countLine, { n: rows.length })}</p>
        </>
      )}
      {list.data?.truncated && <p role="note" className="m-0 text-xs text-muted-foreground">{copy.truncated}</p>}
      {list.isSuccess && all.length === 0 && held && <Card className="p-4"><HeldInvoicesNote held={held} /></Card>}
      {note && <Card className="p-4"><p className="m-0 text-sm text-muted-foreground">{note}</p></Card>}
      {list.isSuccess && rows.length > 0 && <Card className="p-2 sm:p-4"><Table rows={rows} locale={locale} /></Card>}
    </div>
  );
}
