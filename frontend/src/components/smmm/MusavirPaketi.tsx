"use client";

import { useMemo, useState } from "react";
import { FileSpreadsheet } from "lucide-react";
import { CanButton } from "@/components/ui/can-button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import { downloadPaket, getPaketOnizleme, type PaketEksik, type PaketOnizleme, type PaketSayfa } from "@/lib/api/musavirPaketi";

/** The last twelve months, newest first, as "YYYY-MM" (the current month included: the package says it is not over). */
function lastMonths(now: Date, n = 12): string[] {
  const out: string[] = [];
  for (let i = 0; i < n; i++) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
  }
  return out;
}

/** The server's own sentence when it explains a refusal (a month too large, say), else ours. */
function sentenceOf(error: unknown, fallback: string): string {
  const e = error as { status?: number; message?: string } | null;
  const refused = typeof e?.status === "number" && e.status < 500 && e.status >= 400;
  return refused && e?.message ? e.message : fallback;
}

function SheetLine({ sheet, rowsText, noRows }: Readonly<{ sheet: PaketSayfa; rowsText: string; noRows: string }>) {
  return (
    <li className="space-y-0.5">
      <p className="text-xs">
        <span className="font-medium">{sheet.ad}</span>
        {" · "}
        {sheet.bos ? noRows : rowsText}
      </p>
      {sheet.bos_mesaj && <p className="text-xs text-muted-foreground">{sheet.bos_mesaj}</p>}
    </li>
  );
}

function GapLine({ gap, countLabel, askLabel, sheetLabel }: Readonly<{ gap: PaketEksik; countLabel: string; askLabel: string; sheetLabel: string }>) {
  return (
    <li className="space-y-0.5 rounded-md border border-border p-2">
      <p className="text-xs font-medium">{gap.baslik}</p>
      <p className="text-xs text-muted-foreground">{gap.aciklama}</p>
      <p className="text-xs">
        {gap.sayi !== null && `${countLabel}: ${gap.sayi}${gap.para_birimi ? ` ${gap.para_birimi}` : ""} · `}
        {gap.sayfa && `${sheetLabel}: ${gap.sayfa}`}
      </p>
      {gap.soru && (
        <p className="text-xs">
          {askLabel}: {gap.soru}
        </p>
      )}
    </li>
  );
}

/**
 * The month-end package: choose a month, see what the workbook holds and what is missing, then download it.
 * Preview and file are the same package on the server, so the counts and the list shown here are what the file has.
 * Owner, admin, CFO and the company's accountant generate it (`edit`); the server is the gate.
 */
export function MusavirPaketi({ now = new Date() }: Readonly<{ now?: Date }>) {
  const { t } = useI18n();
  const p = t.musavirPaketi;
  const months = useMemo(() => lastMonths(now), [now]);
  const [month, setMonth] = useState("");
  const [data, setData] = useState<PaketOnizleme | null>(null);
  const [busy, setBusy] = useState<"preview" | "download" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function preview(ay: string) {
    setBusy("preview");
    setError(null);
    setData(null);
    try {
      setData(await getPaketOnizleme(ay));
    } catch (e) {
      setError(sentenceOf(e, p.previewError));
    } finally {
      setBusy(null);
    }
  }

  async function download() {
    if (!data) return;
    setBusy("download");
    setError(null);
    try {
      const { blob, fileName } = await downloadPaket(data.ay);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = fileName;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(sentenceOf(e, p.downloadError));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card className="space-y-3 p-4">
      <div className="flex items-center gap-2">
        <FileSpreadsheet className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
        <h2 className="text-base font-semibold">{p.title}</h2>
      </div>
      <p className="text-xs text-muted-foreground">{p.subtitle}</p>

      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="paket-ay" className="text-xs">
          {p.monthLabel}
        </label>
        <select
          id="paket-ay"
          value={month}
          onChange={(e) => {
            setMonth(e.target.value);
            setData(null);
            setError(null);
          }}
          className="rounded-md border border-border bg-card px-2 py-1 text-xs"
        >
          <option value="">{p.chooseMonth}</option>
          {months.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <CanButton action="edit" size="sm" variant="outline" disabled={!month || busy !== null} onClick={() => void preview(month)}>
          {busy === "preview" ? p.previewing : p.preview}
        </CanButton>
      </div>

      {error && (
        <p role="alert" className="text-xs text-red-400">
          {error}
        </p>
      )}

      {data && (
        <div className="space-y-3">
          <p className="text-xs text-muted-foreground">{data.donem_kapali ? p.monthClosed : p.monthOpen}</p>
          <div className="space-y-1">
            <h3 className="text-sm font-medium">{p.sheetsTitle}</h3>
            <ul className="m-0 list-none space-y-1 p-0">
              {data.sayfalar.map((s) => (
                <SheetLine key={s.ad} sheet={s} rowsText={p.rowsCount.replace("{n}", String(s.satir_sayisi))} noRows={p.noRows} />
              ))}
            </ul>
          </div>
          <div className="space-y-1">
            <h3 className="text-sm font-medium">{p.gapsTitle}</h3>
            <p className="text-xs text-muted-foreground">{data.eksikler.length === 0 ? p.gapsNone : p.gapsHint}</p>
            <ul className="m-0 list-none space-y-2 p-0">
              {data.eksikler.map((g) => (
                <GapLine key={`${g.kategori}|${g.baslik}|${g.para_birimi ?? ""}|${g.aciklama}`} gap={g} countLabel={p.count} askLabel={p.askLabel} sheetLabel={p.sheetLabel} />
              ))}
            </ul>
          </div>
          <p className="text-xs text-muted-foreground">{data.sabit_cumle}</p>
          <div className="flex flex-wrap items-center gap-2">
            <CanButton action="edit" size="sm" disabled={busy !== null} onClick={() => void download()}>
              {busy === "download" ? p.downloading : p.download}
            </CanButton>
            <span className="text-xs text-muted-foreground">{p.notSent}</span>
          </div>
        </div>
      )}
    </Card>
  );
}
