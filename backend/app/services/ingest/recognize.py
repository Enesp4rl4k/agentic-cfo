"""What is this file? Decided from its columns, and said plainly when it cannot be.

A file is a candidate for a type when it has every required column of that
type's schema. Among candidates, the one that accounts for more of the file's
columns wins. When two candidates explain the file equally well the answer is
"belirsiz" and both are offered: the person picks, nothing is guessed.

There is no confidence percentage. A recognition is `kesin` (one type clearly
fits), `belirsiz` (more than one fits equally), or `taninmadi` — with the
closest type and the columns it would still need.
"""
from __future__ import annotations

import csv
import io
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from typing import Any

from app.core.turkish import fold
from app.services.ingest import schemas as S
from app.services.ingest.dosya_sinyalleri import (
    BELIRSIZ_PARA_SUTUNU,
    BELIRSIZ_TARIH_SUTUNU,
    BELIRSIZ_TUTAR_SUTUNU,
    ondalik_ayraci,
    tarih_hucresi,
    tarih_sirasi,
    tutar_coz,
)
from app.services.ingest.table import (
    OkunamayanDosya,
    Tablo,
    anahtar,
    bos,
    satirlari_oku,
    satirlari_oku_gizli,
    sayi,
    tabloyu_bul,
    tarih,
)

KESIN = "kesin"
BELIRSIZ = "belirsiz"
TANINMADI = "taninmadi"

FINANSAL_BELGE = "finansal_belge"   # PDF / XML: bank statement or e-document, read by the CFO pipeline
GIT_LOG = "git_log"

# alias key → canonical, per schema; and every alias any schema knows
_ESLER: dict[str, dict[str, str]] = {
    s.tur: {anahtar(e): a.ad for a in s.alanlar for e in a.esler} for s in S.SEMALAR
}
BILINEN: set[str] = {k for m in _ESLER.values() for k in m}
# (type, header key) → the column is monthly and is written as a year
_AYLIK: set[tuple[str, str]] = {(s.tur, anahtar(e)) for s in S.SEMALAR for a in s.alanlar for e in a.aylik}
_KATEGORI: dict[str, str] = {fold(tr): en for tr, en in S.KATEGORI_DEGERLERI.items()}


@dataclass
class Aday:
    tur: str
    alan: str
    etiket: str
    eslesen: dict[str, str]          # canonical column → the file's header
    eksik: list[str]                 # required columns not found (for the closest miss)
    aciklanan: int                   # how many of the file's columns this type accounts for

    def to_dict(self) -> dict[str, Any]:
        return {"tur": self.tur, "alan": self.alan, "etiket": self.etiket,
                "eslesen": self.eslesen, "eksik": self.eksik}


@dataclass
class Tanima:
    durum: str                                   # kesin | belirsiz | taninmadi
    tur: str | None = None
    alan: str | None = None
    etiket: str | None = None
    adaylar: list[Aday] = field(default_factory=list)
    satir_sayisi: int = 0
    sayfa: str | None = None
    ozet: str = ""
    tablo: Tablo | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "durum": self.durum, "tur": self.tur, "alan": self.alan, "etiket": self.etiket,
            "adaylar": [a.to_dict() for a in self.adaylar], "satir_sayisi": self.satir_sayisi,
            "sayfa": self.sayfa, "ozet": self.ozet,
            "sutunlar": self.tablo.basliklar if self.tablo else [],
        }


def _eslestir(sema: S.Sema, basliklar: list[str]) -> Aday:
    esler = _ESLER[sema.tur]
    eslesen: dict[str, str] = {}
    for h in basliklar:
        ad = esler.get(anahtar(h)) if h else None
        if ad and ad not in eslesen:
            eslesen[ad] = h
    eksik = [a.ad for a in sema.alanlar if a.zorunlu and a.ad not in eslesen]
    if sema.en_az_biri and not any(a in eslesen for a in sema.en_az_biri):
        eksik.append(" / ".join(sema.en_az_biri))
    return Aday(sema.tur, sema.alan, sema.etiket, eslesen, eksik, len(eslesen))


def tabloyu_tani(tablo: Tablo) -> Tanima:
    adaylar = [_eslestir(s, tablo.basliklar) for s in S.SEMALAR]
    uyan = sorted((a for a in adaylar if not a.eksik), key=lambda a: -a.aciklanan)
    n = len(tablo.satirlar) - len(tablo.toplam_satirlari)
    if not uyan:
        yakin = sorted(adaylar, key=lambda a: (len(a.eksik), -a.aciklanan))[:2]
        en = yakin[0]
        return Tanima(
            TANINMADI, adaylar=yakin, satir_sayisi=n, sayfa=tablo.sayfa, tablo=tablo,
            ozet=(f"Dosya tanınamadı. En yakın tür '{en.etiket}', ama şu sütunlar bulunamadı: "
                  f"{', '.join(en.eksik)}. Sütun adlarını kontrol edin ya da türü kendiniz seçin."),
        )
    en_iyi = uyan[0]
    esit = [a for a in uyan if a.aciklanan == en_iyi.aciklanan]
    if len(esit) > 1:
        return Tanima(
            BELIRSIZ, adaylar=esit, satir_sayisi=n, sayfa=tablo.sayfa, tablo=tablo,
            ozet=("Bu dosya birden fazla türe uyuyor: " + " ya da ".join(f"'{a.etiket}'" for a in esit)
                  + ". Hangisi olduğunu seçin."),
        )
    ozet = f"{en_iyi.etiket} olarak tanındı: {n} kayıt, {len(en_iyi.eslesen)} sütun eşleşti."
    aylik = [h for h in en_iyi.eslesen.values() if (en_iyi.tur, anahtar(h)) in _AYLIK]
    if aylik:
        ozet += (f" '{', '.join(aylik)}' aylık tutar olarak okundu ve yıllığa çevrildi (×12); "
                 "tutarlar yıllıksa başlığa 'Yıllık' ekleyin.")
    return Tanima(
        KESIN, tur=en_iyi.tur, alan=en_iyi.alan, etiket=en_iyi.etiket, adaylar=uyan[:3],
        satir_sayisi=n, sayfa=tablo.sayfa, tablo=tablo, ozet=ozet,
    )


def _git_log_mu(veri: bytes) -> bool:
    bas = veri[:4000].decode("utf-8", errors="ignore")
    return bas.lstrip().startswith("commit ") and "\nAuthor:" in bas


# An XML namespace identifier, never fetched: it must equal the string GİB's
# documents declare, scheme included.
EDEFTER_NS = "http://www.edefter.gov.tr"  # NOSONAR — namespace URI, not a network call
_EDEFTER_ADLARI = {"defter": "e-Defter (yevmiye / kebir)", "berat": "e-Defter beratı",
                   "defterraporu": "e-Defter raporu"}


def edefter_bilgisi(veri: bytes) -> tuple[str, str] | None:
    """(root element, entriesType) of an e-Defter document — or None.

    Decided by the root element's namespace, never by a word in the text.
    """
    from app.core.xml_safety import UnsafeXMLError, parse_xml

    try:
        kok = parse_xml(veri)
    except (UnsafeXMLError, ET.ParseError, ValueError):  # not XML / unsafe XML: not an e-Defter; a bug propagates
        return None
    if not kok.tag.startswith("{" + EDEFTER_NS + "}"):
        return None
    tur = (kok.findtext(".//{http://www.xbrl.org/int/gl/cor/2006-10-25}documentInfo/"  # NOSONAR
                        "{http://www.xbrl.org/int/gl/cor/2006-10-25}entriesType") or "").strip()  # NOSONAR
    return kok.tag.split("}", 1)[1], tur


def edefter_turu(veri: bytes) -> str | None:
    """A readable name for an e-Defter document, or None when it is not one."""
    bilgi = edefter_bilgisi(veri)
    if bilgi is None:
        return None
    kok, tur = bilgi
    if kok == "defter":
        return {"journal": "e-Defter yevmiye defteri", "ledger": "e-Defter büyük defteri (kebir)",
                "assets": "e-Defter envanter defteri"}.get(tur, "e-Defter (yevmiye / kebir)")
    return _EDEFTER_ADLARI.get(kok, "e-Defter belgesi")


def edefter_ret_nedeni(veri: bytes) -> str | None:
    """Why an e-Defter document cannot be read — or None when it can (a journal)
    or is not an e-Defter at all."""
    bilgi = edefter_bilgisi(veri)
    if bilgi is None:
        return None
    kok, tur = bilgi
    if kok == "defter" and tur == "journal":
        return None
    yukle = "Aynı döneme ait yevmiye defterini (dosya adında -Y- olan) yükleyin."
    if kok == "defter" and tur == "ledger":
        return ("Bu büyük defter (kebir): yevmiyedeki kayıtları hesap sırasıyla taşır, ikisini "
                "birden okumak her kaydı iki kez sayardı. " + yukle)
    if kok == "defter" and tur == "assets":
        return "Bu envanter defteri: dönem sonu bakiyelerini taşır, gelir tablosu üretmez. " + yukle
    if kok == "berat":
        return "Bu bir e-Defter beratı: defterin kendisini değil onayını taşır. " + yukle
    return f"Bu bir {edefter_turu(veri)}; gelir tablosu için okunmaz. " + yukle


def tani(veri: bytes, dosya_adi: str) -> Tanima:
    """Recognise a file from its bytes and name."""
    uzanti = dosya_adi.rsplit(".", 1)[-1].lower() if "." in dosya_adi else ""
    if uzanti == "xml" and edefter_turu(veri) == "e-Defter yevmiye defteri":
        return Tanima(KESIN, tur=FINANSAL_BELGE, alan="cfo", etiket="e-Defter yevmiye defteri",
                      ozet="Yevmiye defteri: gelir tablosu tahakkuk esasıyla okunacak.")
    if uzanti in ("pdf", "xml"):
        return Tanima(KESIN, tur=FINANSAL_BELGE, alan="cfo", etiket="Finansal belge (ekstre / fatura)",
                      ozet="Finansal belge: banka ekstresi, e-Fatura ya da makbuz olarak okunacak.")
    if uzanti in ("txt", "log") and _git_log_mu(veri):
        return Tanima(KESIN, tur=GIT_LOG, alan="cto", etiket="Kod geçmişi (git log)",
                      ozet="Kod geçmişi (git log) olarak tanındı.")
    try:
        sayfalar = satirlari_oku(veri, uzanti)
    except OkunamayanDosya as exc:
        return Tanima(TANINMADI, ozet=str(exc))

    sonuclar: list[Tanima] = []
    for ad, rows in sayfalar:
        tablo = tabloyu_bul(rows, BILINEN, sayfa=ad)
        if tablo is not None:
            sonuclar.append(tabloyu_tani(tablo))
    if not sonuclar:
        return Tanima(TANINMADI, ozet=(
            "Dosyada tanıdık bir sütun başlığı bulunamadı. İlk satırlarda 'Tarih', 'Açıklama', "
            "'Ad Soyad', 'Kampanya' gibi başlıkların olduğu bir liste yükleyin."))
    sira = {KESIN: 0, BELIRSIZ: 1, TANINMADI: 2}
    # A workbook: the sheet that is most clearly something, then the one with the most rows.
    return sorted(sonuclar, key=lambda t: (sira[t.durum], -t.satir_sayisi))[0]


def tabloyu_sec(veri: bytes, dosya_adi: str, tur: str) -> Tablo | None:
    """The table in the file for a type the person chose (or recognition settled)."""
    uzanti = dosya_adi.rsplit(".", 1)[-1].lower() if "." in dosya_adi else ""
    sema = S.SEMA_BY_TUR.get(tur)
    if sema is None:
        return None
    bilinen = set(_ESLER[tur])
    best: Tablo | None = None
    for ad, rows in satirlari_oku(veri, uzanti):
        t = tabloyu_bul(rows, bilinen, sayfa=ad)
        if t and (best is None or _eslestir(sema, t.basliklar).aciklanan > _eslestir(sema, best.basliklar).aciklanan):
            best = t
    return best


def tablolari_sec(veri: bytes, dosya_adi: str, tur: str) -> list[Tablo]:
    """EVERY sheet's table that is complete for the chosen type (a workbook of monthly sheets is one statement per
    sheet); when none is complete, the one closest table (`tabloyu_sec`) so a partial table is still shown and held.

    `tabloyu_sec` alone returned the best sheet and the other sheets' rows were never read, never counted, never
    mentioned: a workbook with a sheet per month booked one month.
    """
    uzanti = dosya_adi.rsplit(".", 1)[-1].lower() if "." in dosya_adi else ""
    sema = S.SEMA_BY_TUR.get(tur)
    if sema is None:
        return []
    bilinen = set(_ESLER[tur])
    tam: list[Tablo] = []
    gizli: list[str] = []
    for ad, rows, gizli_mi in satirlari_oku_gizli(veri, uzanti):
        if gizli_mi:
            gizli.append(str(ad))      # a hidden sheet is not read by default; the caller says so
            continue
        t = tabloyu_bul(rows, bilinen, sayfa=ad)
        if t is not None and t.satirlar and not _eslestir(sema, t.basliklar).eksik:
            tam.append(t)
    if tam:
        return [replace(t, gizli_sayfalar=tuple(gizli)) for t in tam]
    en_iyi = tabloyu_sec(veri, dosya_adi, tur)
    return [en_iyi] if en_iyi is not None else []


# ── Normalisation ───────────────────────────────────────────────────────────

def _deger(alan: S.Alan, v: Any, carpan: int = 1) -> Any:
    if bos(v):
        return ""
    if alan.tur == S.SAYI:
        n = sayi(v)
        if n is None:
            return str(v).strip()
        n *= carpan
        return int(n) if n.is_integer() and abs(n) < 1e15 else round(n, 6)
    if alan.tur == S.TARIH:
        return tarih(v) or str(v).strip()
    if alan.tur == S.KATEGORI:
        k = str(v).strip().lower()
        return _KATEGORI.get(fold(k), k)
    if alan.tur == S.EVET_HAYIR:
        k = str(v).strip().lower()
        return "yes" if k in S.EVET else "no" if k in S.HAYIR else k
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def standart_csv(tablo: Tablo, tur: str, ek_tarihler: list[Any] | None = None) -> tuple[str, dict[str, str]]:
    """The table as the domain parser reads it: its column names, plain numbers, ISO dates.

    Columns the schema does not know are kept under their own names, so nothing
    the person uploaded is dropped. Returns the CSV and the column mapping used.

    `ek_tarihler`: date cells of the other sheets of the same file: more evidence for the day/month order.
    """
    sema = S.SEMA_BY_TUR[tur]
    esler = _ESLER[tur]
    alan_by_ad = {a.ad: a for a in sema.alanlar}
    cikis: list[tuple[int, str, S.Alan | None, int]] = []
    kullanilan: set[str] = set()
    eslesme: dict[str, str] = {}
    # A value date ("Valör") is an alias of the date column, but it is not the movement's date: when the file also
    # has an own transaction-date column, that one is the date, wherever the columns stand.
    tarih_basliklari = [i for i, h in enumerate(tablo.basliklar) if h and esler.get(anahtar(h)) == "tarih"]
    tercih = next((i for i in tarih_basliklari if "valor" not in anahtar(tablo.basliklar[i])), None)
    for i, h in enumerate(tablo.basliklar):
        ad = esler.get(anahtar(h)) if h else None
        if ad == "tarih" and tercih is not None and i != tercih:
            ad = None
        if ad and ad not in kullanilan:
            kullanilan.add(ad)
            eslesme[ad] = h
            # A statement's debit/credit columns keep the file's own words: "Giden" and "Çıkış" name the
            # movement, "Borç" and "Alacak" name a book, and the direction resolver must tell them apart.
            shown = h if tur == S.BANKA_EKSTRESI and ad in ("borç", "alacak") else ad
            cikis.append((i, shown, alan_by_ad[ad], 12 if (tur, anahtar(h)) in _AYLIK else 1))
        elif h:
            cikis.append((i, h, None, 1))

    # A statement's cells are judged against the FILE (app.services.ingest.dosya_sinyalleri): a date such as
    # 02/03/2026 is read in the order another date of the file proves, else the row is held; an amount is read with
    # the file's own decimal separator and held when it cannot be read one way. The held cell's own text travels in
    # a hidden column that exists only in a file that needs it.
    if tur != S.BANKA_EKSTRESI:
        return _yaz_csv(tablo, tur, cikis, [(_duz_satir(tablo, row, cikis), [], row[len(tablo.basliklar):])
                                              for k, row in enumerate(tablo.satirlar)
                                              if k not in tablo.toplam_satirlari], []), eslesme
    sira = tarih_sirasi(
        [r[i] for r in tablo.satirlar for i in tarih_basliklari if i < len(r)] + list(ek_tarihler or []), tablo.donem_metni,
    )
    onceki = {h: i for i, h in enumerate(tablo.basliklar) if h in GIZLI_SUTUNLAR}
    sayi_i = [i for i, _, al, _ in cikis if al is not None and al.tur == S.SAYI]
    ondalik = ondalik_ayraci([r[i] for r in tablo.satirlar for i in sayi_i if i < len(r)])
    para_i = next((i for i, h in enumerate(tablo.basliklar) if h and anahtar(h) in _PARA_SUTUNLARI), None)
    satirlar: list[tuple[list[str], list[str], list[Any]]] = []
    for row in tablo.satirlar:
        vals = _duz_satir(tablo, row, cikis)
        # A file this reader wrote before (ekle._finansal_ekle normalises, then the analysis reads it again) already
        # carries the held cells' text in its hidden columns: they are kept, not shadowed by a second column.
        gizli = [str(row[onceki[ad]]).strip() if ad in onceki and onceki[ad] < len(row) and not bos(row[onceki[ad]]) else ""
                 for ad in GIZLI_SUTUNLAR]
        satir_para = _para_kodu(row[para_i]) if para_i is not None and para_i < len(row) else None
        for n, (i, _, a, _carpan) in enumerate(cikis):
            if a is None or bos(row[i]):
                continue
            if a.tur == S.TARIH and a.ad == "tarih":
                iso, ham = tarih_hucresi(row[i], sira)
                if ham is not None:
                    vals[n], gizli[0] = "", ham
                elif iso is not None:
                    vals[n] = iso
                else:
                    vals[n] = str(row[i]).strip()      # unreadable stays as written: the row waits with it
            elif a.tur == S.SAYI:
                t = tutar_coz(row[i], ondalik)
                if isinstance(row[i], str) and t.kurus is not None:
                    vals[n] = t.metin()                 # exact decimal, read with the file's own separator
                if t.belirsiz:
                    gizli[1] = gizli[1] or str(row[i]).strip()
                if t.para and satir_para and t.para != satir_para:
                    gizli[2] = gizli[2] or f"{str(row[para_i]).strip()} / {str(row[i]).strip()}"   # type: ignore[index]
        satirlar.append((vals, gizli, row[len(tablo.basliklar):]))
    kullanilan_gizli = [n for n, ad in enumerate(GIZLI_SUTUNLAR) if ad not in onceki and any(s[1][n] for s in satirlar)]
    return _yaz_csv(tablo, tur, cikis, satirlar, kullanilan_gizli), eslesme


def tarih_hucreleri(tablo: Tablo, tur: str) -> list[Any]:
    """The cells of every date-named column of a table (the value date too): evidence for the day/month order."""
    esler = _ESLER[tur]
    kolonlar = [i for i, h in enumerate(tablo.basliklar) if h and esler.get(anahtar(h)) == "tarih"]
    return [r[i] for r in tablo.satirlar for i in kolonlar if i < len(r)]


def para_sutunu_var(tablo: Tablo) -> bool:
    return any(h and anahtar(h) in _PARA_SUTUNLARI for h in tablo.basliklar)


GIZLI_SUTUNLAR = (BELIRSIZ_TARIH_SUTUNU, BELIRSIZ_TUTAR_SUTUNU, BELIRSIZ_PARA_SUTUNU)
_PARA_SUTUNLARI = frozenset({"para birimi", "doviz", "doviz cinsi", "pb", "currency"})


def _para_kodu(v: Any) -> str | None:
    """A currency cell as an ISO code ("TL" -> TRY), None when empty or not a currency this reader knows."""
    code = str(v or "").strip().upper()
    code = {"TL": "TRY", "TRL": "TRY", "₺": "TRY", "$": "USD", "€": "EUR", "£": "GBP"}.get(code, code)
    return code if len(code) == 3 and code.isalpha() else None


def _duz_satir(tablo: Tablo, row: list[Any], cikis: list[tuple[int, str, S.Alan | None, int]]) -> list[str]:
    return [(_deger(a, row[i], carpan) if a else ("" if bos(row[i]) else str(row[i]).strip()))
            for i, _, a, carpan in cikis]


def _yaz_csv(tablo: Tablo, tur: str, cikis: list[tuple[int, str, S.Alan | None, int]],
             satirlar: list[Any], kullanilan_gizli: list[int]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([ad for _, ad, _, _ in cikis] + [GIZLI_SUTUNLAR[n] for n in kullanilan_gizli])
    for vals, gizli, tasan in satirlar:
        # Cells beyond the header travel on: the statement reader sees a row wider than its header and holds it.
        w.writerow(vals + [gizli[n] for n in kullanilan_gizli] + [str(c).strip() for c in tasan if not bos(c)])
    return out.getvalue()
