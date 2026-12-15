"use client";

import { useState } from "react";
import { ReminderDialog } from "@/components/bu-hafta/ReminderDialog";
import { useI18n } from "@/hooks/useI18n";

/** "Hatırlatma taslağı" under an overdue line: opens the draft for that line's customer. Not shown without a customer name. */
export function ReminderButton({ itemId, name }: Readonly<{ itemId: string; name: string | null }>) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  if (!name) return null;
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-1 inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-accent"
      >
        {t.reminder.openFromRow}
      </button>
      {open && <ReminderDialog queue={[{ itemId, name }]} onClose={() => setOpen(false)} />}
    </>
  );
}
