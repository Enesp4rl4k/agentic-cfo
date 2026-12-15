"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RequestFailureNotice } from "@/components/ui/no-permission-notice";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/hooks/useI18n";
import { getDigest, SCAN_LIMIT, type DigestAmount } from "@/lib/api/decisionHistory";
import { currentMonth, kindLabel, moneyText } from "@/lib/decision-history";

function AmountLine({ a, locale }: { a: DigestAmount; locale: string }) {
  const { t } = useI18n();
  const h = t.decisionLog.history;
  const direction = a.direction === "payable" ? h.directionPayable : h.directionReceivable;
  return (
    <li className="text-sm" data-testid="digest-amount">
      {moneyText(a.amount_cents, a.currency, locale)} · {direction} · {h.laterCount.replace("{n}", String(a.item_count))}
    </li>
  );
}

/**
 * The month at a glance: how many decisions of each kind, how many have a fact recorded afterwards, and the amounts
 * the decisions were about. Money is added only within one currency and one direction. The notice that these numbers
 * are not a measure of success is always shown.
 */
export function DecisionDigest() {
  const { t, locale } = useI18n();
  const d = t.decisionLog;
  const h = d.history;
  const [month, setMonth] = useState(() => currentMonth(new Date()));
  const q = useQuery({ queryKey: ["decision-digest", month], queryFn: () => getDigest(month), retry: false, enabled: month !== "" });
  const data = q.data;
  return (
    <section aria-labelledby="decision-digest-title" className="flex flex-col gap-3 rounded-md border border-border p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="decision-digest-title" className="m-0 text-base font-semibold">{h.digestTitle}</h2>
        <label className="flex flex-col gap-1 text-xs">
          {h.monthLabel}
          <input
            type="month"
            className="h-9 rounded-md border border-input bg-transparent px-2 text-sm"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
          />
        </label>
      </div>
      {q.isLoading && <Skeleton aria-label={d.loading} className="h-16 w-full" />}
      {q.isError && <RequestFailureNotice error={q.error} message={d.failed} />}
      {data && data.total === 0 && <p className="m-0 text-sm text-muted-foreground">{h.digestEmpty}</p>}
      {data && data.total > 0 && (
        <div className="flex flex-col gap-3">
          <p className="m-0 text-sm">
            <span className="font-medium">{h.digestTotal.replace("{n}", String(data.total))}</span>
            {" · "}
            {h.digestKnown.replace("{n}", String(data.known))}
          </p>
          <div>
            <h3 className="m-0 text-xs font-medium text-muted-foreground">{h.digestByKind}</h3>
            <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0" data-testid="digest-kinds">
              {data.by_kind.map((k) => (
                <li key={k.kind} className="text-sm">
                  {kindLabel(d, k.kind)}: {k.count}
                  <span className="text-muted-foreground"> ({k.known})</span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="m-0 text-xs font-medium text-muted-foreground">{h.digestAmounts}</h3>
            {data.amounts.length === 0 ? (
              <p className="m-0 text-sm text-muted-foreground">{h.digestNoAmounts}</p>
            ) : (
              <ul className="m-0 flex list-none flex-col gap-1 p-0">
                {data.amounts.map((a) => (
                  <AmountLine key={`${a.currency}-${a.direction}`} a={a} locale={locale} />
                ))}
              </ul>
            )}
          </div>
          {data.truncated && <p className="m-0 text-xs text-muted-foreground">{h.digestTruncated.replace("{n}", String(SCAN_LIMIT))}</p>}
        </div>
      )}
      <p className="m-0 text-xs font-medium text-muted-foreground" data-testid="digest-not-a-measure">{h.notAMeasure}</p>
    </section>
  );
}
