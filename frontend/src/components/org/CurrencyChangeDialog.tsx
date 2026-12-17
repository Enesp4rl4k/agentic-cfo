"use client";

import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { useI18n } from "@/hooks/useI18n";

export type CurrencyChange = { from: string; to: string; rows: number; fromChosen?: boolean };

/** Changing the company currency changes how every existing figure is read: it is asked, in plain words, before it happens. */
export function CurrencyChangeDialog({
  change,
  busy,
  onConfirm,
  onCancel,
}: Readonly<{
  change: CurrencyChange | null;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}>) {
  const { t } = useI18n();
  const c = t.decisionGuards.currencyChange;
  return (
    <Dialog open={change !== null} onOpenChange={(open) => { if (!open) onCancel(); }}>
      <DialogContent>
        {change && (
          <>
            <DialogHeader>
              <DialogTitle>{c.title}</DialogTitle>
              <DialogDescription>
                {(change.fromChosen === false ? c.bodyUnchosen : c.body).replaceAll("{from}", change.from).replaceAll("{to}", change.to).replace("{rows}", String(change.rows))}
              </DialogDescription>
            </DialogHeader>
            <ul className="m-0 list-disc space-y-1 pl-5 text-sm">
              <li>{c.kept}</li>
              <li>{c.noRate}</li>
              <li>{c.undo}</li>
            </ul>
            <DialogFooter>
              <Button variant="outline" onClick={onCancel} disabled={busy}>{c.cancel}</Button>
              <Button onClick={onConfirm} disabled={busy}>{c.confirm}</Button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
