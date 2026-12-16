"use client";

import { useI18n } from "@/hooks/useI18n";

/**
 * The one "this could not be read" state: what failed, in the screen's own words, and a button to ask again.
 * A request that failed is never a dead end (radar, calendar, the reminder dialog and the weekly sections all use it).
 */
export function RetryError({ message, onRetry, className = "" }: Readonly<{ message: string; onRetry: () => void; className?: string }>) {
  const { t } = useI18n();
  return (
    <div role="alert" className={`space-y-2 ${className}`}>
      <p className="m-0 text-sm font-medium text-destructive">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent"
      >
        {t.buHafta.retry}
      </button>
    </div>
  );
}
