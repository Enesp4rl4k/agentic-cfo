"use client";

import { formatDay } from "@/components/radar/basis";
import { useI18n } from "@/hooks/useI18n";
import type { ChaseMark, CustomerDelay } from "@/lib/api/receivable-chase";
import { promiseState } from "@/lib/receivable-promise";

/** The customer's promised day as a plain fact next to the owner's own call: passed, or matched by the bank. No blame, no forecast. */
export function PromiseState({ mark, anchor, locale }: Readonly<{ mark: ChaseMark; anchor: string; locale: string }>) {
  const { t } = useI18n();
  const copy = t.buHafta;
  const state = promiseState(mark, anchor);
  if (state.kind === "matched") return <span className="block">{copy.promiseMatched.replace("{date}", formatDay(state.on, locale))}</span>;
  if (state.kind === "passed") return <span className="block">{copy.promisePassed.replace("{n}", String(state.daysAgo))}</span>;
  return null;
}

/** Every statement about this receivable with its day, oldest first, in an expandable line. */
export function PromiseHistory({ mark, locale }: Readonly<{ mark: ChaseMark; locale: string }>) {
  const { t } = useI18n();
  const copy = t.buHafta;
  if (mark.history.length < 2) return null;
  return (
    <details className="text-muted-foreground">
      <summary className="cursor-pointer">{copy.chaseHistory.replace("{n}", String(mark.history.length))}</summary>
      <ul className="m-0 list-none space-y-0.5 p-0 pt-1">
        {mark.history.map((h, i) => (
          <li key={`${h.on}-${i}`} className="break-words">
            {formatDay(h.on, locale)} · {h.kind === "chased" ? copy.chaseHistoryCalled : copy.chaseHistoryWithdrawn}
            {h.promised_on && <> · {copy.chasePromise.replace("{date}", formatDay(h.promised_on, locale))}</>}
            {h.note && <> · {h.note}</>}
          </li>
        ))}
      </ul>
    </details>
  );
}

const MIN_DAYS_TEXT = (n: number) => String(Math.abs(n));

/** How this customer has paid in the past, from confirmed bank matches only: history, never what comes next. */
export function CustomerDelayLine({ delay }: Readonly<{ delay: CustomerDelay | undefined }>) {
  const { t } = useI18n();
  const copy = t.buHafta;
  if (!delay) return null;
  const when = (days: number) => {
    if (days === 0) return copy.delayOnDue;
    return (days > 0 ? copy.delayAfter : copy.delayBefore).replace("{n}", MIN_DAYS_TEXT(days));
  };
  const text = copy.customerDelay
    .replace("{n}", String(delay.closed_count))
    .replace("{avg}", when(delay.average_delay_days))
    .replace("{min}", when(delay.earliest_delay_days))
    .replace("{max}", when(delay.latest_delay_days));
  return <span className="mt-1 block text-xs text-muted-foreground">{text}</span>;
}
