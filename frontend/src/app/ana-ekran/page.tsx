"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSession } from "next-auth/react";
import { Loader2 } from "lucide-react";
import { baslangicDurumu } from "@/lib/api/baslangic";
import { useI18n } from "@/hooks/useI18n";
import { DAILY_ROUTE, HOME_DECISION_MS, homeAfterSignIn } from "@/lib/routes";

/**
 * Where everyone lands after signing in (`APP_HOME`): a company with no finished analysis goes to the first-steps
 * guide, every other to the week (`/bu-hafta`; a read-only member too).
 *
 * It lives OUTSIDE the `(dashboard)` group on purpose: that layout's privacy-notice gate renders nothing of its
 * pages until the notice is accepted, and a router that waits behind it never runs (a person who has just joined
 * through an invitation sits on a blank page). The first-steps endpoint is open to every role and does not need
 * the notice. It always resolves: any failure (403, 404, 5xx, no network) or a answer slower than
 * `HOME_DECISION_MS` opens the week, which handles a missing answer itself; the link below is for a person
 * whose browser did not follow.
 */
export default function AnaEkranPage() {
  const router = useRouter();
  // Read through a ref: the effect runs once, whatever the router object does on a re-render.
  const routerRef = useRef(router);
  routerRef.current = router;
  const { t } = useI18n();
  const { data: session } = useSession();
  // Read through a ref too: a read-only member (an invited accountant) starts on the week, not on the first-steps guide.
  const roleRef = useRef(session?.user?.role);
  roleRef.current = session?.user?.role;
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    let done = false;
    const go = (finished: number | null) => {
      if (done) return;
      done = true;
      // A role denial arrives here with `unauthorized=1`: pass it on, so the screen it ends on can say why.
      const denied = new URLSearchParams(window.location.search).get("unauthorized") === "1" ? "?unauthorized=1" : "";
      routerRef.current.replace(`${homeAfterSignIn(finished, roleRef.current)}${denied}`);
    };
    const timer = setTimeout(() => go(null), HOME_DECISION_MS);
    const hint = setTimeout(() => setSlow(true), 2000);
    // A read-only member has no first-steps answer (the server refuses it): the week opens without asking.
    if (roleRef.current === "viewer") go(null);
    else {
      void baslangicDurumu()
        .then((d) => d.tamamlanan_analiz)
        .catch(() => null)
        .then(go);
    }
    return () => {
      done = true;
      clearTimeout(timer);
      clearTimeout(hint);
    };
  }, []);

  return (
    <div className="flex flex-col items-center justify-center gap-3 py-24 text-muted-foreground" role="status">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
      <span className="sr-only">{t.entry.loading}</span>
      {slow && (
        <Link href={DAILY_ROUTE} className="text-sm font-medium text-primary hover:underline">
          {t.entry.continue}
        </Link>
      )}
    </div>
  );
}
