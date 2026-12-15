"use client";

import { useQuery } from "@tanstack/react-query";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/hooks/useI18n";
import { getHistoryDetail, type ChainEntry, type HistoryDetail } from "@/lib/api/decisionHistory";
import { changeText, factText, kindLabel, moneyText, outcomeLabel, snapshotText, stateLabel, whoText, type MemberNames } from "@/lib/decision-history";
import { formatDay } from "@/lib/decision-outcome";

function Chain({ chain, names, locale }: { chain: ChainEntry[]; names: MemberNames; locale: string }) {
  const { t } = useI18n();
  const d = t.decisionLog;
  return (
    <section aria-label={d.history.chainTitle} className="flex flex-col gap-2">
      <h3 className="m-0 text-sm font-medium">{d.history.chainTitle}</h3>
      <ol className="m-0 flex list-none flex-col gap-2 border-l border-border p-0 pl-3">
        {chain.map((c) => (
          <li key={c.id} className="text-sm" aria-current={c.current ? "true" : undefined} data-testid="chain-entry">
            <p className="m-0">
              <time dateTime={c.decided_at}>{formatDay(c.decided_at, locale)}</time>
              {" · "}
              {outcomeLabel(d, c.outcome)}
              {" · "}
              <span className="text-muted-foreground">{whoText(c, names, d)}</span>
              {c.current ? <span className="font-medium"> · {d.history.chainCurrent}</span> : null}
            </p>
            {c.reason && <p className="m-0 text-xs text-muted-foreground">{d.reason}: {c.reason}</p>}
            {(c.before_lines?.length || c.after_lines?.length) && (
              <p className="m-0 text-xs text-muted-foreground">
                {snapshotText(c.before_lines) || "—"} → {snapshotText(c.after_lines) || "—"}
              </p>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

function Later({ row, locale }: { row: HistoryDetail; locale: string }) {
  const { t } = useI18n();
  const d = t.decisionLog;
  const h = d.history;
  return (
    <section aria-label={h.laterTitle} className="flex flex-col gap-1">
      <h3 className="m-0 text-sm font-medium">{h.laterTitle}</h3>
      <p className="m-0 text-xs text-muted-foreground">{h.laterNote}</p>
      {row.facts.length > 0 ? (
        <ul className="m-0 flex list-none flex-col gap-1 p-0" data-testid="later-facts">
          {row.facts.map((f) => (
            <li key={`${f.type}-${f.at}`} className="text-sm">{factText(f, d, locale)}</li>
          ))}
        </ul>
      ) : (
        <p className="m-0 text-sm" data-testid="later-none">{row.state === "not_tracked" ? h.laterNotTracked : h.laterNone}</p>
      )}
    </section>
  );
}

function Body({ row, names, locale }: { row: HistoryDetail; names: MemberNames; locale: string }) {
  const { t } = useI18n();
  const d = t.decisionLog;
  const h = d.history;
  const change = changeText(row);
  const s = row.subject;
  return (
    <div className="flex flex-col gap-4">
      <p className="m-0 text-sm">
        {formatDay(row.decided_at, locale)} · {whoText(row, names, d)} · {outcomeLabel(d, row.outcome)}
      </p>
      <p className="m-0 text-sm">
        {s.counterparty || s.title || h.subjectNone}
        {s.amount_cents !== null && s.currency ? ` · ${moneyText(s.amount_cents, s.currency, locale)}` : ""}
      </p>
      {row.reason && <p className="m-0 text-sm"><span className="font-medium text-muted-foreground">{d.reason}: </span>{row.reason}</p>}
      <div className="flex flex-col gap-1 text-sm">
        <span className="text-xs font-medium text-muted-foreground">{h.changeLabel}</span>
        <span>{change.before || "—"}</span>
        <span>→ {change.after || "—"}</span>
      </div>
      <blockquote className="m-0 whitespace-pre-line border-l-2 border-border pl-3 text-sm" data-testid="drawer-shown">
        <span className="block text-xs font-medium text-muted-foreground">
          {h.colShown}
          {row.shown_week_start ? ` · ${h.weekOf.replace("{date}", formatDay(row.shown_week_start, locale))}` : ""}
        </span>
        {row.shown_text ?? h.shownNone}
      </blockquote>
      <Chain chain={row.chain} names={names} locale={locale} />
      <Later row={row} locale={locale} />
      <p className="m-0 text-xs text-muted-foreground">{stateLabel(row.state, d)}. {h.notAMeasure}</p>
    </div>
  );
}

/** Everything one decision has: before/after, what was shown, its supersede chain, and the facts recorded since. */
export function DecisionDrawer({ id, names, onClose }: { id: string | null; names: MemberNames; onClose: () => void }) {
  const { t, locale } = useI18n();
  const d = t.decisionLog;
  const q = useQuery({
    queryKey: ["decision-history-detail", id],
    queryFn: () => getHistoryDetail(id as string),
    enabled: id !== null,
    retry: false,
  });
  return (
    <Sheet open={id !== null} onOpenChange={(open) => { if (!open) onClose(); }}>
      <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>{d.history.drawerTitle}</SheetTitle>
          <SheetDescription>{q.data ? kindLabel(d, q.data.kind) : d.history.drawerLoading}</SheetDescription>
        </SheetHeader>
        <div className="mt-4">
          {q.isLoading && <Skeleton aria-label={d.history.drawerLoading} className="h-24 w-full" />}
          {q.isError && <p role="alert" className="m-0 text-sm text-destructive">{d.history.drawerFailed}</p>}
          {q.data && <Body row={q.data} names={names} locale={locale} />}
        </div>
      </SheetContent>
    </Sheet>
  );
}
