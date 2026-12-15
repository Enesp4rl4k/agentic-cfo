"""An MT940 file as the table the statement pipeline already reads (`table.Tablo`), so it is NOT a second pipeline.

Every movement of every statement becomes one row. Direction is explicit in the file (D / C / RD / RC), so it is written
as the movement words "Giriş" / "Çıkış" (account owner's point of view, which is also the SWIFT point of view); the
currency of the row is the statement's, written in a `Para Birimi` column, never assumed. A line the parser could not
read is still a row (its raw text as the description, no amount), so the pipeline holds it and the person sees it.

Opening / closing balances do not become rows: they are checked here (`Mt940Ekstre.mutabakat`) and the result is shown
in the upload preview. The original file is kept beside the normalised one (`ekle._finansal_ekle`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.parsers import mt940
from app.services.ingest.table import Tablo
from app.services.sheet_child import kodlama_tani

UZANTILAR = frozenset({"txt", "sta", "mt940", "940"})
BASLIKLAR = [
    "Tarih", "Valör", "Açıklama", "Giriş", "Çıkış", "Para Birimi", "Hesap No", "Referans", "Banka Referansı",
    "SWIFT İşlem Kodu", "MT940 İşareti", "Ekstre No", "MT940 Ham Metin",
]
ETIKET = "Banka ekstresi (MT940)"


@dataclass
class Mt940Okuma:
    tablo: Tablo
    mutabakat: list[dict[str, object]]
    uyarilar: list[dict[str, Any]] = field(default_factory=list)
    ekstreler: list[dict[str, Any]] = field(default_factory=list)
    kodlama: str = ""


def _iso(d: Any) -> str:
    return d.isoformat() if d is not None else ""


def _tutar(d: Decimal | None) -> str:
    if d is None:
        return ""
    exponent = d.as_tuple().exponent
    return str(d.quantize(Decimal("0.01"))) if isinstance(exponent, int) and exponent >= -2 else str(d)


def _ham(h: mt940.Hareket) -> str:
    parcalar = [f":61:{h.ham_61}"] + ([f":86:{h.ham_86}"] if h.ham_86 else []) + h.ek_alanlar
    return " | ".join(" ".join(p.split()) for p in parcalar)


def _satir(e: mt940.Ekstre, h: mt940.Hareket) -> list[str | None]:
    giris = h.tutar is not None and bool(h.isaret) and not h.para_cikisi
    cikis = h.tutar is not None and bool(h.isaret) and h.para_cikisi
    return [
        _iso(h.giris_tarihi or h.valor), _iso(h.valor), h.aciklama or (" ".join(h.ham_61.split()) if h.okunamadi else ""),
        _tutar(h.tutar) if giris else "", _tutar(h.tutar) if cikis else "", e.para, e.hesap, h.musteri_ref, h.banka_ref,
        h.tur_kodu, h.isaret, e.sira, _ham(h),
    ]


def _uyari(kod: str, mesaj: str, **params: Any) -> dict[str, Any]:
    return {"kod": kod, "mesaj": mesaj, "params": params}


def mt940_oku(veri: bytes) -> Mt940Okuma | None:
    """The file as a table with its checks, or None when it is not an MT940 customer statement."""
    metin, kodlama = kodlama_tani(veri)
    if not mt940.mt940_mi(metin):
        return None
    dosya = mt940.ayristir(metin)
    satirlar: list[list[str | None]] = []
    kaynak: list[int] = []
    sayac = {"giris_tarihi_yok": 0, "iptal": 0}
    for e in dosya.ekstreler:
        for h in e.hareketler:
            satirlar.append(_satir(e, h))
            kaynak.append(h.satir)
            sayac["giris_tarihi_yok"] += int(h.giris_tarihi is None and h.valor is not None)
            sayac["iptal"] += int(h.isaret in ("RC", "RD"))
    uyarilar = [_uyari(u.kod, u.mesaj, satir=u.satir) for u in dosya.uyarilar]
    if satirlar:
        uyarilar.append(_uyari("iki_haneli_yil", "MT940 tarihleri iki haneli yıl taşır; yıllar 20YY olarak okundu."))
    if sayac["giris_tarihi_yok"]:
        uyarilar.append(_uyari("giris_tarihi_yok", f"{sayac['giris_tarihi_yok']} hareketin kayıt tarihi yok; değer tarihi kullanıldı.",
                               adet=sayac["giris_tarihi_yok"]))
    if sayac["iptal"]:
        uyarilar.append(_uyari("iptal_hareketi", f"{sayac['iptal']} iptal (RC/RD) hareketi var; yönü SWIFT tanımına göre okundu "
                               "(RC para çıkışı, RD para girişi).", adet=sayac["iptal"]))
    tablo = Tablo(
        basliklar=list(BASLIKLAR), satirlar=satirlar, sayfa="MT940", baslik_satiri=0,
        ust_metin="MT940 banka ekstresi", ust_satirlar=("MT940 banka ekstresi",), kaynak_satirlari=tuple(kaynak),
    )
    return Mt940Okuma(
        tablo=tablo, mutabakat=[e.mutabakat() for e in dosya.ekstreler], uyarilar=uyarilar, kodlama=kodlama,
        ekstreler=[{"referans": e.referans, "hesap": e.hesap, "para": e.para, "sira": e.sira, "hareket": len(e.hareketler),
                    "acilis_tarihi": _iso(e.acilis.tarih if e.acilis else None),
                    "kapanis_tarihi": _iso(e.kapanis.tarih if e.kapanis else None)} for e in dosya.ekstreler],
    )
