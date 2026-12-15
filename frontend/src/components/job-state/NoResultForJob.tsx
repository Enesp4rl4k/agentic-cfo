"use client";

import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";

/** A finished analysis that gave this page nothing: said as that, never "upload a file" (the file was uploaded and read). */
export function NoResultForJob() {
  const { t } = useI18n();
  const copy = t.firstRun.emptyPages;
  return (
    <div className="flex flex-col items-center justify-center px-6 py-20 text-center" data-testid="no-result-for-job">
      <h2 className="text-base font-semibold">{copy.noResultTitle}</h2>
      <p className="mt-1.5 max-w-sm text-sm leading-relaxed text-muted-foreground">{copy.noResultBody}</p>
      <Link href="/nakit-radari" className="mt-5 text-sm font-medium text-primary underline-offset-4 hover:underline">
        {copy.noResultCta}
      </Link>
    </div>
  );
}
