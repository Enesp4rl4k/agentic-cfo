"use client";

import { useState, type FormEvent } from "react";
import { Eye, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { InviteLinkNotice } from "@/components/org/InviteLinkNotice";
import { useI18n } from "@/hooks/useI18n";
import { apiClient, apiErrorMessage } from "@/lib/api/client";

/** The role this card hands out. Never `smmm`: that is a writer role (it closes months); the accountant here only looks. */
export const READ_ONLY_ROLE = "viewer";

export type MemberRow = { user_id: string; email: string | null; full_name: string | null; role: string };

type Props = Readonly<{
  members: readonly MemberRow[];
  currentUserId?: string;
  /** Called after an invitation or a removal went through, so the page reloads its own lists. */
  onChanged: () => void;
}>;

/**
 * "Invite your accountant": says plainly what the invitee will see and cannot do, asks for an explicit
 * confirmation, then uses the ordinary invitation with the read-only role. Below it, the people who have
 * that access and a way to take it away. The server decides everything: a missing mail sender comes back
 * as its own plain message and nothing is shown as sent.
 */
export function AccountantInviteCard({ members, currentUserId, onChanged }: Props) {
  const { t } = useI18n();
  const a = t.accountantAccess;
  const [email, setEmail] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [link, setLink] = useState<{ url: string; headline: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const readOnly = members.filter((m) => m.role === READ_ONLY_ROLE && m.user_id !== currentUserId);

  async function invite(e: FormEvent) {
    e.preventDefault();
    if (!email || !confirmed || busy) return;
    setBusy(true);
    setNotice(null);
    setLink(null);
    setError(null);
    try {
      const res = await apiClient.post("/org/invite", { email, role: READ_ONLY_ROLE });
      const sentTo = String(res.data?.data?.email ?? email);
      const acceptUrl = res.data?.data?.accept_url;
      // No mail will reach the accountant: the owner gets the link to pass on (the API gives it to them alone).
      setLink(acceptUrl ? { url: String(acceptUrl), headline: res.data?.data?.email_sent ? String(res.data?.data?.mail_notice ?? "") : t.inviteLink.createdNotSent } : null);
      if (acceptUrl) setNotice(null);
      else if (res.data?.data?.email_sent) setNotice(a.sent.replace("{email}", sentTo));
      else setError(a.failed);
      setEmail("");
      setConfirmed(false);
      onChanged();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(m: MemberRow) {
    const name = m.full_name ?? m.email ?? "";
    if (!confirm(a.removeConfirm.replace("{name}", name))) return;
    setError(null);
    try {
      await apiClient.delete(`/org/members/${m.user_id}`);
      onChanged();
    } catch {
      setError(a.removeFailed);
    }
  }

  const sees = [a.seesCash, a.seesWeek, a.seesMoney, a.seesBulletin];
  const cannot = [a.cannotChange, a.cannotApprove, a.cannotUpload, a.cannotMonthEnd];
  return (
    <Card className="space-y-4 p-4" data-testid="accountant-invite">
      <div className="space-y-1">
        <h2 className="flex items-center gap-2 tc-display text-[22px] leading-tight">
          <Eye className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          {a.title}
        </h2>
        <p className="m-0 text-sm text-muted-foreground">{a.intro}</p>
      </div>
      <div className="grid gap-4 text-sm sm:grid-cols-2">
        <section aria-label={a.seesTitle}>
          <h3 className="m-0 mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{a.seesTitle}</h3>
          <ul className="m-0 list-disc space-y-0.5 pl-5">{sees.map((s) => <li key={s}>{s}</li>)}</ul>
        </section>
        <section aria-label={a.cannotTitle}>
          <h3 className="m-0 mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{a.cannotTitle}</h3>
          <ul className="m-0 list-disc space-y-0.5 pl-5">{cannot.map((s) => <li key={s}>{s}</li>)}</ul>
        </section>
      </div>
      <p className="m-0 text-sm">{a.removable}</p>
      <form onSubmit={invite} className="space-y-3">
        <label className="block text-sm">
          <span className="mb-1 block font-medium">{a.emailLabel}</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder={a.emailPlaceholder}
            autoComplete="off"
            className="h-11 w-full rounded-md border border-border bg-background px-3 text-sm"
          />
        </label>
        <label className="flex min-h-[44px] cursor-pointer items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
          {a.confirmLabel}
        </label>
        <Button type="submit" className="min-h-[44px]" disabled={!email || !confirmed || busy}>
          {busy ? <><Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />{a.sending}</> : a.send}
        </Button>
        {link && <InviteLinkNotice url={link.url} headline={link.headline} />}
        {notice && <p role="status" className="m-0 text-sm">{notice}</p>}
        {error && <p role="alert" className="m-0 text-sm text-destructive">{error}</p>}
      </form>
      <div className="border-t border-border pt-3">
        <h3 className="m-0 mb-2 text-sm font-semibold">{a.membersTitle.replace("{count}", String(readOnly.length))}</h3>
        {readOnly.length === 0 && <p className="m-0 text-sm text-muted-foreground">{a.membersEmpty}</p>}
        <ul className="m-0 list-none space-y-1 p-0">
          {readOnly.map((m) => (
            <li key={m.user_id} className="flex items-center justify-between gap-3 text-sm">
              <span className="min-w-0 truncate">{m.full_name ?? m.email}{m.full_name && m.email ? ` · ${m.email}` : ""}</span>
              <Button
                type="button"
                variant="outline"
                className="min-h-[44px] shrink-0"
                aria-label={a.removeAria.replace("{name}", m.full_name ?? m.email ?? "")}
                onClick={() => void remove(m)}
              >
                {a.removeAccess}
              </Button>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}
