"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useI18n } from "@/hooks/useI18n";
import { CEK_KEY } from "@/hooks/useCekSenet";
import { invalidateLedgerReaders } from "@/hooks/useLedgerRefresh";
import { cancelCekSenet, type CekItem } from "@/lib/api/cek-senet";
import { formatFullDay } from "@/lib/cek-senet";

const buttonClass =
  "inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-accent disabled:opacity-50";

/** One cheque or note: who, how much, when, and what the data says about it. Nothing here predicts. */
export function CekRow({ item, canEdit, locale, fmt }: Readonly<{ item: CekItem; canEdit: boolean; locale: string; fmt: (cents: number, currency: string) => string }>) {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  const cancel = useMutation({
    mutationFn: () => cancelCekSenet(item.id, reason),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: CEK_KEY }), invalidateLedgerReaders(client)]),
  });
  const statusText = {
    not_due: copy.statusNotDue,
    due_today: copy.statusDueToday,
    overdue_unmatched: copy.statusOverdueUnmatched,
    no_due_date: copy.statusNoDueDate,
    matched: copy.statusMatched.replace("{date}", item.matched_on ? formatFullDay(item.matched_on, locale) : ""),
  }[item.status];
  const kind = item.instrument === "promissory_note" ? copy.kindNote : copy.kindCheque;
  return (
    <li className="space-y-1 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="min-w-0 break-words text-sm font-medium">
          {item.counterparty ?? "—"} <span className="font-normal text-muted-foreground">· {kind}</span>
        </span>
        <span className="tc-mono shrink-0 text-sm">{fmt(item.amount_cents, item.currency)}</span>
      </div>
      <p className="m-0 text-xs text-muted-foreground">
        {item.due_date ? formatFullDay(item.due_date, locale) : copy.statusNoDueDate} · {statusText}
      </p>
      {item.description && <p className="m-0 break-words text-xs text-muted-foreground">{item.description}</p>}
      {item.has_proposed_match && <p className="m-0 text-xs">{copy.proposedMatch}</p>}
      {item.owner_stated && <p className="m-0 text-xs text-muted-foreground">{copy.ownerStated}</p>}
      {canEdit && item.cancellable && !asking && (
        <button type="button" className={`${buttonClass} print:hidden`} onClick={() => setAsking(true)}>{copy.cancelAction}</button>
      )}
      {asking && (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            cancel.mutate();
          }}
        >
          <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-muted-foreground">
            {copy.cancelReason}
            <input
              type="text" required maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)}
              className="min-h-[44px] rounded-md border border-border bg-background px-3 text-sm text-foreground"
            />
          </label>
          <button type="submit" className={buttonClass} disabled={cancel.isPending || !reason.trim()}>{copy.cancelSave}</button>
          <button type="button" className={buttonClass} disabled={cancel.isPending} onClick={() => setAsking(false)}>{copy.dismiss}</button>
          <span className="basis-full text-xs text-muted-foreground">{copy.cancelNote}</span>
          {cancel.isError && <span role="alert" className="basis-full text-xs text-destructive">{copy.cancelFailed}</span>}
        </form>
      )}
    </li>
  );
}
