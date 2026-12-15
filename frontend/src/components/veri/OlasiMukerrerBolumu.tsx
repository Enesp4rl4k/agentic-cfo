"use client";

import type { OlasiMukerrer } from "@/lib/api/veri";
import { formatDate } from "@/lib/format-date";
import { formatAmountText } from "@/lib/format-amount";
import { doldur, type OnizlemeMetinleri } from "./onizleme-metin";

/**
 * Rows that may be the same transaction as another (same day, amount and direction; a different description). They are
 * listed so the person can decide: nothing is skipped, nothing is unticked, and confirming is not blocked.
 */
export function OlasiMukerrerBolumu({ veri, o, yerel }: { veri: OlasiMukerrer; o: OnizlemeMetinleri; yerel: string }) {
  const d = o.possibleDup;
  const yonler = o.direction as Record<string, string>;
  return (
    <div className="space-y-1">
      <p className="text-xs text-muted-foreground">{d.note}</p>
      <details className="rounded-md border border-warning/30 bg-warning/[0.045] p-2">
        <summary className="min-h-[44px] cursor-pointer py-2 text-sm font-medium">{doldur(d.summary, { count: veri.adet })}</summary>
        {veri.adet > veri.satirlar.length && (
          <p className="mb-1 text-xs text-muted-foreground">{doldur(d.shown, { shown: veri.satirlar.length, count: veri.adet })}</p>
        )}
        <ul className="space-y-1.5">
          {veri.satirlar.map((s) => (
            <li key={`${s.satir ?? "-"}-${s.tarih ?? ""}-${s.tutar_kurus ?? ""}-${s.aciklama}-${s.kaynak}`} className="min-w-0 rounded border border-border/60 bg-card p-2 text-sm">
              <p className="flex flex-wrap gap-x-2 tabular-nums">
                <span className="font-medium">{s.satir === null ? d.noLine : doldur(d.line, { line: s.satir })}</span>
                <span>{s.tarih ? formatDate(s.tarih, yerel) : o.noValue}</span>
                <span>{s.tutar_kurus === null ? o.noValue : formatAmountText((s.tutar_kurus / 100).toFixed(2), s.para ?? undefined, yerel)}</span>
                <span>{s.yon ? yonler[s.yon] : o.noValue}</span>
              </p>
              <p className="break-words">{s.aciklama}</p>
              <p className="text-xs text-muted-foreground">{s.kaynak === "kayit" ? d.twinRecords : d.twinFile}</p>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
