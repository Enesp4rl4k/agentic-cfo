"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle, ArrowRight, CheckCircle2, ChevronDown, Copy, FileSpreadsheet, HelpCircle, Loader2, UploadCloud, XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { UploadAllowanceNote, useUploadAllowance } from "@/components/upload/UploadAllowance";
import { cn } from "@/lib/utils";
import { useSession } from "next-auth/react";
import { ReadOnlyNotice } from "@/components/ui/read-only-notice";
import { useBeyondViewerScope } from "@/hooks/useBeyondViewerScope";
import { isReadOnlyViewer } from "@/lib/roles";
import { useI18n } from "@/hooks/useI18n";
import { useCompanyContextStore } from "@/store/companyContext";
import {
  veriEkle, veriOnizle, veriTurleri, type DosyaSonucu, type OnizlemeSonucu, type TurSecenegi,
} from "@/lib/api/veri";
import { OnizlemeKarti } from "@/components/veri/OnizlemeKarti";
import { EpostaKutusu } from "@/components/veri/EpostaKutusu";
import { RecentUploads } from "@/components/veri/RecentUploads";
import { UploadResult } from "@/components/veri/UploadResult";
import { settledMessage } from "@/lib/upload-message";
import { OodaFooter } from "@/components/brand-app/OodaFooter";
import { isLinkOffered } from "@/lib/nav-focus";
import { QuickDemoBanner } from "@/components/demo/QuickDemoBanner";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { errorStatus } from "@/lib/api/errors";

// What the server reads: Excel (.xlsx and the legacy .xls), CSV/text, MT940 statements, PDF, e-Fatura XML and
// the GİB batch zip.
const KABUL = ".xlsx,.xls,.csv,.pdf,.txt,.xml,.zip,.sta,.mt940,.940";

function omit<T>(kayitlar: Record<string, T>, anahtar: string): Record<string, T> {
  const kopya = { ...kayitlar };
  delete kopya[anahtar];
  return kopya;
}

/**
 * Verilerimi bağla.
 *
 * For someone who exports a list from the program they already use and does
 * not know what a "source type" is. They drop the files; each is recognised
 * from its columns and put where it belongs. When a file fits more than one
 * kind, or none, the page asks — it never files it somewhere on a guess.
 */
export default function BaglanPage() {
  const { setActiveCFOJob } = useCompanyContextStore();
  const { focusMode } = useOrgSettings();
  const { t } = useI18n();
  const baglan = t.baglan;
  const [sonuclar, setSonuclar] = useState<DosyaSonucu[]>([]);
  // Bank statements read and shown back, waiting for the person to confirm. Nothing of them is stored yet.
  const [onizlemeler, setOnizlemeler] = useState<Record<string, OnizlemeSonucu>>({});
  const [onayHatasi, setOnayHatasi] = useState<Record<string, string>>({});
  // The preview said which rows had no currency and took the company's confirmed one; the result card keeps saying it.
  const [paraNotlari, setParaNotlari] = useState<Record<string, { count: number; code: string }>>({});
  const [dosyalar, setDosyalar] = useState<Record<string, File>>({});
  const [yukleniyor, setYukleniyor] = useState(false);
  const [hata, setHata] = useState<string | null>(null);
  const [surukle, setSurukle] = useState(false);
  const [turler, setTurler] = useState<TurSecenegi[]>([]);
  const secici = useRef<HTMLInputElement>(null);
  // A read-only member may neither upload nor read the kinds, the inbox or the recent uploads (all 403): the page
  // says so and does not ask.
  const { data: session } = useSession();
  const salt = isReadOnlyViewer(session?.user?.role);
  const sorabilir = useBeyondViewerScope();
  // What is left of this month's files, known before a file is picked. null: not known (no limit, or unreadable).
  const { hak, unreadable: hakOkunamadi, refresh: hakiOku, full: hakBitti } = useUploadAllowance(sorabilir);

  useEffect(() => {
    if (!sorabilir) return;
    veriTurleri().then(setTurler).catch(() => setTurler([]));
  }, [sorabilir]);

  function sonucuKaydet(out: DosyaSonucu[]) {
    setSonuclar((prev) => {
      const yeni = new Map(prev.map((s) => [s.dosya, s]));
      out.forEach((s) => yeni.set(s.dosya, s));
      return Array.from(yeni.values());
    });
  }

  async function ekle(files: File[], secimler?: Record<string, string>, imzalar?: Record<string, string>) {
    // No job id is sent: the one kept in this browser may belong to an earlier
    // login. The server attaches files to the organisation's latest analysis.
    const out = await veriEkle(files, secimler, undefined, imzalar);
    if (out.job_id && out.dosyalar.some((x) => x.durum === "eklendi")) {
      setActiveCFOJob(out.job_id);
    }
    sonucuKaydet(out.dosyalar);
    hakiOku();
  }

  async function gonder(files: File[], secimler?: Record<string, string>) {
    if (!files.length) return;
    if (hakBitti) {
      // A file dropped on a full month is refused out loud, not ignored.
      setHata(t.firstRun.uploadAllowance.noneShort);
      return;
    }
    setYukleniyor(true);
    setHata(null);
    setDosyalar((d) => ({ ...d, ...Object.fromEntries(files.map((f) => [f.name, f])) }));
    try {
      if (secimler) {
        // The person chose the kind: it is added as chosen.
        await ekle(files, secimler);
        return;
      }
      // Read first, save nothing: a bank statement is shown back and waits for a confirmation.
      const { dosyalar: okunan } = await veriOnizle(files);
      const dogrudan = okunan.filter((x) => x.durum === "dogrudan").map((x) => x.dosya);
      const gosterilecek = okunan.filter((x) => x.durum === "onizleme" && x.onizleme);
      setOnizlemeler((prev) => ({ ...prev, ...Object.fromEntries(gosterilecek.map((x) => [x.dosya, x])) }));
      sonucuKaydet(okunan.filter((x) => x.durum !== "dogrudan" && !(x.durum === "onizleme" && x.onizleme)) as DosyaSonucu[]);
      if (dogrudan.length) await ekle(files.filter((f) => dogrudan.includes(f.name)));
    } catch (e) {
      setHata(e instanceof Error ? e.message : baglan.uploadFailed);
    } finally {
      setYukleniyor(false);
    }
  }

  async function onizlemeyiOnayla(dosya: string) {
    const f = dosyalar[dosya];
    const imza = onizlemeler[dosya]?.onizleme?.imza;
    const para = onizlemeler[dosya]?.onizleme?.para;
    if (!f || !imza) return;
    setYukleniyor(true);
    setOnayHatasi((h) => ({ ...h, [dosya]: "" }));
    try {
      await ekle([f], undefined, { [dosya]: imza });
      if (para && para.varsayilan_uygulanan > 0 && para.taban_onayli) {
        setParaNotlari((prev) => ({ ...prev, [dosya]: { count: para.varsayilan_uygulanan, code: para.taban_onayli as string } }));
      }
      setOnizlemeler((prev) => omit(prev, dosya));
    } catch (e) {
      const durum = errorStatus(e);
      const mesaj = durum === 409 ? baglan.onizleme.stale : e instanceof Error ? e.message : baglan.uploadFailed;
      setOnayHatasi((h) => ({ ...h, [dosya]: mesaj }));
    } finally {
      setYukleniyor(false);
    }
  }

  function onizlemedenVazgec(dosya: string) {
    setOnizlemeler((prev) => omit(prev, dosya));
  }

  function buTurdeEkle(dosya: string, tur: string) {
    const f = dosyalar[dosya];
    if (f) void gonder([f], { [dosya]: tur });
  }

  const eklenen = sonuclar.filter((s) => s.durum === "eklendi");
  const acilanSayfalar = useMemo(
    () => Array.from(new Set(eklenen.map((s) => s.sayfa).filter((p): p is string => !!p && isLinkOffered(p, focusMode)))),
    [eklenen, focusMode],
  );
  const gruplu = useMemo(() => {
    const m = new Map<string, TurSecenegi[]>();
    turler.forEach((t) => m.set(t.alan, [...(m.get(t.alan) ?? []), t]));
    return m;
  }, [turler]);

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4 sm:p-8">
      <div className="flex flex-col gap-1.5">
        <span className="tc-eyebrow text-muted-foreground">{baglan.eyebrow}</span>
        <h1 className="tc-display m-0 text-4xl leading-[1.05] sm:text-[44px]">{baglan.title}</h1>
        <p className="m-0 max-w-2xl text-sm text-muted-foreground">
          {baglan.subtitle}
        </p>
      </div>

      {/* Only a guest demo workspace shows it (the API says so); a real company never sees it. */}
      <QuickDemoBanner />

      <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
        <div className="space-y-4">
          {salt && (
            <>
              <ReadOnlyNotice />
              <p data-testid="upload-unavailable" className="m-0 rounded-xl border-2 border-dashed border-border px-6 py-8 text-center text-sm text-muted-foreground">
                {t.roleGate.noUpload}
              </p>
            </>
          )}
          {!salt && hak && <UploadAllowanceNote hak={hak} />}
          {!salt && hakOkunamadi && !hak && <p className="m-0 text-xs text-muted-foreground">{t.firstRun.uploadAllowance.unreadable}</p>}
          {!salt && <div
            role="button"
            aria-disabled={hakBitti || undefined}
            tabIndex={hakBitti ? -1 : 0}
            aria-label={baglan.dropzone.aria}
            onClick={() => { if (!hakBitti) secici.current?.click(); }}
            onKeyDown={(e) => { if (!hakBitti && (e.key === "Enter" || e.key === " ")) secici.current?.click(); }}
            onDragOver={(e) => { e.preventDefault(); setSurukle(true); }}
            onDragLeave={() => setSurukle(false)}
            onDrop={(e) => {
              e.preventDefault();
              setSurukle(false);
              void gonder(Array.from(e.dataTransfer.files));
            }}
            className={cn(
              "flex cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              surukle ? "border-primary bg-primary/5" : "border-border hover:border-primary/50 hover:bg-muted/30",
              hakBitti && "pointer-events-none opacity-50",
            )}
          >
            {yukleniyor ? (
              <Loader2 className="h-10 w-10 animate-spin text-primary" aria-hidden="true" />
            ) : (
              <UploadCloud className="h-10 w-10 text-muted-foreground" aria-hidden="true" />
            )}
            <div>
              <p className="font-medium">
                {yukleniyor ? baglan.dropzone.reading : baglan.dropzone.hint}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                {baglan.dropzone.formats}
              </p>
            </div>
            <input
              ref={secici}
              type="file"
              multiple
              accept={KABUL}
              className="hidden"
              onChange={(e) => {
                void gonder(Array.from(e.target.files ?? []));
                e.target.value = "";
              }}
            />
          </div>}

          {hata && (
            <p role="alert" className="rounded-md border border-destructive/40 px-3 py-2 text-sm text-destructive">
              {hata}
            </p>
          )}

          {acilanSayfalar.length > 0 && (
            <Card className="flex flex-wrap items-center gap-2 p-3">
              <span className="text-sm">{baglan.linkedPages}</span>
              {acilanSayfalar.map((s) => (
                <Link
                  key={s}
                  href={s}
                  className="inline-flex items-center gap-1 rounded-md bg-primary/10 px-2 py-1 text-xs font-medium text-primary hover:bg-primary/20"
                >
                  {baglan.areas[s.slice(1)] ?? s} <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
              ))}
            </Card>
          )}

          <ul className="space-y-3">
            {Object.values(onizlemeler).map((x) => x.onizleme && (
              <OnizlemeKarti
                key={`onizleme-${x.dosya}`}
                dosya={x.dosya}
                onizleme={x.onizleme}
                mesgul={yukleniyor}
                hata={onayHatasi[x.dosya] || null}
                onOnayla={() => void onizlemeyiOnayla(x.dosya)}
                onVazgec={() => onizlemedenVazgec(x.dosya)}
              />
            ))}
            {sonuclar.map((s) => (
              <DosyaKarti
                key={s.dosya}
                sonuc={s}
                turler={turler}
                mesgul={yukleniyor}
                tekrarGonderilebilir={Boolean(dosyalar[s.dosya])}
                paraNotu={paraNotlari[s.dosya]}
                onSec={(tur) => buTurdeEkle(s.dosya, tur)}
              />
            ))}
          </ul>
        </div>

        <aside className="space-y-3">
          {!salt && <EpostaKutusu />}
          <Card className="p-4">
            <p className="flex items-center gap-1.5 text-sm font-semibold">
              <HelpCircle className="h-4 w-4" aria-hidden="true" /> {baglan.help.title}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {baglan.help.body}
            </p>
            <div className="mt-3 space-y-3">
              {Array.from(gruplu.entries()).filter(([alan]) => alan === NAKIT_ALANI).map(([alan, liste]) => (
                <TurGrubu key={alan} baslik={baglan.areas[alan] ?? alan} liste={liste} />
              ))}
            </div>
            {/* The cash product's own kinds are listed above; the rest only feed the experimental screens and are folded away. */}
            {Array.from(gruplu.entries()).some(([alan]) => alan !== NAKIT_ALANI) && (
              <details className="mt-3 text-xs">
                <summary className="cursor-pointer text-muted-foreground">{baglan.help.otherKinds}</summary>
                <p className="mt-1 text-muted-foreground">{baglan.help.otherKindsNote}</p>
                <div className="mt-2 space-y-3">
                  {Array.from(gruplu.entries()).filter(([alan]) => alan !== NAKIT_ALANI).map(([alan, liste]) => (
                    <TurGrubu key={alan} baslik={baglan.areas[alan] ?? alan} liste={liste} />
                  ))}
                </div>
              </details>
            )}
          </Card>
        </aside>
      </div>

      {!salt && <RecentUploads version={eklenen.length} />}
      <OodaFooter current={0} />
    </div>
  );
}

/** The one area of kinds the weekly cash route is fed by (the finance kinds). */
const NAKIT_ALANI = "cfo";

function TurGrubu({ baslik, liste }: Readonly<{ baslik: string; liste: TurSecenegi[] }>) {
  return (
    <div>
      <p className="text-xs font-medium">{baslik}</p>
      <ul className="mt-0.5 space-y-0.5">
        {liste.map((t) => (
          <li key={t.tur} className="text-xs text-muted-foreground">{t.etiket}</li>
        ))}
      </ul>
    </div>
  );
}

function DosyaKarti({
  sonuc, turler, mesgul, tekrarGonderilebilir, paraNotu, onSec,
}: {
  sonuc: DosyaSonucu;
  turler: TurSecenegi[];
  mesgul: boolean;
  tekrarGonderilebilir: boolean;
  paraNotu?: { count: number; code: string };
  onSec: (tur: string) => void;
}) {
  const [acik, setAcik] = useState(false);
  const [secilen, setSecilen] = useState("");
  const [okundu, setOkundu] = useState(false);
  const { focusMode } = useOrgSettings();
  const { t } = useI18n();
  const baglan = t.baglan;
  const { durum, tanima } = sonuc;
  const ikon =
    durum === "eklendi" ? <CheckCircle2 className="h-5 w-5 text-success" aria-hidden="true" />
    : durum === "secim_gerekli" ? <HelpCircle className="h-5 w-5 text-warning" aria-hidden="true" />
    : durum === "reddedildi" ? <XCircle className="h-5 w-5 text-destructive" aria-hidden="true" />
    : durum === "mukerrer" ? <Copy className="h-5 w-5 text-muted-foreground" aria-hidden="true" />
    : <AlertCircle className="h-5 w-5 text-warning" aria-hidden="true" />;
  const aday = tanima.adaylar[0];
  // Choices: the candidates when recognition was torn; when it found none, only the kinds of table a company owner knows
  // (statement, invoice list, trial balance), never the technical kinds (sprint, git log, KRI) the refusal did not mention.
  const secenekler = durum === "secim_gerekli" ? tanima.adaylar : durum === "taninmadi" ? turler.filter((x) => x.alan === "cfo") : [];

  return (
    <li>
      <Card className="space-y-2 p-4">
        <div className="flex items-start gap-3">
          {ikon}
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-1.5 truncate text-sm font-medium">
              <FileSpreadsheet className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
              {sonuc.dosya}
            </p>
            {durum === "eklendi" && tanima.etiket && (
              <p className="text-sm">
                <span className="font-medium">{tanima.etiket}</span>
                {tanima.satir_sayisi > 0 && (
                  <span className="text-muted-foreground">
                    {" · "}
                    {baglan.records.replace("{count}", String(tanima.satir_sayisi))}
                  </span>
                )}
              </p>
            )}
            <p className="text-xs text-muted-foreground">
              {settledMessage(sonuc.mesaj, sonuc.dispatch, okundu) ?? (sonuc.mesaj ? "" : tanima.ozet)}
            </p>
            {durum === "eklendi" && sonuc.job_id && <UploadResult jobId={sonuc.job_id} onSettled={() => setOkundu(true)} />}
            {durum === "eklendi" && paraNotu && (
              <p className="text-xs text-muted-foreground" data-testid="ingest-currency-assumed">
                {t.heldRows.ingestCurrencyAssumed.replace("{code}", paraNotu.code).replace("{count}", String(paraNotu.count))}
              </p>
            )}
          </div>
          {durum === "eklendi" && sonuc.sayfa && isLinkOffered(sonuc.sayfa, focusMode) && (
            <Link href={sonuc.sayfa} className="shrink-0 text-xs font-medium text-primary hover:underline">
              {baglan.goToPage}
            </Link>
          )}
        </div>

        {durum === "eklendi" && aday && Object.keys(aday.eslesen).length > 0 && (
          <div>
            <button
              type="button"
              onClick={() => setAcik((v) => !v)}
              className="flex min-h-[44px] items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
              aria-expanded={acik}
            >
              <ChevronDown className={cn("h-3 w-3 transition-transform", acik && "rotate-180")} aria-hidden="true" />
              {baglan.columnsRead}
            </button>
            {acik && (
              <ul className="mt-1 flex flex-wrap gap-1.5">
                {Object.values(aday.eslesen).map((h) => (
                  <li key={h} className="rounded bg-muted px-1.5 py-0.5 text-[11px]">{h}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        {secenekler.length > 0 && tekrarGonderilebilir && (
          <div className="flex flex-wrap items-center gap-2 border-t border-border/60 pt-2">
            <label htmlFor={`tur-${sonuc.dosya}`} className="text-xs">{baglan.thisFile}</label>
            <select
              id={`tur-${sonuc.dosya}`}
              value={secilen}
              onChange={(e) => setSecilen(e.target.value)}
              className="min-h-[44px] rounded-md border border-border bg-card px-2 py-1 text-xs"
            >
              <option value="">{baglan.choose}</option>
              {secenekler.map((t) => (
                <option key={t.tur} value={t.tur}>
                  {t.etiket} ({baglan.areas[t.alan] ?? t.alan})
                </option>
              ))}
            </select>
            <Button size="sm" variant="outline" className="min-h-[44px]" disabled={!secilen || mesgul} onClick={() => onSec(secilen)}>
              {baglan.addAsThisType}
            </Button>
          </div>
        )}
      </Card>
    </li>
  );
}
