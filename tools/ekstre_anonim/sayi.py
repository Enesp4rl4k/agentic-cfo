"""Tutar ve tarih YAZIMI: bir hücrenin değeri değişirken yazımı (ayraçlar, işaret, ek, hane sayısı) kaynakla aynı kalır."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

# ── Tutar ────────────────────────────────────────────────────────────────────────────────────────────────

_BINLIKLI = r"\d{1,3}(?:[   .,']\d{3})+(?:[.,]\d+)?"
_TUTAR = re.compile(rf"^(?P<on>[^\d]*?)(?P<govde>{_BINLIKLI}|\d+(?:[.,]\d+)?)(?P<son>[^\d]*)$", re.DOTALL)
_EKSI_ON = re.compile(r"^\s*[-−–]")
_EKSI_SON = re.compile(r"[-−–]\s*$")
_BA = re.compile(r"(?<![A-Za-z])([BA])(?![A-Za-z])")


@dataclass
class Tutar:
    """Okunmuş bir tutar hücresi: değeri ve yazım biçimi."""

    on: str
    son: str
    deger: Decimal           # işaretli
    binlik: str | None       # "." "," " " ... ya da None (görünür kanıt yok)
    ondalik: str | None      # "," "." ya da None (tam sayı)
    hane: int                # ondalık hane sayısı
    isaret: str              # "yok" | "on" | "son" | "parantez" | "ba"
    sayisal: bool = False    # hücre bir sayı nesnesiydi (xlsx), metin değil
    tam: bool = False        # sayı nesnesi tam sayıydı


def _govde(g: str, ipucu: str | None = None) -> tuple[str | None, str | None, int, str]:
    """(binlik ayracı, ondalık ayracı, ondalık hane, yalnız rakamlar ve '.' ile yazılmış sayı)."""
    bosluk = re.search(r"[   ']", g)
    t = re.sub(r"[   ']", "", g)
    noktalar, virgul = t.count("."), t.count(",")
    binlik = ondalik = None
    if noktalar and virgul:
        ondalik = "." if t.rfind(".") > t.rfind(",") else ","
        binlik = "," if ondalik == "." else "."
    elif noktalar or virgul:
        ayrac = "." if noktalar else ","
        parcalar = t.split(ayrac)
        if ipucu is not None and len(parcalar) == 2:
            uc = ayrac != ipucu                       # dosyanın ondalık ayracı belli: o ayraç ondalıktır, öbürü binliktir
        else:
            uc = len(parcalar) > 2 or (len(parcalar[1]) == 3 and len(parcalar[0]) <= 3 and not parcalar[0].startswith("0"))
        if uc:
            binlik = ayrac
        else:
            ondalik = ayrac
    if bosluk and binlik is None:
        binlik = bosluk.group(0)
    hane = 0
    if ondalik:
        hane = len(t.rsplit(ondalik, 1)[1])
    duz = t.replace(binlik, "") if binlik in (".", ",") else t
    if ondalik:
        duz = duz.replace(ondalik, ".")
    return binlik, ondalik, hane, duz


def _kanonik(t: str, binlik: str | None, ondalik: str | None) -> bool:
    """Sayı, saptanan ayraçlarla düzgün yazılmış mı (binlik öbekleri 3 haneli, tek ondalık ayraç, hepsi rakam)."""
    b = re.escape(binlik) if binlik in (".", ",") else ""
    o = re.escape(ondalik) if ondalik else ""
    kalip = rf"\d{{1,3}}(?:{b}\d{{3}})*" if b else r"\d+"
    if o:
        kalip += rf"(?:{o}\d+)?"
    return re.fullmatch(kalip, t) is not None


def oku_tutar(v: Any, ipucu: str | None = None) -> Tutar | None:
    """Bir hücre değerini tutar olarak oku; tutar değilse None. Metin ya da sayı nesnesi olabilir."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        d = Decimal(str(v))
        hane = max(0, -d.as_tuple().exponent) if isinstance(v, float) and d != d.to_integral_value() else 0
        return Tutar("", "", d, None, "." if hane else None, hane, "yok", sayisal=True, tam=isinstance(v, int))
    if not isinstance(v, str) or not v.strip() or len(v) > 60:
        return None
    m = _TUTAR.match(v)
    if not m:
        return None
    on, son = m.group("on"), m.group("son")
    # Tutarın çevresinde yalnız işaret, parantez, para birimi eki ve B/A bayrağı olabilir (harf öbeği en çok 4 karakter).
    if len(re.sub(r"[\s()\-+−–]", "", on)) > 4 or len(re.sub(r"[\s()\-+−–]", "", son)) > 5:
        return None
    binlik, ondalik, hane, duz = _govde(m.group("govde"), ipucu)
    if not _kanonik(re.sub(r"[ \u00a0\u202f']", "", m.group("govde")), binlik, ondalik):
        return None         # "1.234.5", "12..50": bozuk yazım. Onarılmaz (ürün de okumaz); çağıran rakamları maskeler
    if len(duz) > 16:
        return None         # 15+ haneli "tutar" bir tutar değildir (numara, bozuk veri): maskelenir
    try:
        d = Decimal(duz)
    except Exception:
        return None
    isaret = "yok"
    eksi = False
    if _EKSI_ON.match(on):
        isaret, eksi = "on", True
    elif _EKSI_SON.search(son):
        isaret, eksi = "son", True
    elif "(" in on and ")" in son:
        isaret, eksi = "parantez", True
    elif (ba := _BA.search(son)) or (ba := _BA.search(on)):
        isaret, eksi = "ba", ba.group(1) == "A"
    return Tutar(on, son, -d if eksi else d, binlik, ondalik, hane, isaret)


def olcek(deger: Decimal, carpan: Decimal, birim: Decimal) -> Decimal:
    """Değer * çarpan, birimin katına (kuruş) yuvarlanmış; sıfırdan farklı tutar sıfıra düşmez."""
    yeni = (deger * carpan).quantize(birim, rounding=ROUND_HALF_UP)
    if yeni == 0 and deger != 0:
        return birim.copy_abs() if deger > 0 else -birim.copy_abs()
    return yeni


def _gruplu(tam: str, ayrac: str) -> str:
    kalan, parcalar = tam, []
    while len(kalan) > 3:
        parcalar.append(kalan[-3:])
        kalan = kalan[:-3]
    return ayrac.join([kalan, *reversed(parcalar)])


def _isaret_cevir(t: Tutar, eksi: bool) -> tuple[str, str]:
    """Değerin işareti değişti ya da yoksa: (yeni ön ek, yeni son ek). İşaret aynıysa ön/son aynen döner."""
    on, son = t.on, t.son
    if t.isaret == "ba":
        yeni = "A" if eksi else "B"
        m = _BA.search(son)
        if m:
            return on, son[: m.start()] + yeni + son[m.end():]
        m = _BA.search(on)
        return (on[: m.start()] + yeni + on[m.end():] if m else on), son
    if t.isaret == "parantez":
        if eksi:
            return on, son
        return on.replace("(", "", 1), son.replace(")", "", 1)
    if t.isaret == "son":
        if eksi:
            return on, son
        return on, _EKSI_SON.sub("", son, count=1)
    if t.isaret == "on":
        if eksi:
            return on, son
        return re.sub(r"[-−–]", "", on, count=1), son
    return ("-" + on, son) if eksi else (on, son)    # işaretsiz yazılmış değer eksiye döndü


def yaz_tutar(t: Tutar, deger: Decimal, *, binlik: str | None = None, ondalik: str | None = None, hane_en_az: int = 0) -> Any:
    """`deger` (işaretli) `t`nin yazımıyla. Sayı nesnesiyse sayı, metinse metin döner. `binlik`/`ondalik`: hücrede kanıt yoksa varsayılan."""
    eksi_eski = t.deger < 0
    eksi = deger < 0
    mutlak = abs(deger)
    if t.sayisal:
        if t.tam and mutlak == mutlak.to_integral_value():
            return int(deger)
        return float(deger)
    hane = max(t.hane, hane_en_az)
    # Değer hücrenin kendi hane sayısıyla tam yazılamıyorsa gerekli kadar hane kullanılır (bakiye zinciri bozulmasın).
    gerekli = max(0, -mutlak.normalize().as_tuple().exponent)
    hane = max(hane, gerekli)
    oy = t.ondalik or ondalik or ","
    by = t.binlik if t.binlik is not None else binlik
    q = Decimal(1).scaleb(-hane)
    s = f"{mutlak.quantize(q):f}"
    tam, _, kesir = s.partition(".")
    if by and len(tam) >= 4:
        tam = _gruplu(tam, by)
    govde = tam + (oy + kesir if hane else "")
    on, son = (t.on, t.son) if eksi == eksi_eski else _isaret_cevir(t, eksi)
    return on + govde + son


# ── Tarih ────────────────────────────────────────────────────────────────────────────────────────────────

_TARIH = re.compile(r"^(?P<a>\d{1,4})(?P<ay>[./-])(?P<b>\d{1,2})(?P=ay)(?P<c>\d{1,4})(?P<ek>(?:[ T]\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?)$")


def oku_tarih(metin: str) -> date | None:
    r = _tarih_parcala(metin)
    return r[0] if r else None


def _tarih_parcala(metin: str) -> tuple[date, str] | None:
    m = _TARIH.match(metin.strip())
    if not m:
        return None
    a, b, c = m.group("a"), m.group("b"), m.group("c")
    try:
        if len(a) == 4 and len(c) <= 2:
            return date(int(a), int(b), int(c)), "ymd"
        if len(c) == 4 and len(a) <= 2:
            try:
                return date(int(c), int(b), int(a)), "dmy"        # Türk yazımı: gün önce
            except ValueError:
                return date(int(c), int(a), int(b)), "mdy"
        if len(c) == 2 and len(a) <= 2:
            return date(2000 + int(c), int(b), int(a)), "dmy2"
    except ValueError:
        return None
    return None


def kaydir_tarih_metni(metin: str, gun: int) -> str | None:
    """Tarih olan metni `gun` gün kaydırır, yazımı (ayraç, sıfır dolgusu, yıl hanesi, saat eki) korur. Tarih değilse None."""
    m = _TARIH.match(metin.strip())
    r = _tarih_parcala(metin)
    if not m or not r:
        return None
    d, bicim = r
    yeni = d + timedelta(days=gun)
    a, b, c, ay = m.group("a"), m.group("b"), m.group("c"), m.group("ay")

    def p(n: int, ornek: str) -> str:
        return str(n).zfill(len(ornek)) if len(ornek) > 1 else str(n)

    if bicim == "ymd":
        govde = f"{p(yeni.year, a)}{ay}{p(yeni.month, b)}{ay}{p(yeni.day, c)}"
    elif bicim == "dmy":
        govde = f"{p(yeni.day, a)}{ay}{p(yeni.month, b)}{ay}{p(yeni.year, c)}"
    elif bicim == "mdy":
        govde = f"{p(yeni.month, a)}{ay}{p(yeni.day, b)}{ay}{p(yeni.year, c)}"
    else:
        govde = f"{p(yeni.day, a)}{ay}{p(yeni.month, b)}{ay}{str(yeni.year % 100).zfill(2)}"
    bas = len(metin) - len(metin.lstrip())
    son = len(metin) - len(metin.rstrip())
    return metin[:bas] + govde + m.group("ek") + (metin[len(metin) - son:] if son else "")


def kaydir_nesne(v: Any, gun: int) -> Any:
    """datetime/date nesnesini kaydırır (türü korunur)."""
    if isinstance(v, (datetime, date)):
        return v + timedelta(days=gun)
    return v


EXCEL_SERI = (36526, 73051)   # 2000-01-01 .. 2099-12-31 (ürün okuyucusunun da tarih sayıp okuduğu aralık)
