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
  /** Whether the analysis was started ("queued" / "inline") or not; written by the server beside `mesaj`. */
  dispatch?: string;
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
  /** True when letters could not be read (a replacement character in the text, or Windows-1254 failed). Absent on an older server. */
  kodlama_sorunlu?: boolean;
  ayirici?: string;
  sayfa?: string | null;
  baslik_satiri?: number | null;
  sayfa_sayisi?: number;
  sayfalar?: string[];
  gizli_sayfalar?: string[];
  ekstre_sayisi?: number;
  tur_etiketi?: string | null;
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
  /** Same day, amount and direction as another row, with a different description: a question for the person, never a skip. */
  olasi_mukerrer: boolean;
}

/** A row of the possible-duplicate list: where its twin is, "dosya" (this file) or "kayit" (already in the company's records). */
export interface OlasiMukerrerSatir {
  /** The line of the file; null when the file's rows were read as several sheets. */
  satir: number | null;
  tarih: string | null;
  tutar_kurus: number | null;
  yon: "income" | "expense" | null;
  aciklama: string;
  para: string | null;
  kaynak: "dosya" | "kayit";
}

export interface OlasiMukerrer {
  /** How many rows are flagged; `satirlar` holds at most the first 25. */
  adet: number;
  satirlar: OlasiMukerrerSatir[];
}

/** What one column's cells said, and what was decided (backend app/services/ingest/sutun_kararlari.py). */
export interface SutunKarari {
  karar: "tarih_sirasi" | "ondalik_ayraci";
  /** The header; for the decimal sign the amount columns' headers joined with ", ". */
  sutun: string;
  durum: "cogunlukla" | "celiskili";
  /** "gun_once" | "ay_once" for the date order; "," | "." for the decimal sign; null when it could not be decided. */
  sonuc: "gun_once" | "ay_once" | "," | "." | null;
  /** Cells that gave evidence for each reading: { gun_once, ay_once } or { ",", "." }. */
  kanit: Record<string, number>;
  /** How many evidence cells disagreed with the majority. */
  azinlik: number;
  esik: { oran: number; en_az: number };
  /** The file lines of the held cells (at most 25, ascending); empty when undecided or unknown. Absent on an older server. */
  satirlar?: number[];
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
  /** Table files: "dosya_beyani" and the balance lines the file states. MT940: the account, statement reference and order. */
  kaynak?: "dosya_beyani";
  beyanlar?: Array<{ tur: string; metin: string }>;
  hesap?: string;
  ekstre?: string;
  sira?: number;
  /** On `hesaplanamadi`: the file lines whose amount or direction is not known (at most 25). */
  satirlar?: number[];
  /** On `hesaplanamadi`: how many such rows have no known line. */
  kalan_satir?: number;
  /** On `hesaplanamadi` (table files): how many rows have an unknown direction or amount. */
  belirsiz_satir?: number;
  /** On `hesaplanamadi` (MT940): how many movements could not be read. */
  okunamayan?: number;
  /** Held rows that were still added up, named: the check compares the file's own figures with each other. */
  bekleyen_dahil?: { adet: number; satirlar: number[] };
}

export interface OnizlemeUyari {
  kod: string;
  mesaj?: string;
  params?: Record<string, string | number | null>;
}

/**
 * What the file's rows add up to for one currency (accepted and held rows alike). Not a balance, and currencies are never added:
 * `para` null is the group of rows whose currency the file does not state. Rows without a readable amount or direction are in
 * `toplanamayan`, outside both sums.
 */
export interface DosyaToplami {
  para: string | null;
  hareket: number;
  giris_kurus: number;
  cikis_kurus: number;
  toplanamayan: number;
  /** Rows of this currency that wait for a person's answer: in none of the figures above. */
  bekleyen?: { hareket: number; giris_kurus: number; cikis_kurus: number; toplanamayan: number };
}

/** The statement's running-balance column checked (opening + movements = printed closing); plain decimals. */
export type BakiyeSutunu =
  | { durum: "kontrol_edilemedi"; neden: string }
  | {
      durum: "tutuyor" | "tutmuyor"; para: string | null;
      /** null while the first row's "carried-over balance or a movement?" is unanswered, or when `adim.sayilmayan` > 0. */
      acilis: string | null; hareket_toplami: string | null; beklenen_kapanis: string | null;
      kapanis: string; fark: string; satir: number | null; bekleyen_dahil: { adet: number; satirlar: number[] };
      /** Balance steps compared, and those left out because their direction was itself read off the balance. */
      adim?: { sayilan: number; sayilmayan: number };
    };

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
    /** Rows that may be the same transaction as another (see `olasi_mukerrer`); counted apart from `tekrar`. */
    olasi_mukerrer: number;
    /** Rows the ledger will hold for the one account question (same rows in another upload, only one states an account). */
    hesap_sorusu: number;
    /** Rows dated after today (a fact, nothing is blocked). */
    ileri_tarihli?: number;
  };
  olasi_mukerrer: OlasiMukerrer;
  sutun_kararlari: SutunKarari[];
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
  /** The running-balance column's check, as the pipeline counted it; null when the file has none. */
  bakiye_zinciri: Record<string, unknown> | null;
  mutabakat: OnizlemeMutabakat[];
  /** Absent on an older server. */
  dosya_toplamlari?: DosyaToplami[];
  bakiye_sutunu?: BakiyeSutunu | null;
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

/** This month's file allowance (`GET /billing/usage`): known before a file is picked. `left` is null when unlimited. */
export interface YuklemeHakki {
  limit: number;
  used: number;
  left: number | null;
  resetsOn: string | null;
  /** The operator's support contact (SUPPORT_CONTACT) when one is set; null: none configured, nothing is invented. */
  supportContact: string | null;
}

export async function yuklemeHakki(): Promise<YuklemeHakki> {
  const res = await apiClient.get<{ data: { resets_on?: string; support_contact?: string | null; resources?: { upload?: { used: number; limit: number; unlimited: boolean } } } }>("/billing/usage");
  const upload = res.data.data.resources?.upload;
  if (!upload) throw new Error("no upload usage");
  return {
    limit: upload.limit,
    used: upload.used,
    left: upload.unlimited ? null : Math.max(0, upload.limit - upload.used),
    resetsOn: res.data.data.resets_on ?? null,
    supportContact: res.data.data.support_contact ?? null,
  };
}
