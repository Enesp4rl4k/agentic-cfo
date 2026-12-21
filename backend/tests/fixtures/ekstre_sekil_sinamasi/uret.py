"""Sentetik ekstre şekilleri + DOĞRU toplamlar (gerçek veri yok; adlar ve IBAN'lar açıkça uydurma).

Kullanım:  python uret.py <hedef_klasor>   ->  dosyalar + truth.json

`truth.json` her dosya için gerçeği yazar: satır sayısı, para birimi başına giriş/çıkış (kuruş) ve dosyanın kendisinden
yönün anlaşılıp anlaşılamadığı (`beklenen`: okunur = her hareket doğru yönle kabul; kismen = kabul edilenler doğru, kalanı soruyla bekler; bekler = dosya bütünüyle bir soruyla bekler, hiçbir şey kabul edilmez). Gerçek, dosyayı yazmadan ÖNCE hareket listesinden
hesaplanır; okuyucunun çıktısından hiçbir şey kopyalanmaz.

Tüm tutarlar kuruş (int); işaret: + para girdi, - para çıktı (hesap sahibinin gözünden).
"""
from __future__ import annotations

import csv
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

BANKA = "ÖRNEK BANKA A.Ş. (UYDURMA)"
IBAN = "TR00 0000 0000 0000 0000 0000 01"
IBAN_USD = "TR00 0000 0000 0000 0000 0000 02"
IBAN_B = "TR00 0000 0000 0000 0000 0000 03"   # aynı para biriminde (TL) ikinci hesap

# (gün.ay, açıklama, tutar kuruş; + giriş / - çıkış)
HAREKET = [
    ("01.03.2026", "Müşteri tahsilatı ÖRNEK LTD", 1_234_567),
    ("02.03.2026", "Kira ödemesi", -450_000),
    ("03.03.2026", "POS komisyonu", -8_735),
    ("05.03.2026", "Havale gelen ORNEK MUSTERI", 123_456),
    ("07.03.2026", "Elektrik faturası", -125_010),
    ("09.03.2026", "Satış tahsilatı", 2_500_000),
    ("10.03.2026", "Vergi ödemesi", -333_333),
    ("12.03.2026", "Maaş ödemesi", -1_000_000),
]
ACILIS = 1_000_000  # 10.000,00

HAREKET_USD = [
    ("02.03.2026", "Export payment ACME FAKE INC", 500_000),
    ("04.03.2026", "Software subscription", -12_345),
    ("08.03.2026", "Export payment FAKE CO", 250_050),
    ("11.03.2026", "Freight", -99_999),
]
ACILIS_USD = 100_000

HAREKET_B = [   # ikinci TL hesabı (ayrı bakiye zinciri)
    ("03.03.2026", "Tedarikçi ödemesi (B hesabı)", -300_000),
    ("04.03.2026", "Müşteri havalesi (B hesabı)", 800_000),
    ("06.03.2026", "Nakliye (B hesabı)", -45_050),
    ("08.03.2026", "Satış tahsilatı (B hesabı)", 1_200_000),
    ("10.03.2026", "Sigorta (B hesabı)", -77_700),
    ("11.03.2026", "Komisyon (B hesabı)", -1_250),
]
ACILIS_B = 5_000_000

HAREKET_EUR = [
    ("03.03.2026", "Customer receipt EXAMPLE SARL", 750_000),
    ("05.03.2026", "Import payment FAKE GMBH", -200_000),
    ("09.03.2026", "Bank fee", -1_500),
    ("12.03.2026", "Refund FAKE SPA", 33_300),
]
ACILIS_EUR = 400_000

HAREKET_GBP = [
    ("04.03.2026", "Consulting income EXAMPLE LTD", 90_000),
    ("06.03.2026", "Hosting", -4_250),
    ("10.03.2026", "Travel", -12_000),
    ("11.03.2026", "Licence FAKE PLC", 31_000),
]
ACILIS_GBP = 50_000

ECSV = Callable[[], None]

# Birden çok hesap / para birimi taşıyan şekiller: her biri CSV + XLSX + konumlu PDF olarak üretilir.
COK_HESAP = (
    "12_cok_para_birimli_hesap_hesap", "12b_cok_para_birimli_ic_ice", "12c_cok_para_birimli_blok_basliklari",
    "12d_cok_para_birimli_ic_ice_ayirt_edilemez", "12e_iki_hesap_ayni_para_iban_sutunlu", "12f_cok_para_birimli_devirli_isaretsiz_tutar",
)

# Blok başlığı para birimini TÜRKÇE SÖZCÜKLE adlandıran şekiller (para birimi sütunu yok): CSV + XLSX + konumlu PDF.
HESAP_ADI = ("30_hesap_adi_lira_dolar_euro", "30b_hesap_adi_tl_vadesiz_dolar_sterlin", "30c_hesap_adi_tl_abd_dolari_avro")
# Bakiye zinciri bir hesapta bozuk (öteki dengeli): CSV + XLSX.
HESAP_ADI_BOZUK = ("33_hesap_adi_ikinci_hesabin_zinciri_bozuk",)
# Açıklamasında para sözcüğü geçen tek hesaplı dosyalar: bölünmemeli (CSV + XLSX).
HESAP_ADI_ACIKLAMA = ("35_hesap_adi_aciklamada_dolar_euro_tek_hesap",)


def sayi(kurus: int, stil: str = "tr") -> str:
    """Mutlak değer, binlik ve ondalık ayraçlı: tr=1.234,56  en=1,234.56  duz=1234.56"""
    m = abs(kurus)
    t, k = divmod(m, 100)
    if stil == "tr":
        return f"{t:,}".replace(",", ".") + f",{k:02d}"
    if stil == "en":
        return f"{t:,}.{k:02d}"
    return f"{t}.{k:02d}"


def isaretli(kurus: int, stil: str = "tr") -> str:
    return ("-" if kurus < 0 else "") + sayi(kurus, stil)


def bakiyeler(acilis: int, hareket: list[tuple[str, str, int]]) -> list[int]:
    b, cikti = acilis, []
    for _, _, t in hareket:
        b += t
        cikti.append(b)
    return cikti


def gercek(hareket: list[tuple[str, str, int]], para: str = "TRY") -> dict[str, Any]:
    return {"giris": sum(t for *_, t in hareket if t > 0), "cikis": -sum(t for *_, t in hareket if t < 0), "satir": len(hareket)}


def toplam(*bloklar: tuple[str, list[tuple[str, str, int]]], bos_tutar: int = 0) -> dict[str, Any]:
    """{'para': {TRY: {giris, cikis, satir}}, 'satir': n, 'tutarsiz': bos_tutar}"""
    para = {k: gercek(h, k) for k, h in bloklar}
    # her gerçek hareket: [ISO tarih, mutlak tutar (kuruş), yön, para birimi]; okuyucunun kabul ettiği her satır bunlardan biri olmalı
    satirlar = [[f"{t[6:]}-{t[3:5]}-{t[:2]}", abs(a), "income" if a > 0 else "expense", k] for k, h in bloklar for t, _, a in h]
    return {"para": para, "satir": sum(v["satir"] for v in para.values()) + bos_tutar, "tutarsiz": bos_tutar, "satirlar": satirlar}


def baslik_blogu(para: str = "TRY", iban: str = IBAN) -> list[list[str]]:
    return [[BANKA], ["Hesap Hareketleri Ekstresi"], [f"IBAN: {iban}"], [f"Para Birimi: {para}"],
            ["Dönem: 01.03.2026 - 31.03.2026"], []]


def yaz_csv(yol: Path, satirlar: list[list[str]], ayirac: str = ";", kodlama: str = "utf-8-sig") -> None:
    with yol.open("w", encoding=kodlama, newline="") as f:
        csv.writer(f, delimiter=ayirac, lineterminator="\r\n").writerows(satirlar)


def yaz_xlsx(yol: Path, satirlar: list[list[str]]) -> None:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    for s in satirlar:
        ws.append(s)
    wb.save(yol)


_PDF_HARFLERI = str.maketrans("ışğİŞĞ", "isgISG")


def pdf_metni(t: str) -> str:
    """PDF'in yerleşik Helvetica yazı tipi ı ş ğ İ Ş Ğ harflerini taşımaz (yerine başka bir imge yazar); sentetik PDF'lerde bu harfler
    ASCII karşılığıyla yazılır. Gerçek bankaların PDF'i yazı tipini gömer; bu yalnız üreticinin sınırıdır."""
    return t.translate(_PDF_HARFLERI)


def yaz_pdf(yol: Path, satirlar: list[list[str]]) -> None:
    """Metin tabanlı PDF: her hücre kendi sütun konumuna yazılır (bankaların PDF ekstresi gibi, çizgisiz tablo).
    Boş hücre yazılmaz: metin çıkarmada Borç/Alacak ayrımını yalnız konum taşır."""
    import pymupdf

    sutun_x = [30, 95, 230, 300, 370, 440]   # tarih, açıklama, ... (6 sütuna kadar)
    doc = pymupdf.open()
    sayfa = doc.new_page()
    y = 60
    for s in satirlar:
        if y > 780:
            sayfa, y = doc.new_page(), 60
        if len(s) <= 1:   # üst bilgi satırı: tek parça
            if s:
                sayfa.insert_text((30, y), pdf_metni(s[0]), fontsize=8, fontname="helv")
        else:
            for i, hucre in enumerate(s):
                if hucre != "":
                    sayfa.insert_text((sutun_x[min(i, 5)], y), pdf_metni(hucre), fontsize=8, fontname="helv")
        y += 13
    doc.save(str(yol))
    doc.close()


def yaz_pdf_duzen(yol: Path, satirlar: list[list[str]], *, sutun_x: list[float], sag: tuple[int, ...] = (), sayfa_basina: int = 0,
                  baslik_tekrari: bool = False, sar: int = 0) -> None:
    """Konumlu PDF, gerçek banka ekstrelerinin yaptığı gibi: her hücre kendi x'inde (`sag`: o sütunda x = hücrenin SAĞ kenarı),
    `sayfa_basina` hareket satırı başına yeni sayfa (sayfa üstünde başlık, altında "Sayfa i / n"; `baslik_tekrari`: sütun başlığı
    her sayfada yinelenir), `sar`: açıklama bu kadar karakteri aşarsa ikinci satıra sarılır. Boş hücre yazılmaz.
    `satirlar`: başlıktan önceki üst bilgi satırları (tek hücre), sütun başlığı (ilki "Tarih"), hareket satırları, istenirse TOPLAM satırı."""
    import pymupdf

    font = pymupdf.Font("helv")
    bas = next(i for i, s in enumerate(satirlar) if s and s[0] == "Tarih")
    ust, baslik, govde = satirlar[:bas], satirlar[bas], satirlar[bas + 1:]
    toplam_satiri = [s for s in govde if len(s) > 1 and s[1] == "TOPLAM"]
    hareketler = [s for s in govde if s not in toplam_satiri]
    parca = sayfa_basina or len(hareketler) or 1
    sayfalar = [hareketler[i:i + parca] for i in range(0, len(hareketler), parca)] or [[]]
    sayfalar[-1] = [*sayfalar[-1], *toplam_satiri]
    doc = pymupdf.open()

    def yaz(sayfa: Any, y: float, satir: list[str]) -> None:
        for i, hucre in enumerate(satir):
            hucre = pdf_metni(hucre)
            if hucre != "":
                x = sutun_x[i] - (font.text_length(hucre, fontsize=8) if i in sag else 0)
                sayfa.insert_text((x, y), hucre, fontsize=8, fontname="helv")

    for no, hareket_listesi in enumerate(sayfalar, start=1):
        sayfa = doc.new_page()
        y = 60.0
        if no == 1:
            for u in ust:
                if u:
                    sayfa.insert_text((30, y), pdf_metni(u[0]), fontsize=8, fontname="helv")
                y += 13
        else:
            sayfa.insert_text((30, y), pdf_metni(f"{BANKA} - Hesap Hareketleri (devam)"), fontsize=8, fontname="helv")
            y += 26
        if no == 1 or baslik_tekrari:
            yaz(sayfa, y, baslik)
            y += 13
        for satir in hareket_listesi:
            satir = list(satir)
            devam = ""
            if sar and len(satir[1]) > sar:
                kes = satir[1].rfind(" ", 0, sar)
                satir[1], devam = satir[1][:kes], satir[1][kes + 1:]
            yaz(sayfa, y, satir)
            y += 13
            if devam:
                sayfa.insert_text((sutun_x[1], y - 3.5), pdf_metni(devam), fontsize=8, fontname="helv")
                y += 9
        sayfa.insert_text((250, 820), f"Sayfa {no} / {len(sayfalar)}", fontsize=8, fontname="helv")
    doc.save(str(yol))
    doc.close()


def yaz_pdf_satir(yol: Path, satirlar: list[list[str]]) -> None:
    """Metin tabanlı PDF, her tablo satırı TEK metin satırı (dolu hücreler boşlukla birleşir; boş Borç/Alacak hücresi iz bırakmaz).
    Satır satır metin çıkaran PDF üreticilerinin çıktısı budur."""
    import pymupdf

    doc = pymupdf.open()
    sayfa = doc.new_page()
    y = 60
    for s in satirlar:
        sayfa.insert_text((30, y), pdf_metni("   ".join(x for x in s if x != "")), fontsize=8, fontname="helv")
        y += 13
    doc.save(str(yol))
    doc.close()


def govde(hareket: list[tuple[str, str, int]], sutunlar: str, stil: str, acilis: int = ACILIS, para: str = "TRY") -> tuple[list[str], list[list[str]]]:
    """Başlık satırı + veri satırları. `sutunlar`: tek | borc_alacak | ba | ba_bakiye | tek_bakiye | borc_alacak_bakiye | mutlak_bakiye"""
    bak = bakiyeler(acilis, hareket)
    baslik: list[str]
    satir: list[list[str]] = []
    for (tarih, ack, t), b in zip(hareket, bak, strict=True):
        if sutunlar == "tek":
            satir.append([tarih, ack, isaretli(t, stil), para])
        elif sutunlar == "tek_bakiye":
            satir.append([tarih, ack, isaretli(t, stil), sayi(b, stil), para])
        elif sutunlar in ("borc_alacak", "borc_alacak_bakiye"):
            # müşterinin hesap özeti: Borç = hesaptan ÇIKAN, Alacak = hesaba GİREN
            r = [tarih, ack, sayi(-t, stil) if t < 0 else "", sayi(t, stil) if t > 0 else ""]
            satir.append(r + ([sayi(b, stil)] if sutunlar.endswith("bakiye") else []) + [para])
        elif sutunlar == "borc_alacak_ters_bakiye":
            # bankanın defter görünümü: Borç = hesaba GİREN (bankanın müşteriye borcu azalır) -> ters ihracat
            satir.append([tarih, ack, sayi(t, stil) if t > 0 else "", sayi(-t, stil) if t < 0 else "", sayi(b, stil), para])
        elif sutunlar in ("ba", "ba_bakiye"):
            bayrak = "A" if t > 0 else "B"
            satir.append([tarih, ack, sayi(t, stil), bayrak] + ([sayi(b, stil)] if sutunlar == "ba_bakiye" else []) + [para])
        elif sutunlar == "mutlak_bakiye":   # tutar işaretsiz, yön yalnız bakiyeden çıkar
            satir.append([tarih, ack, sayi(t, stil), sayi(b, stil), para])
        else:
            raise ValueError(sutunlar)
    basliklar = {
        "tek": ["Tarih", "Açıklama", "Tutar", "Para Birimi"],
        "tek_bakiye": ["Tarih", "Açıklama", "Tutar", "Bakiye", "Para Birimi"],
        "borc_alacak": ["Tarih", "Açıklama", "Borç", "Alacak", "Para Birimi"],
        "borc_alacak_bakiye": ["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye", "Para Birimi"],
        "borc_alacak_ters_bakiye": ["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye", "Para Birimi"],
        "ba": ["Tarih", "Açıklama", "Tutar", "B/A", "Para Birimi"],
        "ba_bakiye": ["Tarih", "Açıklama", "Tutar", "B/A", "Bakiye", "Para Birimi"],
        "mutlak_bakiye": ["Tarih", "Açıklama", "Tutar", "Bakiye", "Para Birimi"],
    }
    baslik = basliklar[sutunlar]
    return baslik, satir


def alt_toplam(satir_sayisi: int, hareket: list[tuple[str, str, int]], sutunlar: str, stil: str) -> list[list[str]]:
    """Altbilgi: toplam satırı (okuyucu bunu hareket saymamalı)."""
    g, c = gercek(hareket)["giris"], gercek(hareket)["cikis"]
    if sutunlar.startswith("borc_alacak"):
        return [["", "TOPLAM", sayi(c, stil), sayi(g, stil)]]
    return [["", "TOPLAM", sayi(g - c, stil)]]


# ── dosya tanımları ──────────────────────────────────────────────────────────
# ad -> (biçim, kurucu) ; kurucu (hedef) -> (satırlar, gerçek, beklenen)
def _ekstre(sutunlar: str, stil: str = "tr", baslik: bool = False, altbilgi: bool = False, bos: int = 0, devir: bool = False):
    h = list(HAREKET)
    b, s = govde(h, sutunlar, stil)
    if devir:   # bankanın "Devir Bakiye" satırı: tutarı kendi bakiyesine eşit, hareket değil
        s = [["01.03.2026", "Devir Bakiye", *([sayi(ACILIS, stil)] * (2 if sutunlar in ("mutlak_bakiye", "tek_bakiye") else 0)), "TRY"], *s]
        assert sutunlar in ("mutlak_bakiye", "tek_bakiye")
    ek_bos: list[list[str]] = []
    if bos:   # tutarı boş satırlar: bakiye değişmez (bilgi satırı)
        tutar_sutunu = b.index("Tutar") if "Tutar" in b else b.index("Borç")
        son_bakiye = bakiyeler(ACILIS, h)[-1]
        for i in range(bos):
            r = [f"{20 + i}.03.2026", f"Bilgi satırı {i + 1}"] + [""] * (len(b) - 2)
            if "Bakiye" in b:
                r[b.index("Bakiye")] = sayi(son_bakiye, stil)
            r[b.index("Para Birimi")] = "TRY"
            assert r[tutar_sutunu] == ""
            ek_bos.append(r)
    satirlar = ([*baslik_blogu()] if baslik else []) + [b, *s, *ek_bos] + (alt_toplam(len(s), h, sutunlar, stil) if altbilgi else [])
    return satirlar, toplam(("TRY", h), bos_tutar=bos)


def _duzen(satirlar: list[list[str]], sag: bool, **kw: Any) -> dict[str, Any]:
    """`yaz_pdf_duzen` için sütun konumları: sütun sayısına göre. `sag`: tutar sütunları sağa hizalı, aralar geniş."""
    n = len(next(s for s in satirlar if s and s[0] == "Tarih"))
    if sag:
        x = {4: [30, 110, 380, 520], 5: [30, 110, 340, 430, 520], 6: [30, 110, 340, 430, 520, 545]}[n]
        return {"sutun_x": x, "sag": tuple(range(2, n - 1)), **kw}
    if n == 7:   # IBAN sütunu (26 karakter) açıklamayla borç sütunu arasında
        return {"sutun_x": [30, 80, 205, 330, 385, 440, 505], **kw}
    return {"sutun_x": [30, 95, 230, 300, 370, 440][:n], **kw}


YAZICILAR: dict[str, Callable[[Path, list[list[str]]], None]] = {
    "csv": yaz_csv, "xlsx": yaz_xlsx, "pdf": yaz_pdf, "pdf_satir": yaz_pdf_satir,
    # konumlu PDF'ler: sağa hizalı geniş aralıklı tutarlar; çok sayfa + yinelenen başlık; açıklaması ikinci satıra sarılan
    "pdf_sag": lambda y, s: yaz_pdf_duzen(y, s, **_duzen(s, True)),
    "pdf_konumlu": lambda y, s: yaz_pdf_duzen(y, s, **_duzen(s, False)),
    "pdf_sayfali": lambda y, s: yaz_pdf_duzen(y, s, **_duzen(s, False, sayfa_basina=3, baslik_tekrari=True)),
    "pdf_sarili": lambda y, s: yaz_pdf_duzen(y, s, **_duzen(s, False, sar=20)),
}


# Konumlu PDF'ler (16-19, 23-28): her hücre ayrı metin parçası. Sütun konumu okunmadan hiçbir satırı okunmazdı (hepsi beklerdi);
# artık aynı tablonun XLSX'i ne yapıyorsa o (okunur ya da soruyla bekler).
def kurucular() -> dict[str, tuple[str, Callable[[], tuple[list[list[str]], dict[str, Any], str]]]]:
    """ad -> (uzantı, kurucu). `beklenen`: okunur | bekler  (yön dosyanın kendisinden belirlenebilir mi)."""
    def k(sutunlar: str, beklenen: str, **kw: Any) -> Callable[[], tuple[list[list[str]], dict[str, Any], str]]:
        def yap() -> tuple[list[list[str]], dict[str, Any], str]:
            satirlar, g = _ekstre(sutunlar, **kw)
            return satirlar, g, beklenen
        return yap

    def cok_para() -> tuple[list[list[str]], dict[str, Any], str]:
        bt, st = govde(HAREKET, "borc_alacak_bakiye", "tr")
        _, su = govde(HAREKET_USD, "borc_alacak_bakiye", "tr", acilis=ACILIS_USD, para="USD")
        # iki hesap alt alta (TL hesabı, sonra USD hesabı): bakiye her hesabın kendi zinciri
        return [bt, *st, *su], toplam(("TRY", HAREKET), ("USD", HAREKET_USD)), "okunur"

    def cok_para_ic_ice() -> tuple[list[list[str]], dict[str, Any], str]:
        bt, st = govde(HAREKET, "borc_alacak_bakiye", "tr")
        _, su = govde(HAREKET_USD, "borc_alacak_bakiye", "tr", acilis=ACILIS_USD, para="USD")
        # iki hesabın satırları tarih sırasında iç içe: tek "Bakiye" sütununda iki ayrı para birimi zinciri
        hepsi = sorted([*st, *su], key=lambda r: (r[0][6:], r[0][3:5], r[0][:2]))
        return [bt, *hepsi], toplam(("TRY", HAREKET), ("USD", HAREKET_USD)), "okunur"

    def tarih_sirasi(satirlar: list[list[str]]) -> list[list[str]]:
        return sorted(satirlar, key=lambda r: (r[0][6:], r[0][3:5], r[0][:2]))   # kararlı: aynı günde dosyadaki sıra

    def cok_para_bloklu() -> tuple[list[list[str]], dict[str, Any], str]:
        """Hesap hesap alt alta; para birimi sütunu YOK, her bloğu bir başlık satırı adlandırır ("Para Birimi: USD", IBAN)."""
        bt, st = govde(HAREKET, "borc_alacak_bakiye", "tr")
        _, su = govde(HAREKET_USD, "borc_alacak_bakiye", "tr", acilis=ACILIS_USD, para="USD")
        kes = lambda r: r[:-1]  # noqa: E731
        return ([kes(bt), [f"Para Birimi: TRY   IBAN: {IBAN}"], *map(kes, st), [f"Para Birimi: USD   IBAN: {IBAN_USD}"], *map(kes, su)],
                toplam(("TRY", HAREKET), ("USD", HAREKET_USD)), "okunur")

    def cok_para_ic_ice_belirsiz() -> tuple[list[list[str]], dict[str, Any], str]:
        """Satırlar iç içe, tek Bakiye sütunu ve dosyada hangi satırın hangi para birimine ait olduğunu söyleyen HİÇBİR şey yok."""
        bt, st = govde(HAREKET, "borc_alacak_bakiye", "tr")
        _, su = govde(HAREKET_USD, "borc_alacak_bakiye", "tr", acilis=ACILIS_USD, para="USD")
        return [bt[:-1], *(r[:-1] for r in tarih_sirasi([*st, *su]))], toplam(("TRY", HAREKET), ("USD", HAREKET_USD)), "bekler"

    def iki_hesap_ayni_para() -> tuple[list[list[str]], dict[str, Any], str]:
        """İki TL hesabı, satırlar tarihe göre iç içe, IBAN sütunu; her hesabın kendi bakiye zinciri."""
        bt, sa = govde(HAREKET, "borc_alacak_bakiye", "tr")
        _, sb = govde(HAREKET_B, "borc_alacak_bakiye", "tr", acilis=ACILIS_B)
        ekle = lambda rows, iban: [[*r[:2], iban.replace(" ", ""), *r[2:]] for r in rows]  # noqa: E731
        return ([[*bt[:2], "IBAN", *bt[2:]], *tarih_sirasi([*ekle(sa, IBAN), *ekle(sb, IBAN_B)])],
                toplam(("TRY", HAREKET + HAREKET_B)), "okunur")

    def cok_para_devirli_isaretsiz() -> tuple[list[list[str]], dict[str, Any], str]:
        """Hesap hesap alt alta, işaretsiz tutar + yalnız bakiye; her hesabın "Devir Bakiye" satırı kendi zincirini başlatır."""
        bt, st = govde(HAREKET, "mutlak_bakiye", "tr")
        _, su = govde(HAREKET_USD, "mutlak_bakiye", "tr", acilis=ACILIS_USD, para="USD")
        devir = lambda ac, para: ["01.03.2026", "Devir Bakiye", sayi(ac), sayi(ac), para]  # noqa: E731
        return ([bt, devir(ACILIS, "TRY"), *st, devir(ACILIS_USD, "USD"), *su],
                toplam(("TRY", HAREKET), ("USD", HAREKET_USD)), "okunur")

    tablo: dict[str, tuple[str, Callable[[], tuple[list[list[str]], dict[str, Any], str]]]] = {
        "01_tek_isaretli_bakiyesiz": ("csv", k("tek", "bekler")),
        "02_tek_isaretli_bakiyeli": ("csv", k("tek_bakiye", "okunur")),
        "03_borc_alacak_bakiyesiz": ("csv", k("borc_alacak", "bekler")),
        "04_borc_alacak_bakiyeli_musteri_gozu": ("csv", k("borc_alacak_bakiye", "okunur")),
        "05_borc_alacak_bakiyeli_ters_ihracat": ("csv", k("borc_alacak_ters_bakiye", "bekler")),
        "06_tutar_ba_bayrakli_bakiyesiz": ("csv", k("ba", "bekler")),
        "07_tutar_ba_bayrakli_bakiyeli": ("csv", k("ba_bakiye", "okunur")),
        "08_isaretsiz_tutar_yalniz_bakiye_devirsiz": ("csv", k("mutlak_bakiye", "kismen")),
        "08b_isaretsiz_tutar_yalniz_bakiye_devirli": ("csv", k("mutlak_bakiye", "okunur", devir=True)),
        "09_binlik_nokta_ondalik_virgul": ("csv", k("tek_bakiye", "okunur", stil="tr")),
        "10_binlik_virgul_ondalik_nokta": ("csv", k("tek_bakiye", "okunur", stil="en")),
        "11_ust_bilgi_blogu_ve_alt_toplam": ("csv", k("borc_alacak_bakiye", "okunur", baslik=True, altbilgi=True)),
        "12_cok_para_birimli_hesap_hesap": ("csv", cok_para),
        "12b_cok_para_birimli_ic_ice": ("csv", cok_para_ic_ice),
        # Bakiye zinciri (hesap, para birimi) başına: dosyanın kendi sütunu ya da blok başlığı hangi satırın hangi hesaba ait olduğunu söylüyorsa
        "12c_cok_para_birimli_blok_basliklari": ("csv", cok_para_bloklu),
        "12d_cok_para_birimli_ic_ice_ayirt_edilemez": ("csv", cok_para_ic_ice_belirsiz),
        "12e_iki_hesap_ayni_para_iban_sutunlu": ("csv", iki_hesap_ayni_para),
        "12f_cok_para_birimli_devirli_isaretsiz_tutar": ("csv", cok_para_devirli_isaretsiz),
        "13_bos_tutarli_satirlar": ("csv", k("tek_bakiye", "okunur", bos=2)),
        "14_xlsx_borc_alacak_bakiyeli": ("xlsx", k("borc_alacak_bakiye", "okunur", baslik=True)),
        "15_xlsx_tek_isaretli_bakiyesiz": ("xlsx", k("tek", "bekler", baslik=True)),
        "16_pdf_borc_alacak_bakiyeli": ("pdf", k("borc_alacak_bakiye", "okunur", baslik=True)),
        "17_pdf_tek_isaretli_bakiyeli_devirsiz": ("pdf", k("tek_bakiye", "okunur", baslik=True)),
        "18_pdf_tek_isaretli_bakiyeli_devirli": ("pdf", k("tek_bakiye", "okunur", baslik=True, devir=True)),
        "19_pdf_borc_alacak_bakiyesiz": ("pdf", k("borc_alacak", "bekler", baslik=True)),
        # Konumlu PDF'ler, ikinci kuşak: bir PDF, aynı tablonun XLSX'iyle AYNI sonucu verir (test bunu karşılaştırır)
        "23_pdf_cok_sayfali_baslik_tekrari_toplamli": ("pdf_sayfali", k("borc_alacak_bakiye", "okunur", baslik=True, altbilgi=True)),
        "24_pdf_sag_hizali_genis_aralikli_tek_isaretli": ("pdf_sag", k("tek_bakiye", "okunur", baslik=True)),
        "25_pdf_aciklama_iki_satir_borc_alacak_bakiyeli": ("pdf_sarili", k("borc_alacak_bakiye", "okunur", baslik=True)),
        "26_pdf_sag_hizali_borc_alacak_bakiyesiz": ("pdf_sag", k("borc_alacak", "bekler", baslik=True)),
        "27_pdf_cok_sayfali_tek_isaretli_bakiyesiz": ("pdf_sayfali", k("tek", "bekler", baslik=True)),
        "28_pdf_sag_hizali_borc_alacak_ters_ihracat": ("pdf_sag", k("borc_alacak_ters_bakiye", "bekler", baslik=True)),
        "20_pdf_satir_borc_alacak_bakiyesiz": ("pdf_satir", k("borc_alacak", "bekler", baslik=True)),
        "21_pdf_satir_borc_alacak_bakiyeli": ("pdf_satir", k("borc_alacak_bakiye", "kismen", baslik=True)),
        "22_pdf_satir_tek_isaretli_bakiyeli": ("pdf_satir", k("tek_bakiye", "kismen", baslik=True)),
        # Metin yolu + "Devir Bakiye" satırı: CSV'deki (08b) gibi hareket sayılır değil, soruya da dönmez
        "29_pdf_satir_tek_isaretli_bakiyeli_devirli": ("pdf_satir", k("tek_bakiye", "okunur", baslik=True, devir=True)),
    }
    # Çok hesaplı / çok para birimli şekiller aynı tablonun XLSX'i ve konumlu PDF'i olarak da yazılır: üçü de AYNI sonucu vermeli.
    for ad in COK_HESAP:
        _, kur = tablo[ad]
        tablo[f"{ad}_xlsx"] = ("xlsx", kur)
        tablo[f"{ad}_pdf"] = ("pdf_konumlu", kur)
    return tablo


def _blok_dosyasi(bloklar: list[tuple[str, list[tuple[str, str, int]], int, str]], bakiye_bozuk: str = "") -> tuple[list[list[str]], dict[str, Any]]:
    """Hesap hesap alt alta, para birimi sütunu YOK; her bloğu tek hücreli bir başlık satırı adlandırır. bloklar: (başlık, hareket, açılış, para).
    `bakiye_bozuk`: o para biriminin bakiye sütunu hareketlerle ilgisiz rakamlarla yazılır (gerçek toplamlar yine hareket listesinden)."""
    satirlar: list[list[str]] = []
    for n, (baslik, hareket, acilis, para) in enumerate(bloklar):
        b, g = govde(hareket, "borc_alacak_bakiye", "tr", acilis=acilis, para=para)
        if para == bakiye_bozuk:
            i = b.index("Bakiye")
            for r, v in zip(g, (99_900, 12_300, 500, 7_700, 345, 8_100), strict=False):
                r[i] = sayi(v)
        if n == 0:
            satirlar.append(b[:-1])
        satirlar += [[baslik], *(r[:-1] for r in g)]
    return satirlar, toplam(*((para, h) for _, h, _, para in bloklar))


def kurucular_hesap_adi() -> dict[str, tuple[str, Callable[[], tuple[list[list[str]], dict[str, Any], str]]]]:
    """Para birimini Türkçe sözcükle adlandıran blok başlıkları ve çevresindeki sınır şekilleri. ad -> (uzantı, kurucu)."""
    def adli(basliklar: tuple[str, str, str], ucuncu: tuple[list[tuple[str, str, int]], int, str]) -> Callable[[], tuple[list[list[str]], dict[str, Any], str]]:
        def yap() -> tuple[list[list[str]], dict[str, Any], str]:
            satirlar, g = _blok_dosyasi([
                (basliklar[0], HAREKET, ACILIS, "TRY"), (basliklar[1], HAREKET_USD, ACILIS_USD, "USD"),
                (basliklar[2], ucuncu[0], ucuncu[1], ucuncu[2]),
            ])
            return satirlar, g, "okunur"
        return yap

    def bozuk() -> tuple[list[list[str]], dict[str, Any], str]:
        satirlar, g = _blok_dosyasi([("TL Hesabı", HAREKET, ACILIS, "TRY"), ("Dolar Hesabı", HAREKET_USD, ACILIS_USD, "USD")], bakiye_bozuk="USD")
        return satirlar, g, "bekler"

    def aciklamali() -> tuple[list[list[str]], dict[str, Any], str]:
        """Tek TL hesabı; açıklamalarda ve tek hücreli devam satırlarında para sözcükleri geçer: hiçbiri bir hesap başlığı değildir."""
        h = [("01.03.2026", "Dolar alımı", -450_000), ("02.03.2026", "Euro Hesabı'na virman", -200_000), ("03.03.2026", "Müşteri tahsilatı", 1_500_000),
             ("04.03.2026", "Avro bozdurma", 300_000), ("05.03.2026", "Sterlin alımı", -50_000)]
        b, g = govde(h, "borc_alacak_bakiye", "tr")
        return [b, ["TL Hesabı"], *g[:2], ["Dolar alımı"], ["Euro Hesabı'na virman"], *g[2:]], toplam(("TRY", h)), "okunur"

    out: dict[str, tuple[str, Callable[[], tuple[list[list[str]], dict[str, Any], str]]]] = {
        "30_hesap_adi_lira_dolar_euro": ("csv", adli(("Türk Lirası Hesabı", "Dolar Hesabı", "Euro Hesabı"), (HAREKET_EUR, ACILIS_EUR, "EUR"))),
        "30b_hesap_adi_tl_vadesiz_dolar_sterlin": ("csv", adli(("TL Hesabı", "Vadesiz Dolar Hesabı", "Sterlin Hesabı"), (HAREKET_GBP, ACILIS_GBP, "GBP"))),
        "30c_hesap_adi_tl_abd_dolari_avro": ("csv", adli(("TL Hesabı", "ABD Doları", "Avro Hesabı"), (HAREKET_EUR, ACILIS_EUR, "EUR"))),
        "33_hesap_adi_ikinci_hesabin_zinciri_bozuk": ("csv", bozuk),
        "35_hesap_adi_aciklamada_dolar_euro_tek_hesap": ("csv", aciklamali),
    }
    for ad in (*HESAP_ADI, *HESAP_ADI_BOZUK, *HESAP_ADI_ACIKLAMA):
        _, kur = out[ad]
        out[f"{ad}_xlsx"] = ("xlsx", kur)
    for ad in HESAP_ADI:
        out[f"{ad}_pdf"] = ("pdf_konumlu", out[ad][1])
    out.update(_metin_pdfleri())
    return out


def _metin_satirlari(bloklar: list[tuple[str, list[tuple[str, str, int]], int]], baslikli: bool, devirli: bool = True) -> list[list[str]]:
    """Satır satır metin PDF'i için tablo: [Tarih Açıklama Tutar Bakiye] + (başlık satırı +) her hesabın Devir Bakiye satırı ve hareketleri."""
    satirlar: list[list[str]] = [[BANKA], ["Hesap Hareketleri Ekstresi"], ["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for baslik, hareket, acilis in bloklar:
        if baslikli:
            satirlar.append([baslik])
        if devirli:
            satirlar.append(["01.03.2026", "Devir Bakiye", sayi(acilis), sayi(acilis)])
        for (tarih, ack, t), b in zip(hareket, bakiyeler(acilis, hareket), strict=True):
            satirlar.append([tarih, ack, isaretli(t), sayi(b)])
    return satirlar


def _metin_pdfleri() -> dict[str, tuple[str, Callable[[], tuple[list[list[str]], dict[str, Any], str]]]]:
    """Düz metin satırları olarak okunan (sütun yapısı olmayan) PDF'ler: iki hesap, her hesabın kendi Devir Bakiye satırı."""
    iki = [("TL Hesabı", HAREKET, ACILIS), ("Dolar Hesabı", HAREKET_USD, ACILIS_USD)]
    g2 = lambda: toplam(("TRY", HAREKET), ("USD", HAREKET_USD))  # noqa: E731

    def basliklarla() -> tuple[list[list[str]], dict[str, Any], str]:
        return _metin_satirlari(iki, True), g2(), "okunur"

    def uc_hesap() -> tuple[list[list[str]], dict[str, Any], str]:
        uc = [("Türk Lirası Hesabı", HAREKET, ACILIS), ("Dolar Hesabı", HAREKET_USD, ACILIS_USD), ("Euro Hesabı", HAREKET_EUR, ACILIS_EUR)]
        return _metin_satirlari(uc, True), toplam(("TRY", HAREKET), ("USD", HAREKET_USD), ("EUR", HAREKET_EUR)), "okunur"

    def basliksiz() -> tuple[list[list[str]], dict[str, Any], str]:
        return _metin_satirlari(iki, False), g2(), "bekler"

    def bozuk() -> tuple[list[list[str]], dict[str, Any], str]:
        satirlar = _metin_satirlari(iki, True)
        i = next(n for n, r in enumerate(satirlar) if r == ["Dolar Hesabı"])
        for r, v in zip(satirlar[i + 2:], (99_900, 12_300, 500, 7_700), strict=True):
            r[3] = sayi(v)
        return satirlar, g2(), "bekler"

    def aciklamali() -> tuple[list[list[str]], dict[str, Any], str]:
        """Tek hesap; açıklama ikinci satıra taşar ve o satır yalnız "Euro Hesabı'na virman" / "Dolar alımı" der: başlık değil, açıklamanın devamı."""
        h = [("01.03.2026", "Havale", -450_000), ("02.03.2026", "Virman", -200_000), ("03.03.2026", "Müşteri tahsilatı", 1_500_000),
             ("04.03.2026", "Bozdurma", 300_000), ("05.03.2026", "Alım", -50_000)]
        satirlar = _metin_satirlari([("TL Hesabı", h, ACILIS)], True)
        for ek, sira in (("Euro Hesabı'na virman", 6), ("Dolar alımı", 8)):
            satirlar.insert(sira, [ek])
        return satirlar, toplam(("TRY", h)), "okunur"

    return {
        "31_pdf_satir_iki_hesap_basliklari": ("pdf_satir", basliklarla),
        "31b_pdf_satir_uc_hesap_basliklari": ("pdf_satir", uc_hesap),
        "32_pdf_satir_iki_hesap_basliksiz": ("pdf_satir", basliksiz),
        "34_pdf_satir_ikinci_hesabin_zinciri_bozuk": ("pdf_satir", bozuk),
        "36_pdf_satir_aciklama_devami_dolar_euro_tek_hesap": ("pdf_satir", aciklamali),
    }


def uret(hedef: Path, hesap_adi: bool = False) -> dict[str, Any]:
    """`hesap_adi`: Türkçe sözcüklü hesap başlıklarının ve sınır şekillerinin dosyaları da (tests/test_hesap_adi_sozcukleri.py)."""
    hedef.mkdir(parents=True, exist_ok=True)
    truth: dict[str, Any] = {}
    for ad, (uzanti, kur) in {**kurucular(), **(kurucular_hesap_adi() if hesap_adi else {})}.items():
        satirlar, gercek_, beklenen = kur()
        yol = hedef / f"{ad}.{uzanti.split('_')[0]}"
        YAZICILAR[uzanti](yol, satirlar)
        truth[yol.name] = {**gercek_, "beklenen": beklenen}
    (hedef / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    return truth


if __name__ == "__main__":
    uret(Path(sys.argv[1]), hesap_adi=True)
    print("ok")
