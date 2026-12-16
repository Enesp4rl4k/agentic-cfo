"use client";

import Link from "next/link";
import { Section } from "@/components/bu-hafta/Section";
import { Runway, Shortfall, StartingCash } from "@/components/radar/CashStatus";
import { StaleVerdict } from "@/components/radar/RadarAnswer";
import { isStaleVerdict } from "@/lib/radar-verdict";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useI18n } from "@/hooks/useI18n";
import { cashView } from "@/lib/bu-hafta";

/** Cash now, runway and the nearest shortfall: the radar's own blocks. An unproven balance is said to be unproven, never zero. */
export function CashSection() {
  const { t } = useI18n();
  const copy = t.buHafta;
  const { query, fmt, locale } = useBuHaftaRadar();
  const radar = query.data;
  const view = radar ? cashView(radar) : null;
  return (
    <Section title={copy.cashTitle} link={{ href: "/nakit-radari", label: copy.cashOpenRadar }} query={query}>
      {radar && view && (
        <div className="space-y-3">
          {isStaleVerdict(radar) && <StaleVerdict radar={radar} copy={t.cashRadar} locale={locale} />}
          <StartingCash radar={radar} copy={t.cashRadar} fmt={fmt} locale={locale} />
          {!view.balanceKnown && (
            <div className="space-y-2">
              {view.unproven.length > 0 && (
                <div className="space-y-1">
                  <p className="m-0 text-sm font-semibold">{t.cashRadar.unprovenTitle}</p>
                  <ul className="m-0 space-y-0.5 pl-4 text-sm text-muted-foreground">
                    {view.unproven.map((u) => (
                      <li key={`${u.filename}-${u.reason}`}>{u.filename ?? "—"}: {u.reason}</li>
                    ))}
                  </ul>
                </div>
              )}
              <Link href="/baglan" className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
                {copy.cashConnect}
              </Link>
            </div>
          )}
          <Runway radar={radar} copy={t.cashRadar} locale={locale} foldLong />
          <Shortfall radar={radar} copy={t.cashRadar} fmt={fmt} locale={locale} />
        </div>
      )}
    </Section>
  );
}
