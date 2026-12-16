"use client";

import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/hooks/useI18n";
import { contactHref } from "@/lib/contact-href";
import { cn } from "@/lib/utils";
import { yuklemeHakki, type YuklemeHakki } from "@/lib/api/veri";

/** This month's file allowance, read before a file is picked. `unreadable`: it could not be read (the upload can still be tried). */
export function useUploadAllowance(enabled: boolean) {
  const [hak, setHak] = useState<YuklemeHakki | null>(null);
  const [unreadable, setUnreadable] = useState(false);
  const refresh = useCallback(() => {
    yuklemeHakki().then((h) => { setHak(h); setUnreadable(false); }).catch(() => setUnreadable(true));
  }, []);
  useEffect(() => {
    if (enabled) refresh();
  }, [enabled, refresh]);
  return { hak, unreadable, refresh, full: hak?.left === 0 };
}

/** The way forward when the month's files are used up: the operator's contact as a link, else the person who invited you. */
function WayForward({ contact }: Readonly<{ contact: string | null }>) {
  const { t } = useI18n();
  const copy = t.firstRun.uploadAllowance;
  const href = contactHref(contact);
  if (!contact) return <>{copy.askInviter}</>;
  const [before] = copy.askContact.split("{contact}");
  return (
    <>
      {before}
      {href ? <a href={href} className="font-semibold underline underline-offset-2">{contact}</a> : contact}
    </>
  );
}

/**
 * "Bu ay 3 yüklemeden 2 tanesi kullanıldı; 1 hak kaldı. 1 Ocak 2027 tarihinde yenilenir." — before a file is picked.
 * Used up: what happened, when it renews, and the real way forward. Nothing when there is no limit.
 */
export function UploadAllowanceNote({ hak, withContact = true }: Readonly<{ hak: YuklemeHakki; withContact?: boolean }>) {
  const { t } = useI18n();
  const copy = t.firstRun.uploadAllowance;
  if (hak.left === null) return null;
  const renews = hak.resetsOn ? ` ${copy.renews.replace("{date}", hak.resetsOn)}` : "";
  const fill = (text: string) => text.replace("{limit}", String(hak.limit)).replace("{used}", String(hak.used)).replace("{left}", String(hak.left));
  const full = hak.left === 0;
  return (
    <div data-testid="upload-allowance" className={cn("space-y-1 rounded-lg border px-4 py-3 text-sm", full ? "border-destructive/30 bg-destructive/5" : "border-border bg-muted/30 text-muted-foreground")}>
      <p className={cn("m-0", full && "font-medium text-destructive")}>
        {fill(full ? copy.none : copy.left)}{renews}
      </p>
      {full && withContact && (
        <p className="m-0 text-foreground" data-testid="upload-allowance-contact">
          <WayForward contact={hak.supportContact} />
        </p>
      )}
    </div>
  );
}

/** The same note on the billing page, which has its own contact line. */
export function BillingAllowance() {
  const { hak } = useUploadAllowance(true);
  return hak ? <UploadAllowanceNote hak={hak} withContact={false} /> : null;
}

/** "Plan değişikliği için bize yazın: destek@…" with the contact as a link; without a contact, the person who invited you. */
export function PlanContactLine({ contact }: Readonly<{ contact: string | null }>) {
  const { t } = useI18n();
  const href = contactHref(contact);
  if (!contact) return <p className="font-medium">{t.billing.askInviter}</p>;
  return (
    <p className="font-medium">
      {t.billing.contactLine.split("{contact}")[0]}
      {href ? <a href={href} className="underline underline-offset-2">{contact}</a> : contact}
    </p>
  );
}
