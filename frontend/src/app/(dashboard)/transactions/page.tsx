"use client";

import { useState, useCallback } from "react";
import { useAnalysisJob } from "@/hooks/useAnalysisJob";
import { OpeningLatest } from "@/components/job-state/OpeningLatest";
import { Search, X, Download, ChevronLeft, ChevronRight } from "lucide-react";
import { useTransactions } from "@/hooks/useCFO";
import { RuleRerunBanner, UserRuleBadge } from "@/components/transactions/RuleFeedback";
import { DecisionHistoryToggle } from "@/components/decisions/DecisionHistoryToggle";
import {
  CATEGORIES, CategoryEditor, EmptyState, SortTh, buildRows, exportCsv,
  type SortDir, type SortKey,
} from "@/components/transactions/TransactionParts";
import { BaseCurrencyNotice, OtherCurrencyLines, type OtherCurrency } from "@/components/ui/other-currency-lines";
import { RequestFailureNotice } from "@/components/ui/no-permission-notice";
import { useI18n } from "@/hooks/useI18n";
import { codeLabel } from "@/lib/i18n/codes";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { effectiveCurrencyOf } from "@/lib/effective-currency";
import { formatCurrency, cn } from "@/lib/utils";
import { formatDate } from "@/lib/format-date";

const PAGE_SIZE = 50;

// ── Page ──────────────────────────────────────────────────────────────────────

/** The net's colour; a net that does not exist (no row in the headline currency) takes neither the good nor the bad one. */
function netTone(exists: boolean, net: number): string {
  if (!exists) return "text-muted-foreground";
  return net >= 0 ? "text-emerald-400" : "text-destructive";
}

export default function TransactionsPage() {
  const { jobId, loading: jobsLoading } = useAnalysisJob();
  const { org } = useOrgSettings();
  const { t } = useI18n();
  const tp = t.transactionsPage;

  // Filters
  const [search, setSearch] = useState("");
  const [filterCat, setFilterCat] = useState<string>("all");
  const [filterType, setFilterType] = useState<string>("all");

  // Sorting
  const [sortKey, setSortKey] = useState<SortKey>("transaction_date");
  const [sortDir, setSortDir] = useState<SortDir>("desc");

  // Pagination
  const [page, setPage] = useState(1);
  // Analyses a just-saved standing rule changes (plan v5 §F0).
  const [affectedJobs, setAffectedJobs] = useState<string[]>([]);

  // Fetch all transactions (up to 2000 — backend paginates beyond this)
  const { data, isLoading, isError, error } = useTransactions(jobId, 2000, 0);

  const handleSort = useCallback((key: SortKey) => {
    setSortKey((prev) => {
      if (prev === key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
      else setSortDir("asc");
      return key;
    });
    setPage(1);
  }, []);

  if (!jobId) return jobsLoading ? <OpeningLatest /> : <EmptyState />;
  // A refused or failed request is not "no analysis yet": the empty state would claim the data does not exist.
  if (isError) {
    return (
      <div className="p-5">
        <RequestFailureNotice error={error} message={t.roleGate.loadFailed} />
      </div>
    );
  }
  if (!isLoading && !data) return <EmptyState />;

  if (isLoading) {
    return (
      <div className="space-y-3 p-5">
        <div className="h-6 w-40 animate-pulse rounded bg-muted" />
        {[...Array(8)].map((_, i) => (
          <div key={i} className="h-10 animate-pulse rounded-lg bg-muted" />
        ))}
      </div>
    );
  }

  const allTransactions = buildRows(data!.transactions);

  // Filter
  const filtered = allTransactions.filter((t) => {
    if (filterCat !== "all" && t.category !== filterCat) return false;
    if (filterType !== "all" && t.type !== filterType) return false;
    if (search) {
      const q = search.toLowerCase();
      if (
        !t.description?.toLowerCase().includes(q) &&
        !t.vendor?.toLowerCase().includes(q)
      )
        return false;
    }
    return true;
  });

  // Sort
  const sorted = [...filtered].sort((a, b) => {
    let cmp = 0;
    switch (sortKey) {
      case "transaction_date":
        cmp = (a.transaction_date ?? "").localeCompare(b.transaction_date ?? "");
        break;
      case "description":
        cmp = (a.description ?? "").localeCompare(b.description ?? "");
        break;
      case "vendor":
        cmp = (a.vendor ?? "").localeCompare(b.vendor ?? "");
        break;
      case "category":
        cmp = a.category.localeCompare(b.category);
        break;
      case "amount_cents":
        cmp = a.amount_cents - b.amount_cents;
        break;
    }
    return sortDir === "asc" ? cmp : -cmp;
  });

  // Pagination
  const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageRows = sorted.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  // Summary stats (always from full set). Amounts in different currencies are never added. The headline
  // currency comes from the backend's one rule (`effective_base`): the confirmed currency; else the only
  // currency present; else (several, none confirmed) there is no headline and each currency stands alone.
  // Every row stays in the list below, in its own currency.
  const base = data!.base;
  // `data.base` is the backend's verdict; an older payload without it falls back to the effective currency
  // (never the stored `org.base_currency`, whose column default is USD). null: no single currency.
  const headline: string | null = base ? base.currency : effectiveCurrencyOf(org);
  // A row is in its OWN currency. One that names none is unknown: it is neither summed into the headline nor
  // given a symbol (formerly it silently took the headline, or "TRY").
  const currencyOf = (t: { currency?: string | null }) => (t.currency || "").toUpperCase();
  const locale = org?.locale || "tr-TR";
  const sumOf = (rows: typeof allTransactions, type: string) =>
    rows.filter((t) => t.type === type).reduce((s, t) => s + t.amount_cents, 0);
  // The totals of EVERY row of the job come from the backend (`totals`, one grouped query). The page holds at most
  // one page of rows: adding those up gave the total of the page under a heading that read as the job's. Only an
  // older backend without `totals` falls back to the rows that arrived, and the notice below then says so.
  const fromRows: OtherCurrency[] = [...new Set(allTransactions.map(currencyOf).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b))
    .map((currency) => {
      const rows = allTransactions.filter((t) => currencyOf(t) === currency);
      return { currency, cash_in_cents: sumOf(rows, "income"), cash_out_cents: sumOf(rows, "expense"), rows: rows.length };
    });
  const perCurrency: OtherCurrency[] = data!.totals ? data!.totals.filter((line) => line.currency) : fromRows;
  const baseLine = headline ? perCurrency.find((line) => line.currency === headline) : undefined;
  // No row in the headline currency is "nothing to add up", which is not a total of zero: the strip says so with a dash.
  const hasBaseRows = (baseLine?.rows ?? 0) > 0;
  const totalIn = (baseLine?.cash_in_cents ?? 0) / 100;
  const totalOut = (baseLine?.cash_out_cents ?? 0) / 100;
  // The job has more rows than this list: said in words, never left to be noticed.
  const jobRows = Math.max(data!.total ?? 0, allTransactions.length);
  const listIsPartial = jobRows > allTransactions.length;
  const otherCurrencies = perCurrency.filter((c) => c.currency !== headline);
  const money = (value: number, currency: string | null = headline) => formatCurrency(value, currency || null, locale);
  const rowMoney = (cents: number, tx: { currency?: string | null }) => money(cents / 100, currencyOf(tx) || null);

  const hasFilter = search || filterCat !== "all" || filterType !== "all";

  return (
    <div className="space-y-4 p-5">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">{tp.title}</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {hasFilter
              ? tp.countFiltered.replace("{shown}", String(filtered.length)).replace("{total}", String(allTransactions.length))
              : tp.count.replace("{count}", String(jobRows))}
            {!hasFilter && ` · ${tp.editHint}`}
          </p>
        </div>

        {/* Summary strip */}
        <div className="flex items-center gap-4 sm:gap-6">
          {headline && (<>
          <div className="hidden text-right sm:block">
            <p className="text-xs text-muted-foreground">{tp.totalIn}</p>
            <p className="text-sm font-semibold tabular-nums text-emerald-400">
              {hasBaseRows ? money(totalIn) : "—"}
            </p>
          </div>
          <div className="hidden text-right sm:block">
            <p className="text-xs text-muted-foreground">{tp.totalOut}</p>
            <p className="text-sm font-semibold tabular-nums text-destructive">
              {hasBaseRows ? money(totalOut) : "—"}
            </p>
          </div>
          <div className="hidden text-right sm:block">
            <p className="text-xs text-muted-foreground">{tp.net}</p>
            <p
              className={cn(
                "text-sm font-semibold tabular-nums",
                netTone(hasBaseRows, totalIn - totalOut)
              )}
            >
              {hasBaseRows ? money(totalIn - totalOut) : "—"}
            </p>
          </div>
          </>)}

          {/* CSV export */}
          <button
            onClick={() =>
              exportCsv(
                sorted,
                `transactions-${jobId?.slice(0, 8) ?? "export"}.csv`
              )
            }
            className={cn(
              "flex h-8 items-center gap-1.5 rounded-md border border-border bg-card px-3 text-xs font-medium",
              "text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            )}
            aria-label={tp.exportAria}
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            {tp.exportCsv}
          </button>
        </div>
      </div>
      {listIsPartial && (
        <p className="text-xs text-amber-400" role="status" data-testid="transactions-truncated">
          {(data!.totals ? tp.partialList : tp.partialListOldTotals)
            .replace("{total}", String(jobRows))
            .replace("{shown}", String(allTransactions.length))}
        </p>
      )}
      <BaseCurrencyNotice state={base?.state} base={headline} confirmPath={base?.confirm_path} />
      {headline ? (
        <OtherCurrencyLines items={otherCurrencies} base={headline} kind="cash" ratios />
      ) : (
        <OtherCurrencyLines items={perCurrency} base="" kind="cash" />
      )}

      {/* Filter toolbar */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[180px] flex-1">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            type="search"
            placeholder={tp.searchPlaceholder}
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className={cn(
              "h-8 w-full rounded-md border border-border bg-card pl-8 pr-3 text-sm",
              "placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            )}
            aria-label={tp.searchAria}
          />
        </div>

        <select
          value={filterType}
          onChange={(e) => { setFilterType(e.target.value); setPage(1); }}
          className={cn(
            "h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          )}
          aria-label={tp.filterTypeAria}
        >
          <option value="all">{tp.allTypes}</option>
          <option value="income">{tp.income}</option>
          <option value="expense">{tp.expense}</option>
        </select>

        <select
          value={filterCat}
          onChange={(e) => { setFilterCat(e.target.value); setPage(1); }}
          className={cn(
            "h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          )}
          aria-label={tp.filterCategoryAria}
        >
          <option value="all">{tp.allCategories}</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {codeLabel(t, "category", c)}
            </option>
          ))}
        </select>

        {hasFilter && (
          <button
            onClick={() => {
              setSearch("");
              setFilterCat("all");
              setFilterType("all");
              setPage(1);
            }}
            className="flex h-8 items-center gap-1 rounded-md border border-border px-2 text-xs text-muted-foreground transition-colors hover:text-foreground"
            aria-label={tp.clearAria}
          >
            <X className="h-3 w-3" aria-hidden="true" />
            {tp.clear}
          </button>
        )}
      </div>

      <RuleRerunBanner jobIds={affectedJobs} onDismiss={() => setAffectedJobs([])} />

      {/* Table */}
      <div className="rounded-lg border border-border bg-card">
        <div className="overflow-x-auto">
          <table className="w-full text-sm" role="table" aria-label={tp.listAria}>
            <thead>
              <tr className="border-b border-border">
                <SortTh
                  label={tp.colDate}
                  sortKey="transaction_date"
                  current={sortKey}
                  dir={sortDir}
                  onSort={handleSort}
                />
                <SortTh
                  label={tp.colDescription}
                  sortKey="description"
                  current={sortKey}
                  dir={sortDir}
                  onSort={handleSort}
                />
                <SortTh
                  label={tp.colVendor}
                  sortKey="vendor"
                  current={sortKey}
                  dir={sortDir}
                  onSort={handleSort}
                />
                <SortTh
                  label={tp.colCategory}
                  sortKey="category"
                  current={sortKey}
                  dir={sortDir}
                  onSort={handleSort}
                />
                <SortTh
                  label={tp.colAmount}
                  sortKey="amount_cents"
                  current={sortKey}
                  dir={sortDir}
                  align="right"
                  onSort={handleSort}
                />
              </tr>
            </thead>
            <tbody>
              {pageRows.map((tx) => (
                <tr
                  key={tx.id}
                  className="border-b border-border/40 last:border-0 transition-colors hover:bg-muted/20"
                >
                  <td className="whitespace-nowrap px-4 py-2.5 text-xs tabular-nums text-muted-foreground">
                    {formatDate(tx.transaction_date, locale) || "—"}
                    {/* The source had no readable date; this one is a
                        placeholder and decides nothing until reviewed. */}
                    {tx.date_is_estimated && (
                      <span
                        className="ml-1.5 rounded bg-amber-500/15 px-1 py-px text-[10px] font-medium text-amber-400"
                        title={tp.estimatedTitle}
                      >
                        {tp.estimated}
                      </span>
                    )}
                  </td>
                  <td className="max-w-[260px] px-4 py-2.5 text-sm">
                    <div className="truncate" title={tx.raw_text ?? undefined}>
                      {tx.description || "—"}
                    </div>
                    {(tx.kdv_cents != null || tx.stopaj_cents != null) && (
                      <div className="mt-0.5 flex gap-1.5 text-[10px] text-muted-foreground">
                        {tx.kdv_cents != null && (
                          <span title={tp.kdvTitle}>
                            KDV {rowMoney(tx.kdv_cents, tx)}
                          </span>
                        )}
                        {tx.stopaj_cents != null && tx.stopaj_cents > 0 && (
                          <span title={tp.stopajTitle}>
                            · stopaj {rowMoney(tx.stopaj_cents, tx)}
                          </span>
                        )}
                      </div>
                    )}
                  </td>
                  <td className="max-w-[120px] truncate px-4 py-2.5 text-xs text-muted-foreground">
                    {tx.vendor ?? "—"}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center whitespace-nowrap">
                      <CategoryEditor
                        txId={tx.id}
                        current={tx.category}
                        jobId={jobId!}
                        onAffected={setAffectedJobs}
                      />
                      <UserRuleBadge source={tx.category_source} />
                    </div>
                    {/* A hand correction is a recorded decision: who changed it, from what, when (read-only). */}
                    {tx.category_source === "user_edit" && (
                      <div className="mt-1.5 min-w-[240px] whitespace-normal">
                        <DecisionHistoryToggle targetType="transaction" targetId={tx.id} />
                      </div>
                    )}
                  </td>
                  <td
                    className={cn(
                      "px-4 py-2.5 text-right tabular-nums text-sm font-medium",
                      tx.type === "income" ? "text-emerald-400" : "text-foreground"
                    )}
                  >
                    {tx.type === "income" ? "+" : "−"}
                    {rowMoney(tx.amount_cents, tx)}
                    {/* The document did not state a currency; the organisation's was assumed. */}
                    {tx.currency_assumed && (
                      <span
                        className="ml-1.5 rounded bg-amber-500/15 px-1 py-px text-[10px] font-medium text-amber-400"
                        title={tp.assumedTitle}
                      >
                        {tp.assumed.replace("{currency}", tx.currency ?? "")}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {!sorted.length && (
            <div className="py-10 text-center text-sm text-muted-foreground">
              {tp.noMatch}
            </div>
          )}
        </div>

        {/* Pagination footer */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-border px-4 py-2.5">
            <p className="text-xs text-muted-foreground">
              {tp.showing
                .replace("{from}", String((safePage - 1) * PAGE_SIZE + 1))
                .replace("{to}", String(Math.min(safePage * PAGE_SIZE, sorted.length)))
                .replace("{total}", String(sorted.length))}
            </p>
            <div className="flex items-center gap-1">
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={safePage === 1}
                className={cn(
                  "flex h-7 w-7 items-center justify-center rounded border border-border text-muted-foreground transition-colors",
                  "hover:border-primary/40 hover:text-foreground disabled:pointer-events-none disabled:opacity-40"
                )}
                aria-label={tp.prev}
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>

              {/* Page number pills */}
              {Array.from({ length: totalPages }, (_, i) => i + 1)
                .filter(
                  (p) =>
                    p === 1 ||
                    p === totalPages ||
                    Math.abs(p - safePage) <= 1
                )
                .reduce<(number | "…")[]>((acc, p, idx, arr) => {
                  if (idx > 0 && (p as number) - (arr[idx - 1] as number) > 1)
                    acc.push("…");
                  acc.push(p);
                  return acc;
                }, [])
                .map((p, i) =>
                  p === "…" ? (
                    <span
                      key={`ellipsis-${i}`}
                      className="px-1 text-xs text-muted-foreground"
                    >
                      …
                    </span>
                  ) : (
                    <button
                      key={p}
                      onClick={() => setPage(p as number)}
                      className={cn(
                        "flex h-7 min-w-[1.75rem] items-center justify-center rounded border px-1.5 text-xs transition-colors",
                        p === safePage
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border text-muted-foreground hover:border-primary/40 hover:text-foreground"
                      )}
                      aria-label={tp.page.replace("{n}", String(p))}
                      aria-current={p === safePage ? "page" : undefined}
                    >
                      {p}
                    </button>
                  )
                )}

              <button
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={safePage === totalPages}
                className={cn(
                  "flex h-7 w-7 items-center justify-center rounded border border-border text-muted-foreground transition-colors",
                  "hover:border-primary/40 hover:text-foreground disabled:pointer-events-none disabled:opacity-40"
                )}
                aria-label={tp.next}
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
