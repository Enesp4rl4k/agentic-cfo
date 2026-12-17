"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "next-auth/react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CurrencyChangeDialog, type CurrencyChange } from "@/components/org/CurrencyChangeDialog";
import { DecisionHistoryToggle } from "@/components/decisions/DecisionHistoryToggle";
import { useI18n } from "@/hooks/useI18n";
import { confirmBaseCurrency, getBaseCurrency } from "@/lib/api/heldRows";
import { BASE_CURRENCY_OPTIONS } from "@/lib/baseCurrencies";
import { hasRoleClass } from "@/lib/roles";

/** The anchor every "confirm the currency" prompt lands on (`/bekleyen-kayitlar#para-birimi`, and Settings holds the same card). */
export const BASE_CURRENCY_ANCHOR = "para-birimi";

/**
 * THE place where the company currency is confirmed: a list of currencies with none chosen (the person decides, nothing
 * is guessed) and one button. Owner or admin; the server records the decision. Once confirmed, every prompt that
 * asked for it goes away without a reload. Shown only while it is unconfirmed.
 */
export function BaseCurrencyCard({ orgId, onConfirmed }: Readonly<{ orgId?: string; onConfirmed?: (code: string) => void }>) {
  const { t } = useI18n();
  const copy = t.firstRun.currency;
  const queryClient = useQueryClient();
  const { data: session } = useSession();
  const mayDecide = hasRoleClass(session?.user?.role, "decider");
  const [code, setCode] = useState("");
  const [pending, setPending] = useState<CurrencyChange | null>(null);
  const [failed, setFailed] = useState(false);

  const base = useQuery({ queryKey: ["base-currency"], queryFn: () => getBaseCurrency() });

  const save = useMutation({
    mutationFn: async (acknowledged: boolean) => {
      if (!acknowledged) {
        const impact = (await getBaseCurrency(code)).change;
        if (impact?.needs_confirmation) return { ask: { from: impact.from ?? "", to: impact.to, rows: impact.rows_left_out, fromChosen: impact.from_confirmed } };
      }
      await confirmBaseCurrency(code, acknowledged);
      return { ask: null };
    },
    onSuccess: ({ ask }) => {
      setFailed(false);
      if (ask) {
        setPending(ask);
        return;
      }
      setPending(null);
      onConfirmed?.(code);
      // The prompts read the radar, the ledger summary, the company and the waiting rows: all are asked again.
      void queryClient.invalidateQueries();
    },
    onError: () => setFailed(true),
  });

  const shown = !base.isLoading && !base.data?.confirmed;
  // The card is drawn after the answer arrives, later than the browser's own jump to a #fragment: go there now.
  useEffect(() => {
    if (shown && window.location.hash === `#${BASE_CURRENCY_ANCHOR}`) {
      document.getElementById(BASE_CURRENCY_ANCHOR)?.scrollIntoView?.({ block: "center" });
    }
  }, [shown]);

  if (!shown) return null;
  return (
    <Card id={BASE_CURRENCY_ANCHOR} className="scroll-mt-20 space-y-3 p-4" data-testid="base-currency-card">
      <p className="text-sm font-semibold">{copy.title}</p>
      <p className="text-sm text-muted-foreground">{copy.body}</p>
      {mayDecide ? (
        <div className="flex flex-wrap items-end gap-2">
          <div>
            <label htmlFor="base-currency-select" className="mb-1 block text-xs font-medium">{copy.label}</label>
            <select
              id="base-currency-select"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="w-40 rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="" disabled>{copy.placeholder}</option>
              {BASE_CURRENCY_OPTIONS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <Button disabled={!code || save.isPending} onClick={() => save.mutate(false)}>
            {save.isPending ? copy.saving : copy.confirm}
          </Button>
        </div>
      ) : (
        <p className="text-sm">{copy.ownerOnly}</p>
      )}
      {failed && <p role="alert" className="text-sm text-destructive">{copy.failed}</p>}
      {orgId && <DecisionHistoryToggle targetType="organization" targetId={orgId} kind="base_currency_confirmation" />}
      <CurrencyChangeDialog
        change={pending}
        busy={save.isPending}
        onCancel={() => setPending(null)}
        onConfirm={() => save.mutate(true)}
      />
    </Card>
  );
}
