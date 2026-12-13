"use client";

import { Eye } from "lucide-react";
import { useSession } from "next-auth/react";
import { useI18n } from "@/hooks/useI18n";
import { isReadOnlyViewer } from "@/lib/roles";

/** One line for a person whose access is read-only (an invited accountant): nothing here changes anything. Drawn for no one else. */
export function ReadOnlyNotice() {
  const { data } = useSession();
  const { t } = useI18n();
  if (!isReadOnlyViewer(data?.user?.role)) return null;
  return (
    <p role="status" className="m-0 flex items-center gap-2 rounded-md border border-border bg-muted/40 px-3 py-2 text-sm text-muted-foreground">
      <Eye className="h-4 w-4 shrink-0" aria-hidden="true" />
      {t.accountantAccess.readOnlyNotice}
    </p>
  );
}
