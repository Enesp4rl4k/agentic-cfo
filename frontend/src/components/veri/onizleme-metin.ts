import type { MessageTree } from "@/lib/i18n/messages/en";
import type { OnizlemeBicim, OnizlemeMutabakat, OnizlemeUyari, SutunKarari } from "@/lib/api/veri";

/**
 * The sentences of the bank-statement preview that are built from several fields of the answer. The server sends codes,
 * counts and line numbers; the words are the messages' (`baglan.onizleme`). A code this version does not know is said as
 * an unknown one: it is never dropped and never shown as a raw code on its own.
 */

export type OnizlemeMetinleri = MessageTree["baglan"]["onizleme"];

export function doldur(sablon: string, degerler: Record<string, string | number | null | undefined>): string {
  return sablon.replace(/\{(\w+)\}/g, (_, k: string) => String(degerler[k] ?? ""));
}

/** " (satır 7, 9)"; when the server listed fewer lines than rows it says so (" ... ve diğerleri"); "" without lines. */
export function satirEki(o: OnizlemeMetinleri, satirlar: number[] | undefined, toplam: number): string {
  if (!satirlar?.length) return "";
  const lines = satirlar.join(", ");
  return doldur(toplam > satirlar.length ? o.recon.linesMore : o.linesSuffix, { lines });
}

/** "Bakiye kontrolü hesaplanamadı: 1 satır okunamadı (satır 10)" when the answer names the rows; else the reason alone. */
export function hesaplanamadiMetni(m: OnizlemeMutabakat, o: OnizlemeMetinleri): string {
  const r = o.recon;
  if (m.bekleyen_satir) {
    const lines = satirEki(o, m.satirlar, m.bekleyen_satir - (m.kalan_satir ?? 0));
    return doldur(r.yanitBekliyor, { count: m.bekleyen_satir, lines });
  }
  const sayi = m.belirsiz_satir ?? m.okunamayan ?? 0;
  if (sayi > 0) {
    const bilinen = sayi - (m.kalan_satir ?? 0);
    const sablon = m.belirsiz_satir === undefined ? r.hesaplanamadiHareket : r.hesaplanamadiSatir;
    const yeri = (m.kalan_satir ?? 0) > 0 ? ` ${doldur(r.unknownLines, { count: m.kalan_satir })}` : "";
    return doldur(sablon, { count: sayi, lines: satirEki(o, m.satirlar, bilinen) }) + yeri;
  }
  const neden = (o.reconReasons as Record<string, string>)[m.neden ?? ""] ?? m.neden ?? "";
  return doldur(r.hesaplanamadi, { reason: neden });
}

/** The held rows the running-balance check still includes, named; null when none. */
export function bekleyenDahilMetni(b: { adet: number; satirlar: number[] } | undefined, o: OnizlemeMetinleri): string | null {
  if (!b || b.adet <= 0) return null;
  return doldur(o.recon.heldIncluded, { count: b.adet, lines: satirEki(o, b.satirlar, b.adet) });
}

const SIRALAR = { tarih_sirasi: ["gun_once", "ay_once"], ondalik_ayraci: [",", "."] } as const;

function bilinmeyenKarar(k: SutunKarari, o: OnizlemeMetinleri): string {
  return doldur(o.columnDecisions.unknown, { column: k.sutun, code: k.karar });
}

/** The lines of the held cells, as the server names them; without the field (an older server) the count is said alone. */
function azinlikSatirlari(k: SutunKarari, o: OnizlemeMetinleri): string {
  return satirEki(o, k.satirlar, k.azinlik);
}

function cogunluk(k: SutunKarari, o: OnizlemeMetinleri): string {
  const d = o.columnDecisions;
  const sonuc = k.sonuc ?? "";
  const toplam = Object.values(k.kanit).reduce((a, b) => a + b, 0);
  const ortak = {
    column: k.sutun, total: toplam, won: k.kanit[sonuc] ?? 0, minority: k.azinlik,
    held: k.azinlik === 1 ? d.heldOne : d.heldMany, lines: azinlikSatirlari(k, o),
  };
  if (k.karar === "tarih_sirasi") return doldur(d.dateMajority, { ...ortak, order: (d.order as Record<string, string>)[sonuc] ?? sonuc });
  return doldur(d.decimalMajority, { ...ortak, sign: (d.sign as Record<string, string>)[sonuc] ?? sonuc });
}

/** The hold reasons the preview lists (`bekleyen.sorunlar`): a conflict is said to hold rows only when rows are held for it. */
function celiskili(k: SutunKarari, o: OnizlemeMetinleri, bekleyenKodlar: readonly string[]): string {
  const d = o.columnDecisions;
  const esik = { percent: Math.round(k.esik.oran * 100), min: k.esik.en_az };
  if (k.karar === "tarih_sirasi") {
    const held = bekleyenKodlar.includes("date_ambiguous") ? d.dateHeld : d.dateNoneHeld;
    return doldur(d.dateConflict, { column: k.sutun, day: k.kanit.gun_once ?? 0, month: k.kanit.ay_once ?? 0, ...esik, held });
  }
  const held = bekleyenKodlar.includes("amount_uncertain") ? d.decimalHeld : d.decimalNoneHeld;
  return doldur(d.decimalConflict, { column: k.sutun, comma: k.kanit[","] ?? 0, dot: k.kanit["."] ?? 0, ...esik, held });
}

/** One plain sentence for one column decision. */
export function sutunKarariMetni(k: SutunKarari, o: OnizlemeMetinleri, bekleyenKodlar: readonly string[] = ["date_ambiguous", "amount_uncertain"]): string {
  const bilinen = (SIRALAR as Record<string, readonly string[]>)[k.karar];
  if (!bilinen) return bilinmeyenKarar(k, o);
  if (k.durum === "celiskili") return celiskili(k, o, bekleyenKodlar);
  if (k.durum === "cogunlukla" && k.sonuc !== null && bilinen.includes(k.sonuc)) return cogunluk(k, o);
  return bilinmeyenKarar(k, o);
}

/** A warning's sentence: its template; else the server's own text; else the generic line that names the code. */
export function uyariMetni(u: OnizlemeUyari, o: OnizlemeMetinleri): string {
  const sablon = (o.warnings as Record<string, string>)[u.kod];
  if (sablon) {
    const son = u.params?.son;
    // An ISO day is read as day.month.year in the sentence.
    const params = typeof son === "string" && /^\d{4}-\d{2}-\d{2}$/.test(son) ? { ...u.params, son: son.split("-").reverse().join(".") } : (u.params ?? {});
    return doldur(sablon, params);
  }
  return u.mesaj || doldur(o.unknownWarning, { code: u.kod });
}

/** The two column-decision warnings are told in full by the decision's own sentence, when the answer carries it. */
export function kararUyarisiMi(u: OnizlemeUyari, kararlar: SutunKarari[]): boolean {
  if (u.kod !== "sutun_karari_cogunlukla" && u.kod !== "sutun_karari_celiskili") return false;
  return kararlar.some((k) => k.sutun === u.params?.sutun && k.karar === u.params?.karar);
}

/** Stable keys for a list that may hold equal entries (two identical rows are both real): the entry, then its n-th occurrence. */
export function anahtarlar<T>(liste: T[], taban: (t: T) => string): string[] {
  const goruldu = new Map<string, number>();
  return liste.map((t) => {
    const b = taban(t);
    const n = (goruldu.get(b) ?? 0) + 1;
    goruldu.set(b, n);
    return `${b}#${n}`;
  });
}

/** The letters line of the format row: plain words for the owner, the technical encoding name only in the tooltip. Nothing when the server did not say. */
export function kodlamaParcasi(bicim: OnizlemeBicim, o: OnizlemeMetinleri): { metin: string; ipucu?: string } | null {
  if (bicim.kodlama_sorunlu === undefined) return null;
  return {
    metin: bicim.kodlama_sorunlu ? o.encodingBad : o.encodingOk,
    ipucu: bicim.kodlama ? doldur(o.encodingTitle, { value: bicim.kodlama }) : undefined,
  };
}
