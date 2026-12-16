"use client";

import { useEffect, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RetryError } from "@/components/ui/retry-error";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { ReminderRecipient } from "@/components/bu-hafta/ReminderRecipient";
import { ReminderBasis, ReminderHistory, ReminderPromiseBanner, ReminderUnknowns } from "@/components/bu-hafta/ReminderBasis";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { getReminderDraft, recordReminderPrepared, type ReminderAction, type ReminderDraft, type ReminderTone } from "@/lib/api/reminder-drafts";
import { isForbidden } from "@/lib/forbidden";
import { mailtoLink, whatsappLink } from "@/lib/reminder-links";

export const REMINDER_CUSTOMERS_KEY = ["reminder-customers"];
const TONES: ReminderTone[] = ["nazik", "ikinci", "son"];
const buttonClass =
  "inline-flex min-h-[44px] items-center justify-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-accent disabled:opacity-50";

function DraftError({ error, onRetry }: Readonly<{ error: unknown; onRetry: () => void }>) {
  const { t } = useI18n();
  if (isForbidden(error)) return <NoPermissionNotice />;
  const missing = (error as { status?: number } | null)?.status === 404;
  // A customer that is not there is not fixed by asking again; every other failure can be asked again.
  if (missing) return <p role="alert" className="m-0 text-sm text-destructive">{t.reminder.noCustomer}</p>;
  return <RetryError message={t.reminder.draftFailed} onRetry={onRetry} />;
}

function TonePicker({ tone, onChange }: Readonly<{ tone: ReminderTone; onChange: (tone: ReminderTone) => void }>) {
  const { t } = useI18n();
  return (
    <fieldset className="m-0 space-y-1 border-0 p-0">
      <legend className="p-0 text-xs font-medium text-muted-foreground">{t.reminder.toneLabel}</legend>
      <div className="flex flex-wrap gap-2">
        {TONES.map((id) => (
          <button key={id} type="button" aria-pressed={tone === id} className={`${buttonClass} aria-pressed:bg-accent aria-pressed:ring-1 aria-pressed:ring-ring`} onClick={() => onChange(id)}>
            {t.reminder.tones[id]}
          </button>
        ))}
      </div>
      <p className="m-0 text-xs text-muted-foreground">{t.reminder.toneNote}</p>
    </fieldset>
  );
}

function FullTable({ draft }: Readonly<{ draft: ReminderDraft }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  const [done, setDone] = useState(false);
  if (draft.hidden === 0 || !draft.full_table) return null;
  const rows = draft.full_table.split("\n").map((line) => line.split("\t"));
  return (
    <div className="space-y-1" data-testid="reminder-table">
      <p className="m-0 text-xs font-medium text-muted-foreground">{copy.fullTableTitle.replace("{n}", String(draft.item_count))}</p>
      <p className="m-0 text-xs text-muted-foreground">{copy.fullTableNote.replace("{listed}", String(draft.listed)).replace("{hidden}", String(draft.hidden))}</p>
      <div className="max-h-48 overflow-auto rounded-md border border-border">
        <table className="w-full text-xs">
          <thead><tr>{(rows[0] ?? []).map((cell) => <th key={cell} className="p-1 text-left font-medium">{cell}</th>)}</tr></thead>
          <tbody>
            {rows.slice(1).map((cells, r) => (
              <tr key={draft.basis[r]?.id ?? cells.join("|")} className="border-t border-border">
                {cells.map((cell, c) => <td key={rows[0]?.[c] ?? cell} className="break-words p-1">{cell}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button type="button" className={buttonClass} onClick={() => void navigator.clipboard.writeText(draft.full_table ?? "").then(() => setDone(true))}>
        {done ? copy.copied : copy.copyTable}
      </button>
    </div>
  );
}

type Edits = { body?: string; subject?: string };

/** The editable text and the three ways to use it: copy, e-mail link, WhatsApp link. All three take the text as it stands in the box. */
function Editor({ draft, tone, itemId, onTone }: Readonly<{ draft: ReminderDraft; tone: ReminderTone; itemId: string; onTone: (tone: ReminderTone) => void }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  const client = useQueryClient();
  const [edited, setEdited] = useState<Edits>({});
  const [status, setStatus] = useState<"idle" | "copied" | "copyFailed">("idle");
  useEffect(() => setEdited({}), [tone, itemId]);
  const prepared = useMutation({
    mutationFn: (action: ReminderAction) => recordReminderPrepared(itemId, tone, action),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["reminder-draft", itemId] });
      await client.invalidateQueries({ queryKey: REMINDER_CUSTOMERS_KEY });
    },
  });
  const body = edited.body ?? draft.body ?? "";
  const subject = edited.subject ?? draft.subject ?? "";
  const copyText = async () => {
    try {
      await navigator.clipboard.writeText(body);
      setStatus("copied");
      prepared.mutate("copied");
    } catch {
      setStatus("copyFailed");
    }
  };
  return (
    <>
      <TonePicker tone={tone} onChange={onTone} />
      <label className="flex flex-col gap-1 text-xs text-muted-foreground">
        {copy.subjectLabel}
        <input type="text" value={subject} onChange={(e) => setEdited({ ...edited, subject: e.target.value })} className="min-h-[44px] rounded-md border border-border bg-background px-3 text-sm text-foreground" />
      </label>
      <label className="flex flex-col gap-1 text-xs text-muted-foreground">
        {copy.bodyLabel}
        <textarea value={body} rows={14} onChange={(e) => setEdited({ ...edited, body: e.target.value })} className="rounded-md border border-border bg-background p-3 text-sm text-foreground" />
      </label>
      <p className="m-0 text-xs text-muted-foreground">{copy.editedNote}</p>
      <ReminderRecipient contact={draft.contact} itemId={itemId} />
      <div className="flex flex-wrap gap-2">
        <button type="button" className={buttonClass} onClick={() => void copyText()}>{status === "copied" ? copy.copied : copy.copy}</button>
        <a className={buttonClass} href={mailtoLink(subject, body, draft.contact.email)} onClick={() => prepared.mutate("mail_opened")}>{copy.openMail}</a>
        <a className={buttonClass} href={whatsappLink(body, draft.contact.phone)} target="_blank" rel="noopener noreferrer" onClick={() => prepared.mutate("whatsapp_opened")}>{copy.openWhatsapp}</a>
        <button type="button" className={buttonClass} onClick={() => setEdited({})}>{copy.resetText}</button>
      </div>
      {status === "copyFailed" && <p role="alert" className="m-0 text-xs text-destructive">{copy.copyFailed}</p>}
      {prepared.isError && <p role="alert" className="m-0 text-xs text-destructive">{copy.recordFailed}</p>}
      <p className="m-0 text-xs text-muted-foreground">{draft.contact.from_card ? t.customers.recipientNote : copy.linksNote}</p>
      <FullTable draft={draft} />
    </>
  );
}

type BodyProps = Readonly<{ draft: ReminderDraft; tone: ReminderTone; itemId: string; onTone: (tone: ReminderTone) => void; anyway: boolean; onAnyway: () => void; stale: boolean }>;

/** The part under the promise banner: nothing to write, a held-back draft (promise still ahead), the new tone loading, or the editor. */
function DraftBody({ draft, tone, itemId, onTone, anyway, onAnyway, stale }: BodyProps) {
  const { t } = useI18n();
  if (draft.item_count === 0) return <p className="m-0 text-sm text-muted-foreground">{t.reminder.noItems}</p>;
  if (!draft.promise.suggested && !anyway) {
    return <button type="button" className={buttonClass} onClick={onAnyway}>{t.reminder.showAnyway}</button>;
  }
  if (stale) return <p role="status" className="m-0 text-sm text-muted-foreground">{t.reminder.loading}</p>;
  return <Editor draft={draft} tone={tone} itemId={itemId} onTone={onTone} />;
}

/**
 * One customer's reminder draft: the owner reads which records it rests on, edits the text, and copies it or opens it
 * in their own mail or chat app. What is copied or put in a link is the text in the box, as edited. The app sends
 * nothing; the "prepared" note it keeps says prepared / copied / opened, never sent.
 */
export function ReminderDraftPanel({ itemId }: Readonly<{ itemId: string }>) {
  const { t } = useI18n();
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  const [tone, setTone] = useState<ReminderTone>("nazik");
  const [anyway, setAnyway] = useState(false);
  const query = useQuery({ queryKey: ["reminder-draft", itemId, tone], queryFn: () => getReminderDraft(itemId, tone), retry: false, placeholderData: keepPreviousData });
  const draft = query.data;
  if (query.isLoading) return <p role="status" className="m-0 text-sm text-muted-foreground">{t.reminder.loading}</p>;
  if (query.isError || !draft) return <DraftError error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <div className="min-w-0 space-y-3">
      <p className="m-0 break-words text-base font-medium">{draft.customer}</p>
      <ReminderPromiseBanner promise={draft.promise} locale={locale} />
      <DraftBody draft={draft} tone={tone} itemId={itemId} onTone={setTone} anyway={anyway} onAnyway={() => setAnyway(true)} stale={query.isPlaceholderData} />
      <ReminderUnknowns draft={draft} />
      {draft.item_count > 0 && <ReminderBasis draft={draft} locale={locale} />}
      <ReminderHistory history={draft.history} locale={locale} />
    </div>
  );
}
