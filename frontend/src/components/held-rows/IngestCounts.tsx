"use client";

import { useI18n } from "@/hooks/useI18n";

/** What the backend says about an upload's rows (app/services/ingest/summary.py): where every row went. */
export interface IngestSummary {
  processed?: number;
  held?: number;
  rows_read?: number;
  summary_lines_skipped?: number;
  skipped_lines?: Array<{ description: string; date: string; reason?: string }>;
  account_lines_skipped?: number;
  unaccounted?: number;
  reader_fallback?: boolean;
  /** Text (PDF) statements: was the running balance chained? Never presented as reconciled when it was not. */
  balance_check?: "verified" | "verified_partial" | "unverified" | null;
  /** Rows with no balance in a statement whose other rows have one: held, not vouched for by the chain. */
  outside_chain?: number;
  /** Where the upload's rows stand against the company's totals (the ledger's own count; `ingest_totals.py`). */
  totals?: { state: "awaiting_approval" | "adding" | "added"; active: number; held_duplicates: number; excluded: number; already: number;
    /** Rows an earlier reading of the same document had booked and this one asks about: taken out, or left in (closed month, a decision). */
    eski_okuma_ayrilan?: number; eski_okuma_kalan?: number };
  /** Rows whose currency the file did not state, taken as the company's confirmed currency (the codes used). */
  currency_assumed?: number;
  currency_assumed_codes?: string[];
  /** PDF pages that yielded no text (app/services/page_gap.py): per page, Turkish and English, and whether rows may be missing. */
  pages_not_read?: Array<{
    file: string;
    pages: Array<{ page: number; state: "hold" | "scan_verified" | "note"; tr: string; en: string }>;
  }>;
}

function PagesNotRead({ ingest }: Readonly<{ ingest: IngestSummary }>) {
  const { t, locale } = useI18n();
  const files = (ingest.pages_not_read ?? []).filter((f) => f.pages.length > 0);
  if (files.length === 0) return null;
  const held = files.some((f) => f.pages.some((p) => p.state === "hold"));
  return (
    <div className="space-y-1 text-sm" data-testid="pages-not-read">
      <p className={held ? "font-medium text-amber-500" : "font-medium"} role={held ? "alert" : undefined}>
        {t.heldRows.ingestPagesTitle}
        {held && `: ${t.heldRows.ingestPagesHeld}`}
      </p>
      <ul className="list-inside list-disc text-xs text-muted-foreground">
        {files.flatMap((f) =>
          f.pages.map((p) => (
            <li key={`${f.file}-${p.page}`} className={p.state === "hold" ? "text-amber-500" : undefined}>
              {files.length > 1 ? `${f.file}: ` : ""}
              {locale === "en" ? p.en : p.tr}
            </li>
          )),
        )}
      </ul>
    </div>
  );
}

/**
 * "N satır okundu: A kaydedildi, B kararınızı bekliyor, C özet satırı atlandı", with the skipped lines
 * viewable. Nothing the reader was handed disappears unseen: a count that does not add up is said as such.
 * Renders nothing for an upload that reported no row counts (e.g. an invoice XML).
 */
function AssumedCurrency({ ingest }: Readonly<{ ingest: IngestSummary }>) {
  const { t } = useI18n();
  const count = ingest.currency_assumed ?? 0;
  const codes = (ingest.currency_assumed_codes ?? []).join("/");
  if (count <= 0 || !codes) return null;
  return (
    <p className="text-xs text-muted-foreground" data-testid="ingest-currency-assumed">
      {t.heldRows.ingestCurrencyAssumed.replace("{code}", codes).replace("{count}", String(count))}
    </p>
  );
}

export function IngestCounts({ ingest }: Readonly<{ ingest?: IngestSummary | null }>) {
  const { t } = useI18n();
  const copy = t.heldRows;
  if (!ingest) return null;
  if (!ingest.rows_read) return <><AssumedCurrency ingest={ingest} /><PagesNotRead ingest={ingest} /></>;
  const skipped = ingest.summary_lines_skipped ?? 0;
  const transfers = ingest.account_lines_skipped ?? 0;
  const totals = ingest.totals;
  // "In the totals" is said only of rows the ledger holds: an accepted row of a held run is waiting, not saved.
  const template = !totals ? copy.ingestRead
    : totals.state === "awaiting_approval" ? copy.ingestReadApproval
    : totals.state === "adding" ? copy.ingestReadAdding : copy.ingestReadAdded;
  const sentence = template
    .replace("{read}", String(ingest.rows_read))
    .replace("{saved}", String(totals?.state === "added" ? totals.active : ingest.processed ?? 0))
    // Every row that waits for a person, whichever question it waits for: the same rows the note below breaks down.
    .replace("{held}", String((ingest.held ?? 0) + (totals?.state === "added" ? totals.held_duplicates : 0)))
    .replace("{skipped}", String(skipped));
  const lines = ingest.skipped_lines ?? [];
  return (
    <div className="space-y-1 text-sm" data-testid="ingest-counts">
      <p className="font-medium">
        {sentence}
        {transfers > 0 && `, ${copy.ingestTransfers.replace("{count}", String(transfers))}`}
      </p>
      {totals?.state === "awaiting_approval" && <p className="text-xs text-muted-foreground">{copy.ingestWhereApprove}</p>}
      {totals?.state === "added" && totals.held_duplicates > 0 && (
        <p className="text-xs text-amber-500">{copy.ingestDuplicatesWaiting.replace("{count}", String(totals.held_duplicates))}</p>
      )}
      {totals?.state === "added" && totals.already > 0 && (
        <p className="text-xs text-muted-foreground">{copy.ingestAlready.replace("{count}", String(totals.already))}</p>
      )}
      {(totals?.eski_okuma_ayrilan ?? 0) > 0 && (
        <p className="text-xs text-amber-500">{copy.ingestEarlierSetAside.replace("{count}", String(totals?.eski_okuma_ayrilan))}</p>
      )}
      {(totals?.eski_okuma_kalan ?? 0) > 0 && (
        <p role="alert" className="text-xs text-amber-500">{copy.ingestEarlierKept.replace("{count}", String(totals?.eski_okuma_kalan))}</p>
      )}
      {lines.length > 0 && (
        <details className="text-xs text-muted-foreground">
          <summary className="cursor-pointer">{copy.ingestSkippedTitle}</summary>
          <ul className="mt-1 list-inside list-disc">
            {lines.map((l, i) => (
              <li key={`${l.description}-${i}`}>{l.date ? `${l.date} · ${l.description}` : l.description}{l.reason ? `: ${l.reason}` : ""}</li>
            ))}
          </ul>
        </details>
      )}
      {(ingest.unaccounted ?? 0) > 0 && (
        <p role="alert" className="text-amber-500">
          {copy.ingestLost.replace("{count}", String(ingest.unaccounted))}
        </p>
      )}
      {ingest.balance_check === "verified" && !ingest.outside_chain && <p className="text-xs text-muted-foreground">{copy.ingestBalanceVerified}</p>}
      {ingest.balance_check === "verified_partial" && (
        <p className="text-xs text-amber-500">
          {copy.ingestBalancePartial
            .replace("{verified}", String(ingest.processed ?? 0))
            .replace("{held}", String(ingest.held ?? 0))}
        </p>
      )}
      {ingest.balance_check === "unverified" && <p className="text-xs text-amber-500">{copy.ingestBalanceUnverified}</p>}
      {(ingest.outside_chain ?? 0) > 0 && (
        <p className="text-xs text-amber-500">{copy.ingestOutsideChain.replace("{count}", String(ingest.outside_chain))}</p>
      )}
      {ingest.reader_fallback && <p className="text-xs text-muted-foreground">{copy.ingestFallback}</p>}
      <AssumedCurrency ingest={ingest} />
      <PagesNotRead ingest={ingest} />
    </div>
  );
}
