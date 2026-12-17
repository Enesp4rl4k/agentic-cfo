"use client";

import { formatDate, formatDateRange, proseDates } from "@/lib/format-date";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Card } from "@/components/ui/card";
import { PromisedSection } from "@/components/bu-hafta/PromisedSection";
import { BriefingAnswer } from "@/components/bulten/BriefingAnswer";
import { BriefingRelease } from "@/components/bulten/BriefingRelease";
import { LedgerUpdateNotice } from "@/components/ledger/LedgerUpdateNotice";
import { refetchWhilePending, useRefreshWhenLedgerDone } from "@/hooks/useLedgerRefresh";
import { OodaFooter } from "@/components/brand-app/OodaFooter";
import { RadarCurve } from "@/components/radar/RadarCurve";
import { RunwayCard } from "@/components/radar/RunwayCard";
import { formatDay, StaleBalanceNotice } from "@/components/radar/basis";
import { ReadOnlyNotice } from "@/components/ui/read-only-notice";
import { useCan } from "@/hooks/useCan";
import { useCurrencyFormat } from "@/hooks/useCurrencyFormat";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import {
  getMondayBriefing,
  type MondayBriefing,
} from "@/lib/api/briefing";
import { getCashRadar, getPossibleDuplicates, getProposedSettlements } from "@/lib/api/ledger";
import { listPlanChanges } from "@/lib/api/planChanges";
import { cn } from "@/lib/utils";
import { isStaleVerdict, routeWeeks } from "@/lib/radar-verdict";

const BRIEFING_KEY = ["monday-briefing"];

type Copy = ReturnType<typeof useI18n>["t"]["bulten"];
type Fmt = (value: number) => string;

/**
 * The Monday screen: this week's answer first, as the server wrote it, then the figures that back
 * it, the route, what waits for the owner's decision and how they answer. The page computes no
 * figure of its own: the sentences and the stats are the briefing's, the curve is the radar's, the
 * count of decisions is the sum of the lists the approvals page shows.
 */

function Stat({ label, value, negative }: Readonly<{ label: string; value: string; negative?: boolean }>) {
  return (
    <div className="flex flex-col gap-0.5 rounded-xl border border-border bg-card px-4 py-3">
      <dt className="text-[12.5px] text-muted-foreground">{label}</dt>
      <dd className={cn("tc-mono m-0 text-[22px]", negative && "text-destructive")}>{value}</dd>
    </div>
  );
}

function Stats({ briefing, copy, fmt }: Readonly<{ briefing: MondayBriefing; copy: Copy; fmt: Fmt }>) {
  const { t } = useI18n();
  const { org } = useOrgSettings();
  const known = briefing.balance_known;
  // The opening balance is a statement's, not today's: it is labelled with the statement's day.
  // A balance older than the staleness limit is the "last known" one and has no week-end figure beside it.
  const stale = briefing.balance_stale;
  const cashLabel = stale
    ? t.cashRadar.lastKnownBalance
    : briefing.balance_as_of
    ? t.cashRadar.cashAsOf.replace("{date}", formatDay(briefing.balance_as_of, org?.locale || "tr-TR"))
    : copy.statToday;
  return (
    <dl className="m-0 grid grid-cols-[repeat(auto-fit,minmax(180px,1fr))] gap-3">
      {known && briefing.starting_cash_cents !== null && (
        <Stat label={cashLabel} value={fmt(briefing.starting_cash_cents / 100)} negative={briefing.starting_cash_cents < 0} />
      )}
      <Stat label={copy.statNet} value={fmt(briefing.net_change_cents / 100)} negative={briefing.net_change_cents < 0} />
      {known && !stale && <Stat label={copy.statEnd} value={fmt(briefing.end_balance_cents / 100)} negative={briefing.end_balance_cents < 0} />}
      {known && !stale && briefing.late_payer_inflow_cents > 0 && briefing.end_balance_without_late_cents != null && (
        <Stat
          label={copy.statEndWithoutLate.replace("{amount}", fmt(briefing.late_payer_inflow_cents / 100))}
          value={fmt(briefing.end_balance_without_late_cents / 100)}
          negative={briefing.end_balance_without_late_cents < 0}
        />
      )}
      {known && !stale && briefing.unanswered_match_note && (
        <div className="col-span-full m-0 text-sm text-muted-foreground" data-testid="unanswered-match-note">
          {briefing.unanswered_match_note}
        </div>
      )}
      {briefing.approaching_amount_cents > 0 && (
        <Stat
          label={copy.statNext}
          value={`${fmt(briefing.approaching_amount_cents / 100)}${briefing.approaching_date ? ` · ${formatDate(briefing.approaching_date, org?.locale || "tr-TR")}` : ""}`}
        />
      )}
    </dl>
  );
}

function BriefingRunway({ briefing }: Readonly<{ briefing: MondayBriefing }>) {
  const { t } = useI18n();
  const { org } = useOrgSettings();
  if (!briefing.runway_line) return null;
  return (
    <RunwayCard
      status={briefing.runway_status ?? "no_balance"}
      level={briefing.runway_level ?? null}
      basis={briefing.runway_basis ?? null}
      months={briefing.runway_months ?? null}
      text={briefing.runway_line}
      attention={briefing.runway_attention}
      cashGone={briefing.runway_cash_gone}
      uploadHref={briefing.runway_attention && briefing.runway_basis === "assumed" ? "/upload" : null}
      copy={t.cashRadar}
      locale={org?.locale || "tr-TR"}
    />
  );
}

function Route({ copy, fmt }: Readonly<{ copy: Copy; fmt: Fmt }>) {
  const { t } = useI18n();
  const { org } = useOrgSettings();
  const { data: radar } = useQuery({ queryKey: ["cash-radar"], queryFn: getCashRadar });
  if (!radar || radar.weeks.length === 0) return null;
  return (
    <Card className="space-y-3 overflow-x-auto p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="tc-display m-0 text-[22px] leading-tight">{copy.routeTitle}</h2>
        <Link href="/nakit-radari" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
          {copy.routeLink}
        </Link>
      </div>
      <RadarCurve
        weeks={routeWeeks(radar)}
        known={radar.starting_cash_cents !== null && !isStaleVerdict(radar)}
        selected={null}
        onSelect={() => {}}
        copy={t.cashRadar}
        fmt={fmt}
        locale={org?.locale || "tr-TR"}
      />
    </Card>
  );
}

/**
 * What the radar counts and what it leaves out, written from the radar's own data: the recurring and tax rows are in
 * its weeks only when it projected them, and every line it leaves out is said in its own words (`not_included`).
 */
function RadarScope({ copy }: Readonly<{ copy: Copy }>) {
  const { data: radar } = useQuery({ queryKey: ["cash-radar"], queryFn: getCashRadar });
  if (!radar) return null;
  const counted = [
    (radar.recurring_payables_cents ?? 0) > 0 ? copy.radarCountedRecurring : null,
    (radar.tax_obligations_cents ?? 0) > 0 ? copy.radarCountedTax : null,
  ].filter((x): x is string => x !== null);
  const left = radar.not_included ?? [];
  return (
    <p className="m-0 text-xs text-muted-foreground" data-testid="radar-scope">
      {counted.length > 0 ? copy.radarCounted.replace("{items}", counted.join("; ")) : copy.radarCountedOnlyInvoices}{" "}
      {left.length > 0 ? copy.radarNotCounted.replace("{items}", left.join("; ")) : copy.radarNotCountedNone}{" "}
      {copy.radarFullList}{" "}
      <Link href="/nakit-radari" className="font-medium text-primary underline-offset-4 hover:underline">
        {copy.radarLink}
      </Link>
    </p>
  );
}

/** How many decisions wait: said only when every list loaded, so a failed list never reads as zero. */
function Decisions({ copy }: Readonly<{ copy: Copy }>) {
  const canAnswer = useCan("edit").allowed; // the approvals behind it are a writer's
  // The queues are a writer's: for anyone else the hooks stay asleep (a viewer's request would be a 403).
  const settlements = useQuery({ queryKey: ["ledger-settlements"], queryFn: getProposedSettlements, enabled: canAnswer });
  const duplicates = useQuery({ queryKey: ["ledger-duplicates"], queryFn: getPossibleDuplicates, enabled: canAnswer });
  const plans = useQuery({ queryKey: ["plan-changes", "pending"], queryFn: () => listPlanChanges("pending"), enabled: canAnswer });
  if (!canAnswer) return null;
  const loaded = settlements.isSuccess && duplicates.isSuccess && plans.isSuccess;
  const waiting = loaded
    ? (settlements.data?.length ?? 0) + (duplicates.data?.length ?? 0) + (plans.data?.changes.length ?? 0)
    : null;
  return (
    <Card className="space-y-3 p-5" style={waiting ? { borderColor: "var(--tc-ember)", borderWidth: 1.5 } : undefined}>
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="tc-display m-0 text-[22px] leading-tight">{copy.approvalsTitle}</h2>
        {waiting !== null && waiting > 0 && <span className="tc-mono text-sm">{waiting}</span>}
      </div>
      {waiting === 0 && <p className="m-0 text-sm text-muted-foreground">{copy.noApprovals}</p>}
      {waiting !== null && waiting > 0 && (
        <p className="m-0 text-sm text-muted-foreground">{copy.approvalsBody.replace("{n}", String(waiting))}</p>
      )}
      {waiting !== 0 && (
        <Link href="/onay" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
          {copy.approvalsLink}
        </Link>
      )}
    </Card>
  );
}

export default function BultenPage() {
  const { t } = useI18n();
  const copy = t.bulten;
  const fmt = useCurrencyFormat();
  const { org } = useOrgSettings();
  const canUpload = useCan("upload").allowed;
  const locale = org?.locale || "tr-TR";
  const { data: briefing, isLoading, isError } = useQuery({
    queryKey: BRIEFING_KEY,
    queryFn: getMondayBriefing,
    // The ledger is written some seconds after an upload reads "completed": ask again until it is.
    refetchInterval: (q) => refetchWhilePending(q.state.data?.ledger_update === "guncelleniyor"),
  });
  useRefreshWhenLedgerDone(briefing?.ledger_update === "guncelleniyor");

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 sm:p-8">
      {isLoading && <p className="text-sm text-muted-foreground">{copy.loading}</p>}
      {isError && <p className="text-sm text-destructive">{copy.failed}</p>}

      <ReadOnlyNotice />
      {briefing && <LedgerUpdateNotice state={briefing.ledger_update} />}

      {briefing && !briefing.has_data && (
        <>
          <h1 className="tc-display m-0 text-4xl leading-[1.05]">{copy.title}</h1>
          {briefing.ledger_update !== "guncelleniyor" && (
          <Card className="space-y-2 p-5">
            <p className="m-0 text-sm font-semibold">{copy.emptyTitle}</p>
            <p className="m-0 text-sm text-muted-foreground">{copy.emptyBody}</p>
            {canUpload && (
              <Link href="/baglan" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
                {copy.connect}
              </Link>
            )}
          </Card>
          )}
        </>
      )}

      {briefing && briefing.has_data && (
        <>
          {/* Cash running out comes first, above the week's own answer. */}
          {(briefing.runway_level === "critical" || briefing.runway_attention) && <BriefingRunway briefing={briefing} />}
          <header className="space-y-3">
            <span className="tc-eyebrow text-muted-foreground">
              {copy.eyebrow.replace("{start} – {end}", formatDateRange(briefing.week_start, briefing.week_end, locale))}
            </span>
            {/* The sentences are shown as the server wrote them; this page computes nothing. */}
            <h1 className="tc-display m-0 max-w-4xl text-[32px] leading-[1.1] sm:text-[42px]">{proseDates(briefing.sentence_radar, locale)}</h1>
            <p className="m-0 max-w-3xl text-base text-muted-foreground">{proseDates(briefing.sentence_obligation, locale)}</p>
            <p className="m-0 max-w-3xl text-base font-medium">{proseDates(briefing.sentence_action, locale)}</p>
            {!briefing.balance_known && <p className="m-0 text-xs text-muted-foreground">{copy.unknownBalance}</p>}
            {briefing.fallback_used && <p className="m-0 text-xs text-muted-foreground">{copy.fallbackNote}</p>}
          </header>

          {!(briefing.runway_level === "critical" || briefing.runway_attention) && <BriefingRunway briefing={briefing} />}
          <Stats briefing={briefing} copy={copy} fmt={fmt} />
          {briefing.balance_known && briefing.balance_stale && briefing.balance_as_of && (
            <StaleBalanceNotice asOf={briefing.balance_as_of} ageDays={briefing.balance_age_days ?? 0} locale={org?.locale || "tr-TR"} />
          )}

          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
            <Route copy={copy} fmt={fmt} />
            <div className="space-y-4">
              <BriefingRelease briefing={briefing} />
              <Decisions copy={copy} />
              {/* Nothing proposed, nothing to answer: no buttons without an action. */}
              {briefing.action_type !== "none" && briefing.action_title && <BriefingAnswer briefing={briefing} copy={copy} />}
            </div>
          </div>

          {/* The promises the customers gave, the same section as on the week screen (same rules for "none yet"). */}
          <PromisedSection />

          <RadarScope copy={copy} />
        </>
      )}

      <div className="flex flex-wrap items-baseline gap-3 pt-2">
        <span className="tc-display text-[22px] italic">{copy.carpe}</span>
        <span className="tc-eyebrow text-[11px] text-muted-foreground">{copy.carpeSub}</span>
      </div>
      <OodaFooter />
    </div>
  );
}
