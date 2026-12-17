"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useBuHaftaRadar, RADAR_KEY } from "@/hooks/useBuHaftaRadar";
import { useCan } from "@/hooks/useCan";
import { useI18n } from "@/hooks/useI18n";
import { formatDate } from "@/lib/format-date";
import { getAssumedSettlements, undoSettlement } from "@/lib/api/ledger";
import { formatCurrencyExact } from "@/lib/utils";

const ASSUMED_KEY = ["ledger-settlements-assumed"];

/**
 * What the system decided about a bank movement without anyone answering, said where the week is read.
 *
 * - "Ödenmiş saydığım faturalar": a built-in rule (invoice number + exact amount, or name + exact amount with one
 *   fitting invoice) counted an invoice as paid. It left the radar; this lists it, says why, and gives one answer to
 *   take it back.
 * - "Bankada eşleşen ödeme var, onaylayın": a proposal nobody answered. The invoice stays in the list, is not forecast a
 *   second time, and the answer is on the approvals page.
 * Renders nothing when there is nothing to say.
 */
export function SettlementNotice() {
  const { t } = useI18n();
  const copy = t.settlementNotice;
  const { query, locale } = useBuHaftaRadar();
  const canAnswer = useCan("edit").allowed;
  const queryClient = useQueryClient();
  // A read-only member is not admitted to this route (VIEWER_READ_ROUTES), so the list is asked for by people who can undo.
  const assumed = useQuery({ queryKey: ASSUMED_KEY, queryFn: getAssumedSettlements, enabled: canAnswer });
  const undo = useMutation({
    mutationFn: undoSettlement,
    onSuccess: () => {
      for (const key of [ASSUMED_KEY, RADAR_KEY, ["monday-briefing"], ["ledger-settlements"]]) {
        queryClient.invalidateQueries({ queryKey: key });
      }
    },
  });
  const radar = query.data;
  const matched = radar?.bank_matched ?? [];
  const settled = assumed.data ?? [];
  if (matched.length === 0 && settled.length === 0) return null;
  const money = (cents: number, code: string) => formatCurrencyExact(cents / 100, code || null, locale, t.otherCurrency.unknown);
  const kind = (direction: string) => (direction === "receivable" ? copy.kindReceivable : copy.kindPayable);
  const basis = (m: string) => (m === "invoice_number" ? copy.basisInvoiceNumber : copy.basisCounterparty);
  return (
    <div className="space-y-3" data-testid="settlement-notice">
      {matched.length > 0 && (
        <Card className="space-y-2 p-4" style={{ borderColor: "var(--tc-ember)", borderWidth: 1.5 }} data-testid="bank-matched">
          <h2 className="m-0 text-base font-semibold">{copy.matchedTitle}</h2>
          {radar?.bank_matched_line && <p className="m-0 text-sm text-muted-foreground">{radar.bank_matched_line}</p>}
          <ul className="m-0 list-none space-y-1 p-0 text-sm">
            {matched.map((m) => (
              <li key={m.id}>
                {copy.matchedRow
                  .replace("{who}", m.counterparty ?? m.document_id ?? "")
                  .replace("{amount}", money(m.amount_cents, m.currency))
                  .replace("{kind}", kind(m.direction))
                  .replace("{date}", formatDate(m.matched_on, locale))}
              </li>
            ))}
          </ul>
          {canAnswer && (
            <Link href="/onay#eslesmeler" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
              {copy.matchedLink}
            </Link>
          )}
        </Card>
      )}
      {settled.length > 0 && (
        <Card className="space-y-2 p-4" data-testid="assumed-paid">
          <h2 className="m-0 text-base font-semibold">{copy.assumedTitle}</h2>
          <p className="m-0 text-sm text-muted-foreground">{copy.assumedBody}</p>
          <ul className="m-0 list-none space-y-3 p-0">
            {settled.map((s) => (
              <li key={s.id} className="space-y-1 text-sm">
                <p className="m-0 font-medium">
                  {copy.assumedRow
                    .replace("{who}", s.counterparty ?? s.document_id ?? "")
                    .replace("{amount}", money(s.amount_cents, s.currency))
                    .replace("{kind}", kind(s.direction))}
                </p>
                <p className="m-0 text-xs text-muted-foreground">
                  {copy.bankLine.replace("{date}", formatDate(s.matched_on, locale))}
                  {s.bank_description ? `: ${s.bank_description}` : ""}. {basis(s.basis)}.
                </p>
                {canAnswer && (
                  <Button variant="outline" className="min-h-[44px]" disabled={undo.isPending} onClick={() => undo.mutate(s.id)}>
                    {copy.undo}
                  </Button>
                )}
              </li>
            ))}
          </ul>
          {undo.isError && <p role="alert" className="m-0 text-sm text-destructive">{copy.undoFailed}</p>}
          {undo.isSuccess && <p role="status" className="m-0 text-sm">{copy.undone}</p>}
        </Card>
      )}
    </div>
  );
}
