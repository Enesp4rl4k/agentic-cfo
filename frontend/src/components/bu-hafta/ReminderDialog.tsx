"use client";

import { useEffect, useState } from "react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ReminderDraftPanel } from "@/components/bu-hafta/ReminderDraftPanel";
import { useI18n } from "@/hooks/useI18n";

export type ReminderTarget = { itemId: string; name: string };

const buttonClass =
  "inline-flex min-h-[44px] items-center justify-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent";

/**
 * The reminder drafts of one or several customers, one at a time: nothing is sent and nothing is skipped silently.
 * "Sonraki müşteri" only moves on to the next draft; the owner sends each message themselves.
 */
export function ReminderDialog({ queue, onClose }: Readonly<{ queue: ReminderTarget[]; onClose: () => void }>) {
  const { t } = useI18n();
  const copy = t.reminder;
  const [index, setIndex] = useState(0);
  useEffect(() => setIndex(0), [queue]);
  const current = queue[index];
  const last = index >= queue.length - 1;
  return (
    <Dialog open={queue.length > 0} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{copy.dialogTitle}</DialogTitle>
          <DialogDescription>{copy.dialogDescription}</DialogDescription>
          {queue.length > 1 && <p className="m-0 text-xs text-muted-foreground">{copy.step.replace("{i}", String(index + 1)).replace("{n}", String(queue.length))}</p>}
        </DialogHeader>
        {current && <ReminderDraftPanel key={current.itemId} itemId={current.itemId} />}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className={buttonClass} onClick={last ? onClose : () => setIndex(index + 1)}>
            {last ? copy.finish : copy.next}
          </button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
