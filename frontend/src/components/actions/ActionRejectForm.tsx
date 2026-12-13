"use client";

import { useState } from "react";
import { useI18n } from "@/hooks/useI18n";

interface Props {
  busy: boolean;
  onConfirm: (reason: string) => void;
  onCancel: () => void;
}

/** Rejecting an action: the reason is optional and is only ever what the person typed. */
export function ActionRejectForm({ busy, onConfirm, onCancel }: Props) {
  const { t } = useI18n();
  const g = t.decisionGuards.reject;
  const [reason, setReason] = useState("");
  return (
    <form
      className="mt-4 space-y-2 border-t border-border pt-3"
      onSubmit={(e) => {
        e.preventDefault();
        onConfirm(reason.trim());
      }}
    >
      <p className="text-xs font-semibold">{g.title}</p>
      <p className="text-xs text-muted-foreground">{g.hint}</p>
      <label className="block text-xs font-medium" htmlFor="action-reject-reason">
        {g.reasonLabel}
      </label>
      <textarea
        id="action-reject-reason"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        maxLength={1000}
        rows={2}
        className="w-full rounded border border-input bg-background px-2 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
      />
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-500 disabled:opacity-50"
        >
          {g.confirm}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={busy}
          className="rounded-md bg-secondary px-3 py-1.5 text-xs font-semibold text-secondary-foreground hover:bg-secondary/80 disabled:opacity-50"
        >
          {g.cancel}
        </button>
      </div>
    </form>
  );
}
