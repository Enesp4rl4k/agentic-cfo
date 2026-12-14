"use client";

import { Runway } from "@/components/radar/CashStatus";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";

/**
 * The company's runway on a screen that is not the radar: the radar's own card, from the radar's own query
 * (the one /bu-hafta and /nakit-radari share). One method, one sentence, one label and one statement date
 * wherever the number is said; a screen never computes or keeps a runway of its own. When the radar has no
 * runway block to give, the screen says it is not computed (no figure, no guess).
 */
export function CompanyRunway() {
  const { t } = useI18n();
  const { query, locale } = useBuHaftaRadar();
  const radar = query.data;
  if (query.isLoading) {
    return <div className="h-24 animate-pulse rounded-lg bg-muted" aria-hidden="true" data-testid="company-runway-loading" />;
  }
  if (!radar?.runway) {
    return (
      <p className="m-0 text-sm text-muted-foreground" role="status" data-testid="company-runway-unavailable">
        {t.cashRadar.runwayUnavailable}
      </p>
    );
  }
  return <Runway radar={radar} copy={t.cashRadar} locale={locale} />;
}
