"use client";

import { useI18n } from "@/hooks/useI18n";

/** Shown in place of a screen that would call a language model when none runs here (LLM_DATA_MODE=off). */
export function AiOffNotice() {
  const { t } = useI18n();
  return (
    <main className="mx-auto max-w-xl space-y-2 p-6" data-testid="ai-off-notice">
      <h1 className="text-xl font-semibold">{t.aiOff.title}</h1>
      <p className="text-sm text-muted-foreground">{t.aiOff.body}</p>
    </main>
  );
}
