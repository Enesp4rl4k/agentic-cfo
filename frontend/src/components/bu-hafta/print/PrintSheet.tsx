"use client";

import type { ReactNode } from "react";
import { NotIncludedSection } from "@/components/bu-hafta/NotIncludedSection";
import { CashSection } from "@/components/bu-hafta/CashSection";
import { WaitingSection } from "@/components/bu-hafta/DecisionSections";
import { PayablesSection, ReceivablesSection } from "@/components/bu-hafta/MoneySections";
import { PromisedSection } from "@/components/bu-hafta/PromisedSection";
import { WeeklyChangeSection } from "@/components/bu-hafta/WeeklyChangeSection";
import { ObligationsSection } from "@/components/bu-hafta/print/ObligationsSection";
import { UnknownsSection } from "@/components/bu-hafta/print/UnknownsSection";
import { PlainCustomerNames } from "@/components/musteri/CustomerLink";
import { useI18n } from "@/hooks/useI18n";
import type { PrintSectionId } from "@/lib/print-sections";

/** Each section of the sheet is the very component /bu-hafta draws: the paper and the screen cannot show different figures. */
export function SectionBody({ id }: Readonly<{ id: PrintSectionId }>) {
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  const bodies: Record<PrintSectionId, ReactNode> = {
    cash: <CashSection />,
    payables: <PayablesSection />,
    receivables: <ReceivablesSection part="week" />,
    overdue: <ReceivablesSection part="overdue" title={copy.sections.overdue} />,
    promises: <PromisedSection />,
    obligations: <ObligationsSection />,
    change: <WeeklyChangeSection />,
    waiting: <WaitingSection />,
  };
  return <div data-print-section={id}><PlainCustomerNames>{bodies[id]}</PlainCustomerNames></div>;
}

/** The notices that say the paper is partial: what the owner left out, and what this role is not given. */
export function PartialNotices({ hidden, restricted, namesHidden }: Readonly<{ hidden: PrintSectionId[]; restricted: PrintSectionId[]; namesHidden: boolean }>) {
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  const list = (ids: PrintSectionId[]) => ids.map((id) => copy.sections[id]).join(", ");
  return (
    <>
      {hidden.length > 0 && <p data-testid="hidden-notice" className="m-0 border-2 border-foreground p-2 text-sm font-semibold">{copy.hiddenNotice.replace("{list}", list(hidden))}</p>}
      {namesHidden && <p data-testid="names-hidden-notice" className="m-0 border-2 border-foreground p-2 text-sm font-semibold">{copy.namesHiddenNotice}</p>}
      {restricted.length > 0 && <p data-testid="restricted-notice" className="m-0 border border-foreground p-2 text-sm">{copy.restrictedNotice.replace("{list}", list(restricted))}</p>}
    </>
  );
}

/** The sheet: the ticked sections in print order, then the always-printed block of what is not in the summary. */
export function SheetBody({ included }: Readonly<{ included: PrintSectionId[] }>) {
  return (
    <div className="space-y-6">
      {included.map((id) => <SectionBody key={id} id={id} />)}
      <UnknownsSection />
      <NotIncludedSection />
    </div>
  );
}
