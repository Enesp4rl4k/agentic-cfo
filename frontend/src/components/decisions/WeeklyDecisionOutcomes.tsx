"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCentsFormat } from "@/hooks/useCurrencyFormat";
import { useI18n } from "@/hooks/useI18n";
import { listDecisionOutcomes } from "@/lib/api/decisionOutcomes";
import {
  currencyLine,
  deferralSentences,
  formatDay,
  missingItemsSentence,
  proposedText,
  statementText,
  unknownSentence,
  type CurrencyOutcome,
  type DecisionOutcomeRow,
  type OutcomeMessages,
} from "@/lib/decision-outcome";
import { isForbidden } from "@/lib/forbidden";

function CurrencyRow({ c, m, locale }: { c: CurrencyOutcome; m: OutcomeMessages; locale: string }) {
  const money = useCentsFormat(c.currency);
  const { text, notes } = currencyLine(c, { m, locale, money });
  return (
    <li className="text-sm">
      <p className="m-0">{text}</p>
      {notes.map((n) => (
        <p key={n} className="m-0 text-xs text-muted-foreground">{n}</p>
      ))}
    </li>
  );
}

function OutcomeRow({ row, m, locale }: { row: DecisionOutcomeRow; m: OutcomeMessages; locale: string }) {
  const o = row.outcome;
  const unknown = unknownSentence(o, m);
  const missing = missingItemsSentence(o, m);
  const deferral = deferralSentences(o.deferral, m, locale);
  const note = row.owner_statement.note;
  return (
    <li className="rounded-md border border-border p-3" data-testid="weekly-outcome">
      <p className="m-0 text-sm font-medium">{proposedText(row)}</p>
      {/* A record written before the week and text were kept has neither: it keeps the topic and the record date. */}
      {row.week_start && <p className="m-0 text-xs font-medium">{m.weekOf.replace("{date}", formatDay(row.week_start, locale))}</p>}
      <p className="m-0 text-xs text-muted-foreground">
        {m.recordedOn.replace("{date}", formatDay(row.created_at, locale))}
      </p>
      {row.shown_text && (
        <blockquote className="m-0 mt-2 whitespace-pre-line border-l-2 border-border pl-3 text-sm" data-testid="weekly-outcome-shown">
          <span className="block text-xs font-medium text-muted-foreground">{m.shownText}</span>
          {row.shown_text}
        </blockquote>
      )}
      <dl className="m-0 mt-2 flex flex-col gap-1">
        <div className="flex flex-wrap gap-2 text-sm">
          <dt className="font-medium text-muted-foreground">{row.owner_statement.label || m.statementLabel}</dt>
          <dd className="m-0">
            {statementText(row.owner_statement, m, locale)}
            {note ? <span className="text-muted-foreground"> · {m.statementNote.replace("{note}", note)}</span> : null}
          </dd>
        </div>
        <div className="text-sm">
          <dt className="text-xs font-medium text-muted-foreground">{m.expectedActual}</dt>
          <dd className="m-0">
            {unknown ? (
              <p className="m-0">{unknown}</p>
            ) : (
              <ul className="m-0 flex list-none flex-col gap-1 p-0">
                {o.currencies.map((c) => (
                  <CurrencyRow key={c.currency} c={c} m={m} locale={locale} />
                ))}
              </ul>
            )}
            {missing && <p className="m-0 mt-1 text-xs text-muted-foreground">{missing}</p>}
            {deferral.map((s) => (
              <p key={s} className="m-0 mt-1 text-sm">{s}</p>
            ))}
          </dd>
        </div>
      </dl>
    </li>
  );
}

/** The weekly-briefing decisions with what the bank records later show. Reads like a log: no verdicts. */
export function WeeklyDecisionOutcomes() {
  const { t, locale } = useI18n();
  const m = t.decisionOutcome;
  const q = useInfiniteQuery({
    queryKey: ["decision-outcomes"],
    queryFn: ({ pageParam }) => listDecisionOutcomes(pageParam),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.rows.length < last.total && last.rows.length > 0 ? last.offset + last.rows.length : undefined),
    retry: false,
  });
  // A role the server does not let read this: show nothing, not an error block.
  if (q.isError && isForbidden(q.error)) return null;
  const rows = q.data?.pages.flatMap((p) => p.rows) ?? [];
  return (
    <section aria-labelledby="weekly-outcomes-title" className="flex flex-col gap-3">
      <div>
        <h2 id="weekly-outcomes-title" className="m-0 text-base font-semibold">{m.title}</h2>
        <p className="m-0 text-sm text-muted-foreground">{m.subtitle}</p>
      </div>
      {q.isLoading && <Skeleton aria-label={m.loading} className="h-24 w-full" />}
      {q.isError && (
        <div className="flex items-center gap-3">
          <p role="alert" className="m-0 text-sm text-destructive">{m.failed}</p>
          <Button variant="outline" size="sm" onClick={() => void q.refetch()}>{m.retry}</Button>
        </div>
      )}
      {q.data && rows.length === 0 && <p className="m-0 text-sm text-muted-foreground">{m.empty}</p>}
      {rows.length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {rows.map((r) => (
            <OutcomeRow key={r.decision_id} row={r} m={m} locale={locale} />
          ))}
        </ul>
      )}
      {q.hasNextPage && (
        <div>
          <Button variant="outline" size="sm" disabled={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>
            {m.more}
          </Button>
        </div>
      )}
    </section>
  );
}
