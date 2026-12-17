"use client";

import Link from "next/link";
import { useSession } from "next-auth/react";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { isReadOnlyViewer } from "@/lib/roles";
import { formatCurrency } from "@/lib/utils";

/** One non-base currency, summed on its own (backend app/core/currency_totals.py). Kuruş. */
export interface OtherCurrency {
  currency: string;
  revenue_cents?: number | null;
  expense_cents?: number | null;
  /** True when revenue/expense are left out because they may count one sale twice. */
  profit_overlap?: boolean;
  cash_in_cents?: number;
  cash_out_cents?: number;
  rows?: number;
  assumed_rows?: number;
}

/** A currency code for display: an unknown one ("?", empty) is said to be unknown, never printed as a code. */
export const shownCode = (code: string | null | undefined, unknown: string) =>
  /^[A-Za-z]{3}$/.test((code ?? "").trim()) ? (code as string) : unknown;

/**
 * What is not in the headline figure: every other currency, as its own line.
 *
 * Amounts in different currencies are never added, and no exchange rate is kept, so
 * these are shown beside the base total and labelled "not converted". `kind` picks
 * revenue/expense (profit) or money in/out (cash).
 */
export function OtherCurrencyLines({
  items,
  base,
  kind = "profit",
  ratios = false,
}: {
  items: OtherCurrency[] | null | undefined;
  base: string;
  kind?: "profit" | "cash";
  /** Also say that margins and changes are base-currency only. */
  ratios?: boolean;
}) {
  const { t } = useI18n();
  const { org } = useOrgSettings();
  const copy = t.otherCurrency;
  const locale = org?.locale || "tr-TR";
  if (!items?.length) return null;

  const money = (cents: number, code: string) => formatCurrency(cents / 100, code, locale, copy.unknown);
  return (
    <div className="space-y-0.5 text-xs text-muted-foreground" data-testid="other-currency-lines">
      {items.map((item) => {
        const parts =
          kind === "cash"
            ? [
                item.cash_in_cents ? copy.inOf.replace("{amount}", money(item.cash_in_cents, item.currency)) : null,
                item.cash_out_cents ? copy.outOf.replace("{amount}", money(item.cash_out_cents, item.currency)) : null,
              ]
            : [
                item.revenue_cents ? copy.revenueOf.replace("{amount}", money(item.revenue_cents, item.currency)) : null,
                item.expense_cents ? copy.expenseOf.replace("{amount}", money(item.expense_cents, item.currency)) : null,
              ];
        // A masked revenue/expense (null) is said to be not calculated: never dropped as if the currency had none.
        const masked = kind === "profit" && item.profit_overlap && (item.revenue_cents == null || item.expense_cents == null);
        if (masked) {
          return (
            <p key={item.currency}>
              {shownCode(item.currency, copy.unknown)}: {copy.notCalculated}
            </p>
          );
        }
        const amounts = parts.filter(Boolean).join(", ") || shownCode(item.currency, copy.unknown);
        return (
          <p key={item.currency}>
            {base ? copy.notConverted.replace("{amounts}", amounts).replace("{base}", base) : `${item.currency}: ${amounts}`}
            {item.assumed_rows ? ` ${copy.assumed.replace("{n}", String(item.assumed_rows))}` : ""}
          </p>
        );
      })}
      {ratios && <p>{copy.ratiosNote.replace("{base}", base)}</p>}
    </div>
  );
}

/** Where the headline currency comes from, when it is not confirmed (backend `effective_base`). */
export type BaseState = "confirmed" | "single_unconfirmed" | "ambiguous" | "no_data";

export function BaseCurrencyNotice({
  state,
  base,
  confirmPath = "/bekleyen-kayitlar#para-birimi",
  figuresShown = false,
}: {
  state: BaseState | string | null | undefined;
  base?: string | null;
  confirmPath?: string;
  /** The screen shows figures in `base` (the dominant currency) even though none is confirmed: say that, not "no total". */
  figuresShown?: boolean;
}) {
  const { t } = useI18n();
  const copy = t.otherCurrency;
  const { data: session } = useSession();
  if (state !== "single_unconfirmed" && state !== "ambiguous") return null;
  return (
    <div className="space-y-0.5 text-xs text-amber-400" data-testid="base-currency-notice">
      {state === "ambiguous" ? (
        <>
          <p className="font-medium">{copy.chooseTitle}</p>
          <p>{figuresShown && base ? copy.chooseBodyShown.replace("{base}", base) : copy.chooseBody}</p>
        </>
      ) : (
        <p>{copy.unconfirmed.replace("{base}", base ?? "")}</p>
      )}
      {/* The confirming screen is not open to a read-only member: a link there would be a dead end. */}
      {isReadOnlyViewer(session?.user?.role) ? (
        <p>{copy.confirmByOwner}</p>
      ) : (
        <Link href={confirmPath} className="underline underline-offset-2">
          {copy.confirmLink}
        </Link>
      )}
    </div>
  );
}

/** "12 dövizli işlem dahil değil (USD, EUR)": rows a list or total read without. */
export function LeftOutNote({ items }: { items: OtherCurrency[] | null | undefined }) {
  const { t } = useI18n();
  const n = (items ?? []).reduce((sum, i) => sum + (i.rows ?? 0), 0);
  if (!n) return null;
  return (
    <p className="text-xs text-muted-foreground" data-testid="left-out-note">
      {t.otherCurrency.leftOut
        .replace("{n}", String(n))
        .replace("{currencies}", (items ?? []).map((i) => i.currency).join(", "))}
    </p>
  );
}

/** "The figures below are in USD only": a computation that ran on one currency of several says so. */
export function DominantCaption({ currency }: { currency?: string | null }) {
  const { t } = useI18n();
  if (!currency) return null;
  return (
    <p className="text-xs text-muted-foreground" data-testid="dominant-caption">
      {t.otherCurrency.dominantCaption.replace("{currency}", currency)}
    </p>
  );
}

/** "3 dövizli kayıt bu dökümde yok (USD: 3)": entries a statutory export left out (header `X-Para-Birimi-Disi`). */
export function JournalLeftOutBanner({ left }: { left: Record<string, number> | null | undefined }) {
  const { t } = useI18n();
  const entries = Object.entries(left ?? {});
  const n = entries.reduce((sum, [, count]) => sum + count, 0);
  if (!n) return null;
  return (
    <p role="status" className="text-xs text-amber-400" data-testid="journal-left-out">
      {t.otherCurrency.journalLeftOut
        .replace("{n}", String(n))
        .replace("{currencies}", entries.map(([c, count]) => `${c}: ${count}`).join(", "))}
    </p>
  );
}
