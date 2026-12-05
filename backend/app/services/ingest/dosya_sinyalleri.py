"""Bir hücrenin tek başına çözemediği tarih ve tutarlar: DOSYANIN kendi kanıtı, yoksa tahmin değil bekletme.

Tarih. "02/03/2026" Şubat 3 mü, 2 Mart mı? Tek hücre söylemez; aynı dosyadaki başka TARİH hücreleri söyler ("25/02/2026"
gün-ay sırasını kanıtlar, "02/25/2026" ay-gün sırasını). Kanıt YALNIZ o sayfanın (CSV'de dosyanın) kendi işlem tarihi
sütununun hücrelerinden gelir; aynı çalışma kitabının BAŞKA sayfası hiçbir yönde kanıt değildir (bir kart ya da yabancı
kaynak sayfası, banka sayfasının tarihlerini çeviremez). Başlık/üst satırlar ("Dönem", "Oluşturma", müşteri no,
yazdırma zamanı), dönem başı/sonu bakiye satırları ve özet satırları, nasıl etiketlenmiş olurlarsa olsunlar, ASLA kanıt
değildir. Sütunun kendisi karar veremiyorsa ya da çelişiyorsa
eğik çizgili/tireli tarihler tahmin edilmez: `date_ambiguous` ile bekler. Noktalı tarih (gg.aa.yyyy) Türkiye'de tek
anlamlıdır: gün önce okunur (belgelenmiş tahmin). İki haneli yıllı eğik çizgili/tireli tarih ("31/12/99") okunmaz
(`date_unreadable`, ana dalla aynı): yüzyıl seçilmez.

Tutar. TL/USD/EUR'da kuruş hanesi en çok ikidir. Tek ayraçlı ve tam üç haneli kuyruklu bir hücre ("1.234", "12,500")
ya binliktir ya üç ondalıktır: dosyanın ondalık ayracı kendi hücrelerinden bulunur (iki hane kuyruklu hücreler, hem binlik
hem ondalık taşıyan hücreler). Ayraç ondalıksa hücre ondalıktır ("12,500" = 12,50; "12,567" üç gerçek hane: bekler);
ayraç binlikse binliktir; dosya kendiyle çelişiyorsa bekler; hiç kanıt yoksa binlik sayılır (belgelenmiş tahmin). Bilimsel
gösterim ("1,5E+06"), bozuk ayraç ("1.234.5", "12..50") ve 15 haneden uzun tutar hiçbir zaman sessizce okunmaz:
`amount_uncertain` ile bekler. Hiçbir durumda sessiz ×1000 / ÷1000 olmaz.

TEK yol: `satirlari_coz` bir dosyanın bütün tarih ve tutar sütunlarını bu kurallarla okur; `rows._try_parse_csv` her
ekstre yolunda (tablo okuyucusu, genel CSV, yükleme sonrası yeniden okuma) onu çağırır. Hücre başına eski kural
(`parsers.direction.parse_money`, `table.sayi`) ekstre yolunda çağrılmaz (`test_ekstre_dayaniklilik`, mimari test).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.services.ingest.table import bos, tarih

GUN_ONCE = "gun_once"
AY_ONCE = "ay_once"
BELIRSIZ = "belirsiz"        # kanıt yok
CELISKILI = "celiskili"      # dosya hem gün-ay hem ay-gün kanıtlıyor

# bekleyen satırın ham metni burada taşınır (rows._csv_satiri okur)
BELIRSIZ_TARIH_SUTUNU = "__belirsiz_tarih"
BELIRSIZ_TUTAR_SUTUNU = "__belirsiz_tutar"
BELIRSIZ_PARA_SUTUNU = "__belirsiz_para"
# tutar hücresinin kendi metninde yazan para birimi (ISO kodu): satırın para birimidir (rows._csv_satiri okur)
HUCRE_PARA_SUTUNU = "__hucre_para"

_TAM_EGIK = re.compile(r"^\s*(\d{1,2})([/-])(\d{1,2})\2(\d{2}|\d{4})(?:[ T](\d{1,2}:\d{2}(?::\d{2})?))?\s*$")


def tarih_sirasi(hucreler: list[Any]) -> str:
    """Gün/ay sırası kanıtı: yalnız işlem tarihi sütununun hücreleri (tam hücre bir eğik çizgili/tireli tarih)."""
    ilk_buyuk = ikinci_buyuk = False
    for h in hucreler:
        if isinstance(h, str) and (m := _TAM_EGIK.match(h)):
            ilk_buyuk |= int(m.group(1)) > 12
            ikinci_buyuk |= int(m.group(3)) > 12
    if ilk_buyuk and ikinci_buyuk:
        return CELISKILI
    return GUN_ONCE if ilk_buyuk else AY_ONCE if ikinci_buyuk else BELIRSIZ


def tarih_hucresi(v: Any, sira: str) -> tuple[str | None, str | None]:
    """(ISO tarih ya da None, belirsiz ham metin ya da None).

    Eğik çizgili/tireli bir tarih `sira` ile okunur; sıra kanıtlanamıyorsa (ve hücre iki biçimde de geçerliyse)
    (None, ham metin) döner: satır bekler. İki haneli yıllı olan hiç okunmaz: (None, None), yani `date_unreadable`.
    Diğer her şey `table.tarih`'in eski davranışıdır.
    """
    if isinstance(v, (datetime, date)) or bos(v):
        return tarih(v), None
    metin = str(v).strip()
    m = _TAM_EGIK.match(metin)
    if m is None:
        return tarih(v), None
    a, b, yil, saat = int(m.group(1)), int(m.group(3)), m.group(4), m.group(5)
    if len(yil) == 2:
        return None, None                     # "31/12/99": yüzyıl bilinmez, 2099 uydurulmaz (ana dalda da okunamıyordu)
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
    try:
        d = date(int(yil), ay, gun)
    except ValueError:
        return None, None
    if saat:
        hh, mm, *ss = (int(x) for x in saat.split(":"))
        zaman = datetime(d.year, d.month, d.day, hh, mm, ss[0] if ss else 0)
        return (zaman.isoformat() if (zaman.hour or zaman.minute or zaman.second) else d.isoformat()), None
    return d.isoformat(), None


# ── tutar ─────────────────────────────────────────────────────────────────────

_PARA_JETONU = re.compile(r"(?<![^\W\d_])(?:tl|try|trl|usd|eur|gbp)(?![^\W\d_])|[₺$€£]", re.IGNORECASE)
_PARA_KODU = {"TL": "TRY", "TRL": "TRY", "TRY": "TRY", "₺": "TRY", "USD": "USD", "$": "USD", "EUR": "EUR", "€": "EUR",
              "GBP": "GBP", "£": "GBP"}
_EKSI = str.maketrans({"−": "-", "–": "-", "—": "-", "\xa0": " "})
MAKS_HANE = 15


@dataclass(frozen=True)
class Tutar:
    kurus: int | None       # büyüklük (işaretsiz); None: okunamadı
    negatif: bool
    belirsiz: bool          # sessizce okunmamalı: satır bekler
    para: str | None        # hücrenin kendi metnindeki para birimi (varsa)

    def metin(self) -> str:
        """Hücrenin standart yazımı: kesin ondalık, işaretli ("-1234.5", "28500")."""
        k = self.kurus or 0
        sayi = f"{k // 100}.{k % 100:02d}".rstrip("0").rstrip(".")    # the table reader's own plain form: "28500", "10000.5"
        return f"{'-' if self.negatif else ''}{sayi}"


def _binlik_gruplari(s: str, ayrac: str) -> bool:
    parcalar = s.split(ayrac)
    return 1 <= len(parcalar[0]) <= 3 and not (len(parcalar[0]) > 1 and parcalar[0].startswith("0")) and all(
        len(p) == 3 and p.isdigit() for p in parcalar[1:]) and parcalar[0].isdigit()


def tutar_coz(v: Any, ondalik: str | None = None) -> Tutar:
    """Bir tutar hücresi, dosyanın ondalık ayracıyla (`ondalik_ayraci`) okunur; okunamayan ya da belirsiz olan işaretlenir."""
    if isinstance(v, bool) or v is None:
        return Tutar(None, False, False, None)
    if isinstance(v, (int, float)):
        try:
            d = Decimal(str(round(float(v), 6)))
        except (InvalidOperation, ValueError):
            return Tutar(None, False, True, None)
        kus = d.copy_abs() * 100
        belirsiz = kus != kus.to_integral_value() or len(str(abs(int(d)))) > MAKS_HANE
        return Tutar(int(kus.to_integral_value(ROUND_HALF_UP)), d < 0, belirsiz, None)
    metin = str(v).translate(_EKSI).strip()
    kodlar = {_PARA_KODU[j.upper()] for j in _PARA_JETONU.findall(metin)}
    para = next(iter(kodlar)) if len(kodlar) == 1 else None
    govde = _PARA_JETONU.sub("", metin).strip()
    negatif = govde.startswith("-") or govde.endswith("-") or (govde.startswith("(") and govde.endswith(")"))
    rest = re.sub(r"[+\-()\s]", "", govde)
    if not re.search(r"\d", rest) and not re.search(r"\d", metin):
        return Tutar(None, False, False, para)               # "-", "—", boş: sayı değil, boş hücre
    if len(kodlar) > 1 or not re.fullmatch(r"[\d.,]+", rest):
        return Tutar(None, negatif, True, para)              # "1,5E+06", "12abc", iki para birimi
    nokta, virgul = rest.count("."), rest.count(",")
    belirsiz = False
    if nokta and virgul:
        ondalik_ay = "," if rest.rfind(",") > rest.rfind(".") else "."
        t = "." if ondalik_ay == "," else ","
        ip, _, fp = rest.rpartition(ondalik_ay)
        if rest.count(ondalik_ay) != 1 or not _binlik_gruplari(ip, t) or not fp.isdigit():
            return Tutar(None, negatif, True, para)
        tam, kesir = ip.replace(t, ""), fp
    elif nokta or virgul:
        s = "." if nokta else ","
        if rest.count(s) > 1:
            if not _binlik_gruplari(rest, s) or ondalik == s:
                return Tutar(None, negatif, True, para)      # "1.234.5", "12..50"
            tam, kesir = rest.replace(s, ""), ""
        else:
            ip, fp = rest.split(s)
            if (ip == "" and fp == "") or not (ip + fp).isdigit():
                return Tutar(None, negatif, True, para)
            binlik_sekli = len(fp) == 3 and 1 <= len(ip) <= 3 and not ip.startswith("0")
            if binlik_sekli and ondalik == CELISKILI:
                tam, kesir, belirsiz = ip + fp, "", True    # dosya kendiyle çelişiyor: hangisi olduğu bilinemez
            elif binlik_sekli and ondalik != s:
                tam, kesir = ip + fp, ""                    # binlik (başka ayraç ondalık, ya da kanıt yok)
            else:
                tam, kesir = ip or "0", fp
    else:
        tam, kesir = rest, ""
    anlamli = kesir.rstrip("0")
    if len(anlamli) > 2 or len(tam.lstrip("0") or "0") > MAKS_HANE:
        belirsiz = True
    kurus = int(((Decimal(tam or "0") + Decimal("0." + (kesir or "0"))) * 100).quantize(Decimal(1), ROUND_HALF_UP))
    return Tutar(kurus, negatif, belirsiz, para)


def _tek_ayrac_kaniti(rest: str) -> str | None:
    """Bir hücrenin ondalık ayracı kanıtı: iki ayraçlıda sonuncusu; tek ayraçlıda 1-2 hane kuyruklu olan."""
    nokta, virgul = rest.count("."), rest.count(",")
    if nokta and virgul:
        d = "," if rest.rfind(",") > rest.rfind(".") else "."
        ip, _, fp = rest.rpartition(d)
        t = "." if d == "," else ","
        return d if rest.count(d) == 1 and _binlik_gruplari(ip, t) and fp.isdigit() else None
    if nokta + virgul == 1:
        s = "." if nokta else ","
        _, fp = rest.split(s)
        return s if 1 <= len(fp) <= 2 and fp.isdigit() else None
    return None


def ondalik_ayraci(hucreler: list[Any]) -> str | None:
    """Dosyanın ondalık ayracı, metin hücrelerinin kendi kanıtından: "," | "." | CELISKILI | None (kanıt yok).

    Kanıt: iki ayraçlı hücrede SONUNCU ayraç ondalıktır ("1.234,56" -> ","); tek ayraçlı ve 1-2 haneli kuyruklu
    hücrede o ayraç ondalıktır ("12,50", "12.5"). Üç haneli kuyruk ("1.234") kanıt değildir.
    """
    bulunan: set[str] = set()
    for v in hucreler:
        if bos(v) or isinstance(v, (bool, int, float)):
            continue
        govde = _PARA_JETONU.sub("", str(v).translate(_EKSI))
        if k := _tek_ayrac_kaniti(re.sub(r"[+\-()\s]", "", govde)):
            bulunan.add(k)
    return CELISKILI if len(bulunan) > 1 else next(iter(bulunan), None)


def tutar_hassasiyeti_gecersiz(v: Any, ondalik: str | None = None) -> bool:
    """Hücre sessizce okunmamalı mı (üç+ kuruş hanesi, belirsiz ayraç, bilimsel gösterim, bozuk ayraç)."""
    return tutar_coz(v, ondalik).belirsiz


def isaretli_kurus(v: Any, ondalik: str | None = None) -> int | None:
    """Bir tutar/bakiye hücresi, işaretli kuruş olarak (okunamıyorsa None): bakiye hücreleri bunu kullanır."""
    t = tutar_coz(v, ondalik)
    return None if t.kurus is None else (-t.kurus if t.negatif else t.kurus)


def metindeki_para(metin: str) -> set[str]:
    """Bir metinde yazan para birimleri (ISO kodu): "Giden (USD)" -> {"USD"}; hiçbiri ya da birden çok olabilir."""
    return {_PARA_KODU[j.upper()] for j in _PARA_JETONU.findall(metin)}


def para_jetonsuz(metin: str) -> str:
    """Metin, para birimi jetonları çıkarılmış olarak."""
    return _PARA_JETONU.sub(" ", metin)


def para_degeri_mi(v: Any) -> bool:
    """Hücre yalnız bir para birimi mi ("USD", "tl", "₺"): para sütununun değeri."""
    t = str(v or "").strip()
    return bool(t) and bool(_PARA_JETONU.fullmatch(t))


def para_kodu(v: Any) -> str | None:
    """Bir para birimi hücresi ISO kodu olarak ("TL" -> TRY); boşsa ya da bu okuyucunun bilmediği bir şeyse None."""
    kod = str(v or "").strip().upper()
    kod = {"TL": "TRY", "TRL": "TRY", "₺": "TRY", "$": "USD", "€": "EUR", "£": "GBP"}.get(kod, kod)
    return kod if len(kod) == 3 and kod.isalpha() else None


# Katlanmış başlıklar (app.core.turkish.fold): işlem tarihi sütunu ve para birimi sütunu.
ISLEM_TARIHI_SUTUNLARI = ("date", "tarih", "islem tarihi")
PARA_BIRIMI_SUTUNLARI = ("currency", "para birimi", "doviz", "doviz cinsi", "pb", "para cinsi", "doviz kodu", "doviz turu",
                         "kur cinsi", "para", "currency code", "ccy")


def _yaz(r: dict[str, str], k: str, yeni: str) -> None:
    """Rewrite a cell; what the file wrote stays under `direction.RAW_PREFIX` (the direction question shows the person the file's own text)."""
    from app.parsers.direction import RAW_PREFIX

    if r.get(k) != yeni:
        r.setdefault(RAW_PREFIX + k, r.get(k, ""))
    r[k] = yeni


def satirlari_coz(
    satirlar: list[dict[str, str]], atla: frozenset[int] = frozenset(),
) -> None:
    """Bir ekstrenin satırlarındaki bütün tarih ve tutar hücrelerini DOSYANIN kanıtıyla okur (yerinde, TEK yol).

    `satirlar`: katlanmış başlıklı satırlar (`rows._try_parse_csv`); `atla`: hareket olmayan satırların (açılış bakiyesi,
    toplam) indeksleri; bunlar ne kanıt olur ne değişir. Gün/ay kanıtı yalnız bu satırların kendi tarih sütunundandır.

    - İşlem tarihi sütununun hücreleri: ISO tarih (eğik çizgili/tireli olanlar dosyanın gün/ay sırasıyla); sıra kanıtlanamıyorsa hücre boşaltılır ve ham metni
      `__belirsiz_tarih`'e yazılır (satır `date_ambiguous` ile bekler).
    - Tutar sütunları (`direction.AMOUNT_VALUE_COLUMNS`: giden/gelen/ödeme/tahsilat/borç/alacak/tutar/miktar/bakiye ve
      eşleri): düz ondalık yazım; belirsiz hücrenin ham metni `__belirsiz_tutar`'a; hücrenin kendi para birimi ("1.234,50
      USD", "₺50,00") satırın para birimi olarak `__hucre_para`'ya yazılır (sayfa başlığıyla çelişirse `sayfalar._sayfa_para_birimi`
      satırı bekletir); satırın para birimi sütunuyla ya da aynı satırın başka bir hücresiyle çelişiyorsa `__belirsiz_para`'ya.
    Önceden yazılmış `__belirsiz_*` değerleri korunur.
    """
    from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header

    hareketler = [r for i, r in enumerate(satirlar) if i not in atla]
    anahtarlar = {k for r in satirlar for k in r if k}
    tarih_k = sorted(k for k in anahtarlar if k in ISLEM_TARIHI_SUTUNLARI)
    tutar_k = sorted(k for k in anahtarlar if norm_header(k) in AMOUNT_VALUE_COLUMNS)
    para_k = sorted(k for k in anahtarlar if k in PARA_BIRIMI_SUTUNLARI)
    # A named currency column that is only PARTLY filled: a blank cell there holds its row (it is not "the base currency").
    dolu_para_k = [k for k in para_k if any(para_kodu(r.get(k)) for r in hareketler)]
    sira = tarih_sirasi([r.get(k) for r in hareketler for k in tarih_k])
    ondalik = ondalik_ayraci([r.get(k) for r in hareketler for k in tutar_k])
    for i, r in enumerate(satirlar):
        if i in atla:                      # not a movement: only its amounts are written plainly, with the file's convention
            for k in tutar_k:
                if not bos(hucre := r.get(k)) and (t := tutar_coz(hucre, ondalik)).kurus is not None:
                    _yaz(r, k, t.metin())
            continue
        for k in tarih_k:
            if hucre := r.get(k):
                iso, ham = tarih_hucresi(hucre, sira)
                if ham is not None:
                    _yaz(r, k, "")
                    r[BELIRSIZ_TARIH_SUTUNU] = r.get(BELIRSIZ_TARIH_SUTUNU) or ham
                elif iso is not None:
                    _yaz(r, k, iso)
        sutun_paralari = [p for k in para_k if (p := para_kodu(r.get(k)))]
        satir_para = sutun_paralari[0] if sutun_paralari else None
        if not sutun_paralari and any(bos(r.get(k)) for k in dolu_para_k):
            r[BELIRSIZ_PARA_SUTUNU] = r.get(BELIRSIZ_PARA_SUTUNU) or "boş hücre"
        if len(set(sutun_paralari)) > 1:      # two NAMED currency columns that disagree: every one is read, the row waits
            r[BELIRSIZ_PARA_SUTUNU] = r.get(BELIRSIZ_PARA_SUTUNU) or " / ".join(sorted(set(sutun_paralari)))
        for k in tutar_k:
            if bos(hucre := r.get(k)):
                continue
            t = tutar_coz(hucre, ondalik)
            if t.kurus is not None:
                _yaz(r, k, t.metin())
            if t.belirsiz:
                r[BELIRSIZ_TUTAR_SUTUNU] = r.get(BELIRSIZ_TUTAR_SUTUNU) or str(hucre).strip()
            if not t.para:
                continue
            onceki = satir_para or r.get(HUCRE_PARA_SUTUNU)
            if onceki and t.para != onceki:
                r[BELIRSIZ_PARA_SUTUNU] = r.get(BELIRSIZ_PARA_SUTUNU) or f"{onceki} / {str(hucre).strip()}"
            else:
                r[HUCRE_PARA_SUTUNU] = t.para
