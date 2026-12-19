"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import type { FileAnswer, FileQuestion } from "@/lib/api/heldRows";

const SAMPLE_COLUMNS = ["date", "description", "amount", "debit", "credit", "direction", "balance"];

/**
 * ONE question for a whole statement file whose direction nobody could place: what was detected, a few
 * sample rows, and the options. The answer is applied to every row of the file by the server, so the
 * person answers once instead of once per row.
 */
export function FileDirectionCard({
  file,
  pending,
  canRemember,
  onAnswer,
}: Readonly<{
  file: FileQuestion;
  pending: boolean;
  canRemember: boolean;
  onAnswer: (answer: FileAnswer, remember: boolean, standing?: boolean) => void;
}>) {
  const { t } = useI18n();
  const copy = t.heldRows;
  // A list of invoices is asked in the words of an invoice list (alacak / borç), never of a bank statement (giriş / çıkış).
  const invoices = file.question?.document_kind === "open_items";
  // Never ticked for the person: remembering turns an answer into a standing rule, which is theirs to choose (rehearsal 7).
  const [remember, setRemember] = useState(false);
  const [standing, setStanding] = useState(false);
  const roles = copy.fileRoles as Record<string, string>;
  const options = copy.fileOptions as Record<string, string>;
  const openSignOptions = copy.openSignOptions as Record<string, string>;
  const columns = file.question?.columns ?? [];
  const samples = file.question?.samples ?? [];
  const shown = SAMPLE_COLUMNS.filter((role) => samples.some((s) => role in s));
  // Only a convention (or a balance that contradicts the columns) is a property of the statement FORMAT;
  // "this file holds only one kind" is a statement about one file and is never remembered.
  // A list of invoices is never remembered as a format: a receivables list and a payables list look the same.
  const rememberable =
    !invoices &&
    (file.reason === "convention_unverified" || file.reason === "balance_contradicts" || file.reason === "sign_unconfirmed");
  // A convention is only worth remembering for a known account; without one it could never be checked. The sign of
  // an export is a fact about the export's format, so a sign answer does not need the account.
  const needsAccount = file.reason === "convention_unverified";
  const storable = rememberable && canRemember && (file.identity || !needsAccount);
  const mapping = file.question?.mapping ?? [];
  // The earlier answer for the same header words, not evidenced as the same source: asked again with it pre-selected.
  const previous = file.reason === "sign_unconfirmed" ? (file.previous ?? file.question?.previous ?? null) : null;
  const suggested = file.reason === "sign_unconfirmed" ? (file.question?.suggested ?? null) : null;
  const preselect = previous?.answer ?? suggested?.answer ?? null;
  const previousOption = previous ? (copy.fileOptions as Record<string, string>)[previous.answer] : null;
  // An identity-less file may become a standing rule, only by this explicit choice.
  const canStand = file.reason === "sign_unconfirmed" && !file.identity && storable;
  const outLabel = mapping.find((m) => m.means === "expense")?.label;
  const body = {
    no_signal: copy.fileBodyNoSignal,
    balance_contradicts: copy.fileBodyBalance,
    convention_unverified: copy.fileBodyConvention,
    balance_inconclusive: copy.fileBodyInconclusive,
    sign_unconfirmed: invoices
      ? file.question?.uniform ? copy.openSignBodyUniform : copy.openSignBody
      : file.question?.uniform ? copy.fileBodySignUniform : copy.fileBodySign,
  }[file.reason];
  const totals = file.question?.totals_by_currency ?? [];
  const money = (kurus: number, code: string) => {
    const number = (kurus / 100).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return code ? `${number} ${code}` : number;
  };
  const inWord = invoices ? copy.openReceivable : copy.income;
  const outWord = invoices ? copy.openPayable : copy.expense;
  const meaning = (m: { label: string; means: string }) => `${m.label} → ${m.means === "expense" ? outWord : inWord}`;
  const reading = (t: (typeof totals)[number]) =>
    (invoices ? copy.openSignReading : copy.fileSignReading)
      .replace("{inIncome}", money(t.as_read.income, t.currency))
      .replace("{inExpense}", money(t.as_read.expense, t.currency))
      .replace("{outIncome}", money(t.inverted.income, t.currency))
      .replace("{outExpense}", money(t.inverted.expense, t.currency));

  return (
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap justify-between gap-2">
        <p className="text-sm font-semibold">{invoices ? copy.openTitle : copy.fileTitle}</p>
        <p className="text-xs text-muted-foreground">{copy.fileRows.replace("{count}", String(file.rows))}</p>
      </div>
      {file.reason === "convention_unverified" && outLabel && (
        <p className="text-sm font-medium">{copy.fileConventionQuestion.replace("{label}", outLabel)}</p>
      )}
      {file.reason === "sign_unconfirmed" && (
        <p className="text-sm font-medium">{invoices ? copy.openSignQuestion : copy.fileSignQuestion}</p>
      )}
      {previous && (
        <p className="rounded-md border p-2 text-sm" data-testid="previous-answer">
          {copy.filePreviousAnswer
            .replace("{answer}", previousOption ?? previous.answer)
            .replace("{source}", previous.account ?? previous.columns)}
        </p>
      )}
      {suggested && !previous && <p className="text-sm" data-testid="suggested-answer">{copy.fileSuggested}</p>}
      <p className="text-sm text-muted-foreground">{body}</p>
      {file.reason === "sign_unconfirmed" && totals.length > 0 && (
        <div className="space-y-0.5 text-xs text-muted-foreground" data-testid="sign-totals">
          {totals.map((t) => (
            <p key={t.currency || "none"} className="m-0">{reading(t)}</p>
          ))}
        </div>
      )}
      {mapping.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {copy.fileConventionMapping.replace("{mapping}", mapping.map(meaning).join(" · "))}
        </p>
      )}
      {file.question?.note && (file.reason === "balance_inconclusive" || file.question.chain_break) && (
        <p className="text-xs text-muted-foreground">{file.question.note}</p>
      )}

      {columns.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {copy.fileColumns}:{" "}
          {columns.map((c) => (c.role ? `${c.name} (${roles[c.role] ?? c.role})` : c.name)).join(" · ")}
        </p>
      )}
      {samples.length > 0 && (
        <div className="overflow-x-auto">
          <p className="mb-1 text-xs font-medium text-muted-foreground">{copy.fileSamples}</p>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-muted-foreground">
                {shown.map((role) => (
                  <th key={role} className="pr-3 font-medium">{roles[role] ?? role}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {samples.map((sample, i) => (
                <tr key={`${file.file_key}-${i}`}>
                  {shown.map((role) => (
                    <td key={role} className="pr-3 tabular-nums">{sample[role] ?? ""}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {storable && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          {copy.fileRemember}
        </label>
      )}
      {canStand && remember && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={standing} onChange={(e) => setStanding(e.target.checked)} />
          {copy.fileStanding}
        </label>
      )}
      {rememberable && !canRemember && <p className="text-xs text-muted-foreground">{copy.fileRememberDenied}</p>}
      {rememberable && canRemember && !storable && (
        <p className="text-xs text-muted-foreground">{copy.fileNoAccount}</p>
      )}
      <div className="flex flex-wrap gap-2">
        {[...file.options]
          .sort((a, b) => Number(b === preselect) - Number(a === preselect))
          .map((answer) => (
            <Button
              key={answer}
              variant={answer === "mixed" || answer === "only_income" || answer === "only_expense" ? "outline" : "default"}
              disabled={pending}
              aria-pressed={answer === preselect}
              onClick={() => onAnswer(answer, storable && remember && answer !== "mixed", canStand && standing && answer !== "mixed")}
            >
              {answer === previous?.answer ? `${copy.fileConfirm}: ` : ""}
              {invoices ? (openSignOptions[answer] ?? options[answer] ?? answer) : (options[answer] ?? answer)}
            </Button>
          ))}
      </div>
    </Card>
  );
}
