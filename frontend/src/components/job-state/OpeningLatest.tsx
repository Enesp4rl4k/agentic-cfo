"use client";

import { useI18n } from "@/hooks/useI18n";

/** The analyses are being listed to find the latest one: not "nothing uploaded", which would be a claim. */
export function OpeningLatest() {
  const { t } = useI18n();
  return <p role="status" className="p-5 text-sm text-muted-foreground">{t.firstRun.emptyPages.openLatest}</p>;
}
