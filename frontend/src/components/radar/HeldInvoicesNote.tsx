"use client";

import Link from "next/link";
import { useCan } from "@/hooks/useCan";
import { useI18n } from "@/hooks/useI18n";
import type { CashRadar } from "@/lib/api/ledger";

/**
 * Open invoices that were uploaded but wait for the "who pays whom?" answer are in no figure. Wherever a screen would say
 * "no open invoices", "no receivables" or "nobody to call", it first asks the radar (`held_open_invoices`) and says this
 * instead: the count, why they are left out, and the way to the question. "Yok" is never said about "cevabınızı bekliyor".
 */
export function HeldInvoicesNote({ held }: Readonly<{ held: CashRadar["held_open_invoices"] }>) {
  const { t } = useI18n();
  const canAnswer = useCan("edit").allowed; // the question is answered by a writer: a read-only member reads the sentence, gets no link
  if (!held) return null;
  return (
    <div className="space-y-1" data-testid="held-open-invoices">
      <p className="m-0 text-sm font-medium">{held.text}</p>
      {canAnswer && (
        <Link href={held.path} className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline underline-offset-4">
          {t.buHafta.heldInvoicesAnswer}
        </Link>
      )}
    </div>
  );
}
