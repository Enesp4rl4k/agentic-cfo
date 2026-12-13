"use client";

import { useState, type FormEvent } from "react";
import { Loader2, Plus } from "lucide-react";
import { useI18n } from "@/hooks/useI18n";
import { sendPilotInvite } from "@/lib/api/pilot";

const FIELD =
  "h-9 w-full rounded-md border border-border bg-background px-3 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

/**
 * The operator invites one pilot company: the owner's e-mail and the company's name (both required, the name
 * trimmed and not blank), plus a note that is the operator's own and optional. The server mails the link.
 */
export function InviteForm({ onSent }: { onSent: () => void }) {
  const { t } = useI18n();
  const g = t.pilot.generate;
  const [email, setEmail] = useState("");
  const [company, setCompany] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<{ email: string; notice: string | null } | null>(null);

  const ready = email.trim().length > 0 && company.trim().length >= 2;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const sent = await sendPilotInvite({ email, companyName: company, note });
      setDone({ email: sent.email, notice: sent.mail_notice });
      setEmail("");
      setCompany("");
      setNote("");
      onSent();
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : t.pilot.genericError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="rounded-lg border border-border bg-card p-4" data-testid="pilot-invite-form">
      <h2 className="mb-3 flex items-center gap-2 text-sm font-medium">
        <Plus className="h-4 w-4 text-muted-foreground" />
        {g.heading}
      </h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-xs text-muted-foreground">
          <span>{g.emailLabel}</span>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder={g.emailPlaceholder}
            autoComplete="off"
            className={FIELD}
          />
        </label>
        <label className="space-y-1 text-xs text-muted-foreground">
          <span>{g.companyLabel}</span>
          <input
            type="text"
            required
            minLength={2}
            maxLength={200}
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            placeholder={g.companyPlaceholder}
            autoComplete="off"
            className={FIELD}
          />
        </label>
        <label className="space-y-1 text-xs text-muted-foreground sm:col-span-2">
          <span>{g.noteLabel}</span>
          <input
            type="text"
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder={g.notePlaceholder}
            autoComplete="off"
            className={FIELD}
          />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          type="submit"
          disabled={busy || !ready}
          className="flex h-9 items-center gap-1.5 rounded-md bg-primary px-4 text-xs font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Plus className="h-3 w-3" />}
          {g.submit}
        </button>
        {done && (
          <p role="status" className="text-xs text-emerald-400">
            {g.sent.replace("{email}", done.email)}
            {done.notice ? ` ${done.notice}` : ""}
          </p>
        )}
        {error && (
          <p role="alert" className="text-xs text-destructive">
            {error}
          </p>
        )}
      </div>
    </form>
  );
}
