"use client";

import { useEffect, useRef } from "react";
import { Logo } from "@/components/ui/logo";
import { useI18n } from "@/hooks/useI18n";
import { safeHref } from "./types";
import type { NoticeEntry } from "./notice-state";

type Props = {
  ask: NoticeEntry[];
  waiting: NoticeEntry[];
  blocked: boolean;
  busy: boolean;
  error: string | null;
  onAccept: () => void;
  onSignOut: () => void;
};

/**
 * The blocking prompt shown after sign-in while the app may not open (see `NoticeGate`): a published text to read and
 * accept, or acceptance closed because a text is not published on a production host. It shows what the server says.
 * Nothing is pre-ticked, there is no close button and no accept-by-dismissal; there is NO accept button unless there
 * is a published text to accept; the other way out is signing out.
 */
export function NoticePrompt({ ask, waiting, blocked, busy, error, onAccept, onSignOut }: Props) {
  const { t } = useI18n();
  const g = t.noticeGate;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  const canAccept = ask.length > 0;

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4 py-10">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="notice-gate-title"
        aria-describedby="notice-gate-intro"
        className="w-full max-w-lg space-y-5 rounded-xl border border-border bg-card p-5 shadow-sm sm:p-7"
      >
        <div className="flex justify-center"><Logo size="md" /></div>
        <div className="space-y-2">
          <h1 id="notice-gate-title" ref={heading} tabIndex={-1} className="text-xl font-bold outline-none">{canAccept ? g.title : g.blockedTitle}</h1>
          <p id="notice-gate-intro" className="text-sm text-muted-foreground">{canAccept ? g.intro : g.blockedIntro}</p>
        </div>
        <ul className="divide-y divide-border rounded-lg border border-border">
          {ask.map(({ key, label, status }) => (
            <li key={key} className="space-y-1 p-3.5 text-sm">
              <p className="font-semibold">{label}</p>
              <p className="text-xs text-muted-foreground">{g.version.replace("{v}", status.version)}</p>
              <a href={safeHref(status.url) ?? undefined} target="_blank" rel="noreferrer" className="inline-flex min-h-[44px] items-center font-medium text-primary underline underline-offset-4">
                {g.open}
              </a>
            </li>
          ))}
          {waiting.map(({ key, label }) => (
            <li key={key} className="space-y-1 p-3.5 text-sm">
              <p className="font-semibold">{label}</p>
              <p className="text-xs text-muted-foreground">{g.notPublished.replace("{doc}", label)}</p>
            </li>
          ))}
        </ul>
        {canAccept && <p className="text-xs text-muted-foreground">{g.consequence}</p>}
        {blocked && (
          <div role="alert" className="space-y-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900">
            <p className="m-0">{g.blocked}</p>
            <p className="m-0">{g.blockedNext}</p>
          </div>
        )}
        {error && <p role="alert" className="rounded-lg border border-destructive/20 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive">{error}</p>}
        <div className="flex flex-col gap-2 sm:flex-row-reverse">
          {canAccept && (
            <button
              type="button"
              disabled={busy}
              onClick={onAccept}
              className="min-h-[44px] flex-1 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground disabled:opacity-50"
            >
              {busy ? g.accepting : g.accept}
            </button>
          )}
          <button
            type="button"
            onClick={onSignOut}
            className="min-h-[44px] flex-1 rounded-lg border border-border px-4 text-sm font-medium hover:bg-muted"
          >
            {g.signOut}
          </button>
        </div>
      </div>
    </div>
  );
}
