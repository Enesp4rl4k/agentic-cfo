import { apiClient } from "@/lib/api/client";

// Verilerimi bağla — mirrors backend app/api/veri_baglama.py.
// Files are recognised from their columns; nothing is estimated or guessed.

export type TanimaDurumu = "kesin" | "belirsiz" | "taninmadi";
export type EklemeDurumu =
  | "eklendi"
  | "secim_gerekli"
  | "taninmadi"
  | "reddedildi"
  | "finansal_dosya_gerekli"
  /** Read and checked, shown back, and not saved (a trial balance: it is a snapshot, not movements). */
  | "onizleme"
  /** The same file appeared twice in one submission; it was added once. */
  | "mukerrer"
  /** Preview only: a kind of file with no preview; it is added as before once the person confirms. */
  | "dogrudan";

export interface TurSecenegi {
  tur: string;
  alan: string;
  etiket: string;
}

export interface Aday extends TurSecenegi {
  /** Parser column → the header it was read from. */
  eslesen: Record<string, string>;
  /** Required columns not found. */
  eksik: string[];
}

export interface Tanima {
  durum: TanimaDurumu;
  tur: string | null;
  alan: string | null;
  etiket: string | null;
  adaylar: Aday[];
  satir_sayisi: number;
  sayfa: string | null;
  ozet: string;
  sutunlar: string[];
}

export interface DosyaSonucu {
  dosya: string;
  durum: EklemeDurumu;
  mesaj?: string;
  tanima: Tanima;
  job_id?: string;
  source_id?: string;
  /** The page this file feeds, e.g. "/chro". */
  sayfa?: string;
  /** For a trial balance preview: what was read (amounts in kuruş). */
  mizan?: {
    hesap_sayisi: number;
    dengeli: boolean | null;
    fark_kurus: number;
    uyarilar: string[];
  };
}

/** What the preview read from a bank statement (backend app/services/ingest/onizleme.py). Nothing is stored. */
export interface OnizlemeBicim {
  tur: string;
  kodlama?: string;
  ayirici?: string;
  sayfa?: string | null;
  baslik_satiri?: number | null;
  sayfa_sayisi?: number;
  sayfalar?: string[];
  gizli_sayfalar?: string[];
  ekstre_sayisi?: number;
}

export interface OnizlemeSorun {
  kod: string;
  adet: number;
  satirlar: number[];
}

export interface OnizlemeSatir {
  tarih: string | null;
  aciklama: string;
  tutar_kurus: number | null;
  yon: "income" | "expense" | null;
  para: string | null;
}

export interface OnizlemeMutabakat {
  durum: "tutuyor" | "tutmuyor" | "hesaplanamadi";
  para?: string;
  acilis?: string;
  hareket_toplami?: string;
  kapanis?: string;
  fark?: string;
  /** Opening + movements, as computed from the rows; the file's own closing is `kapanis`. */
  beklenen_kapanis?: string;
  neden?: string;
}

export interface OnizlemeUyari {
  kod: string;
  mesaj?: string;
  params?: Record<string, string | number | null>;
}

export interface Onizleme {
  imza: string;
  bicim: OnizlemeBicim;
  eslesme: { eslesen: Array<{ alan: string; sutun: string }>; tutulan: string[]; para_sutunu?: boolean };
  sayilar: {
    okunan: number;
    kabul: number;
    bekleyen: number;
    /** null = could not be checked (no organisation yet). */
    tekrar: number | null;
    yeni: number | null;
    hesaplanamayan: number;
  };
  atlanan: Array<{ neden: string; adet: number; ornekler?: string[] }>;
  bekleyen: { sorunlar: OnizlemeSorun[]; satirlar: Array<OnizlemeSatir & { satir: number | null; nedenler: string[] }> };
  para: {
    kodlar: Record<string, number>;
    belirtilmemis_satir: number;
    varsayilan_uygulanan: number;
    taban_onayli: string | null;
    durum: "belirtilmis" | "belirtilmemis" | "karisik";
  };
  tarih_araligi: { ilk: string; son: string } | null;
  mutabakat: OnizlemeMutabakat[];
  ornek: OnizlemeSatir[];
  uyarilar: OnizlemeUyari[];
  onaylanabilir: boolean;
}

export interface OnizlemeSonucu {
  dosya: string;
  durum: EklemeDurumu;
  mesaj?: string;
  tanima: Tanima;
  onizleme?: Onizleme;
  mizan?: DosyaSonucu["mizan"];
  imza?: string;
}

interface Envelope<T> {
  data: T;
  error: string | null;
}

export async function veriTurleri(): Promise<TurSecenegi[]> {
  const res = await apiClient.get<Envelope<TurSecenegi[]>>("/veri/turler");
  return res.data.data;
}

export async function veriEkle(
  files: File[],
  secimler?: Record<string, string>,
  jobId?: string | null,
  /** sha256 of each file as the preview saw it; the server refuses the file if it differs. */
  imzalar?: Record<string, string>,
): Promise<{ job_id: string | null; dosyalar: DosyaSonucu[] }> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  if (secimler && Object.keys(secimler).length) form.append("secimler", JSON.stringify(secimler));
  if (imzalar && Object.keys(imzalar).length) form.append("imzalar", JSON.stringify(imzalar));
  if (jobId) form.append("job_id", jobId);
  const res = await apiClient.post<Envelope<{ job_id: string | null; dosyalar: DosyaSonucu[] }>>(
    "/veri/ekle",
    form,
    { headers: { "Content-Type": "multipart/form-data" }, timeout: 120_000 },
  );
  return res.data.data;
}

/** Read the files and show what would be saved; nothing is stored. */
export async function veriOnizle(
  files: File[],
  secimler?: Record<string, string>,
): Promise<{ dosyalar: OnizlemeSonucu[] }> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  if (secimler && Object.keys(secimler).length) form.append("secimler", JSON.stringify(secimler));
  const res = await apiClient.post<Envelope<{ dosyalar: OnizlemeSonucu[] }>>("/veri/onizle", form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 120_000,
  });
  return res.data.data;
}

// ── E-postayla veri — backend app/api/email_ingest.py ────────────────────────

export interface EpostaAdresi {
  /** False when the server has no mail inbox configured; then there is no address. */
  acik: boolean;
  adres: string | null;
  olusturuldu?: string | null;
  nasil?: string[];
  mesaj?: string;
}

export interface GelenEposta {
  id: string;
  alindi: string | null;
  gonderen: string;
  konu: string;
  dosyalar: Array<{ dosya: string | null; durum: string; mesaj?: string; etiket?: string | null; sayfa?: string }>;
}

export async function epostaAdresi(): Promise<EpostaAdresi> {
  const res = await apiClient.get<Envelope<EpostaAdresi>>("/email/ingest-address");
  return res.data.data;
}

export async function epostaAdresiYenile(): Promise<EpostaAdresi> {
  const res = await apiClient.post<Envelope<EpostaAdresi>>("/email/ingest-address/yenile", {});
  return res.data.data;
}

export async function gelenEpostalar(): Promise<GelenEposta[]> {
  const res = await apiClient.get<Envelope<GelenEposta[]>>("/email/history");
  return res.data.data;
}
