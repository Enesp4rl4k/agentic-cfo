"""The shapes the package is built from: a sheet is a titled table with its basis, plus the shared limits."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Ay sonu paketi büyüdüğünde sessizce kesilmez: bu sınırların üstü açık bir mesajla reddedilir.
MAX_BANKA_SATIRI = 20_000
MAX_KALEM_SATIRI = 10_000
MAX_ESKIK_SATIRI = 300

# Column kinds the workbook knows how to write.
METIN, PARA, TARIH, SAYI = "metin", "para", "tarih", "sayi"

BILINMIYOR = "bilinmiyor"
HESAPLANMADI = "hesaplanmadı"

SABIT_CUMLE = (
    "Bu çalışma kitabındaki rakamlar Tiphys'te kayıtlı olduğu hâliyle verilmiştir; "
    "beyanname değildir ve vergi hesabı yerine geçmez."
)


class PaketHatasi(Exception):
    """The package cannot be built for this request; `detail` is the sentence for the person, `status` the HTTP code."""

    def __init__(self, detail: str, status: int = 422) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class Kolon:
    baslik: str
    tur: str = METIN
    genislik: int = 18


@dataclass
class Sayfa:
    """One sheet: what it rests on, the dates it covers, its columns and rows.

    `satirlar` hold cents (int) in `PARA` columns, `date` in `TARIH` columns, text or None otherwise; None is
    written as the word "bilinmiyor", never as an empty cell or a zero. `bos_mesaj` is the honest sentence shown
    when there are no rows (an empty month is not a month of zeros).
    """

    ad: str
    baslik: str
    dayanak: str
    tarih_araligi: str
    kolonlar: list[Kolon]
    satirlar: list[list[Any]] = field(default_factory=list)
    notlar: list[str] = field(default_factory=list)
    bos_mesaj: str | None = None


@dataclass(frozen=True)
class Eksik:
    """One thing the system could not determine, as a line the accountant can answer or the owner can fix."""

    kategori: str
    baslik: str
    aciklama: str
    sayi: int | None = None
    para_birimi: str | None = None
    sayfa: str | None = None
    soru: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "kategori": self.kategori, "baslik": self.baslik, "aciklama": self.aciklama, "sayi": self.sayi,
            "para_birimi": self.para_birimi, "sayfa": self.sayfa, "soru": self.soru,
        }


@dataclass
class Paket:
    """The whole month: the cover facts, every sheet, and what is missing."""

    ay: str
    kapak: dict[str, Any]
    sayfalar: list[Sayfa]
    eksikler: list[Eksik]
    olusturuldu: Any  # aware datetime of generation: the one instant every sheet and the file's metadata state
