"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { PageHead } from "@/components/brand-app/PageHead";
import { Card } from "@/components/ui/card";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { BehaviourSection } from "@/components/musteri/BehaviourSection";
import { ContactSection, cardKey } from "@/components/musteri/ContactSection";
import { DecisionsSection, PromisesSection, RemindersSection } from "@/components/musteri/HistorySections";
import { CollectedSection, OpenSection } from "@/components/musteri/ReceivableRows";
import { SpellingsSection } from "@/components/musteri/SimilarSection";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { getCustomerCard, type CustomerCard } from "@/lib/api/customers";
import { getReceivableChases } from "@/lib/api/receivable-chase";
import { isForbidden } from "@/lib/forbidden";
import { CHASES_KEY } from "@/components/bu-hafta/ChaseMark";

function Failure({ error, onRetry }: Readonly<{ error: unknown; onRetry: () => void }>) {
  const { t } = useI18n();
  const copy = t.customers;
  if (isForbidden(error)) return <NoPermissionNotice />;
  const missing = (error as { status?: number } | null)?.status === 404;
  return (
    <Card className="space-y-2 p-4" role="alert">
      <p className="m-0 text-sm font-medium text-destructive">{missing ? copy.notFound : copy.failed}</p>
      {!missing && <button type="button" onClick={onRetry} className="inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent">{copy.retry}</button>}
    </Card>
  );
}

function Body({ card, locale }: Readonly<{ card: CustomerCard; locale: string }>) {
  const { t } = useI18n();
  return (
    <>
      {card.customers_truncated && <p role="note" className="m-0 text-xs text-muted-foreground">{t.customers.truncated}</p>}
      <SpellingsSection card={card} locale={locale} />
      <OpenSection card={card} locale={locale} />
      <CollectedSection card={card} locale={locale} />
      <BehaviourSection b={card.behaviour} locale={locale} />
      <PromisesSection card={card} locale={locale} />
      <RemindersSection card={card} locale={locale} />
      <DecisionsSection card={card} locale={locale} />
      <ContactSection card={card} locale={locale} />
    </>
  );
}

/** One customer's page: what is open, what was collected, what was promised and prepared, measured payment facts. */
export function CustomerCardView({ routeKey }: Readonly<{ routeKey: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  // Who may read cards is asked of the route a read-only member may call: a refused person is told so without a request that would only come back 403.
  const chases = useQuery({ queryKey: CHASES_KEY, queryFn: getReceivableChases });
  const allowed = chases.data?.can_mark === true;
  const query = useQuery({ queryKey: cardKey(routeKey), queryFn: () => getCustomerCard(routeKey), enabled: allowed, retry: false });
  const refused = chases.isSuccess && !allowed;
  const card = query.data;
  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 sm:p-8">
      <PageHead step={1} title={card ? card.name : copy.title} subtitle={card ? copy.title : undefined} />
      <Link href="/musteriler" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">{copy.backToList}</Link>
      {refused && <NoPermissionNotice />}
      {!refused && (chases.isLoading || query.isLoading) && <p role="status" className="m-0 text-sm text-muted-foreground">{copy.loading}</p>}
      {chases.isError && <Failure error={chases.error} onRetry={() => void chases.refetch()} />}
      {query.isError && <Failure error={query.error} onRetry={() => void query.refetch()} />}
      {card && <Body card={card} locale={locale} />}
    </div>
  );
}
