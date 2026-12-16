"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/hooks/useI18n";

/**
 * An invitation the e-mail could not carry: the person who made it (an administrator of this company) gets the link
 * to pass on themselves. The API sends the link only to them, and only when no mail will reach the invitee.
 */
export function InviteLinkNotice({ url, headline }: Readonly<{ url: string; headline: string }>) {
  const { t } = useI18n();
  const words = t.inviteLink;
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setState("copied");
    } catch {
      setState("failed");
    }
  }

  return (
    <div role="status" className="space-y-2 rounded-md border border-border bg-muted/30 p-3 text-sm" data-testid="invite-link-notice">
      <p className="m-0 font-medium">{headline}</p>
      <p className="m-0 text-muted-foreground">{words.passItOn}</p>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          readOnly
          value={url}
          aria-label={words.linkLabel}
          onFocus={(e) => e.currentTarget.select()}
          className="h-11 min-w-0 flex-1 rounded-md border border-border bg-background px-3 text-xs"
        />
        <Button type="button" variant="outline" className="min-h-[44px]" onClick={() => void copy()}>
          {words.copy}
        </Button>
      </div>
      {state === "copied" && <p className="m-0 text-muted-foreground">{words.copied}</p>}
      {state === "failed" && <p className="m-0 text-destructive">{words.copyFailed}</p>}
    </div>
  );
}
