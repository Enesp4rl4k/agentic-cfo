"""Sütun düzeyi kararlar, onizlemede AÇIKÇA söylenir: hangi sütun, hangi kural, hangi eşik, kaç hücre ne dedi.

Bir dosyanın tarih sırası (gün-ay mı ay-gün mü) ve ondalık ayracı tek hücreden değil, sütunun okunan hücrelerinden
alınır (`dosya_sinyalleri`): kanıt veren hücrelerin en az %80'i ve en az 4 hücre aynı yönü gösteriyorsa karar odur ve
uymayan hücre TEK BAŞINA bekler; aksi halde sütun çelişkilidir, o sütunun belirsiz hücreleri bekler ve kişiye hangi
sütunun neden belirsiz kaldığı söylenir. Bu modül kararı yeniden verir (aynı saf işlevlerle) ve yalnız ilginç olanları
döndürür: çoğunlukla karar verilen (azınlık hücreler bekliyor) ve çelişkili sütunlar. Hiç çelişki olmayan sütun listelenmez.

Dönen her giriş: {"karar": "tarih_sirasi" | "ondalik_ayraci", "sutun": başlık, "durum": "cogunlukla" | "celiskili",
"sonuc": "gun_once" | "ay_once" | "," | "." | None, "kanit": {...}, "azinlik": n, "esik": {"oran": 0.8, "en_az": 4}}.
"""
from __future__ import annotations

from typing import Any

from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header
from app.services.ingest.dosya_sinyalleri import (
    AY_ONCE,
    COGUNLUK_EN_AZ,
    COGUNLUK_ORANI,
    GUN_ONCE,
    ISLEM_TARIHI_SUTUNLARI,
    ondalik_ayraci,
    ondalik_kaniti,
    tarih_kaniti,
    tarih_sirasi,
)
from app.services.ingest.table import Tablo, anahtar

ESIK = {"oran": COGUNLUK_ORANI, "en_az": COGUNLUK_EN_AZ}


def _giris(karar: str, sutun: str, sonuc: str | None, kanit: dict[str, int], azinlik: int) -> dict[str, Any] | None:
    """Girişin durumu: çelişki yoksa (azınlık 0) None; sonuç yoksa "celiskili"; yoksa "cogunlukla"."""
    if not azinlik:
        return None
    return {
        "karar": karar, "sutun": sutun, "durum": "celiskili" if sonuc is None else "cogunlukla", "sonuc": sonuc,
        "kanit": kanit, "azinlik": azinlik, "esik": dict(ESIK),
    }


def _tarih_karari(basliklar: list[str], satirlar: list[list[Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, h in enumerate(basliklar):
        if anahtar(h) not in ISLEM_TARIHI_SUTUNLARI:
            continue
        hucreler = [r[i] for r in satirlar if i < len(r)]
        gun, ay = tarih_kaniti(hucreler)
        sira = tarih_sirasi(hucreler)
        sonuc = sira if sira in (GUN_ONCE, AY_ONCE) else None
        giris = _giris("tarih_sirasi", h, sonuc, {GUN_ONCE: gun, AY_ONCE: ay}, min(gun, ay) if gun and ay else 0)
        if giris is not None:
            out.append(giris)
    return out


def _ondalik_karari(basliklar: list[str], satirlar: list[list[Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    sutunlar = [i for i, h in enumerate(basliklar) if norm_header(h) in AMOUNT_VALUE_COLUMNS]
    hucreler = [r[i] for r in satirlar for i in sutunlar if i < len(r)]
    virgul, nokta = ondalik_kaniti(hucreler)
    ayrac = ondalik_ayraci(hucreler)
    sonuc = ayrac if ayrac in (",", ".") else None
    giris = _giris("ondalik_ayraci", ", ".join(basliklar[i] for i in sutunlar), sonuc, {",": virgul, ".": nokta},
                   min(virgul, nokta) if virgul and nokta else 0)
    if giris is not None:
        out.append(giris)
    return out


def kararlar(tablo: Tablo) -> list[dict[str, Any]]:
    """Çoğunlukla verilmiş ya da çelişkili kalmış sütun kararları (boş liste: hiçbir sütunda çelişki yok)."""
    satirlar = [r for k, r in enumerate(tablo.satirlar) if k not in tablo.toplam_satirlari]
    return [*_tarih_karari(tablo.basliklar, satirlar), *_ondalik_karari(tablo.basliklar, satirlar)]
