"use client";

import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";

/** What one revenue or expense figure is made of (backend `revenue_split.profit_parts`); amounts in major units. */
export interface FigureParts {
  total: number;
  cash: number;
  open: number;
  book: number;
  /** Invoices the ledger does not follow: whether they were paid is not known. */
  unknown?: number;
}

export interface PossibleDoubleCount {
  direction: string;
  counterparty: string;
  reason: string;
  atMost: number;
  countedTwice: boolean;
}

/**
 * The plain split under a figure: "₺1.252.700,50 bankaya girdi, ₺500.650,00 henüz tahsil edilmedi". The parts add up to
 * the figure. Where an open invoice may already have been paid by a bank line nobody tied to it, the note says how much
 * may be counted twice (or, for a pending proposal, may already be paid) and that the figure was not changed.
 */
export function FigureSplit({
  kind,
  parts,
  currency,
  notes = [],
}: {
  kind: "income" | "expense";
  parts: FigureParts | null | undefined;
  currency: string | null;
  notes?: PossibleDoubleCount[];
}) {
  const { t } = useI18n();
  const { org } = useOrgSettings();
  const copy = t.figureParts;
  if (!parts || parts.total === 0) return null;
  // Always two decimals: "₺500.650,00", so the parts read as the kuruş they add up to.
  const locale = org?.locale || "tr-TR";
  const money = (v: number) => {
    const digits = { minimumFractionDigits: 2, maximumFractionDigits: 2 };
    try {
      return currency
        ? new Intl.NumberFormat(locale, { style: "currency", currency, ...digits }).format(v)
        : `${new Intl.NumberFormat(locale, digits).format(v)} (${t.otherCurrency.unknown})`;
    } catch {
      return `${new Intl.NumberFormat(locale, digits).format(v)} ${currency}`;
    }
  };
  const income = kind === "income";
  const pieces = [
    parts.cash ? (income ? copy.incomeCash : copy.expenseCash).replace("{amount}", money(parts.cash)) : null,
    parts.open ? (income ? copy.incomeOpen : copy.expenseOpen).replace("{amount}", money(parts.open)) : null,
    parts.book ? copy.book.replace("{amount}", money(parts.book)) : null,
    parts.unknown ? copy.unknown.replace("{amount}", money(parts.unknown)) : null,
  ].filter(Boolean);
  const twice = notes.filter((n) => n.countedTwice);
  const proposed = notes.filter((n) => !n.countedTwice);
  const sum = (list: PossibleDoubleCount[]) => list.reduce((s, n) => s + n.atMost, 0);
  const names = (list: PossibleDoubleCount[]) => [...new Set(list.map((n) => n.counterparty))].slice(0, 3).join(", ");
  return (
    <div className="mt-0.5 space-y-0.5 text-xs text-muted-foreground" data-testid={`figure-split-${kind}`}>
      <p>{pieces.join(", ")}</p>
      {twice.length > 0 && (
        <p data-testid={`double-count-${kind}`}>
          {copy.twice.replace("{amount}", money(sum(twice))).replace("{names}", names(twice))}
        </p>
      )}
      {proposed.length > 0 && (
        <p data-testid={`may-be-paid-${kind}`}>
          {(income ? copy.proposedIncome : copy.proposedExpense).replace("{amount}", money(sum(proposed)))}
        </p>
      )}
    </div>
  );
}
