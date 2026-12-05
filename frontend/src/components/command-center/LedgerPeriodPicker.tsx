"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/hooks/useI18n";
import {
  addMonths,
  currentMonth,
  isMonth,
  PRESET_IDS,
  type PeriodChoice,
  type PresetId,
} from "@/lib/ledgerPeriod";

/** Presets as buttons (a native, keyboard-reachable group), then a custom month range. */
export function LedgerPeriodPicker({
  choice,
  onChange,
  invalidId,
  onDraftInvalidChange,
}: {
  choice: PeriodChoice;
  onChange: (next: PeriodChoice) => void;
  /** Id of the "period is not valid" message, linked to the inputs while it is shown. */
  invalidId?: string;
  /** True while a malformed draft is held in an input (left uncommitted); the card says so and keeps its figures. */
  onDraftInvalidChange?: (held: boolean) => void;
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
  // What is typed is a draft: Safari and desktop Firefox show a plain text box for type="month", so a
  // half-typed "2026-1" must not reach the state or the URL. It is committed once both ends are real
  // months, or when the field is left with both ends filled in (an emptied field then says "not valid").
  // A typed value that is not a month is never committed: on leaving the field it stays in the input, marked
  // invalid ("held"), while the committed period, the figures and the URL stay as they were.
  const [draft, setDraft] = useState({ start: custom?.start ?? "", end: custom?.end ?? "" });
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (custom) setDraft({ start: custom.start, end: custom.end });
    setHeld(false);
  }, [custom?.start, custom?.end]); // eslint-disable-line react-hooks/exhaustive-deps
  const heldNow = held && !!custom;
  useEffect(() => {
    onDraftInvalidChange?.(heldNow);
  }, [heldNow]); // eslint-disable-line react-hooks/exhaustive-deps
  const malformed = (v: string) => !!v && !isMonth(v);
  const edit = (next: { start: string; end: string }, leaving: boolean) => {
    setDraft(next);
    const bothMonths = isMonth(next.start) && isMonth(next.end);
    if (leaving && (malformed(next.start) || malformed(next.end))) {
      setHeld(true);
      return;
    }
    if (bothMonths) setHeld(false);
    if (leaving || bothMonths) {
      if (custom && (next.start !== custom.start || next.end !== custom.end)) onChange({ kind: "custom", ...next });
    }
  };
  const startInvalid = !!custom && (!draft.start || (!!draft.end && draft.start > draft.end));
  const describedBy = ["ledger-period-format", invalidId].filter(Boolean).join(" ");
  const monthInput = {
    type: "month" as const,
    placeholder: copy.monthPlaceholder,
    pattern: "[0-9]{4}-(0[1-9]|1[0-2])",
    "aria-describedby": describedBy,
    className:
      "h-8 rounded-md border border-input bg-background px-2 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
  };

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
        <div className="space-y-1">
          <div className="flex flex-wrap items-end gap-3 text-xs">
            <label className="flex flex-col gap-1">
              <span className="text-muted-foreground">{copy.customStart}</span>
              <input
                {...monthInput}
                value={draft.start}
                aria-invalid={startInvalid || (heldNow && malformed(draft.start))}
                onChange={(e) => edit({ ...draft, start: e.target.value }, false)}
                onBlur={() => edit(draft, true)}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-muted-foreground">{copy.customEnd}</span>
              <input
                {...monthInput}
                value={draft.end}
                aria-invalid={!draft.end || startInvalid || (heldNow && malformed(draft.end))}
                onChange={(e) => edit({ ...draft, end: e.target.value }, false)}
                onBlur={() => edit(draft, true)}
              />
            </label>
          </div>
          <p id="ledger-period-format" className="text-[11px] text-muted-foreground">{copy.monthFormatHint}</p>
        </div>
      )}
    </div>
  );
}
