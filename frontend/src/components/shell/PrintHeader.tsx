"use client";

import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { businessToday } from "@/lib/businessDate";
import { formatDate } from "@/lib/format-date";

/**
 * The line that says whose paper this is and on which day it was printed. Drawn on every dashboard page, shown only
 * on paper: a printout kept in a folder otherwise carries no company name and no date.
 */
export function PrintHeader() {
  const { t } = useI18n();
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  const date = formatDate(businessToday(), locale);
  return (
    <p className="hidden border-b border-border pb-2 text-sm print:mb-4 print:block" data-testid="print-header" suppressHydrationWarning>
      {org?.name ? <strong className="font-semibold">{org.name}</strong> : null}
      {org?.name ? " · " : ""}
      {t.shell.printedOn.replace("{date}", date)}
    </p>
  );
}
