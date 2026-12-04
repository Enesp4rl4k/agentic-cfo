"""Bir hücrenin tek başına çözemediği tarih ve tutarlar: DOSYANIN kendi kanıtı, yoksa tahmin değil bekletme.

Tarih. "02/03/2026" Şubat 3 mü, 2 Mart mı? Tek hücre söylemez; aynı sütundaki ya da başlıktaki başka bir tarih
söyler ("25/02/2026" gün-ay sırasını kanıtlar, "02/25/2026" ay-gün sırasını). Dosyada böyle bir kanıt yoksa, ya da
dosya hem biri hem ötekini kanıtlıyorsa (karışık), eğik çizgili/tireli tarihler tahmin edilmez: `date_ambiguous`
ile bekler. Noktalı tarih (gg.aa.yyyy) Türkiye'de tek anlamlıdır: gün önce okunur (tahmin olarak belgelenmiştir).

Tutar. TL/USD/EUR'da kuruş hanesi en çok ikidir. "1.234,567" ya da "12,3456" üç haneli bir kuruş taşır: bu bir tutar
değil bozuk bir hücredir ve sessizce yuvarlanmaz, `amount_uncertain` ile bekler. "1.234" tek ayraçlı ve üç haneli
kuyruklu ise binliktir (TL'de üç ondalık olamaz), "0,500" ise baştaki sıfır yüzünden binlik OLAMAZ: ondalıktır ve
üç haneli olduğu için aynı kuralla bekler.

Saf fonksiyonlar, G/Ç yok: `recognize.standart_csv` ve testler çağırır.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.ingest.table import bos, tarih

GUN_ONCE = "gun_once"
AY_ONCE = "ay_once"
BELIRSIZ = "belirsiz"        # kanıt yok
CELISKILI = "celiskili"      # dosya hem gün-ay hem ay-gün kanıtlıyor

# hücre adları: bekleyen satırın ham metni burada taşınır (rows._csv_satiri okur)
BELIRSIZ_TARIH_SUTUNU = "__belirsiz_tarih"
BELIRSIZ_TUTAR_SUTUNU = "__belirsiz_tutar"

_EGIK = re.compile(r"(?<!\d)(\d{1,2})([/-])(\d{1,2})\2(\d{2}|\d{4})(?!\d)")
_TAM_EGIK = re.compile(r"^\s*(\d{1,2})([/-])(\d{1,2})\2(\d{2}|\d{4})(?:[ T](\d{1,2}:\d{2}(?::\d{2})?))?\s*$")


def tarih_sirasi(hucreler: list[Any], ek_metin: str = "") -> str:
    """Eğik çizgili/tireli tarihlerin sırası: aynı sütunun hücreleri ve başlık metni kanıttır."""
    ilk_buyuk = ikinci_buyuk = False
    for metin in [*(str(h) for h in hucreler if not bos(h) and isinstance(h, str)), ek_metin]:
        for m in _EGIK.finditer(metin):
            ilk_buyuk |= int(m.group(1)) > 12
            ikinci_buyuk |= int(m.group(3)) > 12
    if ilk_buyuk and ikinci_buyuk:
        return CELISKILI
    return GUN_ONCE if ilk_buyuk else AY_ONCE if ikinci_buyuk else BELIRSIZ


def tarih_hucresi(v: Any, sira: str) -> tuple[str | None, str | None]:
    """(ISO tarih ya da None, belirsiz ham metin ya da None).

    Eğik çizgili/tireli bir tarih `sira` ile okunur; sıra kanıtlanamıyorsa (ve hücre iki biçimde de geçerliyse)
    (None, ham metin) döner: satır bekler. Diğer her şey `table.tarih`'in eski davranışıdır.
    """
    if isinstance(v, (datetime, date)) or bos(v):
        return tarih(v), None
    metin = str(v).strip()
    m = _TAM_EGIK.match(metin)
    if m is None:
        return tarih(v), None
    a, b, yil, saat = int(m.group(1)), int(m.group(3)), m.group(4), m.group(5)
    if a > 12 and b > 12:
        return None, None                     # hiçbir sırayla geçerli değil: okunamaz
    if sira == CELISKILI or (sira == BELIRSIZ and a != b):
        return None, metin                    # sıra kanıtlanamıyor (ya da dosya kendiyle çelişiyor): bekler
    if sira == AY_ONCE:
        if a > 12:
            return None, None                 # kanıtlanan sıraya uymayan hücre: tarih okunamadı
        gun, ay = b, a
    else:                                     # GUN_ONCE, ya da BELIRSIZ ve gün == ay (iki okuma aynı tarih)
        if b > 12:
            return None, None
        gun, ay = a, b
    yil_i = int(yil) + (2000 if len(yil) == 2 else 0)
    try:
        d = date(yil_i, ay, gun)
    except ValueError:
        return None, None
    if saat:
        parcalar = [int(x) for x in saat.split(":")]
        parcalar += [0] * (3 - len(parcalar))
        zaman = datetime(d.year, d.month, d.day, *parcalar)
        return (zaman.isoformat() if (zaman.hour or zaman.minute or zaman.second) else d.isoformat()), None
    return d.isoformat(), None


def _rakam_ayrac(v: Any) -> str:
    return re.sub(r"[^\d,.]", "", re.sub(r"(?i)(?:tl|try|trl|usd|eur|gbp)|[₺$€£]", "", str(v).replace(" ", " ")))


def ondalik_ayraci(hucreler: list[Any]) -> str | None:
    """Dosyanın ondalık ayracı, metin hücrelerinin kendi kanıtından: "," | "." | CELISKILI | None (kanıt yok).

    Kanıt: iki ayraçlı hücrede SONUNCU ayraç ondalıktır ("1.234,56" -> ","); tek ayraçlı ve 1-2 haneli kuyruklu
    hücrede o ayraç ondalıktır ("12,50", "12.5"). Üç haneli kuyruk ("1.234") kanıt değildir.
    """
    bulunan: set[str] = set()
    for v in hucreler:
        if bos(v) or isinstance(v, (bool, int, float)):
            continue
        m = _rakam_ayrac(v)
        if "," in m and "." in m:
            bulunan.add(m[max(m.rfind(","), m.rfind(".")) ])
        elif m.count(",") + m.count(".") == 1 and 1 <= len(m.split("," if "," in m else ".")[1]) <= 2:
            bulunan.add("," if "," in m else ".")
    return CELISKILI if len(bulunan) > 1 else next(iter(bulunan), None)


def tutar_hassasiyeti_gecersiz(v: Any, ondalik: str | None = None) -> bool:
    """Hücre ikiden fazla kuruş hanesi taşıyor mu ("1.234,567", "12,3456", "0,500", 12.345).

    `ondalik`: dosyanın ondalık ayracı (`ondalik_ayraci`). Tek ayraçlı, üç haneli kuyruklu "1.234" / "5,437" normalde
    binliktir; ama dosya o ayracın ondalık olduğunu kanıtlıyorsa (ya da kendiyle çelişiyorsa) üç haneli bir kuruştur.
    """
    if v is None or isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        try:
            d = Decimal(str(round(float(v), 6))).normalize()
        except (InvalidOperation, ValueError):
            return False
        exp = d.as_tuple().exponent
        return isinstance(exp, int) and -exp > 2
    metin = _rakam_ayrac(v)
    if not re.search(r"\d", metin):
        return False
    virgul, nokta = metin.count(","), metin.count(".")
    if virgul and nokta:
        ondalik_kuyruk = metin[max(metin.rfind(","), metin.rfind(".")) + 1:]
    elif virgul + nokta == 1:
        ayrac = "," if virgul else "."
        bas, kuyruk = metin.split(ayrac)
        binlik_olabilir = len(kuyruk) == 3 and bool(bas) and not bas.startswith("0") and len(bas) <= 3
        if binlik_olabilir and ondalik not in (ayrac, CELISKILI):
            return False
        ondalik_kuyruk = kuyruk
    else:
        return False        # birden çok aynı ayraç: binlik
    return len(ondalik_kuyruk.rstrip("0")) > 2
