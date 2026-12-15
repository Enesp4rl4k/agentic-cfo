"use client";

import { useI18n } from "@/hooks/useI18n";
import { formatDate } from "@/lib/format-date";
import type { ReminderDraft, ReminderHistoryRow, ReminderPromise, ReminderTotal } from "@/lib/api/reminder-drafts";
import { formatAmountText } from "@/lib/format-amount";

type Props = Readonly<{ draft: ReminderDraft; locale: string }>;

/** An amount with its kuruş, as the reader's locale writes it: a reminder names exact figures, never rounded ones. */
export function useMoney(locale: string) {
  return (cents: number, code: string) => formatAmountText(cents / 100, code, locale);
}

/** The owner's own promised day (PR #253), said as a fact above the text; never a prediction. */
export function ReminderPromiseBanner({ promise, locale }: Readonly<{ promise: ReminderPromise; locale: string }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  if (promise.state === "none") return null;
  const dates = promise.dates.map((d) => formatDate(d, locale));
  const line = {
    upcoming: copy.promiseUpcoming.replace("{date}", dates[0] ?? ""),
    passed: copy.promisePassed.replace("{date}", dates[0] ?? ""),
    several: copy.promiseSeveral.replace("{dates}", dates.join(", ")),
  }[promise.state];
  return (
    <div role="note" data-testid="reminder-promise" className="space-y-1 rounded-md border border-border bg-muted/40 p-3 text-sm">
      <p className="m-0 font-medium">{line}</p>
      <p className="m-0 text-xs text-muted-foreground">{copy.promiseNote}</p>
    </div>
  );
}

function TotalLines({ totals, locale }: Readonly<{ totals: ReminderTotal[]; locale: string }>) {
  const { t } = useI18n();
  const money = useMoney(locale);
  return (
    <ul className="m-0 list-none p-0">
      {totals.map((row) => (
        <li key={row.currency} className="tc-mono text-sm">
          {t.reminder.totalLine.replace("{amount}", money(row.amount_cents, row.currency)).replace("{n}", String(row.count))}
        </li>
      ))}
    </ul>
  );
}

/** Exactly which records the draft rests on, with their dates, and what the record does not say. */
export function ReminderBasis({ draft, locale }: Props) {
  const { t } = useI18n();
  const copy = t.reminder;
  const money = useMoney(locale);
  return (
    <details className="rounded-md border border-border p-3 text-sm" data-testid="reminder-basis">
      <summary className="min-h-[44px] cursor-pointer font-medium leading-[44px]">
        {copy.basisTitle} ({copy.itemCount.replace("{n}", String(draft.item_count))})
      </summary>
      <p className="mb-2 mt-0 text-xs text-muted-foreground">{copy.basisNote}</p>
      <ul className="m-0 list-none p-0">
        {draft.basis.map((row) => (
          <li key={row.id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 border-t border-border py-2 first:border-t-0">
            <span className="min-w-0 break-words">
              {row.document_no ? copy.basisDocument.replace("{no}", row.document_no) : copy.basisNoDocument}
              <span className="block text-xs text-muted-foreground">
                {copy.basisDue.replace("{date}", formatDate(row.due_date, locale))} · {copy.basisIssued.replace("{date}", formatDate(row.issue_date, locale))} ·{" "}
                {copy.basisDays.replace("{n}", String(row.days_overdue))} · {row.in_message ? copy.basisInMessage : copy.basisOnlyTable}
              </span>
              {row.description && <span className="block break-words text-xs text-muted-foreground">{row.description}</span>}
              {row.payment_note && <span className="block break-words text-xs text-muted-foreground">{row.payment_note}</span>}
            </span>
            <span className="tc-mono shrink-0">{money(row.amount_cents, row.currency)}</span>
          </li>
        ))}
      </ul>
      {draft.basis_truncated && <p className="m-0 pt-1 text-xs text-muted-foreground">{copy.basisTruncated}</p>}
      <p className="m-0 pt-2 text-xs font-medium text-muted-foreground">{copy.totalsTitle}</p>
      <TotalLines totals={draft.totals} locale={locale} />
    </details>
  );
}

/** What the records do not say: each code is a sentence, a count where it is about items. */
export function ReminderUnknowns({ draft }: Readonly<{ draft: ReminderDraft }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  const words = copy.unknown as Record<string, string | undefined>;
  if (draft.unknowns.length === 0) return null;
  return (
    <div className="space-y-1" data-testid="reminder-unknowns">
      <p className="m-0 text-xs font-medium text-muted-foreground">{copy.unknownsTitle}</p>
      <ul className="m-0 list-disc space-y-0.5 pl-5 text-xs text-muted-foreground">
        {draft.unknowns.map((u) => (
          <li key={u.code}>{(words[u.code] ?? u.code).replace("{n}", String(u.count))}</li>
        ))}
      </ul>
    </div>
  );
}

/** "Hazırlanan hatırlatmalar": what the owner prepared, in words that never say sent. */
export function ReminderHistory({ history, locale }: Readonly<{ history: ReminderHistoryRow[]; locale: string }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  return (
    <div className="space-y-1" data-testid="reminder-history">
      <p className="m-0 text-xs font-medium text-muted-foreground">{copy.historyTitle}</p>
      {history.length === 0 ? (
        <p className="m-0 text-xs text-muted-foreground">{copy.historyEmpty}</p>
      ) : (
        <ul className="m-0 list-none space-y-0.5 p-0 text-xs">
          {history.map((h) => (
            <li key={h.id} className="break-words">
              {copy.historyLine
                .replace("{date}", formatDate(h.on, locale))
                .replace("{tone}", copy.tones[h.tone])
                .replace("{n}", String(h.item_count))
                .replace("{action}", copy.actions[h.action])}
              {h.by && <> · {h.by}</>}
            </li>
          ))}
        </ul>
      )}
      <p className="m-0 text-xs text-muted-foreground">{copy.historyNote}</p>
    </div>
  );
}
