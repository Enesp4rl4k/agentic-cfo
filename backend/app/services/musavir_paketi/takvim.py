"""The month's and the next month's statutory deadlines, from the one calendar (`tax_calendar`), with their sources.

Dates only. No tax amount is stated: the repository has no sourced computation of what a company owes, and an
unsourced estimate was deliberately removed from the product, so the amount column says "hesaplanmadı". Whether the
company is liable for a given tax (employees for SGK, provisional tax) is not known either and is said so.
"""
from __future__ import annotations

from datetime import date

from app.services import tax_calendar
from app.services.coverage import month_bounds, next_month
from app.services.musavir_paketi import bicim
from app.services.musavir_paketi.modeller import HESAPLANMADI, METIN, TARIH, Eksik, Kolon, Sayfa

SAYFA_TAKVIM = "Vergi takvimi"


def takvim_sayfasi(ay: str) -> tuple[Sayfa, list[Eksik]]:
    ilk, _ = month_bounds(ay)
    _, sonraki_son = month_bounds(next_month(ay))
    tarihler = tax_calendar.statutory_deadlines(ilk, sonraki_son)
    sayfa = Sayfa(
        ad=SAYFA_TAKVIM, baslik="Beyanname ve ödeme tarihleri (bu ay ve gelecek ay)",
        dayanak="Yasal son tarihler; her satır, tarihi veren kuralın kaynağını ve resmî metinden doğrulanıp doğrulanmadığını taşır. "
                "Hafta sonu / resmî tatil kayması da ayrıca doğrulanmış olmalıdır. Vergi tutarı hesaplanmadı.",
        tarih_araligi=f"{bicim.gun(ilk)} - {bicim.gun(sonraki_son)}",
        kolonlar=[Kolon("Son tarih", TARIH, 14), Kolon("Yükümlülük", METIN, 40), Kolon("Tutar", METIN, 14),
                  Kolon("Kural doğrulandı mı", METIN, 20), Kolon("Doğrulama durumu", METIN, 46), Kolon("Kaynak", METIN, 44),
                  Kolon("Kaynak bağlantısı", METIN, 40), Kolon("Kaynağın kontrol tarihi", TARIH, 18),
                  Kolon("Bu şirket için geçerli mi", METIN, 28)],
        bos_mesaj="Bu iki ay için kayıtlı yasal son tarih bulunamadı.",
    )
    for d in tarihler:
        rec = tax_calendar.deadline_record(d)
        sayfa.satirlar.append([
            d.due, d.label, HESAPLANMADI, "Evet" if d.verified else "Hayır", rec["verification_label"],
            rec["source_label"], rec["source_url"], date.fromisoformat(str(rec["checked_on"])),
            "bilinmiyor (şirketin mükellefiyeti kayıtlı değil)",
        ])
    eksikler: list[Eksik] = []
    dogrulanmamis = sum(1 for d in tarihler if not d.verified)
    if dogrulanmamis:
        eksikler.append(Eksik(
            "takvim", "Resmî metinden doğrulanmamış son tarih",
            "Bu tarihler ya kuralın kaynağı ya da hafta sonu/tatil kayması resmî bir metinden doğrulanmadan hesaplandı.",
            sayi=dogrulanmamis, sayfa=SAYFA_TAKVIM, soru="Bu son tarihleri teyit eder misiniz?"))
    if tarihler:
        eksikler.append(Eksik(
            "takvim", "Vergi tutarları hesaplanmadı",
            "Bu pakette hiçbir vergi için tutar yok: kaynaklı bir hesap bulunmadığından tahmin yazılmadı. "
            "Şirketin hangi vergiden sorumlu olduğu (SGK, geçici vergi gibi) de kayıtlı değil.",
            sayfa=SAYFA_TAKVIM, soru="Bu ay hangi beyannameler verilecek ve tutarları nedir?"))
    return sayfa, eksikler


def takvim_yok(ay: str) -> tuple[Sayfa, list[Eksik]]:
    """The sheet for a company without the Turkey pack: the statutory calendar is Turkey's, so it is not claimed here."""
    ilk, _ = month_bounds(ay)
    _, sonraki_son = month_bounds(next_month(ay))
    return Sayfa(
        ad=SAYFA_TAKVIM, baslik="Beyanname ve ödeme tarihleri",
        dayanak="Yasal son tarih takvimi Türkiye için tutulur; bu şirkette Türkiye paketi etkin olmadığı için tarih yazılmadı.",
        tarih_araligi=f"{bicim.gun(ilk)} - {bicim.gun(sonraki_son)}",
        kolonlar=[Kolon("Son tarih", TARIH, 14)],
        bos_mesaj="Bu şirket için yasal son tarih takvimi etkin değil.",
    ), []


__all__ = ["SAYFA_TAKVIM", "takvim_sayfasi", "takvim_yok"]
