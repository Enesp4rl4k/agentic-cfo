"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "next-auth/react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/hooks/useI18n";
import { getFailedEmails, retryFailedEmail, type FailedEmail } from "@/lib/api/failedEmails";
import { failureMessage, isForbidden } from "@/lib/forbidden";
import { hasRoleClass } from "@/lib/roles";

/**
 * E-mails that could not be delivered: given up (a person may send them again) or waiting for the system's
 * next automatic try. Owner and admin only (the server answers 403 to everyone else). The reason is in
 * words; missing data (no reason, no next time) is said as missing. "Yeniden gönder" only queues the
 * e-mail again: the server sends it once, in its next delivery pass.
 */
export function FailedEmailsCard() {
  const { t, locale } = useI18n();
  const c = t.failedEmails;
  const { data: session } = useSession();
  const allowed = hasRoleClass(session?.user?.role, "decider");
  const queryClient = useQueryClient();
  const q = useQuery({ queryKey: ["failed-emails"], queryFn: getFailedEmails, retry: false, enabled: allowed });
  // Shown after a retry was queued: it stays until the next reload or 8 seconds.
  const [queued, setQueued] = useState(false);
  useEffect(() => {
    if (!queued) return;
    const timer = setTimeout(() => setQueued(false), 8000);
    return () => clearTimeout(timer);
  }, [queued]);
  const retry = useMutation({
    mutationFn: (id: string) => retryFailedEmail(id),
    onMutate: () => setQueued(false),
    onSuccess: () => setQueued(true),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: ["failed-emails"] }),
  });
  if (!allowed) return null;

  const dateTag = locale === "tr" ? "tr-TR" : "en-US";
  const when = (iso: string) => {
    const date = new Date(iso);
    return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(dateTag, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  };
  const words = (f: FailedEmail["last_failure"]): string => (f ? (locale === "tr" ? f.tr : f.en) : "") || c.reasonFallback;

  return (
    <Card className="space-y-3 p-4">
      <h2 className="tc-display m-0 text-[20px]">{c.title}</h2>
      <p className="m-0 text-sm text-muted-foreground">{c.intro}</p>
      {q.isLoading && <Skeleton aria-label={c.loading} className="h-16 w-full" />}
      {q.isError && (
        <p role="alert" className="m-0 text-sm text-destructive">
          {isForbidden(q.error) ? c.forbidden : c.loadFailed}
        </p>
      )}
      {queued && (
        <p role="status" className="m-0 text-sm font-medium">
          {c.queued}
        </p>
      )}
      {q.data && q.data.length === 0 && <p className="m-0 text-sm text-muted-foreground">{c.empty}</p>}
      {q.data && q.data.length > 0 && (
        <ul className="m-0 list-none space-y-3 p-0">
          {q.data.map((mail) => (
            <li key={mail.id} className="space-y-1 rounded-md border border-border p-3">
              <p className="m-0 text-sm font-medium">
                {mail.subject} · <span className="font-normal">{mail.recipient}</span>
              </p>
              <p className={mail.state === "failed" ? "m-0 text-xs font-medium text-destructive" : "m-0 text-xs text-muted-foreground"}>
                {mail.state === "failed"
                  ? c.failed
                  : mail.next_attempt_at
                    ? c.retryingAt.replace("{when}", when(mail.next_attempt_at))
                    : c.retrying}
              </p>
              <p className="m-0 text-xs text-muted-foreground">
                {c.attempts.replace("{n}", String(mail.attempts))} · {c.reason.replace("{reason}", words(mail.last_failure))}
              </p>
              {retry.isError && retry.variables === mail.id && (
                <p role="alert" className="m-0 text-xs text-destructive">
                  {failureMessage(retry.error, c.retryFailed, c.forbidden)}
                </p>
              )}
              {mail.can_retry && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="min-h-[44px]"
                  disabled={retry.isPending}
                  onClick={() => retry.mutate(mail.id)}
                >
                  {c.retry}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
