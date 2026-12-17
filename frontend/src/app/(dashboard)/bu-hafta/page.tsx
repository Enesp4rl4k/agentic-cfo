"use client";

import { BriefingSection, WaitingSection } from "@/components/bu-hafta/DecisionSections";
import { CashSection } from "@/components/bu-hafta/CashSection";
import { SettlementNotice } from "@/components/bu-hafta/SettlementNotice";
import { CekSenetLine } from "@/components/bu-hafta/CekSenetLine";
import { PromisedSection } from "@/components/bu-hafta/PromisedSection";
import { WeeklyChangeSection } from "@/components/bu-hafta/WeeklyChangeSection";
import { PayablesSection, ReceivablesSection } from "@/components/bu-hafta/MoneySections";
import { ReminderSection } from "@/components/bu-hafta/ReminderSection";
import { NotIncludedSection } from "@/components/bu-hafta/NotIncludedSection";
import { PageHead } from "@/components/brand-app/PageHead";
import { AccessDeniedNotice } from "@/components/ui/access-denied-notice";
import { ReadOnlyNotice } from "@/components/ui/read-only-notice";
import { LedgerUpdateNotice } from "@/components/ledger/LedgerUpdateNotice";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useRefreshWhenLedgerDone } from "@/hooks/useLedgerRefresh";
import { useI18n } from "@/hooks/useI18n";
import { WEEK_PRINT_ROUTE } from "@/lib/routes";
import Link from "next/link";

/**
 * The week's management on one screen, built only from what the app already reads: the cash radar, the Monday
 * briefing and the approval queues. Each section loads, fails and empties on its own. The system proposes;
 * the owner decides; whatever is not known is shown as not known.
 */
export default function BuHaftaPage() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const { query } = useBuHaftaRadar();
  const ledgerUpdate = query.data?.ledger_update ?? null;
  useRefreshWhenLedgerDone(ledgerUpdate === "guncelleniyor");
  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 sm:p-8">
      <PageHead step={1} title={copy.title} subtitle={copy.subtitle} />
      <Link href={WEEK_PRINT_ROUTE} className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
        {t.haftalikOzet.openLink}
      </Link>
      <AccessDeniedNotice />
      <ReadOnlyNotice />
      <LedgerUpdateNotice state={ledgerUpdate} />
      <CashSection />
      <SettlementNotice />
      <CekSenetLine />
      <BriefingSection />
      <PromisedSection />
      <PayablesSection />
      <ReceivablesSection />
      <ReminderSection />
      <WaitingSection />
      <WeeklyChangeSection />
      <NotIncludedSection />
    </div>
  );
}
