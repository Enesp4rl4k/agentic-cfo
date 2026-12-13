"use client";

import { useState } from "react";
import { useMutation, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { formatDay } from "@/components/radar/basis";
import { useI18n } from "@/hooks/useI18n";
import {
  markReceivableChased,
  undoReceivableChase,
  type ChaseMark as Mark,
  type ReceivableChases,
} from "@/lib/api/receivable-chase";

export const CHASES_KEY = ["receivable-chases"];

const buttonClass =
  "inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-accent disabled:opacity-50";

/**
 * The owner's "Aradım / hatırlattım" mark under one overdue receivable. It is the owner's own statement, said
 * so on the row; it is never payment, and saving it refreshes only the marks, not the radar: no figure moves.
 */
export function ChaseMark({ itemId, chases, locale }: Readonly<{ itemId: string; chases: UseQueryResult<ReceivableChases>; locale: string }>) {
  const { t } = useI18n();
  const copy = t.buHafta;
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: CHASES_KEY });
  const save = useMutation({
    mutationFn: () => markReceivableChased(itemId, note),
    onSuccess: async () => {
      await refresh();
      setOpen(false);
      setNote("");
    },
  });
  const undo = useMutation({ mutationFn: () => undoReceivableChase(itemId), onSuccess: refresh });

  const data = chases.data;
  if (!data) return null; // loading or failed: the section says so once
  const mark: Mark | undefined = data.marks.find((m) => m.open_item_id === itemId);
  if (mark) {
    return (
      <span className="mt-1 block space-y-0.5 text-xs">
        <span className="block font-medium">{copy.chaseDone.replace("{date}", formatDay(mark.chased_on, locale))}</span>
        {mark.note && <span className="block break-words text-muted-foreground">{mark.note}</span>}
        <span className="block text-muted-foreground">{copy.chaseStatement}</span>
        {data.can_mark && (
          <button type="button" className={buttonClass} disabled={undo.isPending} onClick={() => undo.mutate()}>
            {copy.chaseUndo}
          </button>
        )}
        {undo.isError && <span role="alert" className="block text-destructive">{copy.chaseUndoFailed}</span>}
      </span>
    );
  }
  if (!data.can_mark) return null;
  if (!open) {
    return (
      <button type="button" className={`${buttonClass} mt-1`} onClick={() => setOpen(true)}>
        {copy.chaseAction}
      </button>
    );
  }
  return (
    <form
      className="mt-1 flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-muted-foreground">
        {copy.chaseNoteLabel}
        <input
          type="text"
          value={note}
          maxLength={200}
          onChange={(e) => setNote(e.target.value)}
          className="min-h-[44px] rounded-md border border-border bg-background px-3 text-sm text-foreground"
        />
      </label>
      <button type="submit" className={buttonClass} disabled={save.isPending}>
        {save.isPending ? copy.chaseSaving : copy.chaseSave}
      </button>
      <button type="button" className={buttonClass} disabled={save.isPending} onClick={() => setOpen(false)}>
        {copy.chaseCancel}
      </button>
      {save.isError && <span role="alert" className="basis-full text-xs text-destructive">{copy.chaseFailed}</span>}
    </form>
  );
}
