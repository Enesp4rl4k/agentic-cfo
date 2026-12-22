"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useI18n } from "@/hooks/useI18n";
import type { CurrencyGroup, CurrencyGroupFile } from "@/lib/api/heldRows";

const fill = (template: string, values: Record<string, string>) =>
  Object.entries(values).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, v), template);

const COMMON = ["TRY", "USD", "EUR", "GBP"];
const OTHER = "__other__";

/**
 * A text PDF that shows several accounts and names no currency for its rows: one choice per account block, or one for the
 * whole file when the blocks cannot be told apart (said plainly). Nothing is pre-selected and nothing is applied before the
 * person presses the button that names the count and the currency. A block whose balances do not hold together cannot be
 * answered here: it says why and its rows keep waiting for the row-by-row answers below.
 */
function GroupChoice({
  file,
  group,
  pending,
  onAnswer,
}: Readonly<{
  file: CurrencyGroupFile;
  group: CurrencyGroup;
  pending: boolean;
  onAnswer: (groupNo: number, currency: string) => void;
}>) {
  const { t } = useI18n();
  const copy = t.heldRows.currencyGroups;
  const [picked, setPicked] = useState("");
  const [typed, setTyped] = useState("");
  const code = picked === OTHER ? typed : picked;
  const valid = code.length === 3;
  const count = String(group.rows);
  const selectId = `currency-group-${file.job_id}-${group.no}`;
  const title = file.whole_file
    ? null
    : group.title
      ? fill(copy.groupTitleNamed, { no: String(group.no), title: group.title })
      : fill(copy.groupTitle, { no: String(group.no) });
  const range = group.first_date && group.last_date ? { from: group.first_date, to: group.last_date } : null;

  return (
    <div className="space-y-2 rounded-md border p-3" data-testid={`currency-group-${group.no}`}>
      {title && <p className="text-sm font-semibold">{title}</p>}
      <p className="text-xs text-muted-foreground">
        {range ? fill(copy.meta, { count, ...range }) : fill(copy.metaNoDates, { count })}
      </p>
      {group.samples.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {copy.firstRows} {group.samples.join(" · ")}
        </p>
      )}
      {file.whole_file && <p className="text-sm font-medium">{fill(copy.wholeFile, { count })}</p>}
      {group.chain.state === "broken" ? (
        <div role="note" className="space-y-1 text-sm">
          <p>{copy.cannotNow}</p>
          {group.chain.reason && <p className="text-muted-foreground">{group.chain.reason}</p>}
        </div>
      ) : (
        <>
          {group.chain.state === "unchecked" && <p className="text-xs text-muted-foreground">{group.chain.reason ?? copy.notChecked}</p>}
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <label htmlFor={selectId} className="mb-1 block text-xs font-medium">{copy.chooseLabel}</label>
              <select
                id={selectId}
                className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                value={picked}
                disabled={pending}
                onChange={(e) => setPicked(e.target.value)}
              >
                <option value="">{copy.choosePlaceholder}</option>
                {COMMON.map((c) => <option key={c} value={c}>{c}</option>)}
                <option value={OTHER}>{copy.otherOption}</option>
              </select>
            </div>
            {picked === OTHER && (
              <div>
                <label htmlFor={`${selectId}-other`} className="mb-1 block text-xs font-medium">{copy.otherLabel}</label>
                <Input
                  id={`${selectId}-other`}
                  maxLength={3}
                  className="w-24"
                  value={typed}
                  onChange={(e) => setTyped(e.target.value.toUpperCase())}
                />
              </div>
            )}
            <Button disabled={pending || !valid} onClick={() => onAnswer(group.no, code)}>
              {fill(file.whole_file ? copy.wholeYes : copy.yes, { count, code: valid ? code : copy.codePlaceholder })}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

export function CurrencyGroupsCard({
  file,
  pending,
  error,
  onAnswer,
}: Readonly<{
  file: CurrencyGroupFile;
  pending: boolean;
  /** What went wrong with the last answer, in the server's own plain words (nothing changed). */
  error: string | null;
  onAnswer: (groupNo: number, currency: string) => void;
}>) {
  const { t } = useI18n();
  const copy = t.heldRows.currencyGroups;
  return (
    <Card className="space-y-3 p-4" data-testid="currency-groups-card">
      <p className="text-sm">{fill(copy.intro, { file: file.filename ?? file.job_id })}</p>
      {file.groups.map((group) => (
        <GroupChoice key={group.no} file={file} group={group} pending={pending} onAnswer={onAnswer} />
      ))}
      {!file.whole_file && file.groups.length > 1 && <p className="text-xs text-muted-foreground">{copy.separate}</p>}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </Card>
  );
}
