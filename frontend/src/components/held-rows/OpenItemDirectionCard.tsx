"use client";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import type { FileAnswer, FileQuestion } from "@/lib/api/heldRows";

type Copy = ReturnType<typeof useI18n>["t"]["heldRows"];
type Column = { name: string; role: string | null };

/** A list of open invoices asks in these two cases only; every other reason keeps the statement card. */
export function isOpenItemQuestion(file: FileQuestion): boolean {
  return (
    file.question?.document_kind === "open_items" &&
    (file.reason === "convention_unverified" || file.reason === "no_signal")
  );
}

const capital = (word: string) => (word ? word.charAt(0).toLocaleUpperCase("tr-TR") + word.slice(1) : word);

function money(raw: string | undefined): string {
  const value = Number(raw);
  if (!raw || Number.isNaN(value)) return raw ?? "";
  return value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** One real row of the file in one line: who, the amount, and the word the file wrote for it (its column, or its type cell). */
function exampleLine(file: FileQuestion, copy: Copy): string | null {
  const q = file.question;
  const sample = q?.samples?.[0];
  if (!q || !sample) return null;
  const column = q.columns
    .filter((c) => c.role === "debit" || c.role === "credit")
    .find((c) => (sample[c.role as string] ?? "") !== "");
  const word = capital(column ? column.name : (sample.direction ?? ""));
  const amount = money(sample.amount ?? (column ? sample[column.role as string] : ""));
  const text = column ? copy.openExampleColumn : copy.openExampleValue;
  return word && amount ? text.replace("{name}", sample.description ?? "").replace("{amount}", amount).replace("{word}", word) : null;
}

function questionText(file: FileQuestion, copy: Copy, labelIn: string | undefined): string {
  if (file.reason === "no_signal") return copy.openQuestionAll;
  if (!labelIn) return copy.openQuestionPlain;
  const split = (file.question?.columns ?? []).some((c) => c.role === "debit" || c.role === "credit");
  return (split ? copy.openQuestionColumn : copy.openQuestionValue).replace("{label}", labelIn);
}

function optionText(answer: FileAnswer, copy: Copy, labelIn: string | undefined, labelOut: string | undefined): string {
  const fill = (text: string) => text.replace("{in}", labelIn ?? "").replace("{out}", labelOut ?? "");
  if (answer === "only_income") return copy.openAllIn;
  if (answer === "only_expense") return copy.openAllOut;
  if (answer === "mixed") return (copy.fileOptions as Record<string, string>).mixed;
  if (!labelIn) return (copy.fileOptions as Record<string, string>)[answer] ?? answer;
  if (answer === "as_read") return fill(labelOut ? copy.openAsReadBoth : copy.openAsRead);
  return fill(labelOut ? copy.openInvertedBoth : copy.openInverted);
}

/**
 * The one question for a LIST OF OPEN INVOICES whose Alacak/Borç words do not say whose books they are written from.
 * It is asked in the owner's words (is this owed to you, or do you have to pay it?), shows one real row of the file, and
 * has nothing of a bank statement in it: no account, no "money out", no raw column list.
 */
export function OpenItemDirectionCard({
  file,
  pending,
  onAnswer,
}: Readonly<{
  file: FileQuestion;
  pending: boolean;
  onAnswer: (answer: FileAnswer, remember: boolean, standing?: boolean) => void;
}>) {
  const { t } = useI18n();
  const copy = t.heldRows;
  const mapping = file.question?.mapping ?? [];
  const labelIn = mapping.find((m) => m.means === "income")?.label;
  const labelOut = mapping.find((m) => m.means === "expense")?.label;
  const example = exampleLine(file, copy);
  return (
    <Card className="space-y-3 p-4" data-testid="open-item-direction">
      <div className="flex flex-wrap justify-between gap-2">
        <p className="text-sm font-semibold">{copy.openTitle}</p>
        <p className="text-xs text-muted-foreground">{copy.fileRows.replace("{count}", String(file.rows))}</p>
      </div>
      <p className="text-sm font-medium">{questionText(file, copy, labelIn ? capital(labelIn) : undefined)}</p>
      {example && <p className="text-sm">{example}</p>}
      <p className="text-sm text-muted-foreground">{copy.openBody}</p>
      <p className="text-xs text-muted-foreground">{copy.openNotRemembered}</p>
      <div className="flex flex-wrap gap-2">
        {file.options.map((answer) => (
          <Button
            key={answer}
            variant={answer === "mixed" || answer === "only_income" || answer === "only_expense" ? "outline" : "default"}
            disabled={pending}
            onClick={() => onAnswer(answer, false)}
          >
            {optionText(answer, copy, labelIn ? capital(labelIn) : undefined, labelOut ? capital(labelOut) : undefined)}
          </Button>
        ))}
      </div>
    </Card>
  );
}
