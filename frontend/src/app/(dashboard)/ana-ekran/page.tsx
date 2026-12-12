"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useI18n } from "@/hooks/useI18n";
import { baslangicDurumu } from "@/lib/api/baslangic";
import { homeAfterSignIn } from "@/lib/routes";

/**
 * Where everyone lands after signing in (`APP_HOME`): a company with no finished analysis goes to the first-steps
 * guide, every other to the cash radar. Decided by the same fact `/baslangic` shows (`tamamlanan_analiz`), not by
 * a flag of its own. If the answer cannot be read the radar opens: it handles a missing answer itself.
 */
export default function AnaEkranPage() {
  const router = useRouter();
  const { t } = useI18n();

  useEffect(() => {
    let cancelled = false;
    void baslangicDurumu()
      .then((d) => d.tamamlanan_analiz)
      .catch(() => null)
      .then((done) => {
        if (!cancelled) router.replace(homeAfterSignIn(done));
      });
    return () => {
      cancelled = true;
    };
  }, [router]);

  return (
    <div className="flex items-center justify-center py-24 text-muted-foreground" role="status">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
      <span className="sr-only">{t.entry.loading}</span>
    </div>
  );
}
