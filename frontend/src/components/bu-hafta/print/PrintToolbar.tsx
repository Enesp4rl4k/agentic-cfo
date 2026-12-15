"use client";

import { Printer } from "lucide-react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import { listPreparedSummaries } from "@/lib/api/weekly-summary";
import { formatDateTime } from "@/lib/format-date";
import { PRINT_SECTIONS, type PrintSectionId } from "@/lib/print-sections";
import { WEEK_ROUTE } from "@/lib/routes";

export const PREPARED_KEY = ["weekly-summary-prepared"];

/** "Hazırlanan özetler": who prepared a summary, when, and what was left out. A statement that it was made; never that it was sent. */
export function PreparedList({ locale, canRead }: Readonly<{ locale: string; canRead: boolean }>) {
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  const query = useQuery({ queryKey: PREPARED_KEY, queryFn: listPreparedSummaries, enabled: canRead });
  if (!canRead) return null;
  const rows = query.data?.rows ?? [];
  const names = (ids: string[]) => ids.map((id) => copy.sections[id as PrintSectionId] ?? id).join(", ");
  return (
    <section aria-label={copy.preparedTitle} className="space-y-1">
      <h2 className="m-0 text-sm font-semibold">{copy.preparedTitle}</h2>
      {query.isError && <p role="alert" className="m-0 text-xs text-destructive">{copy.preparedFailed}</p>}
      {!query.isError && !query.isLoading && rows.length === 0 && <p className="m-0 text-xs text-muted-foreground">{copy.preparedEmpty}</p>}
      <ul className="m-0 list-none space-y-1 p-0 text-xs">
        {rows.map((r) => (
          <li key={r.id}>
            {copy.preparedRow.replace("{date}", formatDateTime(r.prepared_at, locale)).replace("{by}", r.prepared_by ?? copy.preparedByUnknown)}
            <span className="block text-muted-foreground">
              {r.hidden.length > 0 ? copy.preparedHidden.replace("{list}", names(r.hidden)) : copy.preparedAll}
              {r.names_hidden && <span className="block">{copy.preparedNamesHidden}</span>}
            </span>
          </li>
        ))}
      </ul>
      <p className="m-0 text-xs text-muted-foreground">{copy.preparedNote}</p>
    </section>
  );
}

/** The controls above the sheet: which sections go on the paper, the print button, the prepared list. None of it is printed. */
export function PrintToolbar({ ticked, restricted, onToggle, hideNames, onHideNames, onPrint, busy, locale, canReadPrepared }: Readonly<{
  ticked: ReadonlySet<PrintSectionId>;
  restricted: readonly PrintSectionId[];
  onToggle: (id: PrintSectionId) => void;
  hideNames: boolean;
  onHideNames: () => void;
  onPrint: () => void;
  busy: boolean;
  locale: string;
  canReadPrepared: boolean;
}>) {
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  return (
    <Card className="mx-auto mb-4 max-w-[210mm] space-y-3 p-4 print:hidden" data-screen-only>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="m-0 text-xl">{copy.title}</h1>
        <Link href={WEEK_ROUTE} className="text-sm font-medium text-primary underline-offset-4 hover:underline">{copy.back}</Link>
      </div>
      <p className="m-0 text-sm text-muted-foreground">{copy.subtitle}</p>
      <fieldset className="m-0 space-y-1 border-0 p-0">
        <legend className="p-0 text-sm font-semibold">{copy.pickTitle}</legend>
        <p className="m-0 text-xs text-muted-foreground">{copy.pickHelp}</p>
        <div className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
          {PRINT_SECTIONS.map((id) => {
            const locked = restricted.includes(id);
            return (
              <label key={id} className="flex min-h-[44px] items-center gap-2 text-sm">
                <input type="checkbox" checked={!locked && ticked.has(id)} disabled={locked} onChange={() => onToggle(id)} />
                <span>{copy.sections[id]}{locked && <span className="text-xs text-muted-foreground"> ({copy.restrictedTag})</span>}</span>
              </label>
            );
          })}
        </div>
      </fieldset>
      <div className="space-y-1">
        <label className="flex min-h-[44px] items-center gap-2 text-sm font-medium">
          <input type="checkbox" checked={hideNames} onChange={onHideNames} />
          <span>{copy.hideNames}</span>
        </label>
        <p className="m-0 text-xs text-muted-foreground">{copy.hideNamesHelp}</p>
      </div>
      <button
        type="button"
        onClick={onPrint}
        disabled={busy}
        className="inline-flex min-h-[44px] items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-60"
      >
        <Printer className="h-4 w-4" aria-hidden="true" />
        {copy.printButton}
      </button>
      <PreparedList locale={locale} canRead={canReadPrepared} />
    </Card>
  );
}
