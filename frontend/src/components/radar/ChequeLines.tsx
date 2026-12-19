import type { RadarWeek } from "@/lib/api/ledger";
import type { useI18n } from "@/hooks/useI18n";

type Copy = ReturnType<typeof useI18n>["t"]["cashRadar"];

/**
 * The cheques inside a week's inflow and outflow, labelled in the weekly table. A received cheque counts only if it is
 * collected; a cheque we gave is an outflow in its due week. Neither is left as an unlabelled amount.
 */
export function ChequeLines({ week, side, copy, fmt }: { week: RadarWeek; side: "in" | "out"; copy: Copy; fmt: (value: number) => string }) {
  const cents = side === "in" ? week.cheque_inflow_cents : week.cheque_outflow_cents;
  if (!(cents > 0)) return null;
  const text = (side === "in" ? copy.weekChequeIn : copy.weekChequeOut).replace("{amount}", fmt(cents / 100));
  return (
    <span className="block text-xs text-muted-foreground" data-testid={side === "in" ? "week-cheque-in" : "week-cheque-out"}>
      {text}
    </span>
  );
}
