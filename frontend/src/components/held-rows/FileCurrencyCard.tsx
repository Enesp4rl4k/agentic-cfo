"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useI18n } from "@/hooks/useI18n";
import type { CurrencyQuestion } from "@/lib/api/heldRows";

const fill = (template: string, values: Record<string, string>) =>
  Object.entries(values).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, v), template);

/**
 * One question for a file whose rows state no currency: "Bu dosyadaki 27 satır TRY mi?". One click releases all of
 * its rows together, in the person's name. A file that mentions two currencies has no such question: it says so and the
 * rows stay for row by row. The company currency is not touched.
 */
export function FileCurrencyCard({
  question,
  pending,
  failed,
  onAnswer,
  offerCompanyCurrency = false,
}: Readonly<{
  question: CurrencyQuestion;
  pending: boolean;
  failed: boolean;
  /** `alsoCompany`: the person ticked the (unticked by default) box, so the company currency is confirmed with this answer. */
  onAnswer: (currency: string, alsoCompany: boolean) => void;
  /** The company currency is not confirmed yet and this person may confirm it: the same answer can do both, by their choice. */
  offerCompanyCurrency?: boolean;
}>) {
  const { t } = useI18n();
  const copy = t.heldRows.fileCurrency;
  const [other, setOther] = useState(false);
  const [typed, setTyped] = useState("");
  // Offered unticked: no default answer. The company currency changes only when the person ticks the box.
  const [alsoCompany, setAlsoCompany] = useState(false);
  const file = question.filename ?? question.job_id;
  const count = String(question.rows);

  if (!question.answerable) {
    return (
      <Card className="space-y-1 p-4" data-testid="file-currency-card">
        <p className="text-sm text-muted-foreground">{fill(copy.mixed, { file, codes: question.mentioned.join(", ") })}</p>
      </Card>
    );
  }

  const code = question.suggested;
  const decided = code && !other;
  const chosen = decided ? code : typed;
  const offer = offerCompanyCurrency && chosen.length === 3;
  return (
    <Card className="space-y-3 p-4" data-testid="file-currency-card">
      <p className="text-sm font-semibold">
        {decided ? fill(copy.title, { count, code }) : fill(copy.pickTitle, { count })}
      </p>
      {code && <p className="text-sm text-muted-foreground">{fill(question.fixed ? copy.bodyMentioned : copy.body, { file, count, code })}</p>}
      {code && !offerCompanyCurrency && !question.fixed && <p className="text-sm text-muted-foreground">{copy.noCompanyChange}</p>}
      {offer && (
        <div className="space-y-1">
          <label className="flex items-center gap-2 text-sm font-medium">
            <input type="checkbox" checked={alsoCompany} onChange={(e) => setAlsoCompany(e.target.checked)} disabled={pending} />
            {fill(copy.companyOffer, { code: chosen })}
          </label>
          <p className="text-xs text-muted-foreground">{fill(copy.companyOfferHint, { code: chosen })}</p>
        </div>
      )}
      <div className="flex flex-wrap items-end gap-2">
        {decided && (
          <Button disabled={pending} onClick={() => onAnswer(code, offer && alsoCompany)}>
            {fill(copy.yes, { count, code })}
          </Button>
        )}
        {decided && !question.fixed && (
          <Button variant="outline" disabled={pending} onClick={() => setOther(true)}>{copy.other}</Button>
        )}
        {!decided && (
          <>
            <div>
              <label htmlFor={`file-currency-${question.job_id}`} className="mb-1 block text-xs font-medium">{copy.otherLabel}</label>
              <Input
                id={`file-currency-${question.job_id}`}
                maxLength={3}
                className="w-24"
                placeholder="TRY"
                value={typed}
                onChange={(e) => setTyped(e.target.value.toUpperCase())}
              />
            </div>
            <Button disabled={pending || typed.length !== 3} onClick={() => onAnswer(typed, offer && alsoCompany)}>{copy.otherYes}</Button>
          </>
        )}
      </div>
      {failed && <p role="alert" className="text-sm text-destructive">{copy.failed}</p>}
    </Card>
  );
}
