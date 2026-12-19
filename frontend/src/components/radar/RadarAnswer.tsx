"use client";

import Link from "next/link";
import { formatDateRange } from "@/lib/format-date";
import { useI18n } from "@/hooks/useI18n";
import type { CashRadar } from "@/lib/api/ledger";
import { formatDayYear } from "@/components/radar/basis";
import { verdictState } from "@/lib/radar-verdict";
import { chequeClearText, chequeGapNote } from "@/components/radar/chequeRoute";

type Copy = ReturnType<typeof useI18n>["t"]["cashRadar"];

/**
 * The missing-data state that replaces the verdict when the freshest statement is too old: the statement's date and
 * age, why nothing is said, and the way to a current one. Neutral on purpose: no verdict, so no green and no red.
 */
export function StaleVerdict({ radar, copy, locale }: { radar: CashRadar; copy: Copy; locale: string }) {
  const opening = radar.opening_cash;
  if (!opening) return null;
  return (
    <div className="space-y-1" data-testid="stale-verdict">
      <p className="tc-display m-0 max-w-3xl text-[28px] leading-[1.15] sm:text-[34px]">
        {copy.staleVerdict.replace("{date}", formatDayYear(opening.as_of, locale)).replace("{days}", String(opening.age_days))}
      </p>
      <Link href="/baglan" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline underline-offset-4">
        {copy.staleVerdictUpload}
      </Link>
    </div>
  );
}

/** "Kasaya eklenmeyen 2 hesap var: A, B. Bunlardan 1 tanesinin son bilinen bakiyesi eksi." */
export function leftOutSummary(left: NonNullable<CashRadar["opening_cash"]>["left_out"], copy: Copy): string {
  const names = left.map((a) => a.name ?? copy.leftOutUnnamed).join(", ");
  const negative = left.filter((a) => a.balance_cents < 0).length;
  return copy.leftOutSummary.replace("{n}", String(left.length)).replace("{names}", names)
    + (negative > 0 ? copy.leftOutNegative.replace("{k}", String(negative)) : "");
}

/**
 * What "the route does not go below zero" may be called. Only a route that rests on documents a person entered
 * (`verdict.evidence === "entered"`) may be said to keep the cash above zero; a route built from the statement alone
 * (the balance and outflows that recurred in the past) says what it was built from and that rent, payroll and tax
 * were not entered. A payload that does not say is treated as history only: no reassurance without evidence.
 */
/** "kira, maaş ve vergi": the essential categories (rent, payroll, tax) that no entered item covers. */
export function missingPhrase(radar: CashRadar, copy: Copy): string {
  const names: Record<string, string> = { rent: copy.missingRent, payroll: copy.missingPayroll, tax: copy.missingTax };
  const list = (radar.verdict?.missing ?? radar.missing_essentials ?? []).map((c) => names[c] ?? c);
  return list.length < 2 ? list.join("") : `${list.slice(0, -1).join(", ")}${copy.missingAnd}${list[list.length - 1]}`;
}

function clearText(radar: CashRadar, copy: Copy, locale: string, scoped: boolean, accounts: number): string {
  const onCheque = chequeClearText(radar, copy, radar.verdict?.evidence === "partial" ? missingPhrase(radar, copy) : "");
  if (onCheque) return onCheque;
  if (radar.verdict?.evidence === "partial") {
    return (scoped ? copy.answerPartialScoped.replace("{n}", String(accounts)) : copy.answerPartial).replace("{missing}", missingPhrase(radar, copy));
  }
  if (radar.verdict?.evidence === "entered") {
    return scoped ? copy.answerClearScoped.replace("{n}", String(accounts)) : copy.answerClear;
  }
  const date = formatDayYear(radar.opening_cash?.as_of ?? radar.starting_cash_as_of ?? "", locale);
  return (scoped ? copy.answerHistoryScoped.replace("{n}", String(accounts)) : copy.answerHistory).replace("{date}", date);
}

/**
 * The Monday answer as one sentence: where the route first goes negative and how
 * low it gets, or that it does not. It says nothing when no balance was proven: a
 * route without a starting balance cannot tell a gap from a missing statement. When
 * the balance is too old it says what is missing instead of a verdict (`verdictState`).
 */
export function RadarAnswer({ radar, copy, fmt, locale }: { radar: CashRadar; copy: Copy; fmt: (v: number) => string; locale: string }) {
  const state = verdictState(radar);
  if (state === "no_balance") return null;
  if (state === "stale") return <StaleVerdict radar={radar} copy={copy} locale={locale} />;
  const gap = radar.shortfall;
  const gapTemplate = radar.inflow_scope?.none_recorded ? copy.answerGapNoReceivables : copy.answerGap;
  const left = radar.opening_cash?.left_out ?? [];
  const accounts = Math.max(1, radar.opening_cash?.accounts?.length ?? 1);
  // The headline names the week the balance first goes below zero AND the week of the lowest point (`lowest_week`):
  // they are two different weeks whenever the balance keeps falling after it first turns negative.
  const lowestTemplate = gap && gap.lowest_week && gap.lowest_week !== gap.week ? copy.lowestLater : copy.lowestSame;
  const text = gap
    ? gapTemplate
        .replace("{lowest}", lowestTemplate)
        .replace("{lowWeek}", String(gap.lowest_week ?? gap.week))
        .replace("{week}", String(gap.week))
        .replace("{start} – {end}", formatDateRange(gap.week_start, gap.week_end, locale))
        .replace("{amount}", fmt(-gap.shortfall_cents / 100)) + chequeGapNote(radar, copy, fmt)
    : clearText(radar, copy, locale, left.length > 0, accounts);
  // Accounts left out of the cash are named beside the headline: it speaks only of the accounts counted.
  return (
    <div className="space-y-1">
      <p className="tc-display m-0 max-w-3xl text-[28px] leading-[1.15] sm:text-[34px]">{text}</p>
      {left.length > 0 && <p className="m-0 text-sm text-muted-foreground" data-testid="left-out-summary">{leftOutSummary(left, copy)}</p>}
    </div>
  );
}
