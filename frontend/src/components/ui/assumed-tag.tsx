"use client";

import { useI18n } from "@/hooks/useI18n";
import { cn } from "@/lib/utils";

/** Sits beside a figure that a fixed coefficient made, not the company's data. */
export function AssumedTag({ className }: { className?: string }) {
  const { t } = useI18n();
  return (
    <span className={cn("text-[10px] font-normal text-muted-foreground", className)}>
      ({t.risk.cascade.assumed})
    </span>
  );
}
