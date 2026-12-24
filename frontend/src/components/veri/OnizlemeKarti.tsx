"use client";

import { AlertTriangle, CheckCircle2, FileSpreadsheet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { formatAmountText } from "@/lib/format-amount";
import { formatDate } from "@/lib/format-date";
import { useI18n } from "@/hooks/useI18n";
import type { BakiyeSutunu, Onizleme, OnizlemeMutabakat, OnizlemeSatir } from "@/lib/api/veri";
import { DosyaToplamlari } from "./DosyaToplamlari";
import { OlasiMukerrerBolumu } from "./OlasiMukerrerBolumu";
import { anahtarlar, bekleyenDahilMetni, doldur, hesaplanamadiMetni, kararUyarisiMi, kodlamaParcasi, sutunKarariMetni, uyariMetni } from "./onizleme-metin";

/**
 * What the server read from a bank statement, shown BEFORE anything is saved. It states what was understood
 * (format, columns, counts, currency, balance check) and what was not (held rows with the file's own row
 * numbers, skipped rows with why). It never fixes a figure: a balance that does not match shows its difference.
 */

export function OnizlemeKarti({
  dosya, onizleme, mesgul, hata, onOnayla, onVazgec,
}: {
  dosya: string;
  onizleme: Onizleme;
  mesgul: boolean;
  hata: string | null;
  onOnayla: () => void;
  onVazgec: () => void;
}) {
  const { t, locale } = useI18n();
  const o = t.baglan.onizleme;
  const yerel = locale === "tr" ? "tr-TR" : "en-US";
  const sayi = (n: number) => n.toLocaleString(yerel);
  const tutar = (s: OnizlemeSatir) => (s.tutar_kurus === null ? o.noValue : formatAmountText((s.tutar_kurus / 100).toFixed(2), s.para, yerel));
  const { bicim, sayilar } = onizleme;
  const turler = o.formatTypes as Record<string, string>;
  const ayiricilar = o.delimiters as Record<string, string>;
  const alanlar = o.fields as Record<string, string>;
  const bicimSatirlari = [
    turler[bicim.tur] ?? o.formatTypes.other,
    bicim.ayirici ? doldur(o.delimiter, { value: ayiricilar[bicim.ayirici] ?? bicim.ayirici }) : null,
    bicim.sayfa && (bicim.sayfa_sayisi ?? 1) <= 1 ? doldur(o.sheet, { value: bicim.sayfa }) : null,
    (bicim.sayfa_sayisi ?? 1) > 1 ? doldur(o.sheets, { count: bicim.sayfa_sayisi }) : null,
    bicim.baslik_satiri ? doldur(o.headerRow, { value: bicim.baslik_satiri }) : null,
    bicim.ekstre_sayisi ? doldur(o.statements, { count: bicim.ekstre_sayisi }) : null,
    bicim.gizli_sayfalar?.length ? doldur(o.hiddenSheets, { value: bicim.gizli_sayfalar.join(", ") }) : null,
  ].filter((x): x is string => !!x);
  const kodlama = kodlamaParcasi(bicim, o);
  const sayimlar: Array<[string, number | null]> = [
    [o.counts.read, sayilar.okunan], [o.counts.accepted, sayilar.kabul], [o.counts.waiting, sayilar.bekleyen],
    [o.counts.duplicate, sayilar.tekrar], [o.counts.fresh, sayilar.yeni], [o.counts.unaccounted, sayilar.hesaplanamayan],
    [o.counts.possible, sayilar.olasi_mukerrer], [o.counts.mayBeBefore, sayilar.hesap_sorusu > 0 ? sayilar.hesap_sorusu : null],
  ];
  const kodlar = Object.entries(onizleme.para.kodlar);
  const gosterilenUyarilar = onizleme.uyarilar.filter((u) => !kararUyarisiMi(u, onizleme.sutun_kararlari));
  const uyariAnahtarlari = anahtarlar(gosterilenUyarilar, (u) => u.kod);
  const mutabakatAnahtarlari = anahtarlar(onizleme.mutabakat, (m) => `${m.para ?? ""}-${m.durum}`);
  const ornekAnahtarlari = anahtarlar(onizleme.ornek, (r) => `${r.tarih}-${r.aciklama}-${r.tutar_kurus}`);

  return (
    <li>
      <Card className="space-y-4 p-4" aria-label={dosya}>
        <div>
          <p className="flex items-center gap-1.5 truncate text-sm font-medium">
            <FileSpreadsheet className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
            {dosya}
          </p>
          <h2 className="mt-1 text-base font-semibold">{o.title}</h2>
          <p className="text-xs text-muted-foreground">{o.intro}</p>
        </div>

        <Bolum baslik={o.formatTitle}>
          <p className="text-sm">
            {bicimSatirlari.join(" · ")}
            {kodlama && (
              <>
                {bicimSatirlari.length > 0 && " · "}
                <span title={kodlama.ipucu}>{kodlama.metin}</span>
              </>
            )}
          </p>
        </Bolum>

        {(onizleme.eslesme.eslesen.length > 0 || onizleme.eslesme.tutulan.length > 0) && (
          <Bolum baslik={o.columnsTitle}>
            <ul className="flex flex-wrap gap-1.5">
              {onizleme.eslesme.eslesen.map((e) => (
                <li key={`${e.alan}-${e.sutun}`} className="rounded bg-muted px-1.5 py-0.5 text-[11px]">
                  {alanlar[e.alan] ?? e.alan}: {e.sutun}
                </li>
              ))}
            </ul>
            {onizleme.eslesme.tutulan.length > 0 && (
              <p className="mt-1 text-xs text-muted-foreground">{doldur(o.columnKept, { value: onizleme.eslesme.tutulan.join(", ") })}</p>
            )}
          </Bolum>
        )}

        <Bolum baslik={o.countsTitle}>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3">
            {sayimlar.filter(([, n]) => n !== null).map(([etiket, n]) => (
              <div key={etiket}>
                <dt className="text-xs text-muted-foreground">{etiket}</dt>
                <dd className="font-medium tabular-nums">{sayi(n as number)}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-1 text-xs text-muted-foreground">{o.countsNote}</p>
          {onizleme.tarih_araligi && (
            <p className="mt-1 text-xs text-muted-foreground">
              {doldur(o.dateRange, { first: formatDate(onizleme.tarih_araligi.ilk, yerel), last: formatDate(onizleme.tarih_araligi.son, yerel) })}
            </p>
          )}
        </Bolum>

        {onizleme.atlanan.length > 0 && (
          <Bolum baslik={o.skippedTitle}>
            <ul className="space-y-0.5 text-sm">
              {onizleme.atlanan.map((a) => (
                <li key={a.neden}>
                  {doldur((o.skipped as Record<string, string>)[a.neden] ?? "{count}", { count: a.adet })}
                  {a.ornekler?.length ? <span className="text-xs text-muted-foreground"> · {doldur(o.skippedExamples, { value: a.ornekler.join(", ") })}</span> : null}
                </li>
              ))}
            </ul>
          </Bolum>
        )}

        {onizleme.bekleyen.sorunlar.length > 0 && (
          <Bolum baslik={o.waitingTitle}>
            <p className="mb-1 text-xs text-muted-foreground">{o.waitingNote}</p>
            <ul className="space-y-0.5 text-sm">
              {onizleme.bekleyen.sorunlar.map((s) => {
                const sablon = (o.issues as Record<string, string>)[s.kod];
                const satirlar = s.satirlar.length ? doldur(o.linesSuffix, { lines: s.satirlar.join(", ") }) : "";
                return (
                  <li key={s.kod}>
                    {sablon ? doldur(sablon, { count: s.adet, lines: satirlar }) : doldur(o.unknownIssue, { count: s.adet, code: s.kod })}
                  </li>
                );
              })}
            </ul>
          </Bolum>
        )}

        {onizleme.olasi_mukerrer.adet > 0 && (
          <Bolum baslik={o.possibleDup.title}>
            <OlasiMukerrerBolumu veri={onizleme.olasi_mukerrer} o={o} yerel={yerel} />
          </Bolum>
        )}

        {onizleme.sutun_kararlari.length > 0 && (
          <Bolum baslik={o.columnDecisions.title}>
            <ul className="space-y-1 text-sm">
              {onizleme.sutun_kararlari.map((k) => (
                <li key={`${k.karar}-${k.sutun}`} className="flex items-start gap-1.5">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                  <span>{sutunKarariMetni(k, o, onizleme.bekleyen.sorunlar.map((s) => s.kod))}</span>
                </li>
              ))}
            </ul>
          </Bolum>
        )}

        <Bolum baslik={o.currencyTitle}>
          {kodlar.length > 0 && (
            <p className="text-sm">{kodlar.map(([kod, n]) => doldur(o.currencyCodes, { code: kod, count: n })).join(" · ")}</p>
          )}
          {onizleme.para.durum === "karisik" && <p className="text-xs text-muted-foreground">{o.currencyMixed}</p>}
          {onizleme.para.belirtilmemis_satir > 0 && (
            <p className="text-xs text-muted-foreground">
              {doldur(onizleme.para.taban_onayli ? o.currencyNoneConfirmed : o.currencyNone, {
                count: onizleme.para.belirtilmemis_satir,
                code: onizleme.para.taban_onayli ?? "",
              })}
            </p>
          )}
          {onizleme.para.varsayilan_uygulanan > 0 && (
            <p className="text-xs text-muted-foreground">
              {doldur(o.currencyAssumed, { count: onizleme.para.varsayilan_uygulanan, code: onizleme.para.taban_onayli })}
            </p>
          )}
        </Bolum>

        {(onizleme.dosya_toplamlari?.length ?? 0) > 0 && (
          <Bolum baslik={o.totalsTitle}>
            <DosyaToplamlari toplamlar={onizleme.dosya_toplamlari ?? []} o={o} yerel={yerel} />
          </Bolum>
        )}

        {(onizleme.mutabakat.length > 0 || onizleme.bakiye_sutunu) && (
          <Bolum baslik={o.reconTitle}>
            <ul className="space-y-1 text-sm">
              {onizleme.bakiye_sutunu && <BakiyeKontrolu b={onizleme.bakiye_sutunu} />}
              {onizleme.mutabakat.map((m, i) => <Mutabakat key={mutabakatAnahtarlari[i]} m={m} />)}
            </ul>
          </Bolum>
        )}

        {onizleme.ornek.length > 0 && (
          <Bolum baslik={o.sampleTitle}>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="text-muted-foreground">
                    <th className="py-1 pr-3 font-medium">{o.sampleCols.date}</th>
                    <th className="py-1 pr-3 font-medium">{o.sampleCols.description}</th>
                    <th className="py-1 pr-3 text-right font-medium">{o.sampleCols.amount}</th>
                    <th className="py-1 font-medium">{o.sampleCols.direction}</th>
                  </tr>
                </thead>
                <tbody>
                  {onizleme.ornek.map((r, i) => (
                    <tr key={ornekAnahtarlari[i]} className="border-t border-border/60">
                      <td className="py-1 pr-3 tabular-nums">{r.tarih ? formatDate(r.tarih, yerel) : o.noValue}</td>
                      <td className="py-1 pr-3">
                        {r.aciklama}
                        {r.olasi_mukerrer && <span className="ml-1.5 inline-block rounded bg-warning/15 px-1.5 py-0.5 text-[11px] font-medium text-warning">{o.possibleDup.badge}</span>}
                      </td>
                      <td className="py-1 pr-3 text-right tabular-nums">{tutar(r)}</td>
                      <td className="py-1">{r.yon ? (o.direction as Record<string, string>)[r.yon] : o.noValue}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Bolum>
        )}

        {gosterilenUyarilar.length > 0 && (
          <Bolum baslik={o.warningsTitle}>
            <ul className="space-y-0.5 text-sm">
              {gosterilenUyarilar.map((u, i) => (
                <li key={uyariAnahtarlari[i]} className="flex items-start gap-1.5">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                  <span>{uyariMetni(u, o)}</span>
                </li>
              ))}
            </ul>
          </Bolum>
        )}

        {!onizleme.onaylanabilir && <p role="alert" className="text-sm text-destructive">{o.cannotConfirm}</p>}
        {hata && <p role="alert" className="text-sm text-destructive">{hata}</p>}

        <div className="flex flex-wrap items-center gap-2 border-t border-border/60 pt-3">
          <Button className="min-h-[44px]" disabled={mesgul || !onizleme.onaylanabilir} onClick={onOnayla}>
            <CheckCircle2 className="mr-1.5 h-4 w-4" aria-hidden="true" />
            {mesgul ? o.confirming : o.confirm}
          </Button>
          <Button variant="outline" className="min-h-[44px]" disabled={mesgul} onClick={onVazgec}>{o.cancel}</Button>
        </div>
      </Card>
    </li>
  );

  function BakiyeKontrolu({ b }: { b: BakiyeSutunu }) {
    const c = o.columnRecon;
    if (b.durum === "kontrol_edilemedi") {
      return <li>{doldur(c.cannot, { reason: (c.reasons as Record<string, string>)[b.neden] ?? b.neden })}</li>;
    }
    const para = (v: string | null) => formatAmountText(v, b.para, yerel);
    // The closing matches and only a balance in between does not: a "difference ₺0" would say nothing.
    const kismi = (b.adim?.sayilmayan ?? 0) > 0;
    const sablon = kismi
      ? (b.durum === "tutuyor" ? c.partial : Number(b.fark) === 0 ? c.partialBetween : c.partialOff)
      : b.acilis === null ? (b.durum === "tutuyor" ? c.openingWaits : Number(b.fark) === 0 ? c.openingWaitsBetween : c.openingWaitsOff)
      : b.durum === "tutuyor" ? c.ok : Number(b.fark) === 0 ? c.between : c.off;
    const cumle = doldur(b.para ? sablon : sablon.replace(/^\{currency\}:\s*/, ""), {
      currency: b.para, opening: para(b.acilis), movements: para(b.hareket_toplami), expected: para(b.beklenen_kapanis),
      closing: para(b.kapanis), difference: para(b.fark), counted: b.adim?.sayilan,
    });
    const dahil = bekleyenDahilMetni({ bekleyen_dahil: b.bekleyen_dahil } as OnizlemeMutabakat, o);
    return (
      <li>
        <span className={b.durum === "tutmuyor" ? "font-medium text-warning" : undefined}>
          {satirBasi(cumle, yerel)}
          {kismi && ` ${doldur(c.skippedSteps, { count: b.adim?.sayilmayan })}`}
          {b.durum === "tutmuyor" && b.satir !== null && ` ${doldur(c.firstLine, { line: b.satir })}`}
        </span>
        {dahil && <span className="mt-0.5 block text-xs text-muted-foreground">{dahil}</span>}
      </li>
    );
  }

  function Mutabakat({ m }: { m: OnizlemeMutabakat }) {
    const r = o.recon;
    if (m.durum === "hesaplanamadi") return <li>{hesaplanamadiMetni(m, o)}</li>;
    // The server sends plain decimals ("10000.00"): written as amounts in the reader's locale, with the currency.
    const para = (v: string | null | undefined) => formatAmountText(v, m.para, yerel);
    const degerler = { currency: m.para ?? "", opening: para(m.acilis), movements: para(m.hareket_toplami), closing: para(m.kapanis), difference: para(m.fark) };
    const dahil = bekleyenDahilMetni(m, o);
    return (
      <li>
        <span className={m.durum === "tutmuyor" ? "font-medium text-warning" : undefined}>{satirBasi(doldur(m.para ? r[m.durum] : r[m.durum].replace(/^\{currency\}:\s*/, ""), { ...degerler, expected: para(m.beklenen_kapanis) }), yerel)}</span>
        {dahil && <span className="mt-0.5 block text-xs text-muted-foreground">{dahil}</span>}
      </li>
    );
  }
}

/** A sentence that lost its "{currency}: " lead (the file names no currency) begins with a capital again. */
function satirBasi(metin: string, yerel: string): string {
  return metin ? metin.charAt(0).toLocaleUpperCase(yerel) + metin.slice(1) : metin;
}

function Bolum({ baslik, children }: { baslik: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{baslik}</h3>
      {children}
    </section>
  );
}
