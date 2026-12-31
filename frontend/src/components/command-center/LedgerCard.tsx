"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CalendarClock } from "lucide-react";
import { CanButton } from "@/components/ui/can-button";
import { Button } from "@/components/ui/button";
import { LedgerPeriodPicker } from "@/components/command-center/LedgerPeriodPicker";
import { Card } from "@/components/ui/card";
import { useCurrencyFormat } from "@/hooks/useCurrencyFormat";
import { useI18n } from "@/hooks/useI18n";
import { BaseCurrencyNotice, OtherCurrencyLines, shownCode } from "@/components/ui/other-currency-lines";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { formatCurrency } from "@/lib/utils";
import { failureMessage } from "@/lib/forbidden";
import {
  choiceFromQuery,
  choiceToQuery,
  currentMonth,
  PERIOD_QUERY_KEYS,
  rangeLabel,
  resolveChoice,
  summaryParams,
  type PeriodChoice,
} from "@/lib/ledgerPeriod";
import {
  getLedgerSummary,
  getPossibleDuplicates,
  getProposedSettlements,
  resolveDuplicate,
  resolveSettlement,
  type LedgerSummary,
} from "@/lib/api/ledger";
import { FigureSplit } from "@/components/ledger/FigureParts";

import { LedgerUpdateNotice } from "@/components/ledger/LedgerUpdateNotice";
import { refetchWhilePending, useRefreshWhenLedgerDone } from "@/hooks/useLedgerRefresh";
import { formatDate } from "@/lib/format-date";

const SUMMARY_KEY = ["ledger-summary"];
const DUPLICATES_KEY = ["ledger-duplicates"];
const SETTLEMENTS_KEY = ["ledger-settlements"];
const INVALID_ID = "ledger-period-invalid";

/** One currency's split of revenue or expense, in major units, with the notes of its own direction only. */
function splitProps(summary: LedgerSummary, currency: string, kind: "income" | "expense") {
  const mine = summary.parts?.[currency];
  const p = mine?.[kind];
  return {
    parts: p ? { total: p.total_cents / 100, cash: p.cash_cents / 100, open: p.open_cents / 100, book: p.book_cents / 100, unknown: (p.unknown_cents ?? 0) / 100 } : null,
    notes: (mine?.double_count ?? [])
      .filter((d) => d.direction === kind)
      .map((d) => ({
        direction: d.direction,
        counterparty: d.counterparty,
        reason: d.reason,
        atMost: d.at_most_cents / 100,
        countedTwice: d.counted_twice,
      })),
  };
}

/** The company's one record of its money, and the rows waiting for a person. */
export function LedgerCard() {
  const { t, locale } = useI18n();
  const copy = t.ledger;
  const fmt = useCurrencyFormat();
  const { org } = useOrgSettings();
  // A row in another currency is shown in its own, never in the base currency's symbol.
  const fmtIn = (value: number, currency?: string) =>
    currency !== undefined && currency !== (org?.base_currency || currency)
      ? formatCurrency(value, currency, org?.locale || "tr-TR", t.otherCurrency.unknown)
      : fmt(value);
  const queryClient = useQueryClient();
  // The period lives in the URL (?donem=…, ?bas=…&bit=…) so a reload or a shared link keeps it.
  const searchParams = useSearchParams();
  const [choice, setChoice] = useState<PeriodChoice>(() => choiceFromQuery((k) => searchParams?.get(k)));
  // Follow the address bar while mounted (back/forward, a link to ?donem=…). `pick` writes the same values
  // it sets, so its own echo is a no-op here.
  const urlKey = PERIOD_QUERY_KEYS.map((k) => searchParams?.get(k) ?? "").join("|");
  useEffect(() => {
    const fromUrl = choiceFromQuery((k) => searchParams?.get(k));
    setChoice((prev) => (JSON.stringify(prev) === JSON.stringify(fromUrl) ? prev : fromUrl));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlKey]);
  // A malformed month typed into the picker: not committed, so the figures below stay those of the last valid period.
  const [draftHeld, setDraftHeld] = useState(false);
  const resolved = resolveChoice(choice);
  const params = summaryParams(resolved);
  const isDefault = choice.kind === "preset" && choice.id === "last12";
  const pick = (next: PeriodChoice) => {
    setChoice(next);
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    PERIOD_QUERY_KEYS.forEach((k) => url.searchParams.delete(k));
    Object.entries(choiceToQuery(next)).forEach(([k, v]) => url.searchParams.set(k, v));
    window.history.replaceState(window.history.state, "", url);
  };
  const {
    data: loaded,
    isLoading: summaryLoading,
    isError: summaryError,
    refetch: refetchSummary,
  } = useQuery({
    queryKey: [...SUMMARY_KEY, params?.start ?? "default", params?.end ?? "default"],
    queryFn: () => getLedgerSummary(params),
    enabled: resolved.state !== "invalid",
    // An upload's rows reach the ledger some seconds after it reads "completed": ask again until they have.
    refetchInterval: (q) => refetchWhilePending(q.state.data?.ledger_update === "guncelleniyor"),
  });
  // An invalid period has no figures: not the default's, which share the cache but answer another question.
  const summary = resolved.state === "invalid" ? undefined : loaded;
  useRefreshWhenLedgerDone(summary?.ledger_update === "guncelleniyor");
  const { data: duplicates } = useQuery({ queryKey: DUPLICATES_KEY, queryFn: getPossibleDuplicates });
  const { data: settlements } = useQuery({ queryKey: SETTLEMENTS_KEY, queryFn: getProposedSettlements });

  const settle = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "confirm" | "reject" }) => resolveSettlement(id, action),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: SUMMARY_KEY });
      queryClient.invalidateQueries({ queryKey: SETTLEMENTS_KEY });
    },
  });

  const decide = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "keep" | "exclude" }) => resolveDuplicate(id, action),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: SUMMARY_KEY });
      queryClient.invalidateQueries({ queryKey: DUPLICATES_KEY });
    },
  });

  const failure = settle.error ?? decide.error;

  // With nothing in the books (default period, no data, nothing waiting) the card stays out of the way;
  // once a period was chosen it stays, or the picker would vanish under the person who used it.
  if (isDefault && !summaryError && !summary?.rows && !duplicates?.length && !summary?.ledger_update) return null;

  const period = summary?.period;
  const shown = rangeLabel(period?.start, period?.end, locale);
  const now = currentMonth();
  // A period that reaches the current month is to date: say so next to every figure.
  const incomplete = !!period?.start && !!period?.end && period.start <= now && period.end >= now;
  const tag = copy.periodOfFigure.replace("{period}", shown) + (incomplete ? ` (${copy.periodIncomplete})` : "");
  const periodNote = (
    <dd className="text-[11px] text-muted-foreground">{tag}</dd>
  );
  const future = period && period.future_rows > 0 ? period : null;
  // future_rows is global (every row after the current month), a period has a start as well as an end.
  // "Included" is said, with the count, only when the period provably holds all of them (it starts by the
  // current month and reaches the latest); "not included" when it stops at the current month; anything
  // else reaches into the future without covering it provably: no count that could read as the included one.
  const futureCover: "none" | "all" | "unknown" | null = !future
    ? null
    : (period?.end ?? "") <= now
      ? "none"
      : (period?.start ?? "") <= now && !!future.future_latest && (period?.end ?? "") >= future.future_latest
        ? "all"
        : "unknown";
  const futureText = future
    ? { none: copy.futureOut, all: copy.futureIn, unknown: copy.futurePartial }[futureCover ?? "unknown"]
        .replace("{n}", String(future.future_rows))
        .replace("{latest}", rangeLabel(future.future_latest, future.future_latest, locale))
    : null;
  const canShowFuture = !!future?.future_latest && !!period?.start && futureCover !== "all";

  return (
    <Card className="space-y-3 p-4">
      <div>
        <p className="flex items-center gap-2 text-sm font-semibold">
          <BookOpen className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          {copy.title}
        </p>
        <p className="mt-0.5 text-xs text-muted-foreground">{copy.body}</p>
      </div>
      <LedgerUpdateNotice state={summary?.ledger_update} />
      {failure && (
        <p role="alert" className="text-xs text-red-400">
          {failureMessage(failure, copy.actionError, t.roleGate.forbidden)}
        </p>
      )}
      <LedgerPeriodPicker
        choice={choice}
        onChange={pick}
        onDraftInvalidChange={setDraftHeld}
        invalidId={resolved.state === "invalid" || draftHeld ? INVALID_ID : undefined}
      />
      <div aria-live="polite">
        {(resolved.state === "invalid" || draftHeld) && (
          <div id={INVALID_ID} role="status" className="rounded-md border border-border p-3 text-xs">
            <p className="font-medium">{copy.periodInvalidTitle}</p>
            <p className="mt-0.5 text-muted-foreground">
              {resolved.state === "invalid" ? copy.periodInvalidBody : copy.periodDraftBody}
            </p>
          </div>
        )}
        {resolved.state !== "invalid" && summaryLoading && (
          <p className="text-xs text-muted-foreground">{copy.periodLoading}</p>
        )}
        {summaryError && (
          <p role="alert" className="flex flex-wrap items-center gap-2 text-xs text-red-400">
            {copy.periodError}
            <Button type="button" size="sm" variant="outline" onClick={() => refetchSummary()}>
              {copy.periodRetry}
            </Button>
          </p>
        )}
        {summary && summary.rows === 0 && (
          <div role="status" className="rounded-md border border-border p-3 text-xs">
            {copy.periodEmpty.replace("{period}", shown || copy.periodShown)}
          </div>
        )}
      </div>
      {futureText && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-500/40 p-3 text-xs">
          <p className="flex items-start gap-2">
            <CalendarClock className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            {futureText}
          </p>
          {canShowFuture && period && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() =>
                pick({
                  kind: "custom",
                  start: (period.start ?? "") < now ? (period.start ?? "") : now,
                  // Never shrink the end the person chose: the later of it and the latest future row.
                  end: (period.end ?? "") > (period.future_latest ?? "") ? (period.end ?? "") : (period.future_latest ?? ""),
                })
              }
            >
              {copy.futureShow}
            </Button>
          )}
        </div>
      )}
      {summary && summary.rows > 0 && (
        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-xs text-muted-foreground">{copy.period}</dt>
            <dd className="font-medium tabular-nums">{shown}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">{copy.rows}</dt>
            <dd className="font-medium tabular-nums">{summary.rows}</dd>
            {periodNote}
          </div>
          {summary.currency && (
            <>
              <div>
                <dt className="text-xs text-muted-foreground">{copy.revenue}</dt>
                <dd className="font-medium tabular-nums">{fmtIn(summary.revenue_cents / 100, summary.currency)}</dd>
                <FigureSplit kind="income" currency={summary.currency} {...splitProps(summary, summary.currency, "income")} />
                {periodNote}
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">{copy.expense}</dt>
                <dd className="font-medium tabular-nums">{fmtIn(summary.expense_cents / 100, summary.currency)}</dd>
                <FigureSplit kind="expense" currency={summary.currency} {...splitProps(summary, summary.currency, "expense")} />
                {periodNote}
              </div>
            </>
          )}
        </dl>
      )}
      {summary && summary.rows > 0 && !summary.currency && summary.currency_totals.length > 0 && (
        /* No single headline: every currency on its own, side by side. */
        <dl className="grid gap-2 text-sm sm:grid-cols-2" data-testid="per-currency-totals">
          {summary.currency_totals.map((c) => (
            <div key={c.currency} className="rounded-md border border-border p-2">
              <dt className="text-xs font-medium text-muted-foreground">{shownCode(c.currency, t.otherCurrency.unknown)}</dt>
              <dd className="tabular-nums">
                {copy.revenue}: {fmtIn((c.revenue_cents ?? 0) / 100, c.currency)} · {copy.expense}:{" "}
                {fmtIn((c.expense_cents ?? 0) / 100, c.currency)}
              </dd>
              <FigureSplit kind="income" currency={c.currency} {...splitProps(summary, c.currency, "income")} />
              <FigureSplit kind="expense" currency={c.currency} {...splitProps(summary, c.currency, "expense")} />
              {periodNote}
            </div>
          ))}
        </dl>
      )}
      {summary && (
        <BaseCurrencyNotice state={summary.base_state} base={summary.currency} confirmPath={summary.confirm_path} />
      )}
      {summary && summary.rows > 0 && summary.currency && (
        <div>
          <OtherCurrencyLines items={summary.other_currencies} base={summary.currency} ratios />
          {summary.other_currencies.length > 0 && <p className="text-[11px] text-muted-foreground">{tag}</p>}
        </div>
      )}
      {summary && summary.open_items.receivable_cents + summary.open_items.payable_cents > 0 && (
        <p className="text-xs">
          {copy.openItems
            .replace("{receivable}", fmt(summary.open_items.receivable_cents / 100))
            .replace("{payable}", fmt(summary.open_items.payable_cents / 100))
            .replace("{noDue}", String(summary.open_items.no_due_date))}{" "}
          <span className="text-muted-foreground">{copy.openItemsNote}</span>
        </p>
      )}
      {summary?.last_upload && (
        <p className="text-xs text-muted-foreground">
          {copy.lastUpload
            .replace("{file}", summary.last_upload.filename)
            .replace("{new}", String(summary.last_upload.new))
            .replace("{already}", String(summary.last_upload.already))
            .replace("{possible}", String(summary.last_upload.possible_duplicate))}
        </p>
      )}
      {!!settlements?.length && (
        <div className="space-y-2">
          <p className="text-xs font-medium">{copy.settlementsTitle.replace("{n}", String(settlements.length))}</p>
          <ul className="space-y-2">
            {settlements.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border p-3">
                <div className="min-w-0 text-xs">
                  <p className="font-medium tabular-nums">
                    {formatDate(s.row.transaction_date, locale)} · {fmtIn(s.amount_cents / 100, s.row.currency)}
                  </p>
                  <p>{s.row.description}</p>
                  {(s.items?.length ? s.items : [s.item]).map((it, k) => (
                    <p key={k} className="text-muted-foreground">
                      {copy.settlesInvoice
                        .replace("{invoice}", it.description ?? "")
                        .replace("{amount}", fmt(it.amount_cents / 100))}
                    </p>
                  ))}
                </div>
                <div className="flex shrink-0 gap-2">
                  <CanButton action="edit" size="sm" variant="outline" disabled={settle.isPending}
                    onClick={() => settle.mutate({ id: s.id, action: "confirm" })}>
                    {copy.settleYes}
                  </CanButton>
                  <CanButton action="edit" size="sm" variant="outline" disabled={settle.isPending}
                    onClick={() => settle.mutate({ id: s.id, action: "reject" })}>
                    {copy.settleNo}
                  </CanButton>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {!!duplicates?.length && (
        <div className="space-y-2">
          <p className="text-xs font-medium">{copy.duplicatesTitle.replace("{n}", String(duplicates.length))}</p>
          <ul className="space-y-2">
            {duplicates.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border p-3">
                <div className="min-w-0 text-xs">
                  <p className="font-medium tabular-nums">
                    {formatDate(row.transaction_date, locale)} · {fmtIn(row.amount_cents / 100, row.currency)}
                  </p>
                  <p>{row.description}</p>
                  {row.matches?.map((match) => (
                    <p key={match.id} className="text-muted-foreground">
                      {copy.alreadyThere.replace("{description}", match.description ?? "")}
                    </p>
                  ))}
                </div>
                <div className="flex shrink-0 gap-2">
                  <CanButton action="edit"
                    size="sm"
                    variant="outline"
                    disabled={decide.isPending}
                    onClick={() => decide.mutate({ id: row.id, action: "keep" })}
                  >
                    {copy.keep}
                  </CanButton>
                  <CanButton action="edit"
                    size="sm"
                    variant="outline"
                    disabled={decide.isPending}
                    onClick={() => decide.mutate({ id: row.id, action: "exclude" })}
                  >
                    {copy.exclude}
                  </CanButton>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
