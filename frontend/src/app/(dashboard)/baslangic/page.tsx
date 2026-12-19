"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useSession } from "next-auth/react";
import { forgetCompanyName, pendingCompanyName } from "@/lib/pendingCompanyName";
import {
  ArrowRight, Building2, Check, CircleAlert, Clock, FileSpreadsheet, Landmark, Loader2, RefreshCw, Repeat,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { useWaitingCounts } from "@/hooks/useWaitingCounts";
import { IngestCounts } from "@/components/held-rows/IngestCounts";
import { baslangicDurumu, firmaOlustur, type BaslangicDurumu } from "@/lib/api/baslangic";
import { kurulumAdimlari } from "@/lib/kurulum-adimlari";
import { HeldReasons } from "@/components/held-analyses/HeldReasons";
import { PageHead } from "@/components/brand-app/PageHead";
import { SailMark } from "@/components/brand-landing/SailMark";
import { LeftOutAccounts } from "@/components/radar/CashStatus";
import { StaleVerdict } from "@/components/radar/RadarAnswer";
import { isStaleVerdict } from "@/lib/radar-verdict";
import { getCashRadar, type CashRadar } from "@/lib/api/ledger";
import { useCentsFormat, useCurrencyFormat } from "@/hooks/useCurrencyFormat";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { cn } from "@/lib/utils";
import { useI18n } from "@/hooks/useI18n";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { isForbidden } from "@/lib/forbidden";
import { LedgerUpdateNotice } from "@/components/ledger/LedgerUpdateNotice";
import { refetchWhilePending, useRefreshWhenLedgerDone } from "@/hooks/useLedgerRefresh";
import { SizeProfileCard } from "@/components/org/SizeProfileCard";
import { isLinkOffered } from "@/lib/nav-focus";
import { followsItsRows } from "@/lib/waiting-questions";

type AdimDurumu = "tamam" | "sirada" | "bekliyor";

/** The status could not be read. A role the server refuses (a viewer) gets the standard sentence and the server's own words. */
function DurumOkunamadi({ hata, yasak, onRetry }: Readonly<{ hata: string; yasak: boolean; onRetry: () => void }>) {
  const { t } = useI18n();
  const bs = t.baslangic;
  if (yasak) {
    return (
      <div className="mx-auto max-w-2xl space-y-2 px-4 py-10">
        <NoPermissionNotice />
        <p className="text-sm text-muted-foreground">{hata}</p>
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-2xl px-4 py-10">
      <Alert variant="destructive">
        <CircleAlert className="h-4 w-4" />
        <AlertTitle>{bs.loadErrorTitle}</AlertTitle>
        <AlertDescription className="mt-2 space-y-3">
          <p>{hata}</p>
          <Button size="sm" variant="outline" onClick={onRetry}>
            <RefreshCw className="h-4 w-4" /> {bs.retry}
          </Button>
        </AlertDescription>
      </Alert>
    </div>
  );
}

/**
 * Başlangıç — what is left to do, read from the organisation's own data.
 *
 * The first-use guide was a slideshow whose progress lived in the browser: it
 * said nothing about whether any data had arrived, and "Atla" counted as done.
 * Every line here is a fact from the database, so someone who uploaded a file
 * yesterday sees that step closed, and someone whose analysis is waiting for
 * their approval sees exactly that, with the button that clears it.
 */
export default function BaslangicPage() {
  const [durum, setDurum] = useState<BaslangicDurumu | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  const [yasak, setYasak] = useState(false);
  const { t } = useI18n();
  const bs = t.baslangic;

  // The radar's starting cash is a fact of the first completed analysis; before one, there is nothing to ask.
  const radar = useQuery({
    queryKey: ["cash-radar"],
    queryFn: getCashRadar,
    enabled: (durum?.tamamlanan_analiz ?? 0) > 0,
    // The ledger is written some seconds after an analysis reads "completed": ask again until it is.
    refetchInterval: (q) => refetchWhilePending(q.state.data?.ledger_update === "guncelleniyor"),
  });
  useRefreshWhenLedgerDone(radar.data?.ledger_update === "guncelleniyor");

  const yukle = useCallback(async () => {
    try {
      setDurum(await baslangicDurumu());
      setHata(null);
      setYasak(false);
    } catch (e) {
      setHata(e instanceof Error ? e.message : bs.loadErrorFallback);
      setYasak(isForbidden(e));
    }
  }, [bs]);

  useEffect(() => { void yukle(); }, [yukle]);

  // A session signed in before the company existed carries no organisation and the role of a new account. The server
  // says the company exists: ask it who this is again (the cookie is only a copy; the server stays the authority).
  const { data: oturum, update: oturumuYenile } = useSession();
  const sunucuFirmaVar = durum?.firma.var === true;
  const oturumFirmasiz = !oturum?.user?.orgId;
  useEffect(() => {
    if (sunucuFirmaVar && oturumFirmasiz) void oturumuYenile();
  }, [sunucuFirmaVar, oturumFirmasiz, oturumuYenile]);

  // The organisation's currency is read from the ledger's rows (`effective_currency`), and a page opened while the
  // first analysis is still running fetched it before there were any: it stays unknown (money written as a bare
  // number) until it is asked again. Ask again once an analysis has completed.
  const { refresh: yenileOrg } = useOrgSettings();
  const yenileOrgRef = useRef(yenileOrg);
  yenileOrgRef.current = yenileOrg;
  const tamamlanan = durum?.tamamlanan_analiz ?? 0;
  useEffect(() => {
    if (tamamlanan > 0) void yenileOrgRef.current();
  }, [tamamlanan]);

  // An analysis in flight finishes without the person reloading the page.
  const suruyor = (durum?.analizler.calisan ?? 0) > 0;
  useEffect(() => {
    if (!suruyor) return;
    const timer = setInterval(() => { void yukle(); }, 5000);
    return () => clearInterval(timer);
  }, [suruyor, yukle]);

  if (hata && !durum) return <DurumOkunamadi hata={hata} yasak={yasak} onRetry={() => void yukle()} />;

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-4 sm:p-8">
      <PageHead title={bs.title} subtitle={bs.subtitle} />

      {suruyor && <Hesaplaniyor />}
      <LedgerUpdateNotice state={radar.data?.ledger_update} />
      {durum === null ? <Yukleniyor /> : <Adimlar durum={durum} yenile={yukle} radar={radar} />}
      {durum?.firma.var && <SizeProfileCard />}
    </div>
  );
}

/** The route is being drawn. Only the honest part of the artboard: no invented stage list. */
function Hesaplaniyor() {
  const { t } = useI18n();
  const copy = t.baslangic.calculating;
  return (
    <section aria-live="polite" className="flex items-center gap-4 rounded-xl border border-border bg-card p-5">
      <span className="shrink-0 animate-pulse text-foreground" aria-hidden="true">
        <SailMark size={44} />
      </span>
      <div className="space-y-1">
        <h2 className="tc-display m-0 text-[24px] leading-tight">{copy.title}</h2>
        <p className="m-0 text-sm text-muted-foreground">{copy.body}</p>
      </div>
    </section>
  );
}

/** Every required step done (Hazır artboard): the first report is ready and where to read it. */
function Hazir({ bekleyen = 0 }: Readonly<{ bekleyen?: number }>) {
  const { t } = useI18n();
  const copy = t.baslangic.ready;
  const { focusMode } = useOrgSettings();
  // A decision waiting in the approvals queue: "ready" is not said (the same list the page's analysis step counts).
  if (bekleyen > 0) {
    return (
      <section className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-6 text-center" data-testid="kurulum-bekleyen">
        <h2 className="tc-display m-0 text-[28px] leading-tight">{copy.waitingTitle.replace("{count}", String(bekleyen))}</h2>
        <p className="m-0 max-w-md text-sm text-muted-foreground">{copy.waitingBody.replace("{count}", String(bekleyen))}</p>
        <Button asChild className="min-h-[44px]">
          <Link href="/onay">{copy.toApprovals}</Link>
        </Button>
      </section>
    );
  }
  return (
    <section className="flex flex-col items-center gap-3 rounded-xl border-[1.5px] bg-card px-6 py-8 text-center" style={{ borderColor: "var(--tc-ember)" }}>
      <span className="text-foreground" aria-hidden="true">
        <SailMark size={56} />
      </span>
      <h2 className="tc-display m-0 text-[34px] leading-tight">{copy.title}</h2>
      <p className="m-0 max-w-md text-sm text-muted-foreground">{copy.body}</p>
      <div className="mt-2 flex flex-wrap justify-center gap-2">
        <Button asChild className="min-h-[44px]">
          <Link href="/nakit-radari">{copy.toRadar}</Link>
        </Button>
        {isLinkOffered("/bulten", focusMode) && (
          <Button asChild variant="outline" className="min-h-[44px]">
            <Link href="/bulten">{copy.toLogbook}</Link>
          </Button>
        )}
      </div>
    </section>
  );
}

function Yukleniyor() {
  return (
    <Card className="divide-y">
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex items-start gap-3 p-4">
          <Skeleton className="h-7 w-7 rounded-full" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-40" />
            <Skeleton className="h-3 w-64" />
          </div>
        </div>
      ))}
    </Card>
  );
}

type RadarDurumu = Pick<UseQueryResult<CashRadar>, "data" | "isLoading" | "isError" | "refetch">;

function Adimlar({
  durum, yenile, radar,
}: { durum: BaslangicDurumu; yenile: () => Promise<void>; radar: RadarDurumu }) {
  const { t } = useI18n();
  const bs = t.baslangic;
  const otomatikTamam = durum.otomatik.eposta || durum.otomatik.parasut_otomatik;

  // The same count the strip above every page shows (`kurulumAdimlari`): one definition.
  const { zorunlu, tamam: tamamSayisi, toplam: ADIM_SAYISI } = kurulumAdimlari(durum, radar.data?.starting_cash_cents != null);
  const [firmaTamam, veriTamam, analizTamam, radarTamam] = zorunlu;
  const siradaki = zorunlu.findIndex((x) => !x); // -1 → hepsi tamam
  // "Setup complete / first report ready" is a claim about the whole: not made while a decision still waits for a person,
  // nor while that is not yet known. The count is the one the approvals badge and /onay show (`useWaitingCounts`).
  const waiting = useWaitingCounts();
  const bekleyenKarar = waiting.total;
  const bilinir = !waiting.loading && !waiting.failed;

  const d = (i: number): AdimDurumu =>
    zorunlu[i] ? "tamam" : i === siradaki ? "sirada" : "bekliyor";

  return (
    <>
      <div className="space-y-2">
        <div className="flex items-baseline justify-between text-sm">
          <span className="font-medium">
            {tamamSayisi === ADIM_SAYISI && bekleyenKarar > 0
              ? bs.progress.completeWaiting.replace("{count}", String(bekleyenKarar))
              : tamamSayisi === ADIM_SAYISI && bilinir
                ? bs.progress.complete
                : bs.progress.count.replace("{done}", String(tamamSayisi)).replace("{total}", String(ADIM_SAYISI))}
          </span>
          <span className="text-muted-foreground">{tamamSayisi}/{ADIM_SAYISI}</span>
        </div>
        <Progress value={(tamamSayisi / ADIM_SAYISI) * 100} aria-label={bs.progress.aria} />
      </div>

      {tamamSayisi === ADIM_SAYISI && (bilinir || bekleyenKarar > 0) && <Hazir bekleyen={bekleyenKarar} />}

      <div className="space-y-3">
        <Adim
          numara="01"
          durumu={d(0)}
          ikon={Building2}
          baslik={bs.steps.company.title}
          ozet={durum.firma.ad ?? undefined}
          aciklama={bs.steps.company.body}
        >
          <FirmaFormu yenile={yenile} />
        </Adim>

        <Adim
          numara="02"
          durumu={d(1)}
          ikon={FileSpreadsheet}
          baslik={bs.steps.data.title}
          ozet={veriTamam
            ? durum.veri.parasut_bagli
              ? bs.steps.data.parasutConnected
              : bs.steps.data.uploaded.replace("{count}", String(durum.veri.analiz_sayisi))
            : undefined}
          aciklama={bs.steps.data.body}
        >
          <div className="mb-3">
            <IngestCounts ingest={durum.son_analiz?.ingest} />
          </div>
          <Button asChild className="min-h-[44px]">
            <Link href="/baglan">{bs.steps.data.cta} <ArrowRight className="h-4 w-4" /></Link>
          </Button>
        </Adim>

        <Adim
          numara="03"
          durumu={d(2)}
          ikon={Clock}
          baslik={bs.steps.analysis.title}
          ozet={analizTamam
            ? bs.steps.analysis.done.replace("{count}", String(durum.tamamlanan_analiz))
            : undefined}
          aciklama={bs.steps.analysis.body}
        >
          <AnalizAdimi durum={durum} veriTamam={veriTamam} />
        </Adim>

        <>
        <Adim
          numara="04"
          durumu={d(3)}
          ikon={Landmark}
          baslik={bs.steps.radar.title}
          ozet={radarTamam && radar.data ? <RadarOzeti radar={radar.data} /> : undefined}
          aciklama={bs.steps.radar.body}
        >
          <RadarAdimi durum={durum} radar={radar} />
        </Adim>
        {radarTamam && radar.data && <RadarEskiBakiye radar={radar.data} />}
        </>

        <Adim
          numara="05"
          durumu={otomatikTamam ? "tamam" : "sirada"}
          ikon={Repeat}
          baslik={bs.steps.auto.title}
          istegeBagli
          ozet={otomatikTamam
            ? [durum.otomatik.eposta ? bs.steps.auto.emailOn : null,
               durum.otomatik.parasut_otomatik ? bs.steps.auto.parasutAuto : null].filter(Boolean).join(" · ")
            : undefined}
          aciklama={bs.steps.auto.body}
        >
          <Button variant="outline" asChild className="min-h-[44px]">
            <Link href="/baglan">{bs.steps.auto.cta} <ArrowRight className="h-4 w-4" /></Link>
          </Button>
        </Adim>
      </div>
    </>
  );
}

function Adim({
  numara, durumu, ikon: Ikon, baslik, ozet, aciklama, istegeBagli, children,
}: {
  numara: string;
  durumu: AdimDurumu;
  ikon: React.ComponentType<{ className?: string }>;
  baslik: string;
  ozet?: React.ReactNode;
  aciklama: string;
  istegeBagli?: boolean;
  children: React.ReactNode;
}) {
  const tamam = durumu === "tamam";
  const acik = durumu === "sirada";
  const { t } = useI18n();
  const bs = t.baslangic;

  return (
    <section
      className={cn(
        "flex items-start gap-3 rounded-xl border bg-card p-4",
        acik ? "border-[1.5px] border-[color:var(--tc-ember)]" : "border-border",
        !acik && !tamam && "opacity-60",
      )}
    >
      <span
        className={cn(
          "mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border",
          tamam ? "border-success/40 bg-success/10 text-success" : "border-border text-muted-foreground",
        )}
        aria-hidden="true"
      >
        {tamam ? <Check className="h-4 w-4" /> : <Ikon className="h-4 w-4" />}
      </span>

      <div className="min-w-0 flex-1">
        <span className="tc-mono text-xs" style={{ color: "var(--tc-ember-text)" }}>{numara}</span>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <h2 className={cn("tc-display m-0 text-[20px] leading-tight", tamam && "text-muted-foreground")}>{baslik}</h2>
          {istegeBagli && !tamam && <Badge variant="outline">{bs.optionalBadge}</Badge>}
          <span className="sr-only">{tamam ? bs.status.done : bs.status.todo}</span>
        </div>

        {tamam ? (
          ozet && <p className="mt-0.5 text-xs text-muted-foreground">{ozet}</p>
        ) : (
          <>
            <p className="mt-1 text-sm text-muted-foreground">{aciklama}</p>
            <div className="mt-3">{children}</div>
          </>
        )}
      </div>
    </section>
  );
}

/** The proven opening balance the radar starts from, as a done-step summary. */
function RadarOzeti({ radar }: { radar: CashRadar }) {
  const { t } = useI18n();
  const fmt = useCentsFormat(); // a balance the radar does not have reads "—", not ₺0
  const { locale } = useOrgSettings();
  const tarih = radar.starting_cash_as_of
    ? new Date(`${radar.starting_cash_as_of}T00:00:00`).toLocaleDateString(locale)
    : "";
  return (
    <>
      {t.baslangic.steps.radar.known
        .replace("{amount}", fmt(radar.starting_cash_cents))
        .replace("{date}", tarih)}
    </>
  );
}

/** The radar page's own verdict rule: an old statement says nothing about this week; an old second account is listed, not summed. */
function RadarEskiBakiye({ radar }: { radar: CashRadar }) {
  const { t } = useI18n();
  const fmt = useCurrencyFormat();
  const { locale } = useOrgSettings();
  return (
    <div className="space-y-3">
      {isStaleVerdict(radar) && <StaleVerdict radar={radar} copy={t.cashRadar} locale={locale} />}
      <LeftOutAccounts radar={radar} copy={t.cashRadar} fmt={fmt} locale={locale} />
    </div>
  );
}

/**
 * Where the radar starting cash stands, from what the analyses actually are: nothing yet, running, waiting
 * for approval, completed without a proven balance, or unreadable. Never a typed-in number, and never
 * "no balance column" said about a file that has not finished (or been approved).
 */
function RadarAdimi({ durum, radar }: { durum: BaslangicDurumu; radar: RadarDurumu }) {
  const { t } = useI18n();
  const copy = t.baslangic.steps.radar;
  const held = t.heldAnalysis.setup;
  const bekleyen = durum.onay_bekleyen;
  const calisan = durum.analizler.calisan;

  if (bekleyen.length > 0) {
    const kanitli = bekleyen.some((a) => a.bakiye_kanitli);
    return (
      <Alert variant="warning">
        <CircleAlert className="h-4 w-4" />
        <AlertTitle>{kanitli ? held.waitingTitle : held.waitingUnknownTitle}</AlertTitle>
        <AlertDescription className="mt-1 space-y-3">
          <p className="text-muted-foreground">{kanitli ? held.waitingBody : held.waitingUnknownBody}</p>
          <Button asChild size="sm" className="min-h-[44px]">
            <Link href="/onay">{held.waitingCta} <ArrowRight className="h-4 w-4" /></Link>
          </Button>
        </AlertDescription>
      </Alert>
    );
  }
  if (calisan > 0) {
    return (
      <p className="flex items-center gap-2 text-xs text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        {held.running}
      </p>
    );
  }
  if (durum.tamamlanan_analiz === 0) return <p className="text-xs text-muted-foreground">{copy.waiting}</p>;
  if (radar.isLoading) return <p className="text-xs text-muted-foreground">{copy.loading}</p>;
  if (radar.isError) {
    return (
      <Alert variant="destructive">
        <CircleAlert className="h-4 w-4" />
        <AlertTitle>{copy.loadError}</AlertTitle>
        <AlertDescription className="mt-2">
          <Button size="sm" variant="outline" onClick={() => void radar.refetch()}>
            <RefreshCw className="h-4 w-4" /> {t.baslangic.retry}
          </Button>
        </AlertDescription>
      </Alert>
    );
  }
  if (radar.data?.ledger_update === "guncelleniyor") {
    // The rows are seconds away: "no balance" would be untrue.
    return (
      <p className="flex items-center gap-2 text-xs text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        {t.ledgerUpdate.updating}
      </p>
    );
  }
  return (
    <Alert variant="warning">
      <CircleAlert className="h-4 w-4" />
      <AlertTitle>{copy.unknownTitle}</AlertTitle>
      <AlertDescription className="mt-1 space-y-3">
        <p className="text-muted-foreground">{copy.unknownBody}</p>
        <Button asChild size="sm" className="min-h-[44px]">
          <Link href="/baglan">{copy.cta} <ArrowRight className="h-4 w-4" /></Link>
        </Button>
      </AlertDescription>
    </Alert>
  );
}

function FirmaFormu({ yenile }: { yenile: () => Promise<void> }) {
  const [ad, setAd] = useState("");
  const [tasindi, setTasindi] = useState(false);
  const { update: oturumuYenile } = useSession();
  // The name typed at sign-up (kept in this browser) is the starting value; it can be changed.
  useEffect(() => {
    const onceki = pendingCompanyName();
    if (onceki) { setAd(onceki); setTasindi(true); }
  }, []);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState<string | null>(null);
  const { t } = useI18n();
  const bs = t.baslangic;

  async function kaydet(e: React.FormEvent) {
    e.preventDefault();
    if (ad.trim().length < 2) return;
    setKaydediliyor(true);
    setHata(null);
    try {
      await firmaOlustur(ad.trim());
      forgetCompanyName();
      // The cookie still says "analyst, no company": read who the server says this is, then the company's own state.
      await oturumuYenile();
      await yenile();
    } catch (err) {
      setHata(err instanceof Error ? err.message : bs.form.createError);
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <form onSubmit={kaydet} className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <label htmlFor="firma-adi" className="sr-only">{bs.form.nameLabel}</label>
        <Input
          id="firma-adi"
          value={ad}
          onChange={(e) => setAd(e.target.value)}
          placeholder={bs.form.namePlaceholder}
          className="w-full sm:w-72"
        />
        <Button type="submit" disabled={kaydediliyor || ad.trim().length < 2}>
          {kaydediliyor && <Loader2 className="h-4 w-4 animate-spin" />}
          {bs.form.save}
        </Button>
      </div>
      {tasindi && ad === pendingCompanyName() && <p className="text-xs text-muted-foreground">{t.firstRun.companyName.carried}</p>}
      {hata && <p className="text-xs text-destructive">{hata}</p>}
    </form>
  );
}

/** The analyses by what became of them: waiting for approval (with why), running, failed, completed. */
function AnalizAdimi({ durum, veriTamam }: { durum: BaslangicDurumu; veriTamam: boolean }) {
  const { t } = useI18n();
  const bs = t.baslangic;
  const held = t.heldAnalysis;
  const { focusMode } = useOrgSettings();
  const analiz = durum.son_analiz;
  const bekleyen = durum.onay_bekleyen;
  const ownCount = bekleyen.filter((a) => !followsItsRows({ reasons: a.nedenler as never })).length;
  const { calisan, tamamlanan } = durum.analizler;

  if (!analiz && bekleyen.length === 0 && calisan === 0 && tamamlanan === 0) {
    return (
      <p className="text-xs text-muted-foreground">
        {veriTamam ? bs.analysis.startingSoon : bs.analysis.connectFirst}
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {bekleyen.length > 0 && (
        <Alert variant="warning">
          <CircleAlert className="h-4 w-4" />
          <AlertTitle>{bs.analysis.approvalTitle}</AlertTitle>
          <AlertDescription className="mt-1 space-y-3">
            <p className="font-medium">{
              // The same count as the approvals page: an analysis that only waits for its rows is not a question of its own.
              (ownCount > 0 ? held.setup.analysesHeld : held.setup.analysesFollowing).replace("{count}", String(ownCount > 0 ? ownCount : bekleyen.length))
            }</p>
            <ul className="m-0 list-none space-y-2 p-0">
              {bekleyen.map((a) => (
                <li key={a.id}>
                  <p className="m-0 text-sm font-medium">{a.dosya}</p>
                  <HeldReasons reasons={a.nedenler} />
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" className="min-h-[44px]" asChild>
                <Link href="/onay">{held.setup.waitingCta} <ArrowRight className="h-4 w-4" /></Link>
              </Button>
              {isLinkOffered("/pnl", focusMode) && (
                <Button variant="outline" size="sm" className="min-h-[44px]" asChild>
                  <Link href={`/pnl?job=${bekleyen[0].id}`}>{bs.analysis.viewResults}</Link>
                </Button>
              )}
            </div>
          </AlertDescription>
        </Alert>
      )}

      {calisan > 0 && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          {analiz && (analiz.durum === "analyzing" || analiz.durum === "pending" || analiz.durum === "ingesting")
            ? bs.analysis.processing.replace("{file}", analiz.dosya)
            : held.setup.analysesRunning.replace("{count}", String(calisan))}
        </p>
      )}

      {analiz?.durum === "failed" && bekleyen.length === 0 && (
        <Alert variant="destructive">
          <CircleAlert className="h-4 w-4" />
          <AlertTitle>{bs.analysis.failedTitle}</AlertTitle>
          <AlertDescription className="mt-1 space-y-3">
            <p>{t.heldAnalysis.unreadable.generic}</p>  {/* the stored error text is internal; never shown */}
            <Button variant="outline" size="sm" asChild>
              <Link href="/baglan">{bs.analysis.reconnect}</Link>
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {tamamlanan > 0 && (bekleyen.length > 0 || calisan > 0) && (
        <p className="text-xs text-muted-foreground">{held.setup.analysesDone.replace("{count}", String(tamamlanan))}</p>
      )}
    </div>
  );
}
