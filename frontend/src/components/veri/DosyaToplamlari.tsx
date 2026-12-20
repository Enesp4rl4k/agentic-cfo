"use client";

import { formatAmountText } from "@/lib/format-amount";
import type { DosyaToplami } from "@/lib/api/veri";
import { doldur } from "./onizleme-metin";

/**
 * What the rows of the file add up to, one block per currency, as three plain lines (total in, total out, number of movements).
 * It is the file's own rows only: not a balance, and nothing is added across currencies. Rows whose currency the file does not
 * state are a block of their own. Rows with an unknown amount or direction are counted and named, never taken as zero.
 */
export function DosyaToplamlari({ toplamlar, o, yerel }: {
  toplamlar: DosyaToplami[];
  o: { totalsNote: string; totalsIncome: string; totalsExpense: string; totalsCount: string; totalsUnknownCurrency: string; totalsUnsummed: string };
  yerel: string;
}) {
  const tutar = (kurus: number, para: string | null) => formatAmountText((kurus / 100).toFixed(2), para, yerel);
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">{o.totalsNote}</p>
      {toplamlar.map((t) => (
        <div key={t.para ?? "belirsiz"} aria-label={t.para ?? o.totalsUnknownCurrency}>
          <p className="text-xs font-medium">{t.para ?? o.totalsUnknownCurrency}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-sm">
            <dt className="text-muted-foreground">{o.totalsIncome}</dt>
            <dd className="font-medium tabular-nums">{tutar(t.giris_kurus, t.para)}</dd>
            <dt className="text-muted-foreground">{o.totalsExpense}</dt>
            <dd className="font-medium tabular-nums">{tutar(t.cikis_kurus, t.para)}</dd>
            <dt className="text-muted-foreground">{o.totalsCount}</dt>
            <dd className="font-medium tabular-nums">{t.hareket.toLocaleString(yerel)}</dd>
          </dl>
          {t.toplanamayan > 0 && <p className="mt-0.5 text-xs text-muted-foreground">{doldur(o.totalsUnsummed, { count: t.toplanamayan })}</p>}
        </div>
      ))}
    </div>
  );
}
