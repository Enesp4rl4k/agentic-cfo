"use client";

import { Button } from "@/components/ui/button";
import { useI18n } from "@/hooks/useI18n";
import {
  addMonths,
  currentMonth,
  PRESET_IDS,
  type PeriodChoice,
  type PresetId,
} from "@/lib/ledgerPeriod";

/** Presets as buttons (a native, keyboard-reachable group), then a custom month range. */
export function LedgerPeriodPicker({
  choice,
  onChange,
}: {
  choice: PeriodChoice;
  onChange: (next: PeriodChoice) => void;
}) {
  const { t } = useI18n();
  const copy = t.ledger;
  const labels: Record<PresetId, string> = {
    thisMonth: copy.presetThisMonth,
    lastMonth: copy.presetLastMonth,
    thisQuarter: copy.presetThisQuarter,
    thisYear: copy.presetThisYear,
    last12: copy.presetLast12,
  };
  const custom = choice.kind === "custom" ? choice : null;
  const startInvalid = !!custom && (!custom.start || (!!custom.end && custom.start > custom.end));

  return (
    <div className="space-y-2" role="group" aria-label={copy.periodGroup}>
      <div className="flex flex-wrap gap-2">
        {PRESET_IDS.map((id) => {
          const active = choice.kind === "preset" && choice.id === id;
          return (
            <Button
              key={id}
              type="button"
              size="sm"
              variant={active ? "default" : "outline"}
              aria-pressed={active}
              onClick={() => onChange({ kind: "preset", id })}
            >
              {labels[id]}
            </Button>
          );
        })}
        <Button
          type="button"
          size="sm"
          variant={custom ? "default" : "outline"}
          aria-pressed={!!custom}
          onClick={() => {
            if (custom) return;
            const now = currentMonth();
            onChange({ kind: "custom", start: addMonths(now, -2), end: now });
          }}
        >
          {copy.presetCustom}
        </Button>
      </div>
      {custom && (
        <div className="flex flex-wrap items-end gap-3 text-xs">
          <label className="flex flex-col gap-1">
            <span className="text-muted-foreground">{copy.customStart}</span>
            <input
              type="month"
              value={custom.start}
              aria-invalid={startInvalid}
              onChange={(e) => onChange({ ...custom, start: e.target.value })}
              className="h-8 rounded-md border border-input bg-background px-2 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-muted-foreground">{copy.customEnd}</span>
            <input
              type="month"
              value={custom.end}
              aria-invalid={!custom.end || startInvalid}
              onChange={(e) => onChange({ ...custom, end: e.target.value })}
              className="h-8 rounded-md border border-input bg-background px-2 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </label>
        </div>
      )}
    </div>
  );
}
