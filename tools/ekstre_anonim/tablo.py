"""Bir sayfanın (CSV ya da bir XLSX sayfası) hücre ızgarasını dönüştürür: yapı aynen, içerik anonim.

Sıra: başlık satırını bul -> sütun rollerini çıkar -> satırları sınıfla (hareket, özet, boş, diğer) -> tutarları ölçekle ve
bakiye zincirini yeniden kur (kuruşu kuruşuna) -> tarihleri kaydır -> metinleri maskele.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from itertools import pairwise
from typing import Any

from . import sayi as S
from .metin import Maskeleyici
from .sozluk import katla, ozet_etiketi, ozet_turu

MAX_BASLIK_ARAMA = 30
_BAYRAKLAR = frozenset({"b", "a", "d", "c", "borc", "alacak", "debit", "credit", "giris", "cikis", "gelen", "giden", "g", "ç",
                        "dr", "cr", "+", "-", "bor", "alc", "giren", "cikan"})
_EKSI_SOZ = ("borc", "cikis", "cikan", "giden", "debit", "odeme")
_ARTI_SOZ = ("alacak", "giris", "giren", "gelen", "credit", "tahsilat")
_EKSI_BAYRAK = frozenset({"b", "d", "borc", "debit", "cikis", "giden", "dr", "cikan", "bor"})
_ARTI_BAYRAK = frozenset({"a", "c", "alacak", "credit", "giris", "gelen", "cr", "giren", "alc", "g", "+"})


def _anahtar(baslik: Any) -> str:
    k = katla(str(baslik))
    k = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", k)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9/ ]", " ", k)).strip()


def baslik_rolu(baslik: Any) -> str:
    """Başlık adından sütun rolü. Tanınmayan: 'diger'."""
    if not isinstance(baslik, str) or not baslik.strip() or len(baslik) > 60:
        return "diger"
    k = _anahtar(baslik)
    kel = set(re.split(r"[ /]", k))
    if "bakiye" in k or "balance" in k:
        return "bakiye"
    if "karsilig" in k:
        return "tutar_ek"
    if "tarih" in k or "valor" in k or "date" in k or k == "gun":
        return "tarih"
    if k in ("saat", "zaman", "time") or k == "kur":
        return "keep"
    if any(w in k for w in ("para birimi", "doviz", "currency", "cinsi")) or k in ("pb", "birim"):
        return "keep"
    if any(w in k for w in ("tutar", "borc", "alacak", "giris", "cikis", "giren", "cikan", "amount", "debit", "credit")) \
            or kel & {"gelen", "giden"}:
        return "tutar"
    if any(w in k for w in ("hesap kodu", "account code", "muhasebe kodu", "hesap plani")):
        return "hesapkodu"                         # TDHP hesap kodu (102.01): okuyucu yönü bununla belirler, kişiyi ele vermez
    if kel & {"no", "numara", "numarasi", "kod", "kodu", "id"} or "iban" in k:
        return "ref"
    if any(w in k for w in ("unvan", "gonderen", "alici", "karsi taraf", "musteri", "ad soyad", "isim", "hesap sahibi",
                            "lehdar", "kesideci", "sube", "cari", "sahip")):
        return "kisi"
    if k.startswith("sira") and len(kel) <= 2:
        return "sira"
    if any(w in k for w in ("referans", "dekont", "iban", "numara", "belge", "kodu", "hesap")) or kel & {"no", "ref", "id", "kod"}:
        return "ref"
    if any(w in k for w in ("aciklama", "detay", "description", "mesaj", "narrative", "islem", "tanim", "not", "ozet")):
        return "aciklama"
    return "diger"


def _yon_sozu(baslik: Any) -> int | None:
    k = _anahtar(baslik)
    if any(w in k for w in _EKSI_SOZ) and not any(w in k for w in _ARTI_SOZ):
        return -1
    if any(w in k for w in _ARTI_SOZ) and not any(w in k for w in _EKSI_SOZ):
        return 1
    return None


def bos(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _tarih_degeri(v: Any, rol_tarih: bool) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        return S.oku_tarih(v)
    if rol_tarih and isinstance(v, (int, float)) and not isinstance(v, bool) and S.EXCEL_SERI[0] <= v < S.EXCEL_SERI[1]:
        return date(1899, 12, 30)
    return None


@dataclass
class Kalem:
    """Bakiye zincirindeki bir kalem: bir hareket satırı ya da bir devir satırı."""

    satir: int
    tutarlar: list[tuple[int, S.Tutar]] = field(default_factory=list)       # (sütun, okunan tutar)
    bakiye: S.Tutar | None = None
    bakiye_sutun: int | None = None
    isaretler: dict[int, int] = field(default_factory=dict)                  # sütun -> sütun adından/bayraktan/metinden işaret
    yon_adayi: int = 1
    # sonuç
    isaret: int = 1
    yeni_m: dict[int, Decimal] = field(default_factory=dict)                 # sütun -> yeni büyüklük
    yeni_bakiye: Decimal | None = None
    s: Decimal = Decimal(0)
    s_yeni: Decimal = Decimal(0)

    @property
    def m(self) -> Decimal:
        return sum((abs(t.deger) for _, t in self.tutarlar), Decimal(0))

    @property
    def aktif(self) -> list[tuple[int, S.Tutar]]:
        """Sıfırdan farklı tutar hücreleri ("0,00" yazılı karşı sütun hareket değildir)."""
        return [(j, t) for j, t in self.tutarlar if t.deger != 0]

    @property
    def tek(self) -> bool:
        return len(self.aktif) == 1


@dataclass
class Sonuc:
    satirlar: list[list[Any]]
    baslik_satiri: int | None
    roller: list[str]
    zincir: str            # "kuruldu" | "yok" | "kurulamadi"
    kalem_sayisi: int = 0
    kirik: int = 0         # özgün zincirde tutmayan adım sayısı (aynen korunur)


def baslik_bul(rows: list[list[Any]]) -> tuple[int | None, list[str]]:
    en_iyi, en_i, roller = 1, None, []
    for i, row in enumerate(rows[:MAX_BASLIK_ARAMA]):
        r = [baslik_rolu(c) for c in row]
        n = sum(1 for x in r if x not in ("diger",))
        if n > en_iyi and ("tarih" in r or "tutar" in r):
            en_iyi, en_i, roller = n, i, r
    return en_i, roller


def donustur(rows: list[list[Any]], m: Maskeleyici, sayfa: str = "") -> Sonuc:
    rows = [list(r) for r in rows]
    rapor = m.rapor
    h, roller = baslik_bul(rows)
    if h is None:
        rapor.uyarilar.append(f"{sayfa or 'Dosya'}: tablo başlığı tanınmadı; yalnız genel maskeleme yapıldı (bakiye zinciri kurulamadı)")
        out = []
        for i, r in enumerate(rows):
            satir = []
            for j, v in enumerate(r):
                m.konum = (sayfa, i + 1, j + 1)
                satir.append(_genel(m, v, "normal", sayfa, i + 1, j + 1, serbest=True))
            out.append(satir)
        return Sonuc(out, None, [], "yok")
    genislik = max(len(r) for r in rows)
    roller = roller + ["diger"] * (genislik - len(roller))
    govde = range(h + 1, len(rows))

    # Bayrak (B/A, D/C...) sütunları: başlıktan değil içerikten
    for j in range(genislik):
        if roller[j] in ("tarih", "bakiye", "tutar_ek", "keep", "sira"):
            continue
        degerler = [katla(str(rows[i][j])).strip() for i in govde if j < len(rows[i]) and not bos(rows[i][j])
                    and not isinstance(rows[i][j], (int, float))]
        if len(degerler) >= 2 and all(d in _BAYRAKLAR for d in degerler):
            roller[j] = "bayrak"
    tarih_sutunlari = [j for j in range(genislik) if roller[j] == "tarih"]
    tutar_sutunlari = [j for j in range(genislik) if roller[j] == "tutar"]
    bakiye_sutunu = next((j for j in range(genislik) if roller[j] == "bakiye"), None)
    bayrak_sutunu = next((j for j in range(genislik) if roller[j] == "bayrak"), None)
    ana_tarih = max(tarih_sutunlari, key=lambda j: sum(1 for i in govde if j < len(rows[i]) and _tarih_degeri(rows[i][j], True)),
                    default=None)
    for j in range(genislik):
        if roller[j] == "diger" and any(not bos(rows[i][j]) for i in govde if j < len(rows[i])):
            rapor.supheli_ekle(sayfa, h + 1, j + 1, "tanınmayan sütun: içeriği metin gibi maskelendi, ondalıklı sayılar ölçeklendi")

    # Satır sınıfları
    sinif: dict[int, str] = {}
    tur: dict[int, str | None] = {}
    for i in govde:
        r = rows[i] + [None] * (genislik - len(rows[i]))
        if all(bos(c) for c in r):
            sinif[i] = "bos"
            continue
        etiket = next((e for c in r if (e := ozet_etiketi(c)) is not None), None)
        if etiket is not None:
            sinif[i], tur[i] = "ozet", ozet_turu(etiket)
            continue
        tarihli = ana_tarih is not None and _tarih_degeri(r[ana_tarih], True) is not None
        paralı = any(not bos(r[j]) for j in tutar_sutunlari) or (bakiye_sutunu is not None and not bos(r[bakiye_sutunu]))
        sinif[i] = "hareket" if (tarihli or ana_tarih is None) and paralı else "diger"

    # Okuma
    m.ipucu = _ondalik_ipucu(rows, govde, [*tutar_sutunlari, *([bakiye_sutunu] if bakiye_sutunu is not None else [])])
    kalemler: dict[int, Kalem] = {}
    okunamayan: set[tuple[int, int]] = set()
    for i in govde:
        if sinif[i] not in ("hareket", "ozet"):
            continue
        r = rows[i] + [None] * (genislik - len(rows[i]))
        k = Kalem(satir=i)
        for j in tutar_sutunlari:
            if bos(r[j]):
                continue
            t = S.oku_tutar(r[j], m.ipucu)
            if t is None:
                okunamayan.add((i, j))
            else:
                k.tutarlar.append((j, t))
        if bakiye_sutunu is not None and not bos(r[bakiye_sutunu]):
            b = S.oku_tutar(r[bakiye_sutunu], m.ipucu)
            if b is None:
                okunamayan.add((i, bakiye_sutunu))
            else:
                k.bakiye, k.bakiye_sutun = b, bakiye_sutunu
        if sinif[i] == "ozet":
            if tur.get(i) == "acilis" and k.bakiye is not None and not k.tutarlar:
                kalemler[i] = k
            continue
        # işaret adayı: sütun adı, bayrak sütunu, metindeki işaret (bakiye zinciri bunu doğrular ya da düzeltir)
        for j, t in k.tutarlar:
            y = _yon_sozu(rows[h][j])
            if y is None and bayrak_sutunu is not None and not bos(r[bayrak_sutunu]):
                b = katla(str(r[bayrak_sutunu])).strip()
                y = -1 if b in _EKSI_BAYRAK else 1 if b in _ARTI_BAYRAK else None
            k.isaretler[j] = y if y is not None else (-1 if t.deger < 0 else 1)
        k.yon_adayi = next(iter(k.isaretler.values()), 1)
        kalemler[i] = k

    # Ondalık birimi: tablodaki en uzun GERÇEK ondalık ("12,500" iki hanelidir: sondaki sıfır yazım dolgusudur)
    tum = [t for k in kalemler.values() for _, t in k.tutarlar] + [k.bakiye for k in kalemler.values() if k.bakiye]
    hane = max([max(0, -t.deger.normalize().as_tuple().exponent) for t in tum] + [2 if any(t.hane > 0 for t in tum) else 0])
    birim = Decimal(1).scaleb(-hane)
    m.birim = birim
    m.varsayilan_binlik, m.varsayilan_ondalik = _sutun_bicimi(kalemler)

    zincir, kirik = _zincir_kur(kalemler, m)
    # Zincirde olmayan tek tutarlar da ölçeklensin
    for k in kalemler.values():
        for j, t in k.tutarlar:
            if j not in k.yeni_m:
                k.yeni_m[j] = S.olcek(abs(t.deger), m.carpan, _kuantum(t))

    # Dönüştürme
    out = [list(r) for r in rows]
    for i in range(h):
        out[i] = _baslik_satiri(m, rows[i], sayfa, i + 1)
    # Sütun başlıkları: sözcükler aynen (yapıdır); yalnız IBAN/e-posta/uzun numara gibi yapısal kimlikler maskelenir
    out[h] = [m.metin(v, "yapisal") if isinstance(v, str) else v for v in rows[h]]
    for i in govde:
        r = rows[i]
        o = out[i]
        s = sinif[i]
        if s == "bos":
            continue
        for j, v in enumerate(r):
            rol = roller[j] if j < len(roller) else "diger"
            m.konum = (sayfa, i + 1, j + 1)
            if bos(v) and not isinstance(v, (int, float)):
                continue
            if s in ("hareket", "ozet") and (i, j) in okunamayan:
                rapor.supheli_ekle(sayfa, i + 1, j + 1, "tutar okunamadı: rakamlar maskelendi")
                o[j] = m.metin(str(v), "tam") if isinstance(v, str) else v
                continue
            k = kalemler.get(i)
            if s == "hareket" and rol == "tarih":
                o[j] = _tarih_hucre(m, v, sayfa, i + 1, j + 1)
            elif k is not None and rol == "tutar" and j in k.yeni_m:
                t = next(t for jj, t in k.tutarlar if jj == j)
                rapor.say("tutar_olceklenen")
                if k.yeni_m[j] != abs(t.deger):
                    o[j] = S.yaz_tutar(t, k.yeni_m[j] if t.deger >= 0 else -k.yeni_m[j],
                                       binlik=m.varsayilan_binlik, ondalik=m.varsayilan_ondalik)
            elif k is not None and rol == "bakiye" and k.bakiye is not None and k.yeni_bakiye is not None:
                rapor.say("bakiye_yeniden")
                if k.yeni_bakiye != k.bakiye.deger:
                    o[j] = S.yaz_tutar(k.bakiye, k.yeni_bakiye, binlik=m.varsayilan_binlik, ondalik=m.varsayilan_ondalik)
            elif rol in ("tutar", "bakiye", "tutar_ek") or (s == "ozet" and S.oku_tutar(v, m.ipucu) is not None):
                o[j] = _para_hucre(m, v, tur.get(i), sayfa, i + 1, j + 1, rol)
            elif rol in ("bayrak", "keep", "sira"):
                continue
            elif s == "ozet":
                m.gecerli_tur = tur.get(i)
                o[j] = _genel(m, v, "normal", sayfa, i + 1, j + 1)
                m.gecerli_tur = None
            elif rol == "aciklama":
                o[j] = _metin_hucre(m, v, "normal")
            elif rol == "kisi":
                o[j] = _metin_hucre(m, v, "tam")
            elif rol == "hesapkodu" or (rol == "ref" and isinstance(v, str) and _HESAP_KODU.fullmatch(v.strip())):
                o[j] = _hesap_kodu(m, v)
            elif rol == "ref":
                o[j] = _metin_hucre(m, v, "ref")
            else:
                o[j] = _genel(m, v, "normal", sayfa, i + 1, j + 1)
    m.gecerli_tur = None
    return Sonuc(out, h, roller, zincir, len(kalemler), kirik)


# ── Zincir ───────────────────────────────────────────────────────────────────────────────────────────────

def _kuantum(t: S.Tutar) -> Decimal:
    """Bir tutar hücresinin yuvarlama birimi: kendi gerçek ondalık hane sayısı (en az 2; tam sayı hücre tam sayı kalır)."""
    gercek = max(0, -t.deger.normalize().as_tuple().exponent)
    return Decimal(1).scaleb(-max(gercek, 2 if t.hane > 0 else 0))


def _ondalik_ipucu(rows: list[list[Any]], govde: range, sutunlar: list[int]) -> str | None:
    """Dosyanın ondalık ayracı, tutar/bakiye sütunlarında KANITLI hücrelerden: iki ayraç birden olan ("1.234,56") ya da tek ayracı 3 hane
    DIŞINDA hane izleyen ("12,5", "1250.50") hücreler. İki ayraç da kanıtlanıyorsa (karışık dosya) kanıt yok sayılır."""
    bulunan: set[str] = set()
    for i in govde:
        for j in sutunlar:
            v = rows[i][j] if j < len(rows[i]) else None
            if not isinstance(v, str):
                continue
            g = re.search(r"\d[\d.,\s\u00a0']*\d|\d", v)
            if not g:
                continue
            t = re.sub(r"[\s\u00a0']", "", g.group(0))
            if "." in t and "," in t:
                bulunan.add("." if t.rfind(".") > t.rfind(",") else ",")
            else:
                for ayrac in (".", ","):
                    if t.count(ayrac) == 1 and len(t.split(ayrac)[1]) != 3:
                        bulunan.add(ayrac)
    return next(iter(bulunan)) if len(bulunan) == 1 else None


def _sutun_bicimi(kalemler: dict[int, Kalem]) -> tuple[str | None, str]:
    """Dosyanın baskın binlik/ondalık ayracı (bir hücrede kanıt yokken kullanılır). Binlik kanıtı yoksa gruplama yapılmaz."""
    from collections import Counter

    b: Counter[str] = Counter()
    o: Counter[str] = Counter()
    for k in kalemler.values():
        for t in [*(t for _, t in k.tutarlar), *([k.bakiye] if k.bakiye else [])]:
            if t.sayisal:
                continue
            if t.binlik:
                b[t.binlik] += 1
            if t.ondalik:
                o[t.ondalik] += 1
    return (b.most_common(1)[0][0] if b else None), (o.most_common(1)[0][0] if o else ",")


def _zincir_kur(kalemler: dict[int, Kalem], m: Maskeleyici) -> tuple[str, int]:
    sirali = [kalemler[i] for i in sorted(kalemler)]
    if not any(k.bakiye is not None for k in sirali):
        return "yok", 0
    birim, f = m.birim, m.carpan

    def uyum(liste: list[Kalem]) -> int:
        n = 0
        for a, b in pairwise(liste):
            if a.bakiye is not None and b.bakiye is not None and abs(b.bakiye.deger - a.bakiye.deger) == b.m:
                n += 1
        return n

    ileri, geri = uyum(sirali), uyum(sirali[::-1])
    kron = sirali[::-1] if geri > ileri else sirali

    son_b: Decimal | None = None
    son_b_yeni = Decimal(0)
    bekleyen = bekleyen_yeni = Decimal(0)
    acilis: tuple[Decimal, Decimal] | None = None
    kirik = 0
    for k in kron:
        # işaret: bakiye zinciri belirler; zincir yoksa sütun adı / bayrak / metindeki işaret
        aday_isaretler = {j: k.isaretler.get(j, 1) for j, _ in k.aktif}
        if k.bakiye is not None and son_b is not None and k.aktif:
            ust = son_b + bekleyen
            gercek = k.bakiye.deger
            adaylar = [aday_isaretler, {j: -v for j, v in aday_isaretler.items()}] if len(k.aktif) > 1 else [{k.aktif[0][0]: 1}, {k.aktif[0][0]: -1}]
            secilen = None
            for ad in adaylar:
                if ust + sum((ad[j] * abs(t.deger) for j, t in k.aktif), Decimal(0)) == gercek:
                    secilen = ad
                    break
            if secilen is None:
                secilen = aday_isaretler
            k.isaretler.update(secilen)
        for j, t in k.tutarlar:
            k.yeni_m[j] = S.olcek(abs(t.deger), f, _kuantum(t))
        k.s = sum((k.isaretler.get(j, 1) * abs(t.deger) for j, t in k.aktif), Decimal(0))
        k.s_yeni = sum((k.isaretler.get(j, 1) * k.yeni_m[j] for j, t in k.aktif), Decimal(0))
        if k.bakiye is not None:
            b = k.bakiye.deger
            if son_b is None:
                ac = b - bekleyen - k.s
                ac_yeni = S.olcek(ac, f, birim)
                acilis = (ac, ac_yeni)
                k.yeni_bakiye = ac_yeni + bekleyen_yeni + k.s_yeni
            else:
                d = b - (son_b + bekleyen + k.s)
                if d != 0:
                    kirik += 1
                k.yeni_bakiye = son_b_yeni + bekleyen_yeni + k.s_yeni + (S.olcek(d, f, birim) if d else Decimal(0))
            son_b, son_b_yeni = b, k.yeni_bakiye
            bekleyen = bekleyen_yeni = Decimal(0)
        else:
            bekleyen += k.s
            bekleyen_yeni += k.s_yeni
    # Özet satırları için bilinen değerler
    a = m.anahtarlar
    if acilis:
        a["opening"] = (abs(acilis[0]), abs(acilis[1]))
    if son_b is not None:
        a["closing"] = (abs(son_b), abs(son_b_yeni))
    hareketler = [k for k in kron if k.tutarlar]
    cikis = sum((abs(k.s) for k in hareketler if k.s < 0), Decimal(0))
    giris = sum((k.s for k in hareketler if k.s > 0), Decimal(0))
    cikis_y = sum((abs(k.s_yeni) for k in hareketler if k.s < 0), Decimal(0))
    giris_y = sum((k.s_yeni for k in hareketler if k.s > 0), Decimal(0))
    a["out"], a["in"] = (cikis, cikis_y), (giris, giris_y)
    net, net_y = giris - cikis, giris_y - cikis_y
    a["net"] = (abs(net), abs(net_y))
    return "kuruldu", kirik


# ── Hücreler ─────────────────────────────────────────────────────────────────────────────────────────────

_HESAP_KODU = re.compile(r"[1-9]\d{2}(?:[.\-]\d{1,6})*")


def _hesap_kodu(m: Maskeleyici, v: Any) -> Any:
    """Hesap planı kodu: ana hesap (ilk 3 hane: 102, 320, 600...) aynen; alt hesap hanelerinin ucu (cari kodu olabilir) maskelenir."""
    if not isinstance(v, str):
        return v
    mt = re.match(r"(\s*[1-9]\d{2})(.*)$", v, re.DOTALL)
    if not mt:
        return m.metin(v, "ref")
    m.rapor.say("hesap_kodu_alt")
    return mt.group(1) + re.sub(r"\d+", lambda x: m.takma.rakam(x.group(0), "hk"), mt.group(2))


def _metin_hucre(m: Maskeleyici, v: Any, kip: str) -> Any:
    if isinstance(v, str):
        return m.metin(v, kip)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        s = str(int(v)) if float(v).is_integer() else ""
        if len(s) >= 3:                       # sayı olarak yazılmış bir numara (dekont no, hesap no)
            m.rapor.say("referans")
            return int(m.takma.rakam(s, "ref"))
    return v


def _tarih_hucre(m: Maskeleyici, v: Any, sayfa: str, satir: int, sutun: int) -> Any:
    if isinstance(v, (datetime, date)):
        if m.gun:
            m.rapor.say("tarih_kaydirilan")
        return S.kaydir_nesne(v, m.gun)
    if isinstance(v, (int, float)) and not isinstance(v, bool) and S.EXCEL_SERI[0] <= v < S.EXCEL_SERI[1]:
        if m.gun:
            m.rapor.say("tarih_kaydirilan")
        return v + m.gun
    if isinstance(v, str):
        yeni = S.kaydir_tarih_metni(v, m.gun) if m.gun else (v if S.oku_tarih(v) else None)
        if yeni is not None:
            if m.gun:
                m.rapor.say("tarih_kaydirilan")
            return yeni
        m.rapor.supheli_ekle(sayfa, satir, sutun, "tarih sütununda okunamayan hücre: rakamlar maskelendi")
        return m.metin(v, "tam")
    return v


def _para_hucre(m: Maskeleyici, v: Any, tur: str | None, sayfa: str, satir: int, sutun: int, rol: str) -> Any:
    t = S.oku_tutar(v, m.ipucu)
    if t is None:
        if isinstance(v, str):
            m.rapor.supheli_ekle(sayfa, satir, sutun, "tutar okunamadı: rakamlar maskelendi")
            return m.metin(v, "tam")
        return v
    yeni = m.tutar_degeri(t.deger, tur)
    m.rapor.say("tutar_olceklenen")
    if m.carpan == 1 and yeni == t.deger:
        return v
    return S.yaz_tutar(t, yeni, binlik=m.varsayilan_binlik, ondalik=m.varsayilan_ondalik)


def _genel(m: Maskeleyici, v: Any, kip: str, sayfa: str, satir: int, sutun: int, serbest: bool = False) -> Any:
    """Rolü bilinmeyen hücre."""
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (datetime, date)):
        if m.gun:
            m.rapor.say("tarih_kaydirilan")
        return S.kaydir_nesne(v, m.gun)
    if isinstance(v, (int, float)):
        if isinstance(v, float) and not v.is_integer():
            m.rapor.say("tutar_olceklenen")
            t = S.oku_tutar(v, m.ipucu)
            return S.yaz_tutar(t, m.tutar_degeri(t.deger), binlik=None, ondalik=".") if t and m.carpan != 1 else v
        return v
    if not isinstance(v, str) or not v.strip():
        return v
    if (yeni := (S.kaydir_tarih_metni(v, m.gun) if m.gun else None)) is not None:
        m.rapor.say("tarih_kaydirilan")
        return yeni
    if S.oku_tarih(v):
        return v
    t = S.oku_tutar(v, m.ipucu)
    if t is not None and (t.ondalik or t.binlik or t.on.strip() or t.son.strip()) and not serbest:
        return _para_hucre(m, v, m.gecerli_tur, sayfa, satir, sutun, "diger")
    if t is not None and serbest and (t.ondalik or t.binlik):
        return _para_hucre(m, v, m.gecerli_tur, sayfa, satir, sutun, "diger")
    return m.metin(v, kip)


def _baslik_satiri(m: Maskeleyici, row: list[Any], sayfa: str, satir: int) -> list[Any]:
    """Başlık bölümünün bir satırı: "Etiket: değer" ya da yan yana etiket | değer."""
    out = list(row)
    bekleyen: str | None = None
    tur: str | None = None
    for j, v in enumerate(row):
        m.konum = (sayfa, satir, j + 1)
        if bos(v) and not isinstance(v, (int, float, datetime, date)):
            continue
        if isinstance(v, str):
            if bekleyen:
                out[j] = m.metin(v, bekleyen)
                if bekleyen == "tam":
                    m.rapor.say("baslik_alani")
                bekleyen = None
                tur = None
                continue
            et = ozet_etiketi(v)
            if et and S.oku_tutar(v, m.ipucu) is None:
                tur = ozet_turu(et)
                out[j] = v
                continue
            if tur and S.oku_tutar(v, m.ipucu) is not None:
                out[j] = _para_hucre(m, v, tur, sayfa, satir, j + 1, "diger")
                tur = None
                continue
            yeni, kip = m.baslik_metni(v)
            out[j] = yeni
            bekleyen = kip
            continue
        if isinstance(v, (datetime, date)):
            out[j] = _genel(m, v, "normal", sayfa, satir, j + 1)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            if tur:
                out[j] = _para_hucre(m, v, tur, sayfa, satir, j + 1, "diger")
                tur = None
            elif bekleyen:
                out[j] = _metin_hucre(m, v, bekleyen)
                bekleyen = None
            else:
                out[j] = _genel(m, v, "normal", sayfa, satir, j + 1)
    return out
