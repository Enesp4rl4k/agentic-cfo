"use client";

import { Badge } from "@/components/ui/badge";
import { CustomerLink } from "@/components/musteri/CustomerLink";
import { useI18n } from "@/hooks/useI18n";
import type { HistoryRow } from "@/lib/api/decisionHistory";
import { changeText, kindLabel, moneyText, outcomeLabel, stateLabel, whoText, type MemberNames } from "@/lib/decision-history";
import { formatDay } from "@/lib/decision-outcome";
import { formatDateTime } from "@/lib/format-date";

/** The subject line: who it was about (or the briefing's title) and the amount in its own currency. */
function Subject({ row, locale }: { row: HistoryRow; locale: string }) {
  const { t } = useI18n();
  const h = t.decisionLog.history;
  const s = row.subject;
  const name = s.counterparty || s.title;
  if (!name && s.amount_cents === null) return <span className="text-muted-foreground">{h.subjectNone}</span>;
  const direction = ({ payable: h.directionPayable, receivable: h.directionReceivable } as Record<string, string>)[s.direction ?? ""];
  const card = s.direction === "receivable" && s.item_id && s.counterparty ? { id: s.item_id, name: s.counterparty } : null;
  return (
    <span>
      {card ? <CustomerLink itemId={card.id} name={card.name} /> : name}
      {s.amount_cents !== null && s.currency ? ` · ${moneyText(s.amount_cents, s.currency, locale)}` : null}
      {direction ? <span className="text-muted-foreground"> · {direction}</span> : null}
    </span>
  );
}

/** "Önce → sonra" when both sides were recorded; a side that was not recorded is left out, never drawn as a dash. */
function changeLine(change: { before: string; after: string }, h: { changeRecorded: string; changeWas: string }): string {
  if (change.before && change.after) return `${change.before} → ${change.after}`;
  return change.after ? `${h.changeRecorded}: ${change.after}` : `${h.changeWas}: ${change.before}`;
}

/** Newest first. A row says what was decided (before → after), what was shown then, and whether a later fact exists. */
export function DecisionHistoryRows({
  rows,
  names,
  onOpen,
  onUndo,
}: {
  rows: HistoryRow[];
  names: MemberNames;
  onOpen: (row: HistoryRow) => void;
  /** Takes a current account answer back; omitted where it is not offered. */
  onUndo?: (row: HistoryRow) => void;
}) {
  const { t, locale } = useI18n();
  const d = t.decisionLog;
  const h = d.history;
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0">
      {rows.map((r) => {
        const change = changeText(r);
        return (
          <li key={r.id} className="rounded-md border border-border p-3" data-testid="history-row">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <time dateTime={r.decided_at} className="text-muted-foreground" title={formatDateTime(r.decided_at, locale)}>
                {formatDay(r.decided_at, locale)}{" "}{formatDateTime(r.decided_at, locale).slice(-5)}
              </time>
              <span className="font-medium">{kindLabel(d, r.kind)}</span>
              <Badge variant="outline">{outcomeLabel(d, r.outcome)}</Badge>
              <span className="text-muted-foreground">{whoText(r, names, d)}</span>
              <button type="button" className="ml-auto text-xs underline" onClick={() => onOpen(r)}>{h.open}</button>
            </div>
            <p className="m-0 mt-1 text-sm" data-testid="history-subject"><Subject row={r} locale={locale} /></p>
            {r.question && (
              <p className="m-0 mt-1 text-sm" data-testid="history-question">
                <span className="font-medium text-muted-foreground">{h.colQuestion}: </span>{r.question}
                {r.answer && <> <span className="font-medium text-muted-foreground">{h.colAnswer}: </span><span className="font-medium">{r.answer}</span></>}
              </p>
            )}
            {onUndo && r.kind === "account_identity" && (r.outcome === "same" || r.outcome === "different") && !r.superseded_by_id && (
              <p className="m-0 mt-1 text-xs">
                <button type="button" className="underline" onClick={() => onUndo(r)} data-testid="history-undo">{h.undo}</button>
                <span className="ml-2 text-muted-foreground">{h.undoHint}</span>
              </p>
            )}
            {(change.before || change.after) && (
              <p className="m-0 mt-1 text-xs text-muted-foreground" data-testid="history-change">
                {changeLine(change, h)}
              </p>
            )}
            <p className="m-0 mt-1 text-xs" data-testid="history-shown">
              <span className="font-medium text-muted-foreground">{h.colShown}: </span>
              {r.shown_text ? <span className="line-clamp-2 whitespace-pre-line">{r.shown_text}</span> : <span className="text-muted-foreground">{h.shownNone}</span>}
            </p>
            <p className="m-0 mt-1 text-xs text-muted-foreground" data-testid="history-state">
              {stateLabel(r.state, d)}
              {r.facts.length > 0 ? ` · ${h.laterCount.replace("{n}", String(r.facts.length))}` : null}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
