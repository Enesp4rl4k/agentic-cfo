"use client";

import { Lock } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useI18n } from "@/hooks/useI18n";

/**
 * One line, shown on the screen a person was sent to when the role gate (`middleware.ts`) turned them away from
 * another page: the redirect carries `unauthorized=1`. Without it the person sees a page they did not ask for and
 * no reason. Drawn for no one who arrived any other way.
 */
export function AccessDeniedNotice() {
  const { t } = useI18n();
  const params = useSearchParams();
  if (params?.get("unauthorized") !== "1") return null;
  return (
    <p role="status" className="m-0 flex items-center gap-2 rounded-md border border-border bg-muted/40 px-3 py-2 text-sm text-muted-foreground">
      <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
      {t.roleGate.redirected}
    </p>
  );
}
