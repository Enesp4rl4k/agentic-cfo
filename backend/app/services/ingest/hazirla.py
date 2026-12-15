"""A recognised bank statement, made ready for the ONE statement pipeline: what is stored, and what the preview shows.

`ekle._finansal_ekle` (the write) and `onizleme.onizle` (the preview) both call `hazirla`, so what the person is shown is
exactly what would be stored: the statement table found under the bank's title rows, one signed or debit/credit layout, ISO
dates, no totals row (and for an MT940 file, one row per movement). The file as it came is returned beside it (`kaynak`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.ingest import acik_kalem
from app.services.ingest import schemas as S
from app.services.ingest.mt940_tablo import ETIKET as MT940_ETIKET
from app.services.ingest.mt940_tablo import UZANTILAR as MT940_UZANTILARI
from app.services.ingest.mt940_tablo import Mt940Okuma, mt940_oku
from app.services.ingest.recognize import Tanima, standart_csv, tablolari_sec
from app.services.ingest.sayfalar import celiski_anmalari
from app.services.ingest.table import OkunamayanDosya, Tablo

TABLO_UZANTILARI = ("csv", "xlsx", "xls", "txt")


@dataclass
class Hazir:
    veri: bytes                                   # what the pipeline will read
    uzanti: str                                   # its extension
    kaynak: tuple[str, bytes] | None = None       # (extension, bytes) of the file as it came, when it was rewritten
    tablo: Tablo | None = None                    # the single table that was found; None: kept as it came (several sheets)
    eslesme: dict[str, str] = field(default_factory=dict)   # canonical column -> the file's own header
    mt940: Mt940Okuma | None = None
    tablolar: int = 0                             # how many statement tables the file holds (sheets of a workbook)
    sayfa_adlari: list[str] = field(default_factory=list)
    # The table the column decisions (date order, decimal separator) are read from, when it is not `tablo` itself: an open-item
    # list is rewritten as statement rows, and its date and amount cells are judged there.
    karar_tablosu: Tablo | None = None


def _uzanti(ad: str) -> str:
    return ad.rsplit(".", 1)[-1].lower() if "." in ad else ""


def _ust_satirlari(tablo: Tablo) -> str:
    """The rows above the header (the bank's title, the account, a "Para Birimi" statement) have no room in the normalised
    table, so they travel as the first lines, which the table reader reads as title rows again: everything the sheet says
    about its currency and its account is still said. What the sheet MENTIONS outside its movement rows (a footer, a dated
    note, a line between the header and the rows, a non-amount column's name, a title line cut short) is not in the
    normalised table either: its currencies travel as one more title line, so the contradiction check sees what it sees on
    the file as it came (sayfalar.celiski_anmalari)."""
    ust = "".join('"' + t[:90_000].replace('"', "") + '"' + chr(10) for t in tablo.ust_satirlar[:30])
    if anma := celiski_anmalari(tablo):
        ust += '"' + " ".join(sorted(anma)) + '"' + chr(10)
    return ust


def hazirla(veri: bytes, dosya_adi: str, tanima: Tanima) -> Hazir:
    uzanti = _uzanti(dosya_adi)
    if tanima.tur == S.ACIK_KALEM and uzanti in TABLO_UZANTILARI:
        return _acik_kalem(veri, dosya_adi, uzanti)
    if tanima.tur != S.BANKA_EKSTRESI:
        return Hazir(veri, uzanti)
    if uzanti in MT940_UZANTILARI and tanima.etiket == MT940_ETIKET and (okuma := mt940_oku(veri)) is not None:
        csv_text, eslesme = standart_csv(okuma.tablo, S.BANKA_EKSTRESI)
        return Hazir((_ust_satirlari(okuma.tablo) + csv_text).encode("utf-8"), "csv", ("mt940", veri), okuma.tablo, eslesme,
                     okuma, tablolar=1)
    if uzanti not in TABLO_UZANTILARI:
        return Hazir(veri, uzanti)
    # The statement as its parser reads it. A workbook with several statement sheets (a sheet per month) is kept as it came:
    # the analysis reads every sheet; rewriting it as one CSV would keep only one.
    tablolar = tablolari_sec(veri, dosya_adi, S.BANKA_EKSTRESI)
    if len(tablolar) != 1:
        return Hazir(veri, uzanti, tablolar=len(tablolar), sayfa_adlari=[str(t.sayfa) for t in tablolar])
    csv_text, eslesme = standart_csv(tablolar[0], S.BANKA_EKSTRESI)
    return Hazir((_ust_satirlari(tablolar[0]) + csv_text).encode("utf-8"), "csv", (uzanti, veri), tablolar[0], eslesme, tablolar=1,
                 sayfa_adlari=[str(tablolar[0].sayfa)] if tablolar[0].sayfa else [])


def _acik_kalem(veri: bytes, dosya_adi: str, uzanti: str) -> Hazir:
    """An open-item list as statement rows (`acik_kalem`): one table, read once, for the preview and for the save."""
    tablolar = tablolari_sec(veri, dosya_adi, S.ACIK_KALEM)
    if len(tablolar) != 1:
        raise OkunamayanDosya(f"Dosyada {len(tablolar)} sayfa açık kalem listesi var; her yüklemede tek liste okunur. "
                              "Listeleri tek sayfada birleştirin ya da ayrı dosyalar olarak yükleyin.")
    okuma = acik_kalem.oku(tablolar[0])
    csv_text, _ = standart_csv(okuma.tablo, S.BANKA_EKSTRESI)
    return Hazir((_ust_satirlari(tablolar[0]) + csv_text).encode("utf-8"), "csv", (uzanti, veri), tablolar[0], okuma.eslesme,
                 tablolar=1, sayfa_adlari=[str(tablolar[0].sayfa)] if tablolar[0].sayfa else [], karar_tablosu=okuma.tablo)


def bicim_bilgisi(hazir: Hazir) -> dict[str, Any]:
    """Where the table was found, for the preview: sheet and header row."""
    t = hazir.tablo
    return {} if t is None else {"sayfa": t.sayfa, "baslik_satiri": t.baslik_satiri + 1}
