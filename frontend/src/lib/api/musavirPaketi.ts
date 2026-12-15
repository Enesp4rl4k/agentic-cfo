import { apiClient } from "@/lib/api/client";

// Müşavir aylık paketi (backend app/api/musavir_paketi.py). Not in the generated pilot schema, so the shapes are written here.

export type PaketSayfa = {
  ad: string;
  baslik: string;
  satir_sayisi: number;
  dayanak: string;
  tarih_araligi: string;
  /** No rows: `bos_mesaj` says so in words (an empty sheet is not a sheet of zeros). */
  bos: boolean;
  bos_mesaj: string | null;
};

export type PaketEksik = {
  kategori: string;
  baslik: string;
  aciklama: string;
  sayi: number | null;
  para_birimi: string | null;
  sayfa: string | null;
  soru: string | null;
};

export type PaketOnizleme = {
  ay: string;
  olusturuldu: string;
  sirket: string;
  donem_kapali: boolean;
  sabit_cumle: string;
  sayfalar: PaketSayfa[];
  eksikler: PaketEksik[];
};

export async function getPaketOnizleme(ay: string): Promise<PaketOnizleme> {
  const res = await apiClient.get("/musavir-paketi/onizleme", { params: { ay } });
  return res.data.data as PaketOnizleme;
}

/** The workbook of the month, as the server built it; the file name is the server's own. */
export async function downloadPaket(ay: string): Promise<{ blob: Blob; fileName: string }> {
  const res = await apiClient.post("/musavir-paketi/indir", { ay }, { responseType: "blob" });
  const blob = new Blob([res.data as BlobPart], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
  return { blob, fileName: `musavir-paketi-${ay}.xlsx` };
}
