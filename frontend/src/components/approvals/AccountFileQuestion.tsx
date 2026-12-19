"use client";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import type { LedgerRow } from "@/lib/api/ledger";

/** Rows held for one reason: the same lines are in another upload and only one of the two files states its account. */
export const ACCOUNT_REASON = "account_not_stated";

export function splitAccountQuestions(rows: LedgerRow[]): { groups: LedgerRow[][]; rest: LedgerRow[] } {
  const byFile = new Map<string, LedgerRow[]>();
  const rest: LedgerRow[] = [];
  for (const row of rows) {
    const file = row.account_question?.job_id;
    if (row.reason === ACCOUNT_REASON && file) byFile.set(file, [...(byFile.get(file) ?? []), row]);
    else rest.push(row);
  }
  return { groups: [...byFile.values()], rest };
}

/** The question in words, from the rows of one file and the two file names the ledger returned. */
export function accountQuestionText(
  copy: { accountAskedHere: string; accountAskedThere: string },
  rows: LedgerRow[],
): string {
  const q = rows[0]?.account_question;
  if (!q) return "";
  return (q.this_states_account ? copy.accountAskedThere : copy.accountAskedHere)
    .replace("{file}", q.this_file ?? "").replace("{other}", q.other_file ?? "").replace("{n}", String(rows.length));
}

/** One question for the whole file: the same account's statement (its held rows are not added) or another account (they are). */
export function AccountFileQuestion({ rows, busy, onAnswer }: Readonly<{
  rows: LedgerRow[];
  busy: boolean;
  onAnswer: (rows: LedgerRow[], action: "keep" | "exclude") => void;
}>) {
  const { t } = useI18n();
  const copy = t.onay;
  const q = rows[0]?.account_question;
  if (!q) return null;
  const n = String(rows.length);
  const asked = accountQuestionText(copy, rows);
  return (
    <Card className="space-y-3 p-4" data-testid="account-file-question">
      <p className="m-0 text-sm font-medium">{asked}</p>
      <p className="m-0 text-xs text-muted-foreground">{copy.accountNote}</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" className="min-h-[44px]" disabled={busy} onClick={() => onAnswer(rows, "exclude")}>
          {copy.accountSame.replace("{n}", n)}
        </Button>
        <Button variant="outline" className="min-h-[44px]" disabled={busy} onClick={() => onAnswer(rows, "keep")}>
          {copy.accountOther.replace("{n}", n)}
        </Button>
      </div>
    </Card>
  );
}
