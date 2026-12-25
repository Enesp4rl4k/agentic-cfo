"use client";

import { useI18n } from "@/hooks/useI18n";

/** What the technology score was calculated without; nothing when every input was measured. */
export function MissingInputs({ keys }: { keys: string[] }) {
  const { t } = useI18n();
  const copy = t.roleDashboards.cto.body;
  const names: Record<string, string> = copy.missingInputNames;
  const items = keys.map((key) => names[key]).filter(Boolean);
  if (items.length === 0) return null;
  return (
    <p className="text-xs text-warning">{copy.missingInputs.replace("{items}", items.join(", "))}</p>
  );
}
