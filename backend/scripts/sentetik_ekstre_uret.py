#!/usr/bin/env python3
"""Sentetik banka ekstresi derlemi: okuyucuyu zorlayan dosyalar ve her birinin KESİN beklenen sonucu.

Çalıştırma (depo kökünden):
    python backend/scripts/sentetik_ekstre_uret.py            # dosyaları yazar
    python backend/scripts/sentetik_ekstre_uret.py --check    # diskteki dosyalar üretecle aynı mı (CI)

Çıktı: backend/tests/fixtures/ekstre_sentetik/  (her dosya + manifest.json).

DÜRÜSTLÜK NOTU. Buradaki hiçbir dosya gerçek bir bankadan alınmadı. Düzenler (sütun adları, kodlama, sayı ve
tarih biçimi), depodaki ayrıştırıcıların beklediği şekilden ve Türk bankalarının dışa aktarımlarında yaygın olan
biçimlerden TÜRETİLDİ. Her fixture "sentetik, gerçek banka dosyasından doğrulanmadı" diye işaretlidir; bir bankanın
adının dosya adında geçmesi, o bankanın gerçek dosyasının böyle olduğu anlamına GELMEZ. Gerçek dosya geldiğinde
docs/pilot/ilk-gercek-ekstre-kontrol-listesi.md izlenir.

Veri tamamen uydurmadır: firma ve karşı taraf adları kurgudur (gerçek kişi/firma yok); IBAN, IBAN belgelerinde ve
eğitim materyallerinde kullanılan ÖRNEK IBAN'dır; tutarlar tohumlu rastgeledir. Saat okunmaz: tohum sabittir, aynı
betik aynı baytları üretir.

Beklenen sonuç (manifest.json) üreteçten gelir, ayrıştırıcıdan değil. `sonuc`:
    kabul         her satır aynen kabul edilir (bekleyen satır yok)
    karma         `satirlar[*].beklenen` satır satır söyler (kabul | bekle)
    dosya_bekler  yön/biçim tek başına kanıtlanamaz: hiçbir satır kabul edilmez, hepsi bir nedenle bekler
    red           dosya okunamaz: satır yok, kullanıcıya söylenen bir ileti var
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
import re
import sys
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

SEED = 20261204
CIKTI = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ekstre_sentetik"
ETIKET = "sentetik, gerçek banka dosyasından doğrulanmadı"
SABIT_ZAMAN = datetime(2026, 1, 1, 0, 0, 0)    # xlsx üst verisi: sabit

FIRMA = "ÖRNEK TEST TİCARET A.Ş. (KURGU)"
ORNEK_IBAN = "TR33 0006 1005 1978 6457 8413 26"   # IBAN belgelerinde geçen örnek IBAN (sağlama toplamı geçerli)
KARSI = [
    "Deneme Gıda Ltd. Şti.", "Sahte Lojistik San. Tic. A.Ş.", "Hayali Yazılım Hizmetleri A.Ş.",
    "Örnek Kırtasiye Ltd. Şti.", "Kurgusal İnşaat Taah. A.Ş.", "Uydurma Çelik Ürünleri A.Ş.",
    "Işıl Örnek Danışmanlık (kurgu)", "Öğrenci Test Yayınları Ltd.", "Çiğdem Kurgu Tekstil San.",
    "Ğ Deneme Ağaç İşleri Ltd. Şti.",
]
# (işlem adı, yön: +1 giriş / -1 çıkış). İ/ı/ş/ğ/ü/ö/ç bilerek bol.
ISLEMLER = [
    ("HAVALE-GELEN", 1), ("FAST-GELEN", 1), ("POS TAHSİLATI", 1), ("ÇEK TAHSİLATI", 1), ("İADE-GELEN", 1),
    ("EFT-GİDEN", -1), ("KİRA ÖDEMESİ", -1), ("MAAŞ ÖDEMESİ", -1), ("KDV ÖDEMESİ", -1), ("KOMİSYON", -1),
    ("FATURA ÖDEMESİ", -1), ("VİRMAN-GİDEN", -1),
]
ACILIS = 500_000_000      # 5.000.000,00


@dataclass
class Hareket:
    tarih: date
    aciklama: str
    kurus: int                 # işaretli: + giriş, - çıkış
    para: str = "TRY"
    bakiye: int | None = None  # bu satırdan SONRAKİ bakiye (kuruş)
    saat: str = "10:15:30"
    ref: str = ""


def hareketler(kimlik: str, n: int, ilk: date, acilis: int = ACILIS, *, para: str = "TRY",
               gun_atla: tuple[int, int] = (0, 3), ozel: dict[int, int] | None = None,
               tam_lira: bool = False) -> list[Hareket]:
    """`n` hareket, kronolojik; `ozel` {indeks: işaretli kuruş} ile belirli tutarlar zorlanır."""
    rng = random.Random(f"{SEED}:{kimlik}")
    out: list[Hareket] = []
    gun, bak = ilk, acilis
    for i in range(1, n + 1):
        gun += timedelta(days=rng.randint(*gun_atla))
        islem, yon = rng.choice(ISLEMLER)
        kademe = rng.choice([0, 1, 1, 2])
        kurus = (rng.randint(500, 99_999), rng.randint(100_000, 9_999_999), rng.randint(10_000_000, 90_000_000))[kademe]
        if tam_lira:
            kurus = max(100, kurus // 100 * 100)
        kurus *= yon
        if ozel and i - 1 in ozel:
            kurus = ozel[i - 1]
        bak += kurus
        ref = f"R{i:03d}"
        out.append(Hareket(gun, f"{islem} {rng.choice(KARSI)} {ref}", kurus, para, bak,
                           f"{rng.randint(8, 17):02d}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}", ref))
    return out


def yeniden_bakiye(hs: list[Hareket], acilis: int = ACILIS) -> list[Hareket]:
    bak = acilis
    out = []
    for h in hs:
        bak += h.kurus
        out.append(Hareket(h.tarih, h.aciklama, h.kurus, h.para, bak, h.saat, h.ref))
    return out


# ── sayı / tarih yazımı ──────────────────────────────────────────────────────

def sayi_yaz(kurus: int, stil: str = "tr") -> str:
    """Büyüklüğü yazar (işaret ayrı: `isaretle`)."""
    tam, kus = divmod(abs(kurus), 100)
    if stil == "tr":
        return f"{tam:,}".replace(",", ".") + f",{kus:02d}"
    if stil == "en":
        return f"{tam:,}.{kus:02d}"
    if stil == "duz":
        return f"{tam}.{kus:02d}"
    if stil == "duz_virgul":
        return f"{tam},{kus:02d}"
    if stil == "bosluk":
        return f"{tam:,}".replace(",", " ") + f",{kus:02d}"
    if stil == "tam_lira_tr":      # kuruşsuz, binlik noktalı: "1.234"
        return f"{tam:,}".replace(",", ".")
    if stil == "ucondalik":        # geçersiz hassasiyet (TL'de 3 hane yoktur)
        return f"{tam:,}".replace(",", ".") + f",{kus:02d}7"
    raise ValueError(stil)


def isaretle(metin: str, negatif: bool, stil: str) -> str:
    if not negatif:
        return {"arti_eksi": "+" + metin, "tl": metin + " TL"}.get(stil, metin)
    return {"eksi": "-" + metin, "sonda": metin + "-", "parantez": f"({metin})", "arti_eksi": "-" + metin,
            "tl": "-" + metin + " TL", "unicode_eksi": "−" + metin, "em_cizgi": "—" + metin}[stil]


def tarih_yaz(d: date, stil: str, saat: str = "10:15:30") -> str:
    return {
        "gg.aa.yyyy": d.strftime("%d.%m.%Y"), "gg/aa/yyyy": d.strftime("%d/%m/%Y"), "gg/aa/yy": d.strftime("%d/%m/%y"),
        "gg.aa.yy": d.strftime("%d.%m.%y"), "yyyy-aa-gg": d.isoformat(), "gg-aa-yyyy": d.strftime("%d-%m-%Y"),
        "aa/gg/yyyy": d.strftime("%m/%d/%Y"), "gg.aa.yyyy ss:dd:sn": f"{d.strftime('%d.%m.%Y')} {saat}",
        "gg.aa.yyyy ss:dd": f"{d.strftime('%d.%m.%Y')} {saat[:5]}", "yyyy-aa-ggTss:dd:sn": f"{d.isoformat()}T{saat}",
        "yyyy-aa-gg ss:dd:sn": f"{d.isoformat()} {saat}", "gg.aa": d.strftime("%d.%m"),
    }[stil]


# ── tablo düzeni ─────────────────────────────────────────────────────────────

CIFTLER = {
    "borc_alacak": ("Borç", "Alacak"), "cikan_giren": ("Çıkan", "Giren"), "giden_gelen": ("Giden", "Gelen"),
    "cikis_giris": ("Çıkış", "Giriş"), "odeme_tahsilat": ("Ödeme", "Tahsilat"), "debit_credit": ("Debit", "Credit"),
    "withdrawal_deposit": ("Withdrawal", "Deposit"),
}
DEFTER_SOZCUKLERI = {"borc_alacak", "debit_credit"}     # kimin defteri? Bakiye zinciri olmadan yön kanıtlanamaz
ISARETCILER = {"ba": ("B", "A"), "borc_alacak": ("Borç", "Alacak"), "dc": ("D", "C"), "gc": ("Çıkış", "Giriş")}
ISARETCI_DEFTER = {"ba", "borc_alacak", "dc"}
ISARETCI_BASLIK = {"ba": "B/A", "borc_alacak": "Borç/Alacak", "dc": "D/C", "gc": "İşlem Yönü"}
BASLIK_ADLARI = {
    "turkce": {"tarih": "Tarih", "valor": "Valör", "saat": "Saat", "aciklama": "Açıklama", "tutar": "Tutar", "bakiye": "Bakiye", "para": "Para Birimi", "sube": "Şube", "fisno": "Fiş No"},
    "buyuk": {"tarih": "İŞLEM TARİHİ", "valor": "VALÖR", "saat": "SAAT", "aciklama": "AÇIKLAMA", "tutar": "TUTAR", "bakiye": "BAKİYE", "para": "PARA BİRİMİ", "sube": "ŞUBE", "fisno": "FİŞ NO"},
    "kucuk": {"tarih": "işlem tarihi", "valor": "valör", "saat": "saat", "aciklama": "açıklama", "tutar": "tutar", "bakiye": "bakiye", "para": "para birimi", "sube": "şube", "fisno": "fiş no"},
    "ascii": {"tarih": "ISLEM TARIHI", "valor": "VALOR", "saat": "SAAT", "aciklama": "ACIKLAMA", "tutar": "TUTAR", "bakiye": "BAKIYE", "para": "PARA BIRIMI", "sube": "SUBE", "fisno": "FIS NO"},
    "valor_tarihi": {"tarih": "İşlem Tarihi", "valor": "Valör Tarihi", "saat": "Saat", "aciklama": "Açıklama", "tutar": "Tutar", "bakiye": "Bakiye", "para": "Para Birimi", "sube": "Şube", "fisno": "Fiş No"},
    "ingilizce": {"tarih": "Date", "valor": "Value Date", "saat": "Time", "aciklama": "Description", "tutar": "Amount", "bakiye": "Balance", "para": "Currency", "sube": "Branch", "fisno": "Receipt No"},
}


@dataclass
class Bicim:
    """Bir dosyanın görünüşü; içeriği (hareketler) ayrıdır."""
    ayirici: str = ";"
    kodlama: str = "utf-8"
    satir_sonu: str = "\r\n"
    sayi: str = "tr"
    isaret: str = "eksi"
    tarih: str = "gg.aa.yyyy"
    duzen: str = "imzali"            # imzali | cift | isaretci
    cift: str = "borc_alacak"
    isaretci: str = "ba"
    bos_hucre: str = ""
    bakiye: bool = True
    valor: bool = False
    valor_once: bool = False        # Valör sütunu İşlem Tarihi'nden ÖNCE
    saat_sutunu: bool = False
    para_sutunu: bool = False
    ekstra_sutunlar: bool = False
    baslik: str = "turkce"
    bakiye_once: bool = False        # Bakiye sütunu Tutar'dan önce
    tirnak_hepsi: bool = False
    ust_satirlar: bool = False
    ust_donem: str = ""
    ust_para: str = ""
    devreden: bool = False
    altbilgi: str = ""               # f1 | f2 | f3 | f4 | kapanis | f1_f3
    tekrar_baslik: int = 0
    sayfa_satiri: bool = False
    bos_satirlar: bool = False
    ters_sira: bool = False
    karisik_sira: bool = False
    hizalama: dict[str, Any] = field(default_factory=dict)


def sutunlar(b: Bicim) -> list[str]:
    """Sütun kimlikleri, dosyadaki sırayla."""
    c = ["tarih"] + (["valor"] if b.valor else []) + (["saat"] if b.saat_sutunu else []) + ["aciklama"]
    if b.valor and b.valor_once:
        c = ["valor", "tarih", *c[2:]]
    if b.bakiye and b.bakiye_once:
        c.append("bakiye")
    if b.duzen == "imzali":
        c.append("tutar")
    elif b.duzen == "isaretci":
        c += ["tutar", "yon"]
    else:
        c += ["borc", "alacak"]
    if b.para_sutunu:
        c.append("para")
    if b.ekstra_sutunlar:
        c += ["sube", "fisno"]
    if b.bakiye and not b.bakiye_once:
        c.append("bakiye")
    return c


def baslik_metni(b: Bicim, kimlik: str) -> str:
    ad = BASLIK_ADLARI[b.baslik]
    if kimlik in ad:
        return ad[kimlik]
    if kimlik == "yon":
        return ISARETCI_BASLIK[b.isaretci]
    cift = CIFTLER[b.cift]
    metin = cift[0] if kimlik == "borc" else cift[1]
    return metin.upper() if b.baslik == "buyuk" else metin


def hucre(h: Hareket, b: Bicim, kimlik: str, sira: int) -> str:
    neg = h.kurus < 0
    if kimlik == "tarih":
        return tarih_yaz(h.tarih, b.tarih, h.saat)
    if kimlik == "valor":
        return tarih_yaz(h.tarih + timedelta(days=1), b.tarih, h.saat)
    if kimlik == "saat":
        return h.saat
    if kimlik == "aciklama":
        return h.aciklama
    if kimlik == "tutar":
        if b.duzen == "imzali":
            return isaretle(sayi_yaz(h.kurus, b.sayi), neg, b.isaret)
        return sayi_yaz(h.kurus, b.sayi)
    if kimlik == "yon":
        cikis, giris = ISARETCILER[b.isaretci]
        return cikis if neg else giris
    if kimlik == "borc":
        return sayi_yaz(h.kurus, b.sayi) if neg else b.bos_hucre
    if kimlik == "alacak":
        return b.bos_hucre if neg else sayi_yaz(h.kurus, b.sayi)
    if kimlik == "para":
        return h.para
    if kimlik == "sube":
        return str(100 + sira % 7)
    if kimlik == "fisno":
        return f"FS{sira:05d}"
    if kimlik == "bakiye":
        bak = h.bakiye or 0
        return isaretle(sayi_yaz(bak, b.sayi), bak < 0, b.isaret if bak < 0 else "eksi")
    raise ValueError(kimlik)


def tablo_uret(hs: list[Hareket], b: Bicim, acilis: int | None) -> tuple[list[list[str]], int]:
    """(satırlar, başlık satırının indeksi). `hs` dosya sırasında."""
    rows: list[list[str]] = []
    if b.ust_satirlar:
        rows += [[FIRMA + " - HESAP HAREKETLERİ"], ["IBAN", ORNEK_IBAN]]
        if b.ust_donem:
            rows.append(["Dönem", b.ust_donem])
        if b.ust_para:
            rows.append(["Hesap Para Birimi", b.ust_para])
        rows.append([])
    kol = sutunlar(b)
    baslik = [baslik_metni(b, k) for k in kol]
    baslik_i = len(rows)
    rows.append(baslik)
    if b.devreden and acilis is not None and b.bakiye:
        satir = [""] * len(kol)
        satir[kol.index("aciklama")] = "Devreden Bakiye"
        satir[kol.index("bakiye")] = sayi_yaz(acilis, b.sayi)
        rows.append(satir)
    for i, h in enumerate(hs, 1):
        if b.tekrar_baslik and i > 1 and (i - 1) % b.tekrar_baslik == 0:
            if b.sayfa_satiri:
                rows.append([f"Sayfa {(i - 1) // b.tekrar_baslik + 1}"])
            rows.append([])
            rows.append(list(baslik))
        rows.append([hucre(h, b, k, i) for k in kol])
        if b.bos_satirlar and i % 4 == 0:
            rows.append([])
    rows += altbilgi(hs, b, kol)
    return rows, baslik_i


def altbilgi(hs: list[Hareket], b: Bicim, kol: list[str]) -> list[list[str]]:
    if not b.altbilgi:
        return []
    giris = sum(h.kurus for h in hs if h.kurus > 0)
    cikis = -sum(h.kurus for h in hs if h.kurus < 0)
    kronolojik = max(hs, key=lambda h: (h.tarih, h.ref)) if hs else None
    kapanis = kronolojik.bakiye if kronolojik else 0
    out: list[list[str]] = [[]]

    def satir(**ver: str) -> list[str]:
        s = [""] * len(kol)
        for k, v in ver.items():
            s[kol.index(k)] = v
        return s

    toplam_tutarlar: dict[str, str] = (
        {"borc": sayi_yaz(cikis, b.sayi), "alacak": sayi_yaz(giris, b.sayi)} if b.duzen == "cift"
        else {"tutar": isaretle(sayi_yaz(giris - cikis, b.sayi), giris < cikis, b.isaret) if b.duzen == "imzali"
              else sayi_yaz(giris + cikis, b.sayi)})
    if b.altbilgi in ("f1", "f1_f3"):
        out.append(satir(tarih="TOPLAM", **toplam_tutarlar))
    if b.altbilgi == "f2":
        out.append(satir(aciklama="TOPLAM", **toplam_tutarlar))
    if b.altbilgi in ("f3", "f1_f3") and b.bakiye:
        out.append(satir(aciklama="Dönem Sonu Bakiye", bakiye=sayi_yaz(kapanis or 0, b.sayi)))
    if b.altbilgi == "kapanis" and b.bakiye and kronolojik:
        out.append(satir(tarih=tarih_yaz(kronolojik.tarih, b.tarih), aciklama="Kapanış Bakiyesi", bakiye=sayi_yaz(kapanis or 0, b.sayi)))
    if b.altbilgi == "f4":
        out.append(satir(aciklama=f"Toplam Borç: {sayi_yaz(cikis, b.sayi)} Toplam Alacak: {sayi_yaz(giris, b.sayi)}"))
    return out


# ── dosyaya yazma ─────────────────────────────────────────────────────────────

def csv_baytlari(rows: list[list[str]], b: Bicim) -> bytes:
    out = io.StringIO()
    w = csv.writer(out, delimiter=b.ayirici, lineterminator=b.satir_sonu,
                   quoting=csv.QUOTE_ALL if b.tirnak_hepsi else csv.QUOTE_MINIMAL)
    for r in rows:
        w.writerow(r)
    metin = out.getvalue()
    k = b.kodlama
    if k == "utf-16le-bom":
        return b"\xff\xfe" + metin.encode("utf-16-le")
    if k == "utf-16be-bom":
        return b"\xfe\xff" + metin.encode("utf-16-be")
    return metin.encode(k)


def _sabit_zip(veri: bytes) -> bytes:
    """openpyxl'in zip'ini sabit zaman damgalarıyla yeniden yaz (aynı içerik)."""
    src = zipfile.ZipFile(io.BytesIO(veri))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for ad in sorted(src.namelist()):
            zi = zipfile.ZipInfo(ad, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            icerik = src.read(ad)
            if ad == "docProps/core.xml":    # openpyxl `modified` alanına kaydetme anını yazar: sabitlenir
                icerik = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)", rb"\g<1>2026-01-01T00:00:00Z\g<2>", icerik)
            dst.writestr(zi, icerik)
    return buf.getvalue()


def xlsx_baytlari(rows: list[list[Any]], hs: list[Hareket], b: Bicim, baslik_i: int, *, sayisal: bool,
                  tarih_hucresi: bool, birlesik_baslik: bool, iki_sayfa: bool) -> bytes:
    """`sayisal`: tutar/bakiye gerçek sayı hücresi; `tarih_hucresi`: tarihler gerçek tarih hücresi."""
    from openpyxl import Workbook

    wb = Workbook()
    wb.properties.created = SABIT_ZAMAN
    wb.properties.modified = SABIT_ZAMAN
    wb.properties.creator = "sentetik"
    ws = wb.active
    ws.title = "Hareketler"
    if iki_sayfa:
        ozet = wb.create_sheet("Özet", 0)
        ozet.append(["Hesap Özeti (sentetik)"])
        ozet.append(["Toplam Giriş", sum(h.kurus for h in hs if h.kurus > 0) / 100])
        ozet.append(["Toplam Çıkış", -sum(h.kurus for h in hs if h.kurus < 0) / 100])
    kol = sutunlar(b)
    by_ref = {h.ref: h for h in hs}
    for i, r in enumerate(rows):
        r = list(r)
        ref = r[kol.index("aciklama")].rsplit(" ", 1)[-1] if len(r) == len(kol) and i > baslik_i else None
        if ref in by_ref and (sayisal or tarih_hucresi):
            h = by_ref[ref]
            for j, k in enumerate(kol):
                if tarih_hucresi and k in ("tarih", "valor"):
                    d = h.tarih + timedelta(days=1 if k == "valor" else 0)
                    r[j] = datetime(d.year, d.month, d.day)
                if sayisal and k == "tutar":
                    r[j] = (h.kurus if b.duzen == "imzali" else abs(h.kurus)) / 100
                if sayisal and k == "bakiye" and r[j] != "":
                    r[j] = (h.bakiye or 0) / 100
                if sayisal and k in ("borc", "alacak") and r[j] != "":
                    r[j] = abs(h.kurus) / 100
        ws.append(r)
    if birlesik_baslik:
        ws.insert_rows(1)
        ws["A1"] = FIRMA + " - HESAP HAREKETLERİ"
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(kol))
    buf = io.BytesIO()
    wb.save(buf)
    return _sabit_zip(buf.getvalue())


# ── beklenen sonuç ────────────────────────────────────────────────────────────

@dataclass
class Fixture:
    kimlik: str
    grup: str
    aciklama: str
    uzanti: str
    veri: bytes
    beklenen: dict[str, Any]


def _beklenen_dosya(b: Bicim) -> tuple[str, str]:
    """(sonuç, neden): düzen ve bakiye sütununa göre belgelenmiş tasarım davranışı (parsers/direction.py)."""
    if b.bakiye:
        return "kabul", ""
    if b.duzen == "imzali":
        return "dosya_bekler", "sign_unconfirmed"
    if b.duzen == "cift":
        return ("dosya_bekler", "convention_unverified") if b.cift in DEFTER_SOZCUKLERI else ("kabul", "")
    return ("dosya_bekler", "convention_unverified") if b.isaretci in ISARETCI_DEFTER else ("kabul", "")


def manifest(hs: list[Hareket], b: Bicim, acilis: int | None, *, sonuc: str | None = None, neden: str = "",
             satir_bekle: dict[str, str] | None = None, para_belirtilen: bool = True, zincir: str | None = None,
             kapanis: Any = "otomatik", satir_neden: dict[str, str] | None = None) -> dict[str, Any]:
    varsayilan, v_neden = _beklenen_dosya(b)
    sonuc = sonuc or varsayilan
    neden = neden or (v_neden if sonuc == "dosya_bekler" else "")
    satir_bekle = satir_bekle or {}
    satirlar = []
    for h in hs:
        bekle = sonuc == "dosya_bekler" or h.ref in satir_bekle
        satirlar.append({
            "ref": h.ref, "tarih": h.tarih.isoformat(), "tutar_kurus": abs(h.kurus),
            "yon": "income" if h.kurus > 0 else "expense", "bakiye_kurus": h.bakiye if b.bakiye else None,
            "para": h.para, "aciklama": h.aciklama, "beklenen": "bekle" if bekle else "kabul",
            "neden": satir_bekle.get(h.ref, neden) if bekle else "",
        })
    kabul = [h for h, s in zip(hs, satirlar, strict=True) if s["beklenen"] == "kabul"]
    kron = max(hs, key=lambda h: (h.tarih, h.ref)) if hs else None
    return {
        "sonuc": sonuc if not satir_bekle or sonuc == "dosya_bekler" else "karma", "neden": neden, "satirlar": satirlar,
        "bakiye_sutunu": b.bakiye, "acilis_kurus": acilis if b.bakiye else None,
        "kapanis_kurus": (kron.bakiye if (kron and b.bakiye) else None) if kapanis == "otomatik" else kapanis,
        "toplam_giris_kurus": sum(h.kurus for h in kabul if h.kurus > 0),
        "toplam_cikis_kurus": -sum(h.kurus for h in kabul if h.kurus < 0),
        "para_belirtilen": para_belirtilen, "zincir": zincir or ("tutarli" if b.bakiye else "yok"),
    }


Degistir = Callable[[list[list[str]], list[str], int], None]    # (satırlar, sütun kimlikleri, başlık indeksi)


def _hucre_ata(ref: str, kimlik: str, deger: str) -> Degistir:
    def uygula(rows: list[list[str]], kol: list[str], baslik_i: int) -> None:
        for r in rows[baslik_i + 1:]:
            if len(r) == len(kol) and r[kol.index("aciklama")].endswith(" " + ref):
                r[kol.index(kimlik)] = deger
                return
        raise AssertionError(f"{ref} bulunamadı")
    return uygula


def _tum_tarihleri_seriye(rows: list[list[str]], kol: list[str], baslik_i: int) -> None:
    i = kol.index("tarih")
    for r in rows[baslik_i + 1:]:
        if len(r) == len(kol) and r[i]:
            d = datetime.strptime(r[i], "%d.%m.%Y").date()
            r[i] = str((d - date(1899, 12, 30)).days)


def _uzun_aciklama(refs: tuple[str, ...]) -> Degistir:
    uzun = ("ÇOK UZUN AÇIKLAMA " + "ayraç;ayraç, \"tırnaklı\" metin; " * 9 + "son")

    def uygula(rows: list[list[str]], kol: list[str], baslik_i: int) -> None:
        for r in rows[baslik_i + 1:]:
            if len(r) == len(kol) and any(r[kol.index("aciklama")].endswith(" " + x) for x in refs):
                r[kol.index("aciklama")] = uzun + " " + r[kol.index("aciklama")]
    return uygula


def _ucondalik(refs: tuple[str, ...]) -> Degistir:
    """Verilen satırların tutarına üçüncü bir kuruş hanesi ekler ("317,94" -> "317,947")."""
    def uygula(rows: list[list[str]], kol: list[str], baslik_i: int) -> None:
        for r in rows[baslik_i + 1:]:
            if len(r) == len(kol) and any(r[kol.index("aciklama")].endswith(" " + x) for x in refs):
                for k in ("borc", "alacak"):
                    if r[kol.index(k)]:
                        r[kol.index(k)] += "7"
    return uygula


def _gun_sonu_bakiye(rows: list[list[str]], kol: list[str], baslik_i: int) -> None:
    """Bakiye yalnız her günün son satırında kalır."""
    bi, ti = kol.index("bakiye"), kol.index("tarih")
    veri = [r for r in rows[baslik_i + 1:] if len(r) == len(kol) and r[ti]]
    for r, sonraki in zip(veri, [*veri[1:], None], strict=True):
        if sonraki is not None and sonraki[ti] == r[ti]:
            r[bi] = ""


def _csv(kimlik: str, grup: str, aciklama: str, hs: list[Hareket], b: Bicim, acilis: int | None = ACILIS, *,
         uzanti: str = "csv", degistir: tuple[Degistir, ...] = (), **kw: Any) -> Fixture:
    sirali = list(hs)
    if b.ters_sira:
        sirali = sirali[::-1]
    if b.karisik_sira:
        random.Random(f"{SEED}:{kimlik}:karistir").shuffle(sirali)
    rows, baslik_i = tablo_uret(sirali, b, acilis)
    kol = sutunlar(b)
    for d in degistir:
        d(rows, kol, baslik_i)
    return Fixture(kimlik, grup, aciklama, uzanti, csv_baytlari(rows, b), manifest(sirali, b, acilis, **kw))


def _xlsx(kimlik: str, grup: str, aciklama: str, hs: list[Hareket], b: Bicim, *, sayisal: bool, tarih_hucresi: bool,
          acilis: int | None = ACILIS, birlesik_baslik: bool = False, iki_sayfa: bool = False, **kw: Any) -> Fixture:
    rows, baslik_i = tablo_uret(hs, b, acilis)
    veri = xlsx_baytlari(rows, hs, b, baslik_i, sayisal=sayisal, tarih_hucresi=tarih_hucresi,
                         birlesik_baslik=birlesik_baslik, iki_sayfa=iki_sayfa)
    return Fixture(kimlik, grup, aciklama, "xlsx", veri, manifest(hs, b, acilis, **kw))


def _xlsx_aylik_sayfalar(kimlik: str, grup: str, aciklama: str, hs: list[Hareket], b: Bicim, bol: int) -> Fixture:
    """Aylık sayfalı çalışma kitabı: hareketlerin ilk `bol` tanesi 'Ocak', kalanı 'Şubat' sayfasında (aynı düzen)."""
    from openpyxl import Workbook

    wb = Workbook()
    wb.properties.created = SABIT_ZAMAN
    wb.properties.modified = SABIT_ZAMAN
    wb.properties.creator = "sentetik"
    for ad, parca in (("Ocak", hs[:bol]), ("Şubat", hs[bol:])):
        ws = wb.active if ad == "Ocak" else wb.create_sheet()
        ws.title = ad
        rows, _ = tablo_uret(parca, b, None)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return Fixture(kimlik, grup, aciklama, "xlsx", _sabit_zip(buf.getvalue()), manifest(hs, b, ACILIS))


def _s(ref: str, tarih: str, kurus: int, para: str = "TRY", neden: str = "", aciklama: str = "") -> dict[str, Any]:
    """Elle yazılmış bir fixture'ın beklenen satırı: `neden` doluysa satır bekler."""
    return {"ref": ref, "tarih": tarih, "tutar_kurus": abs(kurus), "yon": "income" if kurus > 0 else "expense",
            "bakiye_kurus": None, "para": para, "aciklama": aciklama or ref, "beklenen": "bekle" if neden else "kabul",
            "neden": neden}


def _bek(satirlar: list[dict[str, Any]], sonuc: str = "", **ek: Any) -> dict[str, Any]:
    kabul = [s for s in satirlar if s["beklenen"] == "kabul"]
    bekleyen = [s for s in satirlar if s["beklenen"] == "bekle"]
    sonuc = sonuc or ("kabul" if not bekleyen else "dosya_bekler" if not kabul else "karma")
    return {
        "sonuc": sonuc, "neden": bekleyen[0]["neden"] if bekleyen and not kabul else "", "satirlar": satirlar,
        "bakiye_sutunu": False, "acilis_kurus": None, "kapanis_kurus": None,
        "toplam_giris_kurus": sum(s["tutar_kurus"] for s in kabul if s["yon"] == "income"),
        "toplam_cikis_kurus": sum(s["tutar_kurus"] for s in kabul if s["yon"] == "expense"),
        "para_belirtilen": True, "zincir": "yok", **ek,
    }


def _elle_csv(kimlik: str, grup: str, aciklama: str, rows: list[list[str]], beklenen: dict[str, Any], *,
              ayirici: str = ";", kodlama: str = "utf-8") -> Fixture:
    return Fixture(kimlik, grup, aciklama, "csv", csv_baytlari(rows, Bicim(ayirici=ayirici, kodlama=kodlama)), beklenen)


def _elle_xlsx(kimlik: str, grup: str, aciklama: str, sayfalar: list[tuple[str, list[list[Any]], bool]],
               beklenen: dict[str, Any]) -> Fixture:
    from openpyxl import Workbook

    wb = Workbook()
    wb.properties.created = SABIT_ZAMAN
    wb.properties.modified = SABIT_ZAMAN
    wb.properties.creator = "sentetik"
    for n, (ad, rows, gizli) in enumerate(sayfalar):
        ws = wb.active if n == 0 else wb.create_sheet()
        ws.title = ad
        for r in rows:
            ws.append(r)
        if gizli:
            ws.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return Fixture(kimlik, grup, aciklama, "xlsx", _sabit_zip(buf.getvalue()), beklenen)


def _ham(kimlik: str, grup: str, aciklama: str, uzanti: str, veri: bytes, neden: str = "") -> Fixture:
    return Fixture(kimlik, grup, aciklama, uzanti, veri, {
        "sonuc": "red", "neden": neden, "satirlar": [], "bakiye_sutunu": False, "acilis_kurus": None,
        "kapanis_kurus": None, "toplam_giris_kurus": 0, "toplam_cikis_kurus": 0, "para_belirtilen": False, "zincir": "yok",
    })


# ── fixture listesi ───────────────────────────────────────────────────────────

def _h(kimlik: str, n: int = 26, ilk: date = date(2026, 2, 1), **kw: Any) -> list[Hareket]:
    return hareketler(kimlik, n, ilk, **kw)


def _incelemeden() -> list[Fixture]:
    """Bağımsız incelemenin (PR #172) bulduğu girdiler: dosya içerikleri elle, beklenti koddan bağımsız."""
    H = ["İşlem Tarihi", "Açıklama", "Giden", "Gelen"]
    ref_no = iter(range(101, 400))

    def r(ref: str, tarih: str, giden: str = "", gelen: str = "") -> list[str]:
        return [tarih, f"{ref} a", giden, gelen]

    f: list[Fixture] = []
    tl = [r("R101", "05.01.2026", "", "1.000,00"), r("R102", "10.01.2026", "200,00"), r("R103", "15.01.2026", "", "300,00"), r("R104", "20.01.2026", "50,00")]
    usd = [r("R105", "05.02.2026", "", "500,00"), r("R106", "10.02.2026", "100,00"), r("R107", "15.02.2026", "", "70,00"), r("R108", "20.02.2026", "30,00")]
    bt = [_s("R101", "2026-01-05", 100_000, "TRY"), _s("R102", "2026-01-10", -20_000, "TRY"), _s("R103", "2026-01-15", 30_000, "TRY"), _s("R104", "2026-01-20", -5_000, "TRY")]
    bu = [_s("R105", "2026-02-05", 50_000, "USD"), _s("R106", "2026-02-10", -10_000, "USD"), _s("R107", "2026-02-15", 7_000, "USD"), _s("R108", "2026-02-20", -3_000, "USD")]
    f.append(_elle_xlsx("sayfalar_tl_ve_usd_hesabi", "sayfa", "TL hesabı sayfası + USD hesabı sayfası (her biri kendi başlığında para birimini söylüyor): hiçbiri birleştirilmez",
                        [("TL Hesap", [["Hesap Para Birimi: TRY"], H, *tl], False), ("USD Hesap", [["Hesap Para Birimi: USD"], H, *usd], False)],
                        _bek([{**s, "beklenen": "bekle", "neden": "sheet_conflict"} for s in [*bt, *bu]], "dosya_bekler",
                             not_icerir=["TL Hesap", "USD Hesap"])))
    f.append(_elle_xlsx("sayfalar_iki_farkli_iban", "sayfa", "iki hesap sayfası, farklı IBAN, aynı para birimi: birleştirilmez",
                        [("Hesap A", [["Hesap Para Birimi: TRY"], ["IBAN", ORNEK_IBAN], H, *tl], False),
                         ("Hesap B", [["Hesap Para Birimi: TRY"], ["IBAN", "TR33 0006 1005 1978 6457 8413 27"], H, *usd], False)],
                        _bek([{**s, "beklenen": "bekle", "neden": "sheet_conflict", "para": "TRY"} for s in [*bt, *[{**x, "para": "TRY"} for x in bu]]], "dosya_bekler",
                             not_icerir=["Hesap A", "Hesap B"])))
    f.append(_elle_xlsx("sayfalar_ayni_hesap_iki_ay_baslikli", "sayfa", "iki ay sayfası, aynı başlık (TRY, aynı IBAN): ikisi de okunur",
                        [("Ocak", [["Hesap Para Birimi: TRY"], ["IBAN", ORNEK_IBAN], H, *tl], False),
                         ("Şubat", [["Hesap Para Birimi: TRY"], ["IBAN", ORNEK_IBAN], H, *usd], False)],
                        _bek([*bt, *[{**x, "para": "TRY"} for x in bu]])))
    toplu = [*tl, *usd]
    bs = [*bt, *[{**x, "para": "TRY"} for x in bu]]
    f.append(_elle_xlsx("sayfalar_toplu_ve_aylik_tekrar", "sayfa", "'Tüm Hareketler' + 'Ocak' + 'Şubat' (bakiyesiz): aylık sayfalar tekrar, çift sayılmaz",
                        [("Tüm Hareketler", [["Hesap Para Birimi: TRY"], H, *toplu], False), ("Ocak", [["Hesap Para Birimi: TRY"], H, *tl], False),
                         ("Şubat", [["Hesap Para Birimi: TRY"], H, *usd], False)],
                        _bek(bs, atlanan_sayfa_satiri=8, not_icerir=["Ocak", "Şubat"])))
    f.append(_elle_xlsx("sayfalar_kismen_ortusen", "sayfa", "iki sayfa kısmen çakışıyor (R104-R106 ikisinde): emin olunamaz, dosya bekler",
                        [("Sayfa 1", [["Hesap Para Birimi: TRY"], H, *tl, *usd[:2]], False), ("Sayfa 2", [["Hesap Para Birimi: TRY"], H, tl[3], *usd], False)],
                        _bek([{**s, "beklenen": "bekle", "neden": "sheet_conflict"} for s in [*bt, *[{**x, "para": "TRY"} for x in bu[:2]], bt[3], *[{**x, "para": "TRY"} for x in bu]]], "dosya_bekler",
                             not_icerir=["çakışan"])))
    f.append(_elle_xlsx("sayfalar_gizli_sayfa_okunmaz", "sayfa", "görünür sayfa + gizli sayfa: gizli sayfa okunmaz ve söylenir",
                        [("Hareketler", [["Hesap Para Birimi: TRY"], H, *tl], False),
                         ("Eski", [["Hesap Para Birimi: TRY"], H, r("R201", "05.03.2026", "", "9.999,00")], True)],
                        _bek(bt, not_icerir=["Gizli sayfalar", "Eski"])))
    # 3) başlık üstündeki serbest metin gün/ay kanıtı DEĞİLDİR
    def ust(*satirlar: str) -> list[list[str]]:
        return [[x] for x in satirlar]

    govde = [["03/01/2026", "R001 a", "", "100,00", "TRY"], ["05/01/2026", "R002 b", "20,00", "", "TRY"]]
    H5 = ["İşlem Tarihi", "Açıklama", "Giden", "Gelen", "Para Birimi"]
    belirsiz = _bek([_s("R001", "2026-01-03", 10_000, aciklama="R001 a", neden="date_ambiguous"),
                     _s("R002", "2026-01-05", -2_000, aciklama="R002 b", neden="date_ambiguous")], "dosya_bekler")
    for ad, satir in [("musteri_no", "Müşteri No: 4-13-2026"), ("rapor_saati", "Rapor saati 10-15-30"), ("yazdirma", "Printed: 1/15/2026 3:45 PM")]:
        f.append(_elle_csv(f"tarih_baslik_ustu_{ad}", "tarih", f"başlık üstü serbest metin ({satir}) gün/ay kanıtı sayılmaz: gün/ay belirsiz, satırlar bekler",
                           [*ust("Hesap Ekstresi", satir), H5, *govde], belirsiz))
    f.append(_elle_csv("tarih_donem_noktali_baslik", "tarih", "başlıktaki 'Dönem: 01.01.2026 - 31.01.2026' satırı, etiketli olsa da, kanıt DEĞİLDİR: satırlar bekler",
                       [*ust("Hesap Ekstresi"), ["Dönem", "01.01.2026 - 31.01.2026"], H5, *govde], belirsiz))
    f.append(_elle_csv("tarih_donem_etiketsiz_serbest_metin", "tarih", "etiketsiz serbest metin '31.01.2026' dönem sayılmaz",
                       [*ust("Hesap Ekstresi", "Hazırlandı: 31.01.2026"), H5, *govde], belirsiz))
    f.append(_elle_csv("tarih_donem_ay_once_celisiyor", "tarih", "dönem satırı ay-önce (01/31/2026) diyor ama başlık kanıt değil; tarih sütunu (25/02/2026) gün-önce kanıtlıyor",
                       [*ust("Hesap Ekstresi"), ["Dönem", "01/31/2026 - 02/28/2026"], H5, *govde, ["25/02/2026", "R003 c", "", "5,00", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 10_000, aciklama="R001 a"), _s("R002", "2026-01-05", -2_000, aciklama="R002 b"),
                             _s("R003", "2026-02-25", 500, aciklama="R003 c")])))
    f.append(_elle_xlsx("tarih_baska_sayfa_kaniti_degil", "tarih", "sayfa 1 belirsiz, sayfa 2'de 25/02/2026 var: başka sayfanın tarihi kanıt DEĞİLDİR; sayfa 1 bekler, sayfa 2 kendi sütunuyla okunur",
                        [("Ocak", [["Hesap Para Birimi: TRY"], H, ["03/01/2026", "R101 a", "", "100,00"], ["05/01/2026", "R102 a", "20,00", ""]], False),
                         ("Şubat", [["Hesap Para Birimi: TRY"], H, ["25/02/2026", "R103 a", "", "300,00"], ["26/02/2026", "R104 a", "50,00", ""]], False)],
                        _bek([_s("R101", "2026-01-03", 10_000, neden="date_ambiguous"), _s("R102", "2026-01-05", -2_000, neden="date_ambiguous"),
                              _s("R103", "2026-02-25", 30_000), _s("R104", "2026-02-26", -5_000)], "karma")))
    # 4) üç ondalıklı tutarlar
    H6 = ["İşlem Tarihi", "Açıklama", "Giden", "Gelen", "Para Birimi"]
    f.append(_elle_csv("sayi_uc_ondalik_virgul_kanitli", "sayi", "virgül ondalık kanıtlı dosya, 3 ondalıklı yazım: 12,500 = 12,50 (×1000 DEĞİL)",
                       [H6, ["03.01.2026", "R001 a", "", "12,500", "TRY"], ["04.01.2026", "R002 b", "", "1.234,560", "TRY"],
                        ["05.01.2026", "R003 c", "7,250", "", "TRY"], ["06.01.2026", "R004 d", "850,000", "", "TRY"], ["07.01.2026", "R005 e", "", "45,120", "TRY"],
                        ["08.01.2026", "R006 f", "", "12,567", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 1_250), _s("R002", "2026-01-04", 123_456), _s("R003", "2026-01-05", -725), _s("R004", "2026-01-06", -85_000),
                             _s("R005", "2026-01-07", 4_512), _s("R006", "2026-01-08", 1_257, neden="amount_uncertain")])))
    f.append(_elle_csv("sayi_uc_ondalik_virgul_1_500", "sayi", "virgül ondalık dosyada '1,500' = 1,50",
                       [H6, ["03.01.2026", "R001 a", "", "1,500", "TRY"], ["04.01.2026", "R002 b", "10,25", "", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 150), _s("R002", "2026-01-04", -1_025)])))
    f.append(_elle_csv("sayi_uc_ondalik_nokta_kanitli", "sayi", "nokta ondalık kanıtlı dosya: '2.500' = 2,50; '1,234.56' ve '12.50' kanıt",
                       [H6, ["03.01.2026", "R001 a", "", "2.500", "TRY"], ["04.01.2026", "R002 b", "1,234.56", "", "TRY"], ["05.01.2026", "R003 c", "", "12.50", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 250), _s("R002", "2026-01-04", -123_456), _s("R003", "2026-01-05", 1_250)])))
    f.append(_elle_csv("sayi_uc_ondalik_celiskili_dosya", "sayi", "dosya iki biçimi de içeriyor (1.234,56 ve 1,234.56): '2,500' belirsiz, bekler",
                       [H6, ["03.01.2026", "R001 a", "", "1.234,56", "TRY"], ["04.01.2026", "R002 b", "1,234.56", "", "TRY"], ["05.01.2026", "R003 c", "", "2,500", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 123_456), _s("R002", "2026-01-04", -123_456),
                             _s("R003", "2026-01-05", 250_000, neden="amount_uncertain")])))
    f.append(_elle_csv("sayi_sifirla_baslayan_uc_hane", "sayi", "'0,500' / '0,250' (sıfırla başlayan) binlik değildir: 0,50 ve 0,25",
                       [H6, ["03.01.2026", "R001 a", "", "0,500", "TRY"], ["04.01.2026", "R002 b", "0,250", "", "TRY"], ["05.01.2026", "R003 c", "", "10,00", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 50), _s("R002", "2026-01-04", -25), _s("R003", "2026-01-05", 1_000)])))
    # küçükler
    f.append(_elle_csv("sayi_gelen_sutununda_eksi", "sayi", "Gelen sütununda eksi / parantezli değer: işaret düşmez, satır bekler",
                       [H6, ["03.01.2026", "R001 a", "", "-1.500,00", "TRY"], ["04.01.2026", "R002 b", "", "(1.500,00)", "TRY"], ["05.01.2026", "R003 c", "", "10,00", "TRY"],
                        ["06.01.2026", "R004 d", "5,00", "", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 150_000, neden="direction_unknown"), _s("R002", "2026-01-04", 150_000, neden="direction_unknown"),
                             _s("R003", "2026-01-05", 1_000), _s("R004", "2026-01-06", -500)])))
    f.append(_elle_csv("sayi_hucrede_para_kodu_celisiyor", "sayi", "tutar hücresi 'USD 100,00', para birimi sütunu TRY: çelişki, satır bekler",
                       [H6, ["03.01.2026", "R001 a", "USD 100,00", "", "TRY"], ["04.01.2026", "R002 b", "", "TRY 50,00", "TRY"], ["05.01.2026", "R003 c", "", "10,00", "TRY"]],
                       _bek([_s("R001", "2026-01-03", -10_000, neden="currency_unreadable"), _s("R002", "2026-01-04", 5_000), _s("R003", "2026-01-05", 1_000)])))
    f.append(_elle_csv("sayi_bilimsel_ve_bozuk_ayrac", "sayi", "'1,5E+06', '1.234.5', '12..50' ve 17 haneli tutar sessizce okunmaz",
                       [H6, ["03.01.2026", "R001 a", "", "1,5E+06", "TRY"], ["04.01.2026", "R002 b", "1.234.5", "", "TRY"], ["05.01.2026", "R003 c", "", "12..50", "TRY"],
                        ["06.01.2026", "R004 d", "12345678901234567", "", "TRY"], ["07.01.2026", "R005 e", "", "10,25", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 150_000_000, neden="amount_uncertain"), _s("R002", "2026-01-04", -123_450, neden="amount_uncertain"),
                             _s("R003", "2026-01-05", 1_250, neden="amount_uncertain"), _s("R004", "2026-01-06", -1_234_567_890_123_456_700, neden="amount_uncertain"),
                             _s("R005", "2026-01-07", 1_025)])))
    f.append(_elle_csv("yapi_vade_tarihi_okunamaz", "yapi", "Fatura No + Vade sütunları: 'Vade' 31.02.2026 okunamaz, satır sessizce düşmez",
                       [["İşlem Tarihi", "Açıklama", "Giden", "Gelen", "Para Birimi", "Fatura No", "Vade"],
                        ["03.01.2026", "R001 a", "", "100,00", "TRY", "FTR-1", "31.02.2026"], ["04.01.2026", "R002 b", "20,00", "", "TRY", "FTR-2", "15.02.2026"]],
                       _bek([_s("R001", "2026-01-03", 10_000, neden="due_date_unreadable"), _s("R002", "2026-01-04", -2_000)])))
    del ref_no
    f += _ikinci_inceleme(H, tl, usd, bt, bu)
    f += _ucuncu_inceleme(H)
    return f


def _ikinci_inceleme(H: list[str], tl: list[list[str]], usd: list[list[str]], bt: list[dict[str, Any]], bu: list[dict[str, Any]]) -> list[Fixture]:
    """İkinci bağımsız incelemenin (PR #172) girdileri: bir düzeltmenin KOMŞU girdileri. Dosyalar elle, beklentiler koddan bağımsız."""
    f: list[Fixture] = []
    H5 = ["İşlem Tarihi", "Açıklama", "Giden", "Gelen", "Para Birimi"]

    def tutarli(ad: str, basliklar: list[str], aciklama: str) -> None:
        govde = [["03.01.2026", "R001 a", "", "1.234,56", "TRY"], ["04.01.2026", "R002 b", "12,500", "", "TRY"],
                 ["05.01.2026", "R003 c", "", "850,000", "TRY"], ["06.01.2026", "R004 d", "", "1,5E+06", "TRY"]]
        f.append(_elle_csv(ad, "sayi", aciklama, [basliklar, *govde],
                           _bek([_s("R001", "2026-01-03", 123_456), _s("R002", "2026-01-04", -1_250), _s("R003", "2026-01-05", 85_000),
                                 _s("R004", "2026-01-06", 150_000_000, neden="amount_uncertain")])))

    tutarli("sayi_giden_gelen_tutar_basligi", ["İşlem Tarihi", "Açıklama", "Giden Tutar", "Gelen Tutar", "Para Birimi"],
            "'Giden Tutar'/'Gelen Tutar' sütunları da dosyanın ondalık ayracıyla okunur: 12,500 = 12,50; 850,000 = 850,00; 1,5E+06 bekler")
    tutarli("sayi_odeme_tahsilat_tutari_basligi", ["İşlem Tarihi", "Açıklama", "Ödeme Tutarı", "Tahsilat Tutarı", "Para Birimi"],
            "'Ödeme Tutarı'/'Tahsilat Tutarı' sütunları aynı tek okuyucudan geçer")
    f.append(_elle_csv("sayi_giden_gelen_tutar_bakiyeli", "sayi", "'Giden Tutar'/'Gelen Tutar' + Bakiye: 12,500 = 12,50 (bakiye zinciri ×1000'i kabul etmez)",
                       [["İşlem Tarihi", "Açıklama", "Giden Tutar", "Gelen Tutar", "Bakiye", "Para Birimi"],
                        ["02.01.2026", "Devreden Bakiye", "", "", "10.000,00", "TRY"],
                        ["03.01.2026", "R001 a", "", "1.234,56", "11.234,56", "TRY"], ["04.01.2026", "R002 b", "12,500", "", "11.222,06", "TRY"],
                        ["05.01.2026", "R003 c", "", "850,000", "12.072,06", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 123_456), _s("R002", "2026-01-04", -1_250), _s("R003", "2026-01-05", 85_000)])))
    # şemanın tanımadığı başlık: tablo okuyucusu bırakır, genel CSV yolu okur. Aynı dosya-düzeyi kanıt orada da geçerli.
    G = ["Tarih", "Referans", "Ödeme Tutarı", "Tahsilat Tutarı", "Para Birimi"]

    def aciksiz(satirlar: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{**x, "aciklama": ""} for x in satirlar]      # bu dosyada Açıklama sütunu yok: "Referans" açıklama değildir

    f.append(_elle_csv("yapi_genel_csv_gun_ay_ve_tutar_kaniti", "yapi", "şemanın tanımadığı başlık (genel CSV yolu): 01/13/2026 ay-önce kanıtlar: 03/01 = 1 Mart; 12,500 = 12,50",
                       [G, ["01/13/2026", "R001 a", "", "1.234,56", "TRY"], ["03/01/2026", "R002 b", "12,500", "", "TRY"], ["04/01/2026", "R003 c", "", "850,000", "TRY"]],
                       _bek(aciksiz([_s("R001", "2026-01-13", 123_456), _s("R002", "2026-03-01", -1_250), _s("R003", "2026-04-01", 85_000)]))))
    f.append(_elle_csv("yapi_genel_csv_gun_ay_kanitsiz", "yapi", "şemanın tanımadığı başlık, hiçbir tarih 12'yi aşmıyor: gün/ay tahmin edilmez, satırlar bekler",
                       [G, ["03/01/2026", "R001 a", "", "100,00", "TRY"], ["04/01/2026", "R002 b", "20,00", "", "TRY"]],
                       _bek(aciksiz([_s("R001", "2026-01-03", 10_000, neden="date_ambiguous"), _s("R002", "2026-01-04", -2_000, neden="date_ambiguous")]), "dosya_bekler")))
    # E2: gün/ay kanıtı yalnız işlem tarihi sütunundan
    govde = [["03/01/2026", "R001 a", "", "100,00", "TRY"], ["05/01/2026", "R002 b", "20,00", "", "TRY"]]
    belirsiz = _bek([_s("R001", "2026-01-03", 10_000, neden="date_ambiguous"), _s("R002", "2026-01-05", -2_000, neden="date_ambiguous")], "dosya_bekler")
    for ad, ust in [("olusturma_ayni_satirda", ["Dönem: Ocak 2026", "Oluşturma: 1/15/2026"]), ("musteri_no_ayni_satirda", ["Dönem: Ocak 2026", "Müşteri No: 4-13-2026"]),
                    ("donem_basi_bakiye_satiri", ["Dönem Başı Bakiye", "10.000,00", "Rapor", "1/15/2026"]),
                    ("donem_araligi_ayni_satirda", ["Dönem", "01.01.2026 - 31.01.2026", "Yazdırma", "31/01/2026 14:30"])]:
        f.append(_elle_csv(f"tarih_baslik_satiri_{ad}", "tarih", f"başlık satırı {ust}: hiçbir üst satır, etiketi ne olursa olsun, gün/ay kanıtı değil; satırlar bekler",
                           [["Hesap Ekstresi"], ust, H5, *govde], belirsiz))
    f.append(_elle_csv("tarih_acilis_bakiyesi_satiri_kanit_degil", "tarih", "tablodaki açılış/devreden bakiye satırının tarihi (25/01/2026) gün/ay kanıtı değil; hareketler bekler",
                       [["İşlem Tarihi", "Açıklama", "Giden", "Gelen", "Para Birimi", "Bakiye"], ["25/01/2026", "Devreden Bakiye", "", "", "TRY", "10.000,00"],
                        ["03/01/2026", "R001 a", "", "100,00", "TRY", "10.100,00"], ["05/01/2026", "R002 b", "20,00", "", "TRY", "10.080,00"]],
                       belirsiz))
    # E3: tekrar sayfa denetimi hesap kimliğiyle ve yönle
    iban2 = "TR33 0006 1005 1978 6457 8413 27"
    h_t = ["İşlem Tarihi", "Açıklama", "Tutar", "Bakiye"]
    v1 = [["05.01.2026", "EFT GELEN R101", "+10.000,00", "10.000,00"], ["20.01.2026", "VIRMAN R401", "-5.000,00", "5.000,00"], ["31.01.2026", "HESAP ISLETIM UCRETI R301", "-25,00", "4.975,00"]]
    v2 = [["20.01.2026", "VIRMAN R401", "+5.000,00", "5.000,00"], ["31.01.2026", "HESAP ISLETIM UCRETI R301", "-25,00", "4.975,00"]]
    bekle = [{**_s("R101", "2026-01-05", 1_000_000, aciklama="EFT GELEN R101"), "beklenen": "bekle", "neden": "sheet_conflict"},
             {**_s("R401", "2026-01-20", -500_000, aciklama="VIRMAN R401"), "beklenen": "bekle", "neden": "sheet_conflict"},
             {**_s("R301", "2026-01-31", -2_500, aciklama="HESAP ISLETIM UCRETI R301"), "beklenen": "bekle", "neden": "sheet_conflict"},
             {**_s("R401", "2026-01-20", 500_000, aciklama="VIRMAN R401"), "beklenen": "bekle", "neden": "sheet_conflict"},
             {**_s("R301", "2026-01-31", -2_500, aciklama="HESAP ISLETIM UCRETI R301"), "beklenen": "bekle", "neden": "sheet_conflict"}]
    f.append(_elle_xlsx("sayfalar_virman_iki_hesap", "sayfa", "iki hesap (farklı IBAN): hesaplar arası virman ve aynı ücret satırı tekrar sayılmaz, hiçbir satır düşmez",
                        [("Vadesiz 1", [["Hesap Para Birimi: TRY"], ["IBAN", ORNEK_IBAN], h_t, *v1], False),
                         ("Vadesiz 2", [["Hesap Para Birimi: TRY"], ["IBAN", iban2], h_t, *v2], False)],
                        _bek(bekle, "dosya_bekler", atlanan_sayfa_satiri=0, not_icerir=["Vadesiz 1", "Vadesiz 2", "hesap"])))
    f.append(_elle_xlsx("sayfalar_ayni_hesap_ters_yonlu_ayni_tutar", "sayfa", "kimliksiz iki sayfa: aynı tarih/tutar/açıklama ama TERS yön (+5.000 / -5.000) tekrar değildir",
                        [("Hesap 1", [["Hesap Para Birimi: TRY"], ["İşlem Tarihi", "Açıklama", "Giden", "Gelen"], ["20.01.2026", "VIRMAN R401", "", "5.000,00"]], False),
                         ("Hesap 2", [["Hesap Para Birimi: TRY"], ["İşlem Tarihi", "Açıklama", "Giden", "Gelen"], ["20.01.2026", "VIRMAN R401", "5.000,00", ""]], False)],
                        _bek([_s("R401", "2026-01-20", 500_000, aciklama="VIRMAN R401"), _s("R401", "2026-01-20", -500_000, aciklama="VIRMAN R401")], atlanan_sayfa_satiri=0)))
    f.append(_elle_xlsx("sayfalar_biri_iban_biri_kimliksiz", "sayfa", "biri IBAN'lı biri IBAN'sız iki sayfa aynı satırları taşıyor: aynı hesap olduğu bilinmez, tekrar sayılmaz, bekler",
                        [("Tüm Hareketler", [["Hesap Para Birimi: TRY"], ["IBAN", ORNEK_IBAN], H, *tl], False), ("Ocak", [["Hesap Para Birimi: TRY"], H, *tl], False)],
                        _bek([{**s, "beklenen": "bekle", "neden": "sheet_conflict"} for s in [*bt, *bt]], "dosya_bekler", atlanan_sayfa_satiri=0)))
    # E4: para birimi yalnız sayfanın kendi başlığından / satırlarından
    f.append(_elle_xlsx("sayfalar_ozet_tl_sonra_usd_hesap", "sayfa", "tablo olmayan 'Özet' sayfası 'Para Birimi: TL' diyor, ekstre sayfası USD: satırlar USD (özet konuşmaz)",
                        [("Özet", [["Hesap Özeti"], ["Para Birimi: TL"], ["Toplam Bakiye", "12.345,00"]], False), ("USD Hesap", [["Hesap Para Birimi: USD"], H, *usd], False)],
                        _bek(bu)))
    f.append(_elle_xlsx("sayfalar_gizli_sayfa_para_birimi_gecmez", "sayfa", "gizli sayfa 'Para Birimi: TL' diyor, görünür sayfa USD: gizli sayfa para birimi veremez",
                        [("Eski", [["Para Birimi: TL"], H, ["05.03.2026", "R201 a", "", "9.999,00"]], True), ("USD Hesap", [["Hesap Para Birimi: USD"], H, *usd], False)],
                        _bek(bu, not_icerir=["Gizli sayfalar", "Eski"])))
    f.append(_elle_xlsx("sayfalar_ozet_tl_sonra_para_birimsiz_sayfa", "sayfa", "'Özet' sayfası TL diyor, ekstre sayfası para birimi söylemiyor: özet konuşmaz, taban para birimi 'varsayılan' diye işaretlenir",
                        [("Özet", [["Hesap Özeti"], ["Para Birimi: TL"], ["Toplam Bakiye", "12.345,00"]], False), ("Hareketler", [H, *tl], False)],
                        _bek([{**x, "para": "TRY"} for x in bt], para_belirtilen=False)))
    f.append(_elle_csv("para_baslik_usd_satir_sutunu_try", "para", "sayfa başlığı 'Hesap Para Birimi: USD', satırların Para Birimi sütunu TRY: kaynaklar çelişiyor, satırlar bekler",
                       [["Hesap Para Birimi: USD"], H5, ["03.01.2026", "R001 a", "", "100,00", "TRY"], ["04.01.2026", "R002 b", "20,00", "", "TRY"]],
                       _bek([_s("R001", "2026-01-03", 10_000, neden="currency_unreadable"), _s("R002", "2026-01-04", -2_000, neden="currency_unreadable")], "dosya_bekler")))
    return f


def _ucuncu_inceleme(H: list[str]) -> list[Fixture]:
    """Üçüncü bağımsız incelemenin (PR #172) üç gerilemesi: ana dalda doğru okunan ya da bekleyen girdiler. Dosyalar elle."""
    f: list[Fixture] = []
    HG = ["İşlem Tarihi", "Açıklama", "Giden", "Gelen"]
    # B1: para birimi tutar hücresinde yazıyorsa satırın para birimi odur (ana dalda da böyleydi)
    f.append(_elle_csv("para_hucrede_usd", "para", "tutar hücresi '1.234,50 USD' / '10,00 USD', başka para kaynağı yok: satırlar USD (TRY varsayılmaz)",
                       [HG, ["03.01.2026", "R001 a", "", "1.234,50 USD"], ["04.01.2026", "R002 b", "10,00 USD", ""]],
                       _bek([_s("R001", "2026-01-03", 123_450, "USD"), _s("R002", "2026-01-04", -1_000, "USD")])))
    f.append(_elle_xlsx("para_hucrede_eur_xlsx", "para", "XLSX, tutar hücreleri metin '1.234,50 EUR' / '10,00 EUR': satırlar EUR",
                        [("Hareketler", [HG, ["03.01.2026", "R001 a", "", "1.234,50 EUR"], ["04.01.2026", "R002 b", "10,00 EUR", ""]], False)],
                        _bek([_s("R001", "2026-01-03", 123_450, "EUR"), _s("R002", "2026-01-04", -1_000, "EUR")])))
    f.append(_elle_csv("para_hucrede_simgeler_ve_kodlar", "para", "tutar hücresinde ₺ $ £ € TL TRY USD, önde ve sonda: her satırın para birimi kendi hücresinden",
                       [HG, ["03.01.2026", "R001 a", "", "₺50,00"], ["04.01.2026", "R002 b", "$5,00", ""], ["05.01.2026", "R003 c", "", "7,00 £"],
                        ["06.01.2026", "R004 d", "€3,00", ""], ["07.01.2026", "R005 e", "", "12,00 TL"], ["08.01.2026", "R006 f", "8,00 TRY", ""],
                        ["09.01.2026", "R007 g", "", "USD 9,00"]],
                       _bek([_s("R001", "2026-01-03", 5_000, "TRY"), _s("R002", "2026-01-04", -500, "USD"), _s("R003", "2026-01-05", 700, "GBP"),
                             _s("R004", "2026-01-06", -300, "EUR"), _s("R005", "2026-01-07", 1_200, "TRY"), _s("R006", "2026-01-08", -800, "TRY"),
                             _s("R007", "2026-01-09", 900, "USD")])))
    f.append(_elle_csv("para_hucrede_usd_sayfa_basligi_try", "para", "başlık 'Hesap Para Birimi: TRY', bir tutar hücresi 'USD': o satır bekler (çelişki), jetonsuz satır başlığın para birimini alır",
                       [["Hesap Para Birimi: TRY"], HG, ["03.01.2026", "R001 a", "", "100,00 USD"], ["04.01.2026", "R002 b", "20,00", ""]],
                       _bek([_s("R001", "2026-01-03", 10_000, neden="currency_unreadable"), _s("R002", "2026-01-04", -2_000)])))
    f.append(_elle_xlsx("para_hucrede_eur_sayfa_basligi_usd_xlsx", "para", "XLSX sayfa başlığı 'Hesap Para Birimi: USD', hücre '50,00 EUR': satır bekler",
                        [("Hareketler", [["Hesap Para Birimi: USD"], HG, ["03.01.2026", "R001 a", "", "50,00 EUR"], ["04.01.2026", "R002 b", "20,00", ""]], False)],
                        _bek([_s("R001", "2026-01-03", 5_000, neden="currency_unreadable"), _s("R002", "2026-01-04", -2_000, "USD")])))
    # B1 devamı: bazı tutar hücrelerinde para birimi var, bazılarında yok; karar verecek başlık yoksa jetonsuz satır bekler
    f.append(_elle_csv("para_hucrede_usd_ve_jetonsuz", "para", "'1.234,50 USD' + jetonsuz '10,00', başlıkta para birimi yok, taban TRY: USD satırı USD, jetonsuz satır bekler (ne TRY ne USD tahmin edilir)",
                       [HG, ["03.01.2026", "R001 a", "", "1.234,50 USD"], ["04.01.2026", "R002 b", "10,00", ""]],
                       _bek([_s("R001", "2026-01-03", 123_450, "USD"), _s("R002", "2026-01-04", -1_000, neden="currency_unreadable")], "karma")))
    f.append(_elle_csv("para_hucrede_tl_ve_jetonsuz", "para", "'100,00 TL' + jetonsuz '10,00', taban TRY: jetonlar tabanla uyuşuyor, jetonsuz satır da kabul",
                       [HG, ["03.01.2026", "R001 a", "", "100,00 TL"], ["04.01.2026", "R002 b", "10,00", ""]],
                       _bek([_s("R001", "2026-01-03", 10_000, "TRY"), _s("R002", "2026-01-04", -1_000, "TRY")])))
    f.append(_elle_csv("para_hucrede_usd_ve_jetonsuz_baslik_usd", "para", "başlık 'Hesap Para Birimi: USD', '1.234,50 USD' + jetonsuz '10,00': başlık jetonsuz satırın kaynağı, ikisi de USD",
                       [["Hesap Para Birimi: USD"], HG, ["03.01.2026", "R001 a", "", "1.234,50 USD"], ["04.01.2026", "R002 b", "10,00", ""]],
                       _bek([_s("R001", "2026-01-03", 123_450, "USD"), _s("R002", "2026-01-04", -1_000, "USD")])))
    f += _sayfanin_kendi_para_birimi(HG)
    # B2: gün/ay sırası YALNIZ aynı sayfanın kendi işlem tarihi sütunundan
    f.append(_elle_xlsx("tarih_hesap_ve_kart_sayfasi", "tarih", "'Hesap' (03/01, 05/01, 09/01: sütun karar vermiyor) + 'Kart' (01/25/2026): Kart'ın ay-önce kanıtı Hesap'ı ÇEVİRMEZ; Hesap bekler",
                        [("Hesap", [["Hesap Para Birimi: TRY"], HG, ["03/01/2026", "R001 a", "", "100,00"], ["05/01/2026", "R002 b", "20,00", ""], ["09/01/2026", "R003 c", "", "5,00"]], False),
                         ("Kart", [["Hesap Para Birimi: TRY"], ["Date", "Description", "Withdrawal", "Deposit"], ["01/25/2026", "R101 d", "10,00", ""]], False)],
                        _bek([_s("R001", "2026-01-03", 10_000, neden="date_ambiguous"), _s("R002", "2026-01-05", -2_000, neden="date_ambiguous"),
                              _s("R003", "2026-01-09", 500, neden="date_ambiguous"), _s("R101", "2026-01-25", -1_000)], "karma")))
    f.append(_elle_xlsx("tarih_sayfalar_her_biri_kendi_siralariyla", "tarih", "'Hesap' kendi sütunuyla gün-önce (25/01), 'Kart' kendi sütunuyla ay-önce (01/25): ikisi de okunur, biri ötekini etkilemez",
                        [("Hesap", [["Hesap Para Birimi: TRY"], HG, ["03/01/2026", "R001 a", "", "100,00"], ["25/01/2026", "R002 b", "20,00", ""]], False),
                         ("Kart", [["Hesap Para Birimi: TRY"], ["Date", "Description", "Withdrawal", "Deposit"], ["03/01/2026", "R101 d", "10,00", ""], ["01/25/2026", "R102 e", "", "4,00"]], False)],
                        _bek([_s("R001", "2026-01-03", 10_000), _s("R002", "2026-01-25", -2_000), _s("R101", "2026-03-01", -1_000), _s("R102", "2026-01-25", 400)])))
    # B3: iki haneli yıl (eğik çizgili / tireli) ana dalda okunamıyor sayılır; 2099 uydurulmaz
    H5 = [*HG, "Para Birimi"]
    f.append(_elle_csv("tarih_iki_haneli_yil_99", "tarih", "'31/12/99', '15/12/99', '31-12-99', '03/02/26': iki haneli yıl okunamaz, satırlar bekler (2099 / 2026 uydurulmaz)",
                       [H5, ["31/12/99", "R001 a", "", "100,00", "TRY"], ["15/12/99", "R002 b", "10,00", "", "TRY"], ["31-12-99", "R003 c", "", "5,00", "TRY"],
                        ["03/02/26", "R004 d", "6,00", "", "TRY"]],
                       _bek([_s("R001", "2099-12-31", 10_000, neden="date_unreadable"), _s("R002", "2099-12-15", -1_000, neden="date_unreadable"),
                             _s("R003", "2099-12-31", 500, neden="date_unreadable"), _s("R004", "2026-02-03", -600, neden="date_unreadable")], "dosya_bekler")))
    return f


def _uzun_lira(n: int, ad: str = "FAST TL") -> tuple[list[list[str]], list[tuple[str, str, int]]]:
    """n lira hareketi (Giden/Gelen, 'FAST TL Rnnn' açıklamalı): CSV/XLSX satırları ve beklenen (ref, tarih, kuruş)."""
    def tr(k: int) -> str:
        return f"{k // 100:,}".replace(",", ".") + f",{k % 100:02d}"
    rows, ref = [], []
    for i in range(n):
        gun, ay, k = 1 + i % 28, 1 + i // 28, 10_000 + 1_337 * i
        yon = -1 if i % 3 == 1 else 1
        rows.append([f"{gun:02d}.{ay:02d}.2026", f"{ad} R{i + 1:03d} x", tr(k) if yon < 0 else "", tr(k) if yon > 0 else ""])
        ref.append((f"R{i + 1:03d}", f"2026-{ay:02d}-{gun:02d}", yon * k))
    return rows, ref


def _sayfanin_kendi_para_birimi(HG: list[str]) -> list[Fixture]:
    """Dördüncü/beşinci inceleme: yalnız AÇIK bir para birimi ifadesi satırın para birimini KOYAR: hücredeki jeton, ADLI para sütunu,
    tutar/bakiye sütun adındaki kod, başlıktaki ya da SON hareketten sonraki etiketli satır. Rastlantısal anma (serbest metin, kur
    notu, açıklama, ikinci tablo, toplam satırı, adsız kod sütunu) para birimi koymaz: en çok bekletir (toplam satırı, adsız kod
    sütunu) ya da hiç etkilemez (ana daldaki gibi taban para birimi `assumed` ya da taban yoksa bekler)."""
    f: list[Fixture] = []
    veri = [("05.01.2026", "ODEME R001 a", "", "1.234,50"), ("06.01.2026", "ODEME R002 b", "10,00", ""),
            ("14.01.2026", "ODEME R003 c", "", "2.500,00"), ("20.01.2026", "ODEME R004 d", "450,75", "")]
    tl_veri = [(t, d.replace("ODEME", "FAST TL"), g, ge) for t, d, g, ge in veri]
    bakiye = ["11.234,50", "11.224,50", "13.724,50", "13.273,75"]
    ref = [("R001", "2026-01-05", 123_450), ("R002", "2026-01-06", -1_000), ("R003", "2026-01-14", 250_000), ("R004", "2026-01-20", -45_075)]
    iso = {"USD": "USD", "EUR": "EUR", "GBP": "GBP", "TL": "TRY"}

    def bek(c: str, neden: str = "", **kw: Any) -> dict[str, Any]:
        return _bek([_s(r, t, k, iso.get(c, c), neden=neden) for r, t, k in ref], "dosya_bekler" if neden else "", **kw)

    def yaz(kimlik: str, ac: str, fmt: str, rows: list[list[str]], beklenen: dict[str, Any]) -> None:
        if fmt == "csv":
            f.append(_elle_csv(kimlik, "para", ac, rows, beklenen))
        else:
            f.append(_elle_xlsx(kimlik, "para", ac, [("Hareketler", rows, False)], beklenen))

    kod = lambda c: c.lower()  # noqa: E731
    # (3) para birimi tutar/bakiye sütununun ADINDA (açık)
    for fmt, c, bicim in [("csv", "USD", "({})"), ("csv", "EUR", "{}"), ("xlsx", "USD", "{}"), ("xlsx", "EUR", "({})"), ("csv", "GBP", "({})"), ("xlsx", "TL", "{}")]:
        ad = bicim.format(c)
        yaz(f"para_sutun_adinda_{kod(c)}_{fmt}", f"sütun adlarında para birimi 'Giden {ad}', 'Gelen {ad}', 'Bakiye {ad}': satırlar {iso[c]}", fmt,
            [["İşlem Tarihi", "Açıklama", f"Giden {ad}", f"Gelen {ad}", f"Bakiye {ad}"], *[[*v, b] for v, b in zip(veri, bakiye, strict=True)]], bek(c))
    # (2) ADLI para sütunu (açık)
    for fmt, c, sutun in [("csv", "USD", "Para Cinsi"), ("csv", "EUR", "Döviz Kodu"), ("csv", "USD", "Döviz Türü"), ("csv", "EUR", "Kur Cinsi"),
                          ("csv", "USD", "Para"), ("csv", "EUR", "Currency Code"), ("csv", "USD", "Ccy"), ("csv", "GBP", "Currency"),
                          ("csv", "TL", "Döviz Cinsi"), ("xlsx", "USD", "Para Cinsi"), ("xlsx", "EUR", "Döviz Kodu"), ("xlsx", "USD", "Ccy"),
                          ("xlsx", "TL", "Para Birimi"), ("xlsx", "GBP", "Currency Code")]:
        yaz(f"para_adli_sutun_{sutun.lower().replace(' ', '_').replace('ö', 'o').replace('ü', 'u')}_{kod(c)}_{fmt}",
            f"adlı para sütunu '{sutun}' ({c}): satırlar {iso[c]}", fmt, [[*HG, sutun], *[[*v, c] for v in veri]], bek(c))
    # (4) BAŞLIKTAKİ sıkı etiketli beyan (açık): etiket + tek kod, satırın geri kalanında ikinci kod ve rakam yok
    for fmt, c in [("csv", "USD"), ("csv", "EUR"), ("xlsx", "USD"), ("xlsx", "EUR"), ("csv", "GBP"), ("xlsx", "TL")]:
        for ek, satir in [("birim", [f"Para Birimi: {c}"]), ("cumle", [f"Tüm tutarlar {c} cinsindendir"]), ("en", [f"All amounts in {c}"]),
                          ("currency", ["Currency", c])]:
            yaz(f"para_ust_beyan_{ek}_{kod(c)}_{fmt}", f"başlıkta '{' '.join(satir)}' ({c}): sıkı beyan, satırlar {iso[c]}", fmt,
                [satir, HG, *[list(v) for v in veri]], bek(c))
    # TABLONUN ALTINDAKİ satır para birimi KOYMAZ; yalnız bütün satırı `<etiket>: <KOD>` ise ve kod satırların alacağı para biriminden
    # farklıysa satırlar BEKLER (currency_unreadable). Taban TRY iken 'TL' etiketi tabanla aynı: satırlar TRY (assumed).
    for fmt, c in [("csv", "USD"), ("csv", "EUR"), ("xlsx", "USD"), ("xlsx", "EUR"), ("csv", "GBP"), ("xlsx", "GBP")]:
        for ek, satir in [("birim", [f"Para Birimi: {c}"]), ("currency", ["Currency", c]), ("doviz", [f"Döviz Cinsi: {c}"])]:
            yaz(f"para_alt_etiket_{ek}_{kod(c)}_{fmt}", f"son hareketten sonra yalnız '{' '.join(satir)}': para birimi koymaz, satırlar bekler", fmt,
                [HG, *[list(tv) for tv in tl_veri], [], satir], bek(c, "currency_unreadable"))
    for fmt in ("csv", "xlsx"):
        yaz(f"para_alt_etiket_tl_{fmt}", "son hareketten sonra yalnız 'Para Birimi: TL', taban TRY: tabanla aynı, satırlar TRY (assumed); taban yokken bekler", fmt,
            [HG, *[list(tv) for tv in tl_veri], [], ["Para Birimi: TL"]], _bek([_s(r, t, k, "TRY") for r, t, k in ref], para_belirtilen=False))
    # BAŞLIKTA gevşek etiketli satır (rakam ya da ikinci kod var): para birimi koymaz, ana daldan gevşek değil; kod tabandan farklıysa bekler
    for fmt in ("csv", "xlsx"):
        for ek, satir in [("hesap_no_bakiye", "Hesap No: 123 Para Birimi: USD Bakiye: 1.000,00"), ("kur_kutusu", "Döviz Kodu: EUR Alış 38,40 Satış 38,90"),
                          ("cift_kod", "Currency: USD/TRY 35,12")]:
            yaz(f"para_baslik_gevsek_{ek}_{fmt}", f"başlıkta gevşek '{satir}': sıkı beyan değil, USD/EUR koymaz, satırlar bekler", fmt,
                [[satir], HG, *[list(tv) for tv in tl_veri]], bek("USD", "currency_unreadable"))
    # ADLI para sütunu KISMEN dolu: boş hücre, sütunda başka satırlar kod taşırken satırı BEKLETİR (taban TRY'ye düşmez)
    for fmt, sutun in [("csv", "Para Birimi"), ("xlsx", "Currency"), ("csv", "Döviz Kodu")]:
        yaz(f"para_adli_sutun_kismen_bos_{sutun.lower().replace(' ', '_').replace('ö', 'o')}_{fmt}", f"'{sutun}' sütununda 3 satır USD, 1 satır boş: boş satır bekler, ötekiler USD", fmt,
            [[*HG, sutun], [*veri[0], "USD"], [*veri[1], "USD"], [*veri[2], ""], [*veri[3], "USD"]],
            _bek([_s("R001", "2026-01-05", 123_450, "USD"), _s("R002", "2026-01-06", -1_000, "USD"),
                  _s("R003", "2026-01-14", 250_000, "USD", neden="currency_unreadable"), _s("R004", "2026-01-20", -45_075, "USD")], "karma"))
    # rastlantısal anma YALNIZ bekletir: toplam satırı, adsız kod sütunu (başka kanıt yok)
    for fmt, c in [("csv", "USD"), ("csv", "EUR"), ("xlsx", "USD"), ("xlsx", "EUR")]:
        yaz(f"para_toplam_satiri_{kod(c)}_{fmt}", f"tablonun altında yalnız 'Toplam Giriş 3.734,50 {c}': rastlantısal anma, para birimi koymaz, satırlar bekler", fmt,
            [HG, *[list(v) for v in veri], [], ["Toplam Giriş", "", "", f"3.734,50 {c}"]], bek(c, "currency_unreadable"))
        yaz(f"para_adsiz_kod_sutunu_{kod(c)}_{fmt}", f"adı para sütunu olmayan 'Birim' sütunu, her satırda {c}, başka kanıt yok: para birimi koymaz, satırlar bekler", fmt,
            [[*HG, "Birim"], *[[*v, c] for v in veri]], bek(c, "currency_unreadable"))
    # iki ADLI para sütunu: hepsi bakılır
    for fmt in ("csv", "xlsx"):
        yaz(f"para_iki_adli_sutun_celisiyor_{fmt}", "'Para Cinsi'=USD ve 'Döviz Kodu'=EUR: iki açık kaynak çelişiyor, satırlar bekler", fmt,
            [[*HG, "Para Cinsi", "Döviz Kodu"], *[[*v, "USD", "EUR"] for v in veri]], bek("USD", "currency_unreadable"))
    yaz("para_iki_adli_sutun_uyumlu_csv", "'Para Cinsi'=USD ve 'Döviz Kodu'=USD: kaynaklar tutuyor, satırlar USD", "csv",
        [[*HG, "Para Cinsi", "Döviz Kodu"], *[[*v, "USD", "USD"] for v in veri]], bek("USD"))
    # hareketler arasındaki devam satırı hiç okunmaz; etiketli başlık yine kazanır
    ara = ["", "USD 1.000,00 KUR 35,12", "", ""]
    yaz("para_devam_satiri_etiketli_eur_csv", "başlıkta 'Hesap Para Birimi: EUR', hareketlerin arasında 'USD 1.000,00 KUR' devam satırı: satırlar EUR", "csv",
        [["Hesap Para Birimi: EUR"], HG, list(veri[0]), list(veri[1]), ara, list(veri[2]), list(veri[3])], bek("EUR"))
    # VARSAYIM KORUMASI (kalıcı): açık kaynağı olmayan satır (taban TRY ya da başka bir varsayılanla kabul edilecek) YALNIZ hareket satırlarının
    # kendi hücreleri dışında, sayfanın HİÇBİR yerinde (başlık satırı, başlıkla hareketler arası, hareketler arası/sonrası tarihsiz satır, ikinci
    # tablo, sütun adı) varsayılandan FARKLI bir para kodu/simgesi yoksa kabul edilir; varsa BEKLER (currency_unreadable), taban yokken de.
    # Koruma hiçbir zaman para birimi koymaz ve açık kaynağı ezmez. Hareket satırlarının AÇIKLAMA hücresindeki anma sayılmaz (ana dal paritesi).
    def tut(ad: str, ac: str, fmt: str, rows: list[list[str]], r4: bool = True, rf: list[tuple[str, str, int]] | None = None) -> None:
        rf = rf or (ref if r4 else uzun_ref)
        yaz(f"para_yanlis_pozitif_{ad}_{fmt}", f"varsayım koruması ({ac}): açık kaynak yok, sayfada başka para birimi anılıyor: satırlar bekler", fmt, rows,
            _bek([_s(r, t, k, "TRY", neden="currency_unreadable") for r, t, k in rf], "dosya_bekler", para_belirtilen=False))

    def kabul(ad: str, ac: str, fmt: str, rows: list[list[str]]) -> None:
        yaz(f"para_kabul_kalir_{ad}_{fmt}", f"varsayım koruması dışında ({ac}): taban TRY (assumed)", fmt, rows,
            _bek([_s(r, t, k, "TRY") for r, t, k in ref], para_belirtilen=False))

    def acik(ad: str, ac: str, fmt: str, rows: list[list[str]], r4: bool = True, para: str = "USD") -> None:
        rf = ref if r4 else uzun_ref
        yaz(f"para_siki_beyan_{ad}_{fmt}", f"sıkı başlık beyanı ({ac}): {para}, koruma ezmez", fmt, rows,
            _bek([_s(r, t, k, para) for r, t, k in rf]))

    govde = [list(v) for v in tl_veri]
    uzun_veri, uzun_ref = _uzun_lira(70)
    for fmt in ("csv", "xlsx"):
        tut("kur_notu_altta", "'Gösterge kur: USD 35,12' tablonun altında", fmt, [HG, *govde, [], ["Gösterge kur: USD 35,12"]])
        tut("serbest_metin_usd", "'Döviz hesaplarınız için USD kur bilgisi…' altbilgi", fmt,
            [HG, *govde, [], ["Döviz hesaplarınız için USD kur bilgisi şubemizden alınabilir."]])
        tut("serbest_metin_eur", "'SWIFT/EUR gelen transferler…' altbilgi", fmt, [HG, *govde, [], ["SWIFT/EUR gelen transferler ertesi gün yansır."]])
        tut("kur_esitligi", "'1 USD = 35,12 TL' altbilgi", fmt, [HG, *govde, [], ["1 USD = 35,12 TL"]])
        tut("usd_alis_kuru_baslik", "başlıkta 'USD Alış Kuru: 35,12'", fmt, [["USD Alış Kuru: 35,12"], HG, *govde])
        tut("eposta_dolar", "altbilgide e-posta adresi 'destek$ornek@banka.example'", fmt, [HG, *govde, [], ["Bilgi: destek$ornek@banka.example"]])
        tut("ikinci_tablo_doviz_ozeti", "altta küçük 'Döviz Özeti' tablosu (USD 35,12 / EUR 38,40)", fmt,
            [HG, *govde, [], ["Döviz Özeti"], ["USD", "35,12"], ["EUR", "38,40"]])
        tut("devam_satiri_arada", "hareketler arasında ';USD 1.000,00 KUR 35,12;;' devam satırı", fmt, [HG, govde[0], govde[1], ara, govde[2], govde[3]])
        tut("etiket_hareketlerin_arasinda", "'Para Birimi: USD' satırı hareketlerin ARASINDA", fmt, [HG, govde[0], govde[1], ["Para Birimi: USD"], govde[2], govde[3]])
        tut("alt_cumle_tr", "'Tüm tutarlar USD cinsindendir' son hareketten sonra", fmt, [HG, *govde, [], ["Tüm tutarlar USD cinsindendir"]])
        tut("alt_cumle_en", "'All amounts in USD' son hareketten sonra", fmt, [HG, *govde, [], ["All amounts in USD"]])
        kabul("palet_tipi_eur", "açıklamalarda FAST TL, 'Palet Tipi' sütunu her satırda EUR (adı para sütunu değil)", fmt, [[*HG, "Palet Tipi"], *[[*v, "EUR"] for v in govde]])
        kabul("not_sutunu_tek_usd", "'Not' sütununda yalnız bir 'USD' hücresi (hareket satırının kendi hücresi)", fmt,
              [[*HG, "Not"], [*govde[0], ""], [*govde[1], "USD"], [*govde[2], ""], [*govde[3], ""]])
        kabul("aciklamada_usd_alis", "hareket açıklamasında 'USD ALIŞ' (hareket satırının kendi hücresi: ana dal paritesi)", fmt,
              [HG, ["05.01.2026", "FAST TL R001 a USD ALIŞ", "", "1.234,50"], govde[1], govde[2], govde[3]])
        kabul("baslikta_tl", "başlıkta yalnız 'Hesap sahibi: Örnek A.Ş. TL hesabı' (varsayılanla aynı kod)", fmt, [["Hesap sahibi: Örnek A.Ş. TL hesabı"], HG, *govde])
    # Alttaki / aradaki / başlıktaki satırlar, 4 ve 70 hareketli dosyada (CSV + XLSX): hepsi BEKLER, hiçbiri USD/EUR/TRY kabul edilmez
    alt_satirlar = [
        ("kur_kutusu_tek", [["Döviz Cinsi: USD   Gösterge Kur: 35,12"]]),
        ("cift_kod", [["Currency: USD/TRY 35,12"]]),
        ("usd_eur_cumlesi", [["Döviz cinsi USD/EUR olan işlemler gösterge kur ile TL'ye çevrilmiştir."]]),
        ("kur_farki", [["Para birimi USD olan işlemler için kur farkı uygulanır."]]),
        ("alis_satis", [["Döviz Kodu: EUR Alış 38,40 Satış 38,90"]]),
        ("hesap_no_bakiye", [["Hesap No: 123 Para Birimi: USD Bakiye: 1.000,00"]]),
        ("kur_kutusu_hucreli", [["Döviz Cinsi:", "USD", "Gösterge Kur:", "35,12"]]),
        ("gosterge_cumlesi", [["All amounts in USD are indicative; account is held in TL."]]),
        ("nokta_etiket", [["Para Birimi: USD."]]),
        ("nokta_cumle", [["Tüm tutarlar USD cinsindendir."]]),
        ("hesap_para_birimi_bakiye", [["Hesap Para Birimi: USD  Bakiye: 3.274,25"]]),
        ("hesap_para_birimi_bakiye_hucreli", [["Hesap Para Birimi:", "USD", "Bakiye:", "3.274,25"]]),
    ]
    ara_satirlar = [
        ("basliktan_sonra_etiket", [["Para Birimi: USD"]], 0),
        ("ilk_veri_satirlari_etiket", [["Hesap Para Birimi: USD"]], 2),
        ("ikinci_tablo_basligi", [["Döviz", "Alış", "Satış"], ["USD", "35,12", "35,40"]], -1),
    ]
    for fmt in ("csv", "xlsx"):
        for n, vr in ((4, govde), (70, uzun_veri)):
            r4 = n == 4
            for ad, alt in alt_satirlar:
                tut(f"alt_{ad}_{n}", f"{n} hareketli, altta {alt[0]}", fmt, [HG, *vr, [], *alt], r4)
            for ad, ara_s, yer in ara_satirlar:
                if yer < 0:
                    tut(f"ara_{ad}_{n}", f"{n} hareketli, altta {ara_s[0]}", fmt, [HG, *vr, [], *ara_s], r4)
                else:
                    tut(f"ara_{ad}_{n}", f"{n} hareketli, {yer}. hareketten sonra {ara_s[0]}", fmt, [HG, *vr[:yer], *ara_s, *vr[yer:]], r4)
            for ad, satir in (("hesap_turu", ["Hesap Türü: Foreign Currency Account   Para Birimi: USD"]), ("currency_code", ["Currency Code: USD"]),
                              ("doviz_cinsi_kodu", ["Döviz Cinsi Kodu: USD"]), ("para_birimi_kodu", ["Para Birimi Kodu: USD"]),
                              ("para_birimi_parantez", ["Para Birimi (USD)"])):
                acik(f"{ad}_{n}", f"başlıkta '{satir[0]}'", fmt, [satir, HG, *vr], r4)
    # ORAKEL KORUMASI (kalıcı): ana dalın para birimi tespiti (`ana_surum_para_birimi`) başka bir para birimi okuyorsa varsayım kabul edilmez.
    # Yazıyla açılmış adlar (EURO, DOLAR, STERLIN, US DOLLAR, TÜRK LİRASI), tarihli not satırı, başka sayfadaki beyan; 4 ve 300 hareketli.
    uzun3_veri, uzun3_ref = _uzun_lira(300)
    for fmt in ("csv", "xlsx"):
        for n, vr, rf3 in ((4, govde, None), (300, uzun3_veri, uzun3_ref)):
            r4 = n == 4
            for ad, satir, para in (("euro", ["Para Birimi: EURO"], "EUR"), ("dolar", ["Para Birimi: Dolar"], "USD"), ("sterlin", ["Para Birimi: STERLIN"], "GBP"),
                                    ("avro_parantez", ["Para Birimi (AVRO)"], "EUR"), ("turk_lirasi", ["Para Birimi: TÜRK LİRASI"], "TRY")):
                rows_ = [satir, HG, *vr]
                yaz(f"para_siki_beyan_ad_{ad}_{n}_{fmt}", f"başlıkta '{satir[0]}': yazıyla açılmış ad sıkı beyandır, satırlar {para}", fmt, rows_,
                    _bek([_s(r, t, k, para) for r, t, k in (rf3 or ref)]))
            if fmt == "xlsx":
                yaz(f"para_siki_beyan_ad_ayri_hucre_{n}_{fmt}", "başlıkta 'Para Birimi' | 'EURO' ayrı hücrelerde: EUR", fmt, [["Para Birimi", "EURO"], HG, *vr],
                    _bek([_s(r, t, k, "EUR") for r, t, k in (rf3 or ref)]))
            for ad, satir in (("us_dollar_hesap", ["US DOLLAR ACCOUNT"]), ("euro_hesabi", ["EURO HESABI"])):
                tut(f"ad_baslik_{ad}_{n}", f"{n} hareketli, başlıkta '{satir[0]}'", fmt, [satir, HG, *vr], r4, rf3)
                tut(f"ad_alt_{ad}_{n}", f"{n} hareketli, altta '{satir[0]}'", fmt, [HG, *vr, [], satir], r4, rf3)
                tut(f"ad_ara_{ad}_{n}", f"{n} hareketli, 2. hareketten sonra '{satir[0]}'", fmt, [HG, *vr[:2], satir, *vr[2:]], r4, rf3)
            tut(f"ad_alt_ayri_hucre_{n}", f"{n} hareketli, altta 'Para Birimi' | 'EURO' ayrı hücrelerde", fmt, [HG, *vr, [], ["Para Birimi", "EURO"]], r4, rf3)
            tut(f"ad_alt_dolar_hucreli_{n}", f"{n} hareketli, altta 'Hesap Para Birimi:' | 'DOLAR' | 'Bakiye:' | '3.274,25'", fmt,
                [HG, *vr, [], ["Hesap Para Birimi:", "DOLAR", "Bakiye:", "3.274,25"]], r4, rf3)
            for ad, satir in (("tum_tutarlar", ["31.01.2026", "Bilgi: tüm tutarlar USD cinsindendir", "", ""]), ("kur", ["31.01.2026", "Bilgi: gösterge kur USD 35,12", "", ""])):
                tut(f"tarihli_not_alt_{ad}_{n}", f"{n} hareketli, altta TARİHLİ not satırı '{satir[1]}'", fmt, [HG, *vr, satir], r4, rf3)
                tut(f"tarihli_not_ara_{ad}_{n}", f"{n} hareketli, 2. hareketten sonra TARİHLİ not satırı '{satir[1]}'", fmt, [HG, *vr[:2], satir, *vr[2:]], r4, rf3)
    # başka sayfadaki beyan (ana dal tüm çalışma kitabının metnini okurdu)
    # başka sayfa fixture'larında açıklamalarda `TL` YOK: ana dal iki kodu birden görüp sessiz kalmasın (oracle okuyabilsin)
    odeme3_veri, _ = _uzun_lira(300, "ODEME")
    odeme4 = [list(v) for v in veri]
    for ad, bilgi in (("para_birimi_usd", [["Para Birimi: USD"]]), ("tum_tutarlar_usd", [["Tüm tutarlar USD cinsindendir"]]), ("euro_hesabi", [["EURO HESABI"]]),
                      ("us_dollar", [["US DOLLAR ACCOUNT"], ["Hesap özeti"]])):
        for n, vr, rf3 in ((4, odeme4, None), (300, odeme3_veri, uzun3_ref)):
            for yer in ("once", "sonra"):
                if n == 300 and yer == "sonra":
                    continue      # ana dalın 2000 karakterlik penceresi 300 satırın ardındaki sayfayı da görmezdi
                sayfalar = [("Hareketler", [HG, *vr], False), ("Bilgi", bilgi, False)]
                if yer == "once":
                    sayfalar.reverse()
                rf = rf3 or ref
                f.append(_elle_xlsx(f"para_yanlis_pozitif_sayfa_{ad}_{yer}_{n}", "para", f"başka sayfada ({yer}) {bilgi[0][0]}: lira hareketleri bekler", sayfalar,
                                    _bek([_s(r, t, k, "TRY", neden="currency_unreadable") for r, t, k in rf], "dosya_bekler", para_belirtilen=False)))
    return f


def fixtureler() -> list[Fixture]:
    f: list[Fixture] = []
    ust = {"ust_satirlar": True, "ust_donem": "01.02.2026 - 31.03.2026", "ust_para": "TL"}

    # ── 1. Bankalar ──────────────────────────────────────────────────────────────────────────────────
    banka = [
        ("ziraat", "Ziraat Bankası (Borç/Alacak ayrı sütun, cp1254)", Bicim(kodlama="cp1254", duzen="cift", cift="borc_alacak", altbilgi="f1", **ust)),
        ("isbank", "İş Bankası (Valör + Borç/Alacak, cp1254)", Bicim(kodlama="cp1254", duzen="cift", valor=True, devreden=True, **ust)),
        ("garanti", "Garanti BBVA (tek işaretli Tutar, UTF-8 BOM)", Bicim(kodlama="utf-8-sig", duzen="imzali", **ust)),
        ("akbank", "Akbank (Borç/Alacak ayrı, boş hücre 0,00)", Bicim(kodlama="cp1254", duzen="cift", bos_hucre="0,00", altbilgi="f2", **ust)),
        ("yapikredi", "Yapı Kredi (tek işaretli Tutar, eksi önde)", Bicim(kodlama="cp1254", duzen="imzali", altbilgi="f3", **ust)),
        ("halkbank", "Halkbank (işaretli, sonda eksi)", Bicim(kodlama="utf-8", duzen="imzali", isaret="sonda", **ust)),
        ("vakifbank", "VakıfBank (Tutar mutlak + B/A işaretçisi)", Bicim(kodlama="cp1254", duzen="isaretci", isaretci="ba", **ust)),
        ("qnb", "QNB (sekme ayraçlı, parantezli negatif)", Bicim(kodlama="utf-8", ayirici="\t", duzen="imzali", isaret="parantez", **ust)),
        ("denizbank", "DenizBank (ayrı Saat sütunu)", Bicim(kodlama="cp1254", duzen="imzali", saat_sutunu=True, **ust)),
        ("teb", "TEB (Çıkış/Giriş, gg/aa/yyyy)", Bicim(kodlama="cp1254", duzen="cift", cift="cikis_giris", tarih="gg/aa/yyyy", **ust)),
    ]
    for ad, acik, bic in banka:
        f.append(_csv(f"banka_{ad}_csv", "banka", acik, _h(f"banka_{ad}", 26), bic))
    f.append(_xlsx("banka_ziraat_xlsx", "banka", "Ziraat XLSX, metin hücreleri (Türkçe sayı)", _h("banka_ziraat_x"),
                   Bicim(duzen="cift", altbilgi="f1", **ust), sayisal=False, tarih_hucresi=False))
    f.append(_xlsx("banka_isbank_xlsx", "banka", "İş XLSX, gerçek tarih hücresi + metin tutar", _h("banka_isbank_x"),
                   Bicim(duzen="cift", valor=True, **ust), sayisal=False, tarih_hucresi=True))
    f.append(_xlsx("banka_garanti_xlsx", "banka", "Garanti XLSX, sayısal tutar ve tarih hücreleri, birleşik başlık", _h("banka_garanti_x"),
                   Bicim(duzen="imzali"), sayisal=True, tarih_hucresi=True, birlesik_baslik=True))
    f.append(_xlsx("banka_akbank_xlsx", "banka", "Akbank XLSX, sayısal Borç/Alacak", _h("banka_akbank_x"),
                   Bicim(duzen="cift", **ust), sayisal=True, tarih_hucresi=True))
    f.append(_xlsx("banka_vakifbank_xlsx", "banka", "VakıfBank XLSX, B/A işaretçisi, metin", _h("banka_vakifbank_x"),
                   Bicim(duzen="isaretci", isaretci="ba", **ust), sayisal=False, tarih_hucresi=False))
    f.append(_xlsx("banka_denizbank_xlsx", "banka", "DenizBank XLSX, iki sayfa (özet + hareket)", _h("banka_deniz_x"),
                   Bicim(duzen="imzali", saat_sutunu=True), sayisal=True, tarih_hucresi=True, iki_sayfa=True))

    f.append(_xlsx_aylik_sayfalar("banka_xlsx_aylik_iki_sayfa", "banka", "XLSX, her ay ayrı sayfa (Ocak + Şubat), aynı düzen, bakiye zincirli",
                                  _h("banka_aylik_x", 24, ilk=date(2026, 1, 5), gun_atla=(1, 3)), Bicim(duzen="imzali"), 12))

    # ── 2. Kodlamalar ────────────────────────────────────────────────────────────────────────────────
    govde = _h("kodlama", 22)
    for kod, ad in [("utf-8", "utf8"), ("utf-8-sig", "utf8_bom"), ("cp1254", "cp1254"), ("iso-8859-9", "iso88599"),
                    ("utf-16le-bom", "utf16le_bom"), ("utf-16be-bom", "utf16be_bom")]:
        f.append(_csv(f"kodlama_{ad}", "kodlama", f"Kodlama {kod}", govde, Bicim(kodlama=kod, baslik="buyuk", **ust)))
    f.append(_csv("kodlama_utf16le_sekme", "kodlama", "UTF-16LE + sekme (Excel 'Unicode Metin' dışa aktarımı)", govde,
                  Bicim(kodlama="utf-16le-bom", ayirici="\t", **ust)))

    # ── 3. Ayraçlar ──────────────────────────────────────────────────────────────────────────────────
    f.append(_csv("ayirici_noktalivirgul", "ayirici", "; ve Türkçe sayı", _h("ay1"), Bicim(ayirici=";")))
    f.append(_csv("ayirici_virgul_en", "ayirici", ", ayraç, İngilizce sayı (1,234.56), tırnaklı", _h("ay2"), Bicim(ayirici=",", sayi="en")))
    f.append(_csv("ayirici_virgul_tr_tirnakli", "ayirici", ", ayraç, Türkçe sayı tırnak içinde", _h("ay3"), Bicim(ayirici=",", sayi="tr")))
    f.append(_csv("ayirici_sekme", "ayirici", "sekme ayraç", _h("ay4"), Bicim(ayirici="\t")))
    f.append(_csv("ayirici_boru", "ayirici", "| ayraç", _h("ay5"), Bicim(ayirici="|")))
    f.append(_csv("ayirici_hepsi_tirnakli_lf", "ayirici", "her hücre tırnaklı, LF satır sonu", _h("ay6"), Bicim(tirnak_hepsi=True, satir_sonu="\n")))
    f.append(_csv("ayirici_cr_satir_sonu", "ayirici", "eski Mac CR satır sonu", _h("ay7"), Bicim(satir_sonu="\r")))

    # ── 4. Sayı biçimleri, yön gösterme yolları ─────────────────────────────────────────────────────
    f.append(_csv("sayi_duz_nokta", "sayi", "1234.56 (binliksiz, nokta ondalık)", _h("s1"), Bicim(sayi="duz")))
    f.append(_csv("sayi_duz_virgul", "sayi", "1234,56 (binliksiz, virgül ondalık)", _h("s2"), Bicim(sayi="duz_virgul")))
    f.append(_csv("sayi_bosluk_binlik", "sayi", "1 234,56 (boşluk binlik)", _h("s3"), Bicim(sayi="bosluk")))
    f.append(_csv("sayi_en_binlikli", "sayi", "1,234.56 (İngilizce binlikli), ; ayraç", _h("s4"), Bicim(sayi="en")))
    f.append(_csv("sayi_sonda_eksi", "sayi", "negatif sonda eksi 1.234,56-", _h("s5"), Bicim(isaret="sonda")))
    f.append(_csv("sayi_parantez", "sayi", "negatif parantezli (1.234,56)", _h("s6"), Bicim(isaret="parantez")))
    f.append(_csv("sayi_arti_eksi", "sayi", "+1.234,56 / -1.234,56", _h("s7"), Bicim(isaret="arti_eksi")))
    f.append(_csv("sayi_tl_ekli", "sayi", "1.234,56 TL / -1.234,56 TL", _h("s8"), Bicim(isaret="tl")))
    f.append(_csv("sayi_unicode_eksi", "sayi", "Unicode eksi işareti (U+2212)", _h("s9"), Bicim(isaret="unicode_eksi")))
    f.append(_csv("sayi_buyuk_milyon", "sayi", "milyonluk tutarlar (1.234.567,89)", _h("s10", 22, ozel={2: 123_456_789, 5: -234_567_891, 9: 100_000_000}), Bicim()))
    f.append(_csv("sayi_kucuk_kurus", "sayi", "0,05 / 0,50 / 0,99 TL gibi kuruş tutarlar", _h("s11", 22, ozel={1: 5, 3: -50, 6: 99, 8: -1}), Bicim()))
    f.append(_csv("sayi_ayri_bos_sifir", "sayi", "boş hücre 0,00 yazılı", _h("s12"), Bicim(duzen="cift", bos_hucre="0,00", cift="giden_gelen")))
    f.append(_csv("sayi_ayri_bos_tire", "sayi", "boş hücre '-' yazılı", _h("s13"), Bicim(duzen="cift", bos_hucre="-", cift="giden_gelen")))
    f.append(_csv("sayi_tam_lira_noktali", "sayi", "kuruşsuz '1.234' tutarlar (binlik nokta), bakiye zincirli", _h("s14", 22, tam_lira=True),
                  Bicim(sayi="tam_lira_tr")))
    f.append(_csv("sayi_tam_lira_noktali_bakiyesiz", "sayi", "kuruşsuz '1.234' tutarlar, bakiye yok, Giden/Gelen",
                  _h("s15", 22, tam_lira=True), Bicim(sayi="tam_lira_tr", duzen="cift", cift="giden_gelen", bakiye=False)))
    f.append(_csv("sayi_ucondalik_gecersiz", "sayi", "bazı tutarlar '317,947' (TL'de 3 kuruş hanesi olmaz): sessizce yuvarlanmamalı, 5,437 binlik sanılmamalı",
                  _h("s16", 20), Bicim(duzen="cift", cift="giden_gelen", bakiye=False),
                  satir_bekle=dict.fromkeys(("R002", "R005", "R009", "R014"), "amount_uncertain"),
                  degistir=(_ucondalik(("R002", "R005", "R009", "R014")),)))
    for ad in ("cikan_giren", "giden_gelen", "odeme_tahsilat", "debit_credit", "withdrawal_deposit"):
        f.append(_csv(f"cift_{ad}", "cift", f"ayrı sütun adları: {CIFTLER[ad]}", _h(f"c_{ad}"), Bicim(duzen="cift", cift=ad)))
        f.append(_csv(f"cift_{ad}_bakiyesiz", "cift", f"{CIFTLER[ad]}, bakiye sütunu YOK", _h(f"cb_{ad}"), Bicim(duzen="cift", cift=ad, bakiye=False)))
    for ad, isc in [("ba", "ba"), ("borc_alacak", "borc_alacak"), ("dc", "dc"), ("cikis_giris", "gc")]:
        f.append(_csv(f"isaretci_{ad}", "isaretci", f"tutar mutlak + yön işaretçisi {ISARETCILER[isc]}", _h(f"i_{ad}"), Bicim(duzen="isaretci", isaretci=isc)))
        f.append(_csv(f"isaretci_{ad}_bakiyesiz", "isaretci", f"{ISARETCILER[isc]}, bakiye sütunu YOK", _h(f"ib_{ad}"), Bicim(duzen="isaretci", isaretci=isc, bakiye=False)))
    f.append(_csv("imzali_bakiyesiz", "isaretci", "tek işaretli sütun, bakiye YOK: işaret tek başına kanıt değil", _h("ib_imza"), Bicim(duzen="imzali", bakiye=False)))
    f.append(_csv("imzali_sadece_negatif", "isaretci", "tek işaretli, hepsi çıkış (işaret hiçbir şey söylemez), bakiye zincirli",
                  _h("ib_neg", 18, ozel={i: -(20_000 + 111 * i) for i in range(18)}), Bicim(duzen="imzali")))

    # ── 5. Tarihler ─────────────────────────────────────────────────────────────────────────────────
    uzun = {"n": 28}
    f.append(_csv("tarih_gg_aa_yyyy_nokta", "tarih", "gg.aa.yyyy", _h("t1", **uzun), Bicim(tarih="gg.aa.yyyy")))
    f.append(_csv("tarih_gg_aa_yyyy_egik", "tarih", "gg/aa/yyyy (gün>12 satırlar yönü çözer)", _h("t2", **uzun), Bicim(tarih="gg/aa/yyyy")))
    f.append(_csv("tarih_gg_aa_yy_egik", "tarih", "gg/aa/yy (iki haneli yıl): okunamaz, ana dalda da böyleydi", _h("t3", **uzun), Bicim(tarih="gg/aa/yy"),
                  sonuc="dosya_bekler", neden="date_unreadable"))
    f.append(_csv("tarih_gg_aa_yy_nokta", "tarih", "gg.aa.yy (iki haneli yıl)", _h("t3b", **uzun), Bicim(tarih="gg.aa.yy")))
    f.append(_csv("tarih_iso", "tarih", "yyyy-aa-gg", _h("t4", **uzun), Bicim(tarih="yyyy-aa-gg")))
    f.append(_csv("tarih_gg_aa_yyyy_tire", "tarih", "gg-aa-yyyy", _h("t5", **uzun), Bicim(tarih="gg-aa-yyyy")))
    f.append(_csv("tarih_saatli", "tarih", "gg.aa.yyyy ss:dd:sn (saatli)", _h("t6", **uzun), Bicim(tarih="gg.aa.yyyy ss:dd:sn")))
    f.append(_csv("tarih_saatli_kisa", "tarih", "gg.aa.yyyy ss:dd", _h("t6b", **uzun), Bicim(tarih="gg.aa.yyyy ss:dd")))
    f.append(_csv("tarih_iso_t", "tarih", "yyyy-aa-ggTss:dd:sn", _h("t7", **uzun), Bicim(tarih="yyyy-aa-ggTss:dd:sn")))
    f.append(_csv("tarih_iso_bosluk_saat", "tarih", "yyyy-aa-gg ss:dd:sn", _h("t7b", **uzun), Bicim(tarih="yyyy-aa-gg ss:dd:sn")))
    f.append(_csv("tarih_aa_gg_yyyy_abd", "tarih", "aa/gg/yyyy (ABD sırası; gün>12 ikinci alanda)", _h("t8", **uzun), Bicim(tarih="aa/gg/yyyy")))
    belirsiz = hareketler("t9", 8, date(2026, 2, 3), gun_atla=(1, 1))       # 04..11 Şubat: iki alan da <=12, gün != ay
    f.append(_csv("tarih_belirsiz_gg_aa", "tarih", "gg/aa/yyyy, hiçbir tarih 12'yi aşmıyor: 02/03 Şubat 3 mü, 2 Mart mı?", belirsiz,
                  Bicim(tarih="gg/aa/yyyy"), sonuc="dosya_bekler", neden="date_ambiguous"))
    f.append(_csv("tarih_belirsiz_baslikta_cozulur", "tarih", "aynı belirsiz satırlar; başlıktaki dönem 28/02/2026 diyor ama başlık kanıt değil: bekler", belirsiz,
                  Bicim(tarih="gg/aa/yyyy", ust_satirlar=True, ust_donem="01/02/2026 - 28/02/2026"), sonuc="dosya_bekler", neden="date_ambiguous"))
    f.append(_csv("tarih_yilsiz", "tarih", "'03.02' (yıl yok): yıl uydurulmamalı", hareketler("t10", 12, date(2026, 2, 1)),
                  Bicim(tarih="gg.aa"), sonuc="dosya_bekler", neden="date_unreadable"))
    f.append(_csv("tarih_gecersiz_31_subat", "tarih", "bir satırda 31.02.2026 (olmayan tarih): o satır bekler, diğerleri kabul",
                  hareketler("t11", 14, date(2026, 2, 1)), Bicim(tarih="gg.aa.yyyy"), satir_bekle={"R005": "date_unreadable"},
                  degistir=(_hucre_ata("R005", "tarih", "31.02.2026"),)))
    f.append(_csv("tarih_excel_seri_numarasi", "tarih", "tarih sütununda Excel seri numarası (46054)", hareketler("t12", 12, date(2026, 2, 1)),
                  Bicim(), sonuc="dosya_bekler", neden="date_unreadable", degistir=(_tum_tarihleri_seriye,)))

    # ── 6. Yapı ─────────────────────────────────────────────────────────────────────────────────────
    for kod, acik in [("f1", "TOPLAM tarih sütununda"), ("f2", "TOPLAM açıklama sütununda"),
                      ("f3", "'Dönem Sonu Bakiye' (tarihsiz, yalnız bakiye)"), ("f4", "tek hücrede 'Toplam Borç: … Toplam Alacak: …'"),
                      ("kapanis", "'Kapanış Bakiyesi' satırı tarihli"), ("f1_f3", "TOPLAM + Dönem Sonu Bakiye")]:
        f.append(_csv(f"yapi_altbilgi_{kod}", "yapi", f"altbilgi: {acik}", _h(f"y_{kod}", 20), Bicim(duzen="cift", cift="giden_gelen", altbilgi=kod, **ust)))
        f.append(_csv(f"yapi_altbilgi_{kod}_imzali", "yapi", f"altbilgi (işaretli tek sütun): {acik}", _h(f"yi_{kod}", 20), Bicim(duzen="imzali", altbilgi=kod, **ust)))
    f.append(_csv("yapi_ust_satirlar", "yapi", "firma, IBAN, dönem, para birimi başlık öncesi", _h("y_ust"), Bicim(**ust)))
    f.append(_csv("yapi_devreden_bakiye", "yapi", "ilk satır 'Devreden Bakiye' (yalnız bakiye)", _h("y_dev"), Bicim(devreden=True, **ust)))
    f.append(_csv("yapi_sayfa_sonu_baslik_tekrari", "yapi", "her 8 satırda sayfa sonu: boş satır + başlık tekrarı", _h("y_pg", 30), Bicim(tekrar_baslik=8, **ust)))
    f.append(_csv("yapi_sayfa_sonu_sayfa_no", "yapi", "sayfa sonunda 'Sayfa N' tek hücreli satır + başlık tekrarı", _h("y_pg2", 30), Bicim(tekrar_baslik=8, sayfa_satiri=True, **ust)))
    f.append(_csv("yapi_bos_satirlar", "yapi", "satır aralarında boş satırlar", _h("y_bos"), Bicim(bos_satirlar=True, **ust)))
    f.append(_csv("yapi_baslik_buyuk_noktali_i", "yapi", "İŞLEM TARİHİ/AÇIKLAMA/TUTAR/BAKİYE (noktalı İ)", _h("y_b1"), Bicim(baslik="buyuk")))
    f.append(_csv("yapi_baslik_kucuk", "yapi", "işlem tarihi/açıklama/tutar/bakiye (küçük)", _h("y_b2"), Bicim(baslik="kucuk")))
    f.append(_csv("yapi_baslik_ascii", "yapi", "ISLEM TARIHI/ACIKLAMA (noktasız ASCII)", _h("y_b3"), Bicim(baslik="ascii")))
    f.append(_csv("yapi_baslik_ingilizce", "yapi", "Date/Description/Amount/Balance", _h("y_b4"), Bicim(baslik="ingilizce")))
    f.append(_csv("yapi_sutun_sirasi_bakiye_once", "yapi", "Bakiye sütunu Tutar'dan önce", _h("y_b5"), Bicim(bakiye_once=True)))
    f.append(_csv("yapi_valor_islem_tarihinden_once", "yapi", "Valör sütunu İşlem Tarihi'nden önce: hareket tarihi İŞLEM tarihidir", _h("y_val"),
                  Bicim(valor=True, valor_once=True, baslik="buyuk")))
    f.append(_csv("yapi_ekstra_sutunlar", "yapi", "Valör, Şube, Fiş No gibi fazladan sütunlar", _h("y_ex"), Bicim(valor=True, ekstra_sutunlar=True)))
    f.append(_csv("yapi_uzun_aciklama_ayiracli", "yapi", "300+ karakter açıklama, içinde ; , ve \" (tırnaklı alan)", _h("y_uzun", 16), Bicim(),
                  degistir=(_uzun_aciklama(("R004", "R009")),)))

    # ── 7. Para birimi ──────────────────────────────────────────────────────────────────────────────
    coklu = hareketler("p1", 24, date(2026, 2, 1))
    for i, h in enumerate(coklu):
        h.para = ("TRY", "USD", "EUR")[i % 3]
    f.append(_csv("para_coklu_sutunlu", "para", "Para Birimi sütunu: TRY/USD/EUR karışık (bakiye yok)", coklu,
                  Bicim(duzen="cift", cift="giden_gelen", para_sutunu=True, bakiye=False)))
    f.append(_csv("para_baslikta_usd", "para", "'Hesap Para Birimi: USD' başlıkta, sütun yok", hareketler("p2", 20, date(2026, 2, 1), para="USD"),
                  Bicim(ust_satirlar=True, ust_para="USD")))
    f.append(_csv("para_baslikta_tl", "para", "'Hesap Para Birimi: TL' başlıkta", _h("p3", 20), Bicim(ust_satirlar=True, ust_para="TL")))
    f.append(_csv("para_belirtilmemis", "para", "dosyada hiçbir yerde para birimi yok", _h("p4", 20), Bicim(), para_belirtilen=False))
    f.append(_csv("para_hucresi_okunamaz", "para", "bir satırın para birimi 'XXX': o satır bekler", hareketler("p5", 14, date(2026, 2, 1)),
                  Bicim(duzen="cift", cift="giden_gelen", para_sutunu=True, bakiye=False), satir_bekle={"R004": "currency_unreadable"},
                  degistir=(_hucre_ata("R004", "para", "XXX"),)))

    # ── 8. Bakiye ───────────────────────────────────────────────────────────────────────────────────
    f.append(_csv("bakiye_ters_siralama", "bakiye", "en yeni önce (ters kronolojik), bakiye zincirli", _h("b1", 24), Bicim(ters_sira=True, **ust)))
    f.append(_csv("bakiye_ters_siralama_borc_alacak", "bakiye", "en yeni önce, Borç/Alacak", _h("b1b", 24), Bicim(ters_sira=True, duzen="cift", **ust)))
    f.append(_csv("bakiye_negatif_sonda_eksi", "bakiye", "eksi bakiye (kredili hesap) sonda eksi yazılı", _h("b2", 22, acilis=-300_000), Bicim(isaret="sonda"), acilis=-300_000))
    f.append(_csv("bakiye_negatif_parantez", "bakiye", "eksi bakiye parantezli", _h("b2b", 22, acilis=-300_000), Bicim(isaret="parantez"), acilis=-300_000))
    f.append(_csv("bakiye_zincir_kopuk_tek_satir", "bakiye", "tek satırın bakiyesi bozuk: zincir kopuk, kullanıcıya söylenmeli",
                  _h("b3", 24), Bicim(duzen="cift", cift="giden_gelen"), zincir="kopuk", kapanis=None,
                  satir_bekle={"R010": "balance_mismatch", "R011": "balance_mismatch"},
                  degistir=(_hucre_ata("R010", "bakiye", "777,00"),)))
    f.append(_csv("bakiye_karisik_sira", "bakiye", "satırlar karışık sırada (zincir hiçbir yönde tutmaz)", _h("b4", 24),
                  Bicim(duzen="cift", cift="giden_gelen", karisik_sira=True), zincir="kopuk", kapanis=None,
                  sonuc="dosya_bekler", neden="balance_"))
    f.append(_csv("bakiye_gun_sonu_yalniz", "bakiye", "bakiye yalnız günün son satırında yazılı", _h("b5", 24), Bicim(duzen="cift", cift="giden_gelen"),
                  zincir="kismi", degistir=(_gun_sonu_bakiye,)))
    f.append(_csv("bakiye_acilis_devreden_satirinda", "bakiye", "açılış bakiyesi 'Devreden Bakiye' satırında", _h("b6", 24), Bicim(devreden=True, duzen="cift", **ust)))

    # ── 9. Tekrar, yıl sonu, hacim ──────────────────────────────────────────────────────────────────
    ayni = _h("r1", 18)
    ayni_ek = yeniden_bakiye([*ayni[:5], Hareket(ayni[4].tarih, ayni[4].aciklama, ayni[4].kurus, ayni[4].para, None, ayni[4].saat, ayni[4].ref), *ayni[5:]])
    f.append(_csv("tekrar_ayni_islem_iki_kez", "tekrar", "aynı tarih/açıklama/tutar iki kez (gerçek iki hareket)", ayni_ek, Bicim()))
    f.append(_csv("tekrar_ayni_islem_iki_kez_giden_gelen", "tekrar", "aynı işlem iki kez, Giden/Gelen", ayni_ek, Bicim(duzen="cift", cift="giden_gelen")))
    yil = hareketler("y1", 22, date(2025, 12, 12), gun_atla=(0, 2))
    f.append(_csv("yil_sonu_gg_aa_yyyy", "yil", "12.2025 -> 01.2026 (gg.aa.yyyy)", yil, Bicim(tarih="gg.aa.yyyy")))
    f.append(_csv("yil_sonu_gg_aa_yy", "yil", "yıl sonu, gg/aa/yy: iki haneli yıl okunamaz, bekler", yil, Bicim(tarih="gg/aa/yy"),
                  sonuc="dosya_bekler", neden="date_unreadable"))
    f.append(_csv("yil_sonu_ters", "yil", "yıl sonu, en yeni önce", yil, Bicim(tarih="yyyy-aa-gg", ters_sira=True)))
    f.append(_csv("hacim_800_satir", "hacim", "800 satır (sayım ve süre)", hareketler("h1", 800, date(2025, 1, 2), gun_atla=(0, 1)), Bicim(**ust)))

    f += _incelemeden()
    f.append(_csv("yapi_valor_once_turkce_baslik", "yapi", "Valör (ilk sütun) + Tarih, Türkçe başlık", _h("y_val2"),
                  Bicim(valor=True, valor_once=True, baslik="turkce")))
    f.append(_csv("yapi_valor_tarihi_islem_tarihinden_once", "yapi", "'Valör Tarihi' sütunu 'İşlem Tarihi'nden önce", _h("y_val3"),
                  Bicim(valor=True, valor_once=True, baslik="valor_tarihi")))
    f.append(_csv("sayi_em_cizgisi_eksi", "sayi", "negatif tutar em çizgisiyle (—1.234,56)", _h("s17"), Bicim(isaret="em_cizgi")))
    # ── 10. Boş / yanlış tür ────────────────────────────────────────────────────────────────────────
    f.append(_ham("bos_dosya", "tur", "0 baytlık .csv", "csv", b""))
    f.append(_ham("bos_sadece_bosluk", "tur", "yalnız boşluk/satır sonu", "csv", b"\r\n \r\n\r\n"))
    f.append(_ham("sadece_baslik", "tur", "yalnız başlık satırı, veri yok", "csv", "Tarih;Açıklama;Tutar;Bakiye\r\n".encode()))
    f.append(_ham("sadece_baslik_ve_bos_satirlar", "tur", "başlık + boş satırlar", "csv", "Tarih;Açıklama;Tutar;Bakiye\r\n;;;\r\n;;;\r\n".encode()))
    f.append(_ham("yanlis_tur_png_csv", "tur", "PNG baytları, adı .csv", "csv", b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4))
    f.append(_ham("yanlis_tur_json_csv", "tur", "JSON metni, adı .csv", "csv", b'{"hareketler": [{"tarih": "2026-02-01", "tutar": 10}]}'))
    f.append(_ham("yanlis_tur_metin_csv", "tur", "düz yazı, adı .csv", "csv", "Bu bir ekstre değil, sadece bir not.\r\nİkinci satır.\r\n".encode()))
    f.append(_ham("yanlis_tur_xlsx_ama_csv_icerik", "tur", "CSV içeriği, adı .xlsx", "xlsx", "Tarih;Açıklama;Tutar;Bakiye\r\n01.02.2026;X;1,00;1,00\r\n".encode()))
    f.append(_ham("yanlis_tur_html_xls", "tur", "HTML tablosu, adı .xls", "xls", b"<html><table><tr><td>Tarih</td><td>Tutar</td></tr></table></html>"))
    f.append(_ham("xls_eski_format", "tur", "eski Excel (OLE) baytları, adı .xls", "xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64))
    f.append(_ham("xlsx_bozuk_zip", "tur", "PK başlıklı ama bozuk zip, adı .xlsx", "xlsx", b"PK\x03\x04" + b"\x00" * 40))
    f.append(_ham("mt940_txt", "tur", "MT940 SWIFT ekstresi (desteklenmiyor), adı .txt", "txt",
                  (":20:STMT0001\r\n:25:TR330006100519786457841326\r\n:28C:1/1\r\n:60F:C260201TRY1000,00\r\n"
                   ":61:2602010201C250,00NTRFNONREF\r\n:86:HAVALE GELEN SENTETIK\r\n:62F:C260201TRY1250,00\r\n").encode("ascii"),
                  neden="mt940"))
    ids = [x.kimlik for x in f]
    assert len(ids) == len(set(ids)), "yinelenen fixture kimliği"
    return f


# ── yazma / denetim ───────────────────────────────────────────────────────────

def _zip_icerigi(veri: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(veri)) as z:
        return {ad: z.read(ad) for ad in z.namelist()}


def ayni_mi(a: bytes, b: bytes, uzanti: str) -> bool:
    if uzanti == "xlsx" and a[:2] == b"PK" and b[:2] == b"PK":
        try:
            return _zip_icerigi(a) == _zip_icerigi(b)
        except zipfile.BadZipFile:
            return a == b
    return a == b


def manifest_json(fx: list[Fixture]) -> str:
    return json.dumps({
        "etiket": ETIKET, "tohum": SEED,
        "fixtureler": {x.kimlik: {"dosya": f"{x.kimlik}.{x.uzanti}", "grup": x.grup, "aciklama": x.aciklama,
                                  "etiket": ETIKET, "beklenen": x.beklenen} for x in fx},
    }, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="diskteki dosyalar üretecle aynı mı")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    fx = fixtureler()
    farkli: list[str] = []
    if args.check:
        for x in fx:
            yol = CIKTI / f"{x.kimlik}.{x.uzanti}"
            if not yol.exists() or not ayni_mi(yol.read_bytes(), x.veri, x.uzanti):
                farkli.append(yol.name)
        mj = CIKTI / "manifest.json"
        if not mj.exists() or mj.read_text(encoding="utf-8") != manifest_json(fx):
            farkli.append("manifest.json")
        beklenen = {f"{x.kimlik}.{x.uzanti}" for x in fx} | {"manifest.json"}
        farkli += [p.name for p in CIKTI.iterdir() if p.name not in beklenen and not p.name.startswith(".")]
        if farkli:
            print("üreteçle uyuşmayan:", ", ".join(farkli), file=sys.stderr)
            return 1
        print(f"{len(fx)} fixture üreteçle aynı")
        return 0
    CIKTI.mkdir(parents=True, exist_ok=True)
    for x in fx:
        (CIKTI / f"{x.kimlik}.{x.uzanti}").write_bytes(x.veri)
    (CIKTI / "manifest.json").write_text(manifest_json(fx), encoding="utf-8", newline="\n")
    print(f"{len(fx)} fixture yazıldı: {CIKTI}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
