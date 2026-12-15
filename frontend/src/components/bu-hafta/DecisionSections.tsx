"use client";

import { useOrgLocale } from "@/hooks/useOrgLocale";
import { proseDates } from "@/lib/format-date";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Card } from "@/components/ui/card";
import { Section } from "@/components/bu-hafta/Section";
import { WaitingSummary } from "@/components/approvals/WaitingSummary";
import { BriefingAnswer } from "@/components/bulten/BriefingAnswer";
import { refetchWhilePending } from "@/hooks/useLedgerRefresh";
import { useCan } from "@/hooks/useCan";
import { useI18n } from "@/hooks/useI18n";
import { useWaitingCounts } from "@/hooks/useWaitingCounts";
import { getMondayBriefing } from "@/lib/api/briefing";

export const BRIEFING_KEY = ["monday-briefing"];

/** The Monday briefing's action with its own Yaptım / Ertele / Gerek yok answer. Empty is the briefing's own state: no action means nothing to answer. */
export function BriefingSection() {
  const { t } = useI18n();
  const locale = useOrgLocale();
  const copy = t.buHafta;
  const canUpload = useCan("upload").allowed; // a read-only member is not sent to a page they cannot use
  const query = useQuery({
    queryKey: BRIEFING_KEY,
    queryFn: getMondayBriefing,
    refetchInterval: (q) => refetchWhilePending(q.state.data?.ledger_update === "guncelleniyor"),
  });
  const briefing = query.data;
  const hasAction = !!briefing && briefing.action_type !== "none" && !!briefing.action_title;
  return (
    <Section title={copy.briefingTitle} query={query}>
      {briefing && hasAction && (
        <div className="space-y-3">
          <Card className="space-y-1 p-4">
            <p className="m-0 text-sm font-medium">{proseDates(briefing.action_title ?? "", locale)}</p>
            <p className="m-0 text-xs text-muted-foreground">{proseDates(briefing.action_detail ?? "", locale)}</p>
          </Card>
          <BriefingAnswer briefing={briefing} copy={t.bulten} />
        </div>
      )}
      {briefing && !hasAction && (
        <Card className="space-y-2 p-4">
          {/* The briefing's own sentence for this state ("upload your statement", "the ledger is updating"); else the plain "nothing to answer". */}
          <p className="m-0 text-sm text-muted-foreground">{briefing.sentence_action ? proseDates(briefing.sentence_action, locale) : copy.briefingNone}</p>
          {canUpload && briefing.upload_path && briefing.ledger_update !== "guncelleniyor" && (
            <Link href={briefing.upload_path} className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
              {t.ledgerUpdate.emptyUpload}
            </Link>
          )}
        </Card>
      )}
    </Section>
  );
}

/** Decisions waiting for the owner: the same counts /onay shows. Hidden when nothing waits; an unreadable kind is said, not counted as zero. */
export function WaitingSection() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const counts = useWaitingCounts();
  const canAnswer = useCan("edit").allowed; // the queues behind it are a writer's to answer
  if (!canAnswer || (!counts.loading && !counts.failed && counts.total === 0)) return null;
  return (
    <Section
      title={copy.waitingTitle}
      link={{ href: "/onay", label: copy.waitingOpen }}
      query={{ isLoading: counts.loading, isError: counts.failed, refetch: counts.retry }}
    >
      <Card className="p-4"><WaitingSummary counts={counts} base="/onay" /></Card>
    </Section>
  );
}
