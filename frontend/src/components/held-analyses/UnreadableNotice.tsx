"use client";

import { useI18n } from "@/hooks/useI18n";
import type { Unreadable } from "@/types";

/**
 * Why a file could not be read, in words: the backend sends a code with the headers it found
 * (app/services/ingest/tablo_kontrol.py); the wording is here. A missing or unknown code is the generic
 * sentence, never the backend's own string.
 */
export function UnreadableNotice({ unreadable }: Readonly<{ unreadable?: Unreadable | null }>) {
  const { t } = useI18n();
  const copy = t.heldAnalysis.unreadable;
  const code = unreadable?.code;
  const headline =
    code === "no_date_amount_columns" ? copy.noDateAmount
    : code === "no_data_rows" ? copy.noRows
    : code === "no_transactions_read" ? copy.noTransactions
    : copy.generic;
  const showColumns = code === "no_date_amount_columns" || code === "no_data_rows";
  const headers = unreadable?.headers ?? [];
  return (
    <div className="space-y-1" data-testid="unreadable-notice">
      <p className="m-0 text-muted-foreground">{headline}</p>
      {showColumns && (
        <>
          <p className="m-0 text-muted-foreground">
            {copy.headersFound.replace("{headers}", headers.length > 0 ? headers.join(", ") : copy.noHeaders)}
          </p>
          {(unreadable?.expected?.length ?? 0) > 0 && (
            <p className="m-0 text-muted-foreground">{copy.expected.replace("{expected}", (unreadable?.expected ?? []).join(", "))}</p>
          )}
          <p className="m-0 text-muted-foreground">{copy.whatNext}</p>
        </>
      )}
    </div>
  );
}
