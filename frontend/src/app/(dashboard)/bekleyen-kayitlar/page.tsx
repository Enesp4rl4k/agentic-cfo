"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { GuestSampleBadge } from "@/components/demo/GuestSampleBadge";
import { PageHead } from "@/components/brand-app/PageHead";
import { invalidateLedgerReaders } from "@/hooks/useLedgerRefresh";
import { useI18n } from "@/hooks/useI18n";
import { formatCurrencyExact } from "@/lib/utils";
import { formatDate } from "@/lib/format-date";
import { parseAmountToCents } from "@/lib/cek-senet";
import { serverSentence } from "@/lib/api/errors";
import { getJobStatus } from "@/lib/api/cfo";
import { IngestCounts } from "@/components/held-rows/IngestCounts";
import { DirectionMappings } from "@/components/held-rows/DirectionMappings";
import { DecisionHistoryToggle } from "@/components/decisions/DecisionHistoryToggle";
import { BaseCurrencyCard } from "@/components/org/BaseCurrencyCard";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { hasRoleClass } from "@/lib/roles";
import { FileDirectionCard } from "@/components/held-rows/FileDirectionCard";
import { FileCurrencyCard } from "@/components/held-rows/FileCurrencyCard";
import { CurrencyGroupsCard } from "@/components/held-rows/CurrencyGroupsCard";
import { isOpenItemQuestion, OpenItemDirectionCard } from "@/components/held-rows/OpenItemDirectionCard";
import {
  answerCurrencyGroup,
  answerFileCurrency,
  answerFileDirection,
  confirmBaseCurrency,
  getBaseCurrency,
  listCurrencyGroups,
  listCurrencyQuestions,
  listDirectionMappings,
  listFileQuestions,
  listHeldRows,
  rejectHeldRows,
  releaseHeldRows,
  revokeDirectionMapping,
  undoCurrencyGroup,
  type HeldAction,
  type HeldCorrection,
  type HeldRow,
} from "@/lib/api/heldRows";

const HELD_KEY = ["held-rows"];

/** What a row still lacks to be accepted: the fields a person must supply. */
function lacking(row: HeldRow): Array<keyof HeldCorrection> {
  const out: Array<keyof HeldCorrection> = [];
  if (!row.currency) out.push("currency");
  if (!row.type) out.push("type");
  if (!row.amount_cents) out.push("amount_cents");
  if (row.reasons.includes("date_unreadable") || row.reasons.includes("date_ambiguous")) out.push("transaction_date");
  return out;
}

/**
 * Rows the system would not book alone. Each shows its source document, what was extracted and the
 * reason it waits; the person accepts it as it is, corrects what was the problem and accepts it, or
 * rejects it. These rows are in no total until accepted.
 */
export default function BekleyenKayitlarPage() {
  const { t } = useI18n();
  const copy = t.heldRows;
  const { org } = useOrgSettings();
  const queryClient = useQueryClient();
  const jobId = useSearchParams()?.get("job") ?? undefined;
  const [failed, setFailed] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<HeldCorrection>({});
  // The amount is typed the way it is written (lira, "1.500,50"), never in minor units: it is converted on save.
  const [amountText, setAmountText] = useState("");
  const [amountBad, setAmountBad] = useState(false);
  const startEditing = (id: string | null) => {
    setEditing(id);
    setDraft({});
    setAmountText("");
    setAmountBad(false);
  };

  const rows = useQuery({ queryKey: [...HELD_KEY, jobId ?? "all"], queryFn: () => listHeldRows(jobId) });
  const upload = useQuery({
    queryKey: ["job-ingest", jobId],
    queryFn: () => getJobStatus(jobId as string),
    enabled: Boolean(jobId),
  });
  const files = useQuery({ queryKey: [...HELD_KEY, "files"], queryFn: listFileQuestions });
  const mappings = useQuery({ queryKey: [...HELD_KEY, "mappings"], queryFn: listDirectionMappings });
  const currencyFiles = useQuery({ queryKey: [...HELD_KEY, "currency-files"], queryFn: listCurrencyQuestions });
  const currencyGroups = useQuery({ queryKey: [...HELD_KEY, "currency-groups"], queryFn: listCurrencyGroups });
  // The last block answer, kept so that it can be taken back from here (all its rows, or none).
  const [lastGroupAnswer, setLastGroupAnswer] = useState<{ decisionIds: string[]; currency: string; rows: number; left: number; figuresUpdated: boolean } | null>(null);
  const [groupMessage, setGroupMessage] = useState<string | null>(null);
  const { data: session } = useSession();
  const baseCurrency = useQuery({ queryKey: ["base-currency"], queryFn: () => getBaseCurrency() });
  // The same answer can also confirm the company currency, only when it is still open and this person may confirm it.
  const offerCompanyCurrency = hasRoleClass(session?.user?.role, "decider") && baseCurrency.data?.confirmed === false;

  const refreshed = () => {
    setFailed(false);
    startEditing(null);
    for (const key of [HELD_KEY, ["base-currency"]]) queryClient.invalidateQueries({ queryKey: key });
    void invalidateLedgerReaders(queryClient);
  };
  const answer = useMutation({
    mutationFn: ({ release, action }: { release: boolean; action: HeldAction }) =>
      release ? releaseHeldRows(action) : rejectHeldRows(action),
    onSuccess: refreshed,
    onError: () => setFailed(true),
  });
  const fileAnswer = useMutation({
    mutationFn: (v: Parameters<typeof answerFileDirection>[0]) => answerFileDirection(v),
    onSuccess: refreshed,
    onError: () => setFailed(true),
  });
  const fileCurrency = useMutation({
    mutationFn: async (v: { jobId: string; currency: string; alsoCompany: boolean }) => {
      await answerFileCurrency(v.jobId, v.currency);
      if (!v.alsoCompany) return;
      // The person left the visible box ticked. If the server wants an acknowledgement (other currencies are in the
      // ledger) it is not given for them: the company-currency card stays and asks, as it always does.
      try {
        await confirmBaseCurrency(v.currency, false);
      } catch {
        /* the file's rows are accepted; the company currency is still the card's question */
      }
    },
    onSuccess: () => {
      refreshed();
      for (const key of [["held-analyses"], ["jobs"], ["job"], ["dashboard"]]) queryClient.invalidateQueries({ queryKey: key });
    },
    onError: () => setFailed(true),
  });
  // The shared client rejects with an Error whose message is the server's sentence (no `.response` on it).
  const serverWords = (e: unknown, fallback: string) => serverSentence(e) ?? fallback;
  // The unit beside the amount box: the row's own currency ("TL" for lira), or the one being typed for it.
  const unitOf = (row: HeldRow) => {
    const code = (row.currency ?? draft.currency ?? "").trim().toUpperCase();
    return code === "TRY" ? "TL" : /^[A-Z]{3}$/.test(code) ? code : "";
  };
  const saveCorrection = (row: HeldRow, needsAmount: boolean) => {
    let corrected = draft;
    if (needsAmount) {
      const cents = parseAmountToCents(amountText);
      // An amount that cannot be read as written is not guessed at and not sent: "1500.50" would otherwise book another figure.
      if (cents === null) {
        setAmountBad(true);
        return;
      }
      corrected = { ...draft, amount_cents: cents };
    }
    setAmountBad(false);
    answer.mutate({ release: true, action: { ids: [row.id], corrections: { [row.id]: corrected } } });
  };
  const groupAnswer = useMutation({
    mutationFn: (v: { jobId: string; groupNo: number; currency: string }) => answerCurrencyGroup(v.jobId, v.groupNo, v.currency),
    onSuccess: (res) => {
      refreshed();
      setGroupMessage(null);
      setLastGroupAnswer({
        decisionIds: res.decision_ids,
        currency: res.currency,
        rows: res.resolved,
        left: res.still_waiting_in_file,
        figuresUpdated: res.figures_updated,
      });
      for (const key of [["held-analyses"], ["jobs"], ["job"], ["dashboard"]]) queryClient.invalidateQueries({ queryKey: key });
    },
    onError: (e) => setGroupMessage(serverWords(e, copy.currencyGroups.failed)),
  });
  // Nothing is shown as done that is not: the figures move only when the ledger took the file in (a run completes with its last row).
  const groupAnswerText = (a: { rows: number; currency: string; left: number; figuresUpdated: boolean }) => {
    const g = copy.currencyGroups;
    const template = a.figuresUpdated ? g.done : a.left > 0 ? g.recordedWaiting : g.recordedOther;
    return template.replace("{count}", String(a.rows)).replace("{code}", a.currency).replace("{left}", String(a.left));
  };
  const groupUndo = useMutation({
    mutationFn: (ids: string[]) => undoCurrencyGroup(ids),
    onSuccess: () => {
      refreshed();
      setLastGroupAnswer(null);
      setGroupMessage(copy.currencyGroups.undone);
    },
    onError: (e) => setGroupMessage(serverWords(e, copy.currencyGroups.undoFailed)),
  });
  const forget = useMutation({
    mutationFn: (id: string) => revokeDirectionMapping(id),
    onSuccess: refreshed,
    onError: () => setFailed(true),
  });

  // Rows of a file waiting on its one question are answered through that question, not one by one.
  // Likewise the rows of a file whose one question is its currency (FileCurrencyCard): they are released together.
  const currencyQuestions = currencyFiles.data ?? [];
  const byCurrency = new Set(currencyQuestions.filter((q) => q.answerable).map((q) => q.job_id));
  const onlyCurrency = (r: HeldRow) => r.reasons.length > 0 && r.reasons.every((c) => c === "currency_unknown" || c === "currency_unreadable");
  const list = (rows.data ?? []).filter((r) => !r.direction_file && !(byCurrency.has(r.job_id) && onlyCurrency(r)));
  const fileList = files.data?.files ?? [];
  const canRemember = files.data?.canRemember ?? false;
  const reasonText = (code: string) => (copy.reasons as Record<string, string>)[code] ?? copy.reasons.unknown;  // a code with no wording is never shown raw
  // The opening-balance question is "devir mi, gerçek hareket mi?": its two buttons answer it in those words (release = a real
  // movement, which counts; reject = an opening balance, which counts for nothing). Other questions keep the general words.
  const openingKind = (reasons: string[]) => reasons.find((c) => c.startsWith("opening_or_"));
  // A possible total is asked the same way: "toplam satırı mı, gerçek hareket mi?".
  const isTotal = (reasons: string[]) => reasons.includes("summary_suspect");
  const looksLike = (reasons: string[]) => (openingKind(reasons) ? copy.openingLooks : isTotal(reasons) ? copy.summaryLooks : null);
  const evidenceText = (row: HeldRow) =>
    (copy.summaryEvidence as Record<string, string>)[row.summary_evidence?.code ?? ""]?.replace("{count}", String(row.summary_evidence?.count ?? ""));
  const releaseLabel = (reasons: string[]) => {
    const kind = openingKind(reasons);
    if (!kind) return isTotal(reasons) ? copy.openingIsMovement : copy.release;
    return kind === "opening_or_deposit" ? copy.openingIsDeposit : kind === "opening_or_withdrawal" ? copy.openingIsWithdrawal : copy.openingIsMovement;
  };
  const rejectLabel = (reasons: string[]) => (openingKind(reasons) ? copy.openingIsBalance : isTotal(reasons) ? copy.summaryIsTotal : copy.reject);
  const sameDocument = (row: HeldRow) =>
    row.document_id ? list.filter((o) => o.job_id === row.job_id && o.document_id === row.document_id) : [];

  return (
    <div className="space-y-4 p-5">
      <PageHead title={copy.title} subtitle={copy.subtitle} />
      <GuestSampleBadge />
      {jobId && <IngestCounts ingest={upload.data?.ingest} />}
      {failed && <p role="alert" className="text-sm text-destructive">{copy.actionFailed}</p>}
      {rows.isError && <p role="alert" className="text-sm text-destructive">{copy.failed}</p>}

      {lastGroupAnswer && (
        <Card className="flex flex-wrap items-center gap-3 p-3" data-testid="currency-group-done">
          <p className="text-sm">
            {groupAnswerText(lastGroupAnswer)}
          </p>
          <Button variant="outline" disabled={groupUndo.isPending} onClick={() => groupUndo.mutate(lastGroupAnswer.decisionIds)}>
            {copy.currencyGroups.undo}
          </Button>
        </Card>
      )}
      {!lastGroupAnswer && groupMessage === copy.currencyGroups.undone && <p role="status" className="text-sm">{groupMessage}</p>}

      {(currencyGroups.data ?? []).map((file) => (
        <CurrencyGroupsCard
          key={`groups-${file.job_id}`}
          file={file}
          pending={groupAnswer.isPending}
          error={groupMessage !== copy.currencyGroups.undone ? groupMessage : null}
          onAnswer={(groupNo, currency) => groupAnswer.mutate({ jobId: file.job_id, groupNo, currency })}
        />
      ))}

      {currencyQuestions.map((question) => (
        <FileCurrencyCard
          key={`currency-${question.job_id}`}
          question={question}
          pending={fileCurrency.isPending}
          failed={fileCurrency.isError}
          offerCompanyCurrency={offerCompanyCurrency}
          onAnswer={(currency, alsoCompany) => fileCurrency.mutate({ jobId: question.job_id, currency, alsoCompany })}
        />
      ))}

      {fileList.map((file) => (
        <div key={`${file.job_id}-${file.file_key}`} className="space-y-2">
          {isOpenItemQuestion(file) ? (
            <OpenItemDirectionCard
              file={file}
              pending={fileAnswer.isPending}
              onAnswer={(answer, remember) =>
                fileAnswer.mutate({ job_id: file.job_id, file_key: file.file_key, answer, remember })
              }
            />
          ) : (
            <FileDirectionCard
              file={file}
              pending={fileAnswer.isPending}
              canRemember={canRemember}
              onAnswer={(answer, remember, standing) =>
                fileAnswer.mutate({ job_id: file.job_id, file_key: file.file_key, answer, remember, ...(standing ? { standing } : {}) })
              }
            />
          )}
          <DecisionHistoryToggle targetType="statement_file" targetId={file.file_key} />
        </div>
      ))}

      {!rows.isLoading && !rows.isError && list.length === 0 && fileList.length === 0 && currencyQuestions.length === 0 && (
        <p className="text-sm text-muted-foreground">{copy.empty}</p>
      )}

      <ul className="space-y-3">
        {list.map((row) => {
          const missing = lacking(row);
          const mates = sameDocument(row);
          return (
            <li key={row.id}>
              <Card className="space-y-2 p-4">
                <div className="flex flex-wrap justify-between gap-2">
                  <div>
                    <p className="text-sm font-medium">{row.description ?? row.vendor ?? "—"}</p>
                    <p className="text-xs text-muted-foreground">
                      {copy.from}: {row.source.filename ?? row.source.job_id}
                    </p>
                  </div>
                  <div className="text-right text-sm tabular-nums">
                    {/* One currency mark: the amount in the row's OWN currency (never the company symbol plus the row's code). */}
                    {row.amount_cents ? formatCurrencyExact(row.amount_cents / 100, row.currency, org?.locale || "tr-TR", copy.unknownCurrency) : copy.unknownAmount}
                    {row.currency_assumed && <span className="ml-1 text-xs text-muted-foreground">({copy.assumedCurrency})</span>}
                    <p className="text-xs text-muted-foreground">
                      {row.transaction_date ? formatDate(row.transaction_date, org?.locale || "tr-TR") : copy.unknownDate} ·{" "}
                      {row.type ? (row.type === "income" ? copy.income : copy.expense) : copy.unknownDirection}
                    </p>
                  </div>
                </div>
                {looksLike(row.reasons) && <p className="text-sm font-medium text-amber-500">{looksLike(row.reasons)}</p>}
                {evidenceText(row) && <p className="text-xs text-muted-foreground">{evidenceText(row)}</p>}
                <p className="text-xs text-amber-500">{row.reasons.map(reasonText).join(" · ")}</p>

                {editing === row.id && (
                  <div className="flex flex-wrap items-end gap-2">
                    {missing.includes("type") && (
                      <select
                        aria-label={copy.direction}
                        className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                        value={draft.type ?? ""}
                        onChange={(e) => setDraft({ ...draft, type: (e.target.value || undefined) as HeldCorrection["type"] })}
                      >
                        <option value="">{copy.direction}</option>
                        <option value="income">{copy.income}</option>
                        <option value="expense">{copy.expense}</option>
                      </select>
                    )}
                    {missing.includes("currency") && (
                      <Input aria-label={copy.currency} maxLength={3} className="w-24" placeholder="TRY"
                        onChange={(e) => setDraft({ ...draft, currency: e.target.value })} />
                    )}
                    {missing.includes("transaction_date") && (
                      <Input aria-label={copy.date} type="date" className="w-40"
                        onChange={(e) => setDraft({ ...draft, transaction_date: e.target.value })} />
                    )}
                    {missing.includes("amount_cents") && (
                      <label className="flex flex-col gap-1 text-xs text-muted-foreground">
                        <span>{unitOf(row) ? `${copy.amount} (${unitOf(row)})` : copy.amount}</span>
                        <Input type="text" inputMode="decimal" className="w-36" placeholder={copy.amountExample}
                          value={amountText} aria-invalid={amountBad}
                          onChange={(e) => { setAmountText(e.target.value); setAmountBad(false); }} />
                      </label>
                    )}
                    <Button onClick={() => saveCorrection(row, missing.includes("amount_cents"))}>
                      {copy.save}
                    </Button>
                    <Button variant="ghost" onClick={() => startEditing(null)}>{copy.cancel}</Button>
                    {amountBad && <p role="alert" className="w-full text-sm text-destructive">{copy.amountInvalid}</p>}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <Button
                    disabled={missing.length > 0}
                    title={missing.length > 0 ? copy.blocked : undefined}
                    onClick={() => answer.mutate({ release: true, action: { ids: [row.id] } })}
                  >
                    {releaseLabel(row.reasons)}
                  </Button>
                  {missing.length > 0 && (
                    <Button variant="outline" onClick={() => startEditing(row.id)}>
                      {copy.correct}
                    </Button>
                  )}
                  <Button variant="outline" onClick={() => answer.mutate({ release: false, action: { ids: [row.id] } })}>
                    {rejectLabel(row.reasons)}
                  </Button>
                  {mates.length > 1 && (
                    <Button
                      variant="ghost"
                      onClick={() => answer.mutate({ release: true, action: { document_id: row.document_id ?? undefined, job_id: row.job_id } })}
                    >
                      {copy.releaseGroup} ({mates.length})
                    </Button>
                  )}
                </div>
                <DecisionHistoryToggle targetType="held_transaction" targetId={row.id} />
              </Card>
            </li>
          );
        })}
      </ul>

      {/* The questions about the uploaded files and rows come first; the company currency and the remembered answers are below them. */}
      <BaseCurrencyCard orgId={org?.org_id} />

      <DirectionMappings
        mappings={mappings.data ?? []}
        status={mappings.isLoading ? "loading" : mappings.isError ? "error" : "ready"}
        pending={forget.isPending}
        canRevoke={canRemember}
        onRevoke={(id) => forget.mutate(id)}
      />
    </div>
  );
}
