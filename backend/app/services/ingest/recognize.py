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
from app.services.ingest import acik_kalem
from app.services.ingest import schemas as S
from app.services.ingest.acik_kalem import CARI_ANAHTARLARI, FATURA_NO_ANAHTARLARI, VADE_ANAHTARLARI
from app.services.ingest.dosya_sinyalleri import (
    BELIRSIZ_PARA_SUTUNU,
    BELIRSIZ_TARIH_SUTUNU,
    BELIRSIZ_TUTAR_SUTUNU,
    HUCRE_PARA_SUTUNU,
    PARA_BIRIMI_SUTUNLARI,
    metindeki_para,
    satirlari_coz,
    tutar_coz,
)
from app.services.ingest.mt940_tablo import ETIKET as MT940_ETIKET
from app.services.ingest.mt940_tablo import UZANTILAR as MT940_UZANTILARI
from app.services.ingest.mt940_tablo import mt940_oku
from app.services.ingest.pdf_kaniti import pdf_finansal_kaniti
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
_FATURA_ROLLERI: dict[str, str] = {**dict.fromkeys(FATURA_NO_ANAHTARLARI, "fatura no"), **dict.fromkeys(CARI_ANAHTARLARI, "cari"),
                                   **dict.fromkeys(VADE_ANAHTARLARI, "vade")}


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
    # The file itself cannot be read (damaged, wrong kind of file, empty): asking "which type is it?" is pointless, it is refused.
    okunamaz: bool = False
    tablo: Tablo | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "durum": self.durum, "tur": self.tur, "alan": self.alan, "etiket": self.etiket,
            "adaylar": [a.to_dict() for a in self.adaylar], "satir_sayisi": self.satir_sayisi,
            "sayfa": self.sayfa, "ozet": self.ozet,
            "sutunlar": self.tablo.basliklar if self.tablo else [],
        }


# Fields whose column is CHOSEN among several that carry the field's name (not simply the first): the date and the description.
_SECILEN_ALANLAR = ("tarih", "açıklama")
_ZAYIF: dict[str, frozenset[str]] = {ad: frozenset(anahtar(e) for e in es) for ad, es in S.ZAYIF_ESLER.items()}


def _alan_sutunu(tur: str, basliklar: list[str], ad: str) -> int | None:
    """The index of the header that plays field `ad` (`tarih` / `açıklama`), or None: no column for it, or several that look equally
    like it. The movement's own date outranks a value date ("Valör"), wherever the columns stand. A statement's uncertain names
    (`schemas.ZAYIF_ESLER`) count only when no other column has the field, and two of them are not chosen between: None."""
    esler = _ESLER[tur]
    adaylar = [i for i, h in enumerate(basliklar) if h and esler.get(anahtar(h)) == ad]
    zayif = _ZAYIF.get(ad, frozenset()) if tur == S.BANKA_EKSTRESI else frozenset()
    guclu = [i for i in adaylar if anahtar(basliklar[i]) not in zayif and not (ad == "tarih" and "valor" in anahtar(basliklar[i]))]
    if guclu:
        return guclu[0]
    belirsiz = [i for i in adaylar if anahtar(basliklar[i]) in zayif]
    if belirsiz:
        return belirsiz[0] if len(belirsiz) == 1 else None
    return adaylar[0] if adaylar else None


def _eslestir(sema: S.Sema, basliklar: list[str]) -> Aday:
    esler = _ESLER[sema.tur]
    eslesen: dict[str, str] = {}
    for h in basliklar:
        ad = esler.get(anahtar(h)) if h else None
        if ad and ad not in eslesen:
            eslesen[ad] = h
    for ad in _SECILEN_ALANLAR:
        if ad in eslesen:
            i = _alan_sutunu(sema.tur, basliklar, ad)
            if i is None:
                del eslesen[ad]
            else:
                eslesen[ad] = basliklar[i]
    eksik = [a.ad for a in sema.alanlar if a.zorunlu and a.ad not in eslesen]
    if sema.en_az_biri and not any(a in eslesen for a in sema.en_az_biri):
        eksik.append(" / ".join(sema.en_az_biri))
    return Aday(sema.tur, sema.alan, sema.etiket, eslesen, eksik, len(eslesen))


_KDV_SUTUNLARI = frozenset({"matrah", "kdv", "kdv tutari", "kdv hari\u00e7", "kdv haric tutar"})
# What to do instead, said once: a pre-accounting list is not read, the statement and the e-documents are.
_BASKA_YOL = ("Banka ekstresini bankanızın internet şubesinden Excel (.xlsx) ya da CSV olarak, faturaları e-Fatura XML "
              "ya da PDF olarak yükleyin.")
# A voucher / journal listing has these columns and a trial balance never does: one row per posting, not per account.
_FIS_SUTUNLARI = frozenset({"fis no", "fis numarasi", "fis tarihi", "fis turu", "yevmiye no", "yevmiye madde no", "madde no"})
_FIS_ILETISI = ("Bu dosya bir muhasebe fişi / yevmiye dökümü gibi görünüyor (satır başına bir kayıt, Fiş No ya da Fiş Tarihi "
                "sütunu var); mizan değildir, çünkü mizan hesap başına tek satırdır. Okunmadı. Mizanı Hesap Kodu, Hesap Adı, "
                "Borç, Alacak, Borç Bakiye, Alacak Bakiye sütunlarıyla yükleyin. " + _BASKA_YOL)

# The kinds of table a company owner uploads, and the only ones a refusal talks about: nobody is told about a type they never heard of.
_MALI_TURLER = (S.BANKA_EKSTRESI, S.ACIK_KALEM, S.MIZAN)
# The columns that only an invoice list has: two of them make a file an invoice list, whatever else it resembles.
_FATURA_ISARETLERI = frozenset({"cari", "vade", "fatura no"})
_GOSTERILEN_ADLAR = {
    "tarih": "Tarih", "açıklama": "Açıklama", "cari": "Cari (Unvan / Firma / Müşteri / Tedarikçi)", "vade": "Vade (Vade Tarihi)",
    "fatura no": "Fatura No (Belge No / Evrak No)", "hesap kodu": "Hesap Kodu",
}
_TUTAR_ADLARI = {
    S.BANKA_EKSTRESI: "Tutar (ya da Borç ve Alacak)",
    S.ACIK_KALEM: "Tutar (ya da Kalan, ya da Borç ve Alacak); alacak mı borç mu olduğunu Tür sütunu ya da ayrı Borç / Alacak sütunları söyler",
    S.MIZAN: "Borç ve Alacak (ya da Borç Bakiye ve Alacak Bakiye)",
}
_MAX_GORULEN_BASLIK = 15


def _gosterilen(ad: str, tur: str) -> str:
    return _TUTAR_ADLARI[tur] if " / " in ad else _GOSTERILEN_ADLAR.get(ad, ad.capitalize())


def _tur_satiri(a: Aday) -> str:
    """One supported type: the columns it needs, and which of them this file does not have."""
    sema = S.SEMA_BY_TUR[a.tur]
    gerek = [_gosterilen(f.ad, a.tur) for f in sema.alanlar if f.zorunlu]
    if sema.en_az_biri:
        gerek.append(_TUTAR_ADLARI[a.tur])
    eksik = [_gosterilen(e, a.tur).split(";")[0] for e in a.eksik]
    return f"{a.etiket}: {', '.join(gerek)}." + (f" Bu dosyada olmayan: {', '.join(eksik)}." if eksik else "")


DOSYA_BOS_METNI = "Dosya boş: içinde okunacak bir satır yok."
OKUNAMAYAN_DOSYA_METNI = "Bu dosya okunamadı: içinde okunabilen bir tablo ya da metin yok."
# Bu iki söz dosyanın kendisinin okunamadığını söyler: ona "hangi tür?" diye sormanın anlamı yok, dosya reddedilir.
OKUNAMAYAN_DOSYA_SOZLERI = frozenset({DOSYA_BOS_METNI, OKUNAMAYAN_DOSYA_METNI})


DUZ_YAZI_METNI = "Bu dosyanın türünü anlayamadım: düz yazı gibi görünüyor, içinde sütunlu bir tablo yok. " + _BASKA_YOL


def gorulen_basliklar(basliklar: list[str]) -> str:
    """The header cells of the file as the person wrote them (never more than a screenful, each cut short)."""
    dolu = [t[:40] for t in ("".join(c for c in h.strip() if c.isprintable()) for h in basliklar if h and h.strip()) if t]
    return ", ".join(dolu[:_MAX_GORULEN_BASLIK]) + (" ..." if len(dolu) > _MAX_GORULEN_BASLIK else "") if dolu else "(başlık satırı bulunamadı)"


_KISA_TUTAR = {S.BANKA_EKSTRESI: "Tutar (ya da Borç ve Alacak)", S.ACIK_KALEM: "Tutar (ya da Kalan)", S.MIZAN: "Borç ve Alacak"}


def _kisa_tur_satiri(a: Aday) -> str:
    """One supported type, short: only the column names a person must write (no synonyms, no list of what is missing)."""
    sema = S.SEMA_BY_TUR[a.tur]
    gerek = [f.ad.split(" / ")[0].title() for f in sema.alanlar if f.zorunlu]
    if sema.en_az_biri:
        gerek.append(_KISA_TUTAR[a.tur])
    return f"{a.etiket}: {', '.join(gerek)}."


def anlayamadim_metni(basliklar: list[str], adaylar: list[Aday]) -> str:
    """The refusal when no supported type fits, or two do: what the file has, and what each supported type needs."""
    mali = sorted((a for a in adaylar if a.tur in _MALI_TURLER), key=lambda a: _MALI_TURLER.index(a.tur))
    if max((len(a.eslesen) for a in mali), default=0) < 2:
        # Hardly anything (at most one column, usually a date) looks like a supported table: the per-type "what is missing" would only repeat the whole
        # list, so the refusal is the headers seen and the few names to write.
        return ("Bu dosyanın türünü anlayamadım. Dosyada gördüğüm başlıklar: " + gorulen_basliklar(basliklar) + ". "
                "Okuyabildiğim dosyalar ve gerektirdikleri başlıklar: " + " ".join(_kisa_tur_satiri(a) for a in mali)
                + " Matrah / KDV dökümü gibi ön muhasebe listeleri bu sürümde okunmaz. "
                "Başlıkları bu adlarla yazıp dosyayı yeniden yükleyin. " + _BASKA_YOL)
    return ("Bu dosyanın türünü anlayamadım. Dosyada gördüğüm başlıklar: " + gorulen_basliklar(basliklar) + ". "
            "Okuyabildiğim dosyalar ve gerektirdikleri başlıklar: " + " ".join(_tur_satiri(a) for a in mali)
            + " Fatura ya da ön muhasebe listesiyse (matrah / KDV dökümü gibi) bu sürüm okumaz; yalnızca kalan tutarı olan açık "
            "fatura listesi okunur: tutar sütununu 'Tutar', 'Kalan' ya da 'Borç' ve 'Alacak' adıyla yazın. "
            "Başlıkları bu adlardan biriyle yazıp dosyayı yeniden yükleyin. " + _BASKA_YOL)


def _mali_kural(uyan: list[Aday], adaylar: list[Aday], basliklar: list[str]) -> list[Aday]:
    """Weak evidence is not evidence. An invoice list is not a statement; and a file that has two of an invoice list's own
    columns (cari, vade, fatura no) is never filed under an unrelated kind (a "Hizmet" and a "Tutar" column do not make an
    invoice list a cloud bill): it is an invoice list, a statement, or nothing the reader knows."""
    if any(a.tur == S.ACIK_KALEM for a in uyan):
        uyan = [a for a in uyan if a.tur != S.BANKA_EKSTRESI]
    if _KDV_SUTUNLARI & {anahtar(h) for h in basliklar if h}:
        # An invoice register (net amount and VAT per rate) is not an open-item list: it says what was invoiced, not what is still open.
        uyan = [a for a in uyan if a.tur != S.ACIK_KALEM]
    acik = next(a for a in adaylar if a.tur == S.ACIK_KALEM)
    if len(_FATURA_ISARETLERI & set(acik.eslesen)) >= 2:
        uyan = [a for a in uyan if a.tur in _MALI_TURLER]
    return uyan


def tabloyu_tani(tablo: Tablo) -> Tanima:
    adaylar = [_eslestir(s, tablo.basliklar) for s in S.SEMALAR]
    n = len(tablo.satirlar) - len(tablo.toplam_satirlari)
    uyan = _mali_kural(sorted((a for a in adaylar if not a.eksik), key=lambda a: -a.aciklanan), adaylar, tablo.basliklar)
    if not uyan:
        yakin = sorted((a for a in adaylar if a.tur in _MALI_TURLER), key=lambda a: (len(a.eksik), -a.aciklanan))[:2]
        return Tanima(TANINMADI, adaylar=yakin, satir_sayisi=n, sayfa=tablo.sayfa, tablo=tablo,
                      ozet=anlayamadim_metni(tablo.basliklar, adaylar))
    en_iyi = uyan[0]
    if en_iyi.tur == S.MIZAN and _FIS_SUTUNLARI & {anahtar(h) for h in tablo.basliklar if h}:
        return Tanima(TANINMADI, adaylar=[en_iyi], satir_sayisi=n, sayfa=tablo.sayfa, tablo=tablo, ozet=_FIS_ILETISI)
    esit = [a for a in uyan if a.aciklanan == en_iyi.aciklanan]
    if len(esit) > 1:
        return Tanima(
            BELIRSIZ, adaylar=esit, satir_sayisi=n, sayfa=tablo.sayfa, tablo=tablo,
            ozet=("Bu dosya birden fazla türe uyuyor: " + " ya da ".join(f"'{a.etiket}'" for a in esit)
                  + ". Hangisi olduğunu seçin."),
        )
    if en_iyi.tur == S.ACIK_KALEM:  # the same count the preview and the save use: the totals row it finds is not a record
        okuma = acik_kalem.oku(tablo).tablo
        n = len(okuma.satirlar) - len(okuma.toplam_satirlari)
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
    if uzanti == "pdf" and (neden := pdf_finansal_kaniti(veri)) is not None:
        return Tanima(TANINMADI, ozet=neden, okunamaz=True)
    if uzanti in ("pdf", "xml"):
        return Tanima(KESIN, tur=FINANSAL_BELGE, alan="cfo", etiket="Finansal belge (ekstre / fatura)",
                      ozet="Finansal belge: banka ekstresi, e-Fatura ya da makbuz olarak okunacak.")
    if uzanti in ("txt", "log") and _git_log_mu(veri):
        return Tanima(KESIN, tur=GIT_LOG, alan="cto", etiket="Kod geçmişi (git log)",
                      ozet="Kod geçmişi (git log) olarak tanındı.")
    if uzanti in MT940_UZANTILARI and (okuma := mt940_oku(veri)) is not None:
        # An MT940 customer statement (SWIFT): read as a table of movements, with its balances checked (mt940_tablo).
        n = len(okuma.tablo.satirlar)
        return Tanima(KESIN, tur=S.BANKA_EKSTRESI, alan="cfo", etiket=MT940_ETIKET, satir_sayisi=n, tablo=okuma.tablo,
                      ozet=f"{MT940_ETIKET} olarak tanındı: {len(okuma.ekstreler)} ekstre, {n} hareket.")
    try:
        sayfalar = satirlari_oku(veri, uzanti)
    except OkunamayanDosya as exc:
        return Tanima(TANINMADI, ozet=str(exc), okunamaz=True)

    if not any(not bos(c) for _ad, rows in sayfalar for row in rows for c in row):
        return Tanima(TANINMADI, ozet=DOSYA_BOS_METNI, okunamaz=True)
    if uzanti != "xls" and _ikili_mi(sayfalar):      # bozuk eski .xls: aşağıdaki açıklama ("Excel (.xlsx) olarak kaydedin") daha yararlı
        return Tanima(TANINMADI, ozet=OKUNAMAYAN_DOSYA_METNI, okunamaz=True)
    sonuclar: list[Tanima] = []
    for ad, rows in sayfalar:
        tablo = tabloyu_bul(rows, BILINEN, sayfa=ad)
        if tablo is not None:
            sonuclar.append(tabloyu_tani(tablo))
    if not sonuclar and uzanti == "txt":
        # Düz yazı: başlık listesi ve her türün sütunları yazının içinden çıkarılmaz; kısa söylenir, ne yapılacağı bir cümle.
        return Tanima(TANINMADI, ozet=DUZ_YAZI_METNI)
    if not sonuclar:
        return Tanima(TANINMADI, ozet=anlayamadim_metni(_ilk_satir(sayfalar), [_eslestir(s, []) for s in S.SEMALAR]))
    fatura_sayfalari = [t for t in sonuclar if t.durum == KESIN and t.tur == S.ACIK_KALEM]
    if len(fatura_sayfalari) > 1:
        return Tanima(TANINMADI, adaylar=[], sayfa=None, ozet=(
            f"Bu çalışma kitabında {len(fatura_sayfalari)} sayfa açık fatura listesi: "
            + ", ".join(f"'{t.sayfa}'" for t in fatura_sayfalari)
            + ". Her yüklemede tek liste okunur; hangi sayfanın okunacağını ben seçmiyorum. Listeleri tek sayfada birleştirip "
              "ya da sayfaları ayrı dosyalar olarak yükleyin."))
    sira = {KESIN: 0, BELIRSIZ: 1, TANINMADI: 2}
    # A workbook: the sheet that is most clearly something, then the one with the most rows.
    return sorted(sonuclar, key=lambda t: (sira[t.durum], -t.satir_sayisi))[0]


def _ikili_mi(sayfalar: list[tuple[str | None, list[list[Any]]]]) -> bool:
    """A file whose cells are mostly control characters or replacement marks is a program or an image under a table's name:
    nothing of it is shown back (`gorulen_basliklar` would print its bytes as "headers")."""
    metin = "".join(str(c) for _ad, rows in sayfalar[:1] for row in rows[:40] for c in row if isinstance(c, str))[:4000]
    if not metin:
        return False
    kotu = sum(1 for ch in metin if ch == "\ufffd" or (not ch.isprintable() and ch not in "\t\n\r"))
    return kotu / len(metin) > 0.02


def _ilk_satir(sayfalar: list[tuple[str | None, list[list[Any]]]]) -> list[str]:
    """The first row with anything in it, within the first rows of the first sheet that has one: what a person calls "the headers"."""
    for _ad, rows in sayfalar:
        for row in rows[:25]:
            if dolu := [str(c) for c in row if not bos(c)]:
                return dolu
    return []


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


def standart_csv(tablo: Tablo, tur: str) -> tuple[str, dict[str, str]]:
    """The table as the domain parser reads it: its column names, plain numbers, ISO dates.

    Columns the schema does not know are kept under their own names, so nothing
    the person uploaded is dropped. Returns the CSV and the column mapping used.
    """
    sema = S.SEMA_BY_TUR[tur]
    esler = _ESLER[tur]
    alan_by_ad = {a.ad: a for a in sema.alanlar}
    cikis: list[tuple[int, str, S.Alan | None, int]] = []
    kullanilan: set[str] = set()
    eslesme: dict[str, str] = {}
    # A value date ("Valör") is an alias of the date column, but it is not the movement's date: when the file also
    # has an own transaction-date column, that one is the date, wherever the columns stand. Two columns that look equally like
    # the date (or the description) are not chosen between: neither is read as it (`_alan_sutunu`).
    secilen = {ad: _alan_sutunu(tur, tablo.basliklar, ad) for ad in _SECILEN_ALANLAR}
    for i, h in enumerate(tablo.basliklar):
        ad = esler.get(anahtar(h)) if h else None
        if ad in secilen and secilen[ad] != i:
            ad = None
        if ad and ad not in kullanilan:
            kullanilan.add(ad)
            eslesme[ad] = h
            # A statement's debit/credit columns keep the file's own words: "Giden" and "Çıkış" name the
            # movement, "Borç" and "Alacak" name a book, and the direction resolver must tell them apart.
            shown = h if tur == S.BANKA_EKSTRESI and ad in ("borç", "alacak") else ad
            # The currency written in an amount or balance column's NAME ("Tutar (USD)", "Bakiye EUR") is evidence the
            # canonical name would drop: it stays in the name, so the rewritten file says what the original said.
            if tur == S.BANKA_EKSTRESI and shown == ad and alan_by_ad[ad].tur == S.SAYI and len(kodlar := metindeki_para(h)) == 1:
                shown = f"{ad} ({next(iter(kodlar))})"
            cikis.append((i, shown, alan_by_ad[ad], 12 if (tur, anahtar(h)) in _AYLIK else 1))
        elif h:
            # The three columns that open an invoice are read by the statement reader under these names, so they are
            # reported as read (and named so) here: what the preview says about a column is what the reader does with it.
            rol = _FATURA_ROLLERI.get(fold(h.strip())) if tur == S.BANKA_EKSTRESI else None
            if rol and rol not in kullanilan:
                kullanilan.add(rol)
                eslesme[rol] = h
                cikis.append((i, rol, None, 1))
            else:
                cikis.append((i, h, None, 1))

    # A statement's date and amount cells are read by the ONE routine (dosya_sinyalleri.satirlari_coz) that
    # `rows._try_parse_csv` also runs on every statement it reads; running it here makes the normalised file carry the
    # same decisions (held cells blank, their text in a hidden column), and a second pass over it changes nothing.
    if tur != S.BANKA_EKSTRESI:
        return _yaz_csv(tablo, tur, cikis, [(_duz_satir(tablo, row, cikis), [], row[len(tablo.basliklar):])
                                              for k, row in enumerate(tablo.satirlar)
                                              if k not in tablo.toplam_satirlari], []), eslesme
    satirlar: list[tuple[list[str], list[str], list[Any]]] = []
    for row in tablo.satirlar:
        vals = _duz_satir(tablo, row, cikis)
        gizli = [""] * len(GIZLI_SUTUNLAR)
        for n, (i, _, a, _carpan) in enumerate(cikis):
            if a is not None and not bos(row[i]) and not isinstance(row[i], str) and a.tur == S.SAYI:
                t = tutar_coz(row[i])          # a number cell (Excel): exact, and a third kuruş digit is marked
                if t.kurus is not None:
                    vals[n] = t.metin()
                if t.belirsiz:
                    gizli[1] = str(row[i]).strip()
            elif a is not None and not bos(row[i]) and isinstance(row[i], str) and a.tur in (S.TARIH, S.SAYI):
                vals[n] = str(row[i]).strip()      # text stays as the file wrote it: satirlari_coz reads it
        satirlar.append((vals, gizli, row[len(tablo.basliklar):]))
    adlar = [fold(ad) for _, ad, _, _ in cikis]
    if len(set(adlar)) == len(adlar):
        dicts = [{**dict(zip(adlar, v, strict=True)), **{GIZLI_SUTUNLAR[n]: g[n] for n in range(len(g)) if g[n]}}
                 for v, g, _ in satirlar]
        from app.services.ingest.rows import hareket_siniflari

        satirlari_coz(dicts, frozenset(hareket_siniflari(dicts)[2]) | tablo.toplam_satirlari)
        satirlar = [([d[ad] for ad in adlar], [d.get(c, "") for c in GIZLI_SUTUNLAR], t)
                    for d, (_, _, t) in zip(dicts, satirlar, strict=True)]
    kullanilan_gizli = [n for n in range(len(GIZLI_SUTUNLAR)) if any(s[1][n] for s in satirlar)]
    return _yaz_csv(tablo, tur, cikis, satirlar, kullanilan_gizli), eslesme


def para_sutunu_var(tablo: Tablo) -> bool:
    """Whether the table has a currency column under one of the known names (a column of currency codes under another name is
    not one: see `sayfalar._adsiz_kod_sutunu`)."""
    return any(h and anahtar(h) in _PARA_SUTUNLARI for h in tablo.basliklar)


def para_sutunu_mu(baslik: str | None) -> bool:
    """Whether this header is one of the known currency column names (such a column is read, never "kept as it is")."""
    return bool(baslik) and anahtar(str(baslik)) in _PARA_SUTUNLARI


GIZLI_SUTUNLAR = (BELIRSIZ_TARIH_SUTUNU, BELIRSIZ_TUTAR_SUTUNU, BELIRSIZ_PARA_SUTUNU, HUCRE_PARA_SUTUNU)
_PARA_SUTUNLARI = frozenset(PARA_BIRIMI_SUTUNLARI)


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
