"""Banka ekstresi biçimleri: KURGUSAL dosyaların üreteci (hiçbiri gerçek bir bankanın dosyası değildir).

Her dosya aynı dört hareketi taşır (şirket adları uydurma, tutarlar yuvarlak, elle kontrol edilir):

    açılış                                  1.000,00
    16.03.2026  Alfa Ltd tahsilat          +5.000,00   -> 6.000,00
    17.03.2026  Beta AS odeme              -1.250,50   -> 4.749,50
    18.03.2026  Gamma kira                   -750,00   -> 3.999,50
    19.03.2026  Delta havale               +2.000,25   -> 5.999,75   (kapanış)

Banka adı taşıyan dosyalar yalnız o bankanın bilinen DÜZEN ÖZELLİKLERİNİ (sütun adı, ayraç, işaret biçimi) taklit eder;
gerçek düzenleri doğrulanmadı (bkz. docs/pilot/ekstre-destek-matrisi.md). `python tests/banka_bicim_ornekleri.py`
dosyaları `tests/fixtures/banka_bicimleri/` altına yazar; `test_banka_bicimleri.py` diskle bu üretecin aynı olduğunu denetler.
"""
from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook

KLASOR = Path(__file__).resolve().parent / "fixtures" / "banka_bicimleri"
ACILIS = 100_000
HAREKETLER: list[tuple[str, int, str]] = [
    ("2026-03-16", 500_000, "Alfa Ltd tahsilat"),
    ("2026-03-17", -125_050, "Beta AS odeme"),
    ("2026-03-18", -75_000, "Gamma kira"),
    ("2026-03-19", 200_025, "Delta havale"),
]
BAKIYELER = [600_000, 474_950, 399_950, 599_975]
KAPANIS = 599_975
IBAN = "TR330006100519786457841326"
UST = "ORNEK TICARET LTD. STI."     # uydurma şirket


@dataclass
class Dosya:
    kimlik: str
    uzanti: str
    veri: bytes
    aciklama: str
    # beklenen: kabul = [(tarih, kuruş işaretli)], bekleyen sayısı, para birimi (None: dosyada yok), açılış/kapanış kuruş (None: kanıtlanmaz)
    kabul: list[tuple[str, int]] = field(default_factory=lambda: [(t, k) for t, k, _ in HAREKETLER])
    bekleyen: int = 0
    para: str | None = "TRY"
    acilis: int | None = ACILIS
    kapanis: int | None = KAPANIS
    taban: str | None = "TRY"       # kuruluşun taban para birimi (para dosyada yoksa varsayımın kaynağı)
    neden: str = ""                 # bekleyen satırlar için beklenen neden (alt dize)


def tr(k: int, binlik: bool = True) -> str:
    s = f"{abs(k) // 100:,}".replace(",", ".") if binlik else str(abs(k) // 100)
    return f"{'-' if k < 0 else ''}{s},{abs(k) % 100:02d}"


def en(k: int, binlik: bool = False) -> str:
    return f"{'-' if k < 0 else ''}{abs(k) // 100:,}.{abs(k) % 100:02d}" if binlik else f"{'-' if k < 0 else ''}{abs(k) // 100}.{abs(k) % 100:02d}"


def gg(t: str, ayrac: str = ".") -> str:
    y, a, g = t.split("-")
    return f"{g}{ayrac}{a}{ayrac}{y}"


def _csv(satirlar: list[list[str]], ayrac: str = ";", tirnak: bool = False) -> str:
    def h(x: str) -> str:
        if tirnak or ayrac in x or '"' in x or "\n" in x:
            return '"' + x.replace('"', '""') + '"'
        return x
    return "\r\n".join(ayrac.join(h(x) for x in s) for s in satirlar) + "\r\n"


def _ust(para: str = "TL", logo: bool = True) -> list[list[str]]:
    s = [["ORNEK BANKA A.S. - Internet Sube"], ["HESAP HAREKETLERI"]] if logo else []
    return [*s, [f"Hesap Sahibi: {UST}"], [f"IBAN: {IBAN}"], [f"Para Birimi: {para}"], ["Donem: 16.03.2026 - 19.03.2026"], []]


def _xlsx(satirlar: list[list[Any]], bicim: dict[tuple[int, int], str] | None = None, ad: str = "Hareketler") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = ad
    for r in satirlar:
        ws.append(r)
    for (i, j), f in (bicim or {}).items():
        ws.cell(row=i + 1, column=j + 1).number_format = f
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _toplamlar() -> tuple[int, int]:
    return sum(-k for _, k, _ in HAREKETLER if k < 0), sum(k for _, k, _ in HAREKETLER if k > 0)


def dosyalar() -> list[Dosya]:  # düz bir liste: her dosya kendi düzeniyle
    out: list[Dosya] = []
    cikis, giris = _toplamlar()

    # 1. Ziraat benzeri: cp1254, ayrı Borç/Alacak, logo + IBAN başlık bloğu, altbilgi toplamı
    s = [*_ust(), ["Tarih", "Valör", "Açıklama", "Borç", "Alacak", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), gg(t), a, tr(-k) if k < 0 else "", tr(k) if k > 0 else "", tr(b)])
    s.append(["TOPLAM", "", "", tr(cikis), tr(giris), ""])
    out.append(Dosya("ziraat_benzeri_cp1254_borc_alacak", "csv", _csv(s).encode("cp1254"), "cp1254, ayrı Borç/Alacak, Valör, logo+IBAN bloğu, toplam satırı"))

    # 2. İş Bankası benzeri: xlsx, gerçek tarih hücreleri, tek işaretli sayı hücresi, valör, altbilgi
    s2: list[list[Any]] = [[x[0] if x else None] for x in _ust()]
    s2.append(["İşlem Tarihi", "Valör", "Açıklama", "Tutar (TL)", "Bakiye (TL)"])
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        d = datetime.fromisoformat(t)
        s2.append([d, d, a, k / 100, b / 100])
    s2.append(["Toplam", None, None, (giris - cikis) / 100, None])
    n0 = len(_ust()) + 1
    fm = {(i, j): f for i in range(n0, n0 + 4) for j, f in ((0, "dd.mm.yyyy"), (1, "dd.mm.yyyy"), (3, "#,##0.00"), (4, "#,##0.00"))}
    out.append(Dosya("isbank_benzeri_xlsx_tek_isaretli", "xlsx", _xlsx(s2, fm), "xlsx, tarih ve tutar gerçek hücre, tek işaretli, valör, toplam"))

    # 3. Garanti benzeri: UTF-8 BOM, ';', tek işaretli, Türkçe sayı
    s = [["Tarih", "Açıklama", "Etiket", "Tutar", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a, "", tr(k), tr(b)])
    out.append(Dosya("garanti_benzeri_utf8bom_tek_isaretli", "csv", b"\xef\xbb\xbf" + _csv(_ust() + s).encode(), "UTF-8 BOM, tek işaretli, boş Etiket sütunu"))

    # 4. Akbank benzeri: xlsx, tarih Excel seri numarası (sayı hücresi, tarih biçimi yok), ayrı Saat sütunu
    seri = [(date.fromisoformat(t) - date(1899, 12, 30)).days for t, _, _ in HAREKETLER]
    s2 = [["Hesap Para Birimi: TL"], ["Tarih", "Saat", "Açıklama", "Tutar", "Bakiye"]]
    for n, ((_, k, a), b) in enumerate(zip(HAREKETLER, BAKIYELER, strict=True)):
        s2.append([seri[n], f"1{n}:30:00", a, k / 100, b / 100])
    out.append(Dosya("akbank_benzeri_xlsx_excel_seri_saat", "xlsx", _xlsx(s2), "xlsx, Excel seri tarih, ayrı Saat sütunu"))

    # 5. Yapı Kredi benzeri: ',' ayraç, tüm alanlar tırnaklı, Türkçe sayı virgüllü olduğundan tırnak şart
    s = [["İşlem Tarihi", "Açıklama", "İşlem Tutarı", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a, tr(k), tr(b)])
    out.append(Dosya("yapikredi_benzeri_virgul_ayracli", "csv", _csv(_ust(logo=False)[:0] + s, ",", True).encode("utf-8"), "',' ayraç, hepsi tırnaklı, tek işaretli"))

    # 6. QNB benzeri: TAB, mutlak tutar + B/A bayrağı, bakiye
    s = [["Tarih", "Açıklama", "Tutar", "B/A", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a, tr(abs(k)), "B" if k < 0 else "A", tr(b)])
    out.append(Dosya("qnb_benzeri_sekme_ba_bayragi", "csv", _csv(_ust() + s, "\t").encode("cp1254"), "TAB, mutlak tutar + B/A bayrağı (B=borç=çıkış; bakiye zinciri doğrular)"))
    ters = [[*r[:3], {"A": "B", "B": "A"}.get(r[3], r[3]), *r[4:]] if len(r) == 5 else r for r in [*_ust(), *s]]
    out.append(Dosya("qnb_benzeri_ba_bayragi_ters", "csv", _csv(ters, "\t").encode("cp1254"), "B/A anlamı bakiyeye ters: tahmin edilmez, dosya tek soruyla bekler",
                     kabul=[], bekleyen=4, acilis=None, kapanis=None, neden="balance_contradicts"))

    # 7. Nokta ondalıklı, ',' ayraçlı, işaretli, binlik yok
    s = [["Date", "Description", "Amount", "Balance"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([t, a, en(k), en(b)])
    out.append(Dosya("nokta_ondalik_isaretli_iso_tarih", "csv", _csv([["Currency: TRY"], *s], ",").encode(), "ondalık nokta, ISO tarih, İngilizce başlık"))
    # 8. Nokta ondalık + virgüllü binlik (tırnaklı)
    s = [["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a, en(k, True), en(b, True)])
    out.append(Dosya("nokta_ondalik_virgullu_binlik", "csv", _csv([["Para Birimi: TRY"], *s], ",", True).encode(), "1,250.50 biçimi (virgül binlik, nokta ondalık)"))

    # 9. gg/aa/yyyy, gün 13'ten büyük olanlar gün/ay sırasını kanıtlar
    s = [["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t, "/"), a, tr(k), tr(b)])
    out.append(Dosya("tarih_gg_aa_yyyy_egik_cizgi", "csv", _csv(_ust() + s).encode("utf-8"), "gg/aa/yyyy, kanıtlı gün-önce"))

    # 10. çok satırlı açıklama (tırnak içinde satır sonu), csv ve xlsx
    s = [["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), f"{a}\nFT26076-REF{abs(k)}\nHavale/EFT", tr(-k) if k < 0 else "", tr(k) if k > 0 else "", tr(b)])
    out.append(Dosya("cok_satirli_aciklama_csv", "csv", _csv(_ust() + s).encode("utf-8"), "tırnak içinde satır sonu olan açıklama"))
    s2 = [["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s2.append([gg(t), f"{a}\nFT26076-REF{abs(k)}", k / 100, b / 100])
    out.append(Dosya("cok_satirli_aciklama_xlsx", "xlsx", _xlsx(s2), "hücre içinde satır sonu olan açıklama (xlsx)"))

    # 11. ISO-8859-9, ';', tek işaretli, Türkçe harfli açıklama
    s = [["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a.replace("Alfa", "ÖĞÜŞİ"), tr(k), tr(b)])
    out.append(Dosya("kodlama_iso_8859_9", "csv", _csv(_ust() + s).encode("iso-8859-9"), "ISO-8859-9, Türkçe harfler"))

    # 12. USD hesabı: para birimi başlık bloğunda; kuruluş tabanı TRY ama dosya USD diyor
    s = [["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a, tr(k), tr(b)])
    out.append(Dosya("doviz_hesabi_usd_baslik_blogunda", "csv", _csv(_ust("USD") + s).encode("utf-8"), "USD hesap, para birimi yalnız başlık bloğunda", para="USD"))
    out.append(Dosya("doviz_hesabi_eur_xlsx", "xlsx", _xlsx([["Hesap Para Birimi: EUR"], [f"IBAN: {IBAN}"], *s]), "EUR hesap, xlsx", para="EUR"))


    # 12c. USD hesabı + 'TL Karşılığı' sütunu: iki para birimi kanıtı, biri hesabın biri çevrimin: tahmin edilmez, satırlar bekler
    s = [["Hesap Para Birimi: USD"], ["Tarih", "Açıklama", "Tutar (USD)", "Kur", "TL Karşılığı", "Bakiye (USD)"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a, tr(k), "32,10", tr(k * 3210 // 100), tr(b)])
    out.append(Dosya("doviz_hesabi_tl_karsiligi_sutunu", "csv", _csv(s).encode("utf-8"), "USD hesap + Kur + TL Karşılığı: para birimi tek anlamlı değil, satırlar bekler",
                     kabul=[], bekleyen=4, para="USD", acilis=None, kapanis=None, neden="currency_unreadable"))

    s = [["Tarih", "Açıklama", "Tutar", "Bakiye"]] + [[gg(t), a, tr(k), tr(b)] for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True)]
    # 13. para birimi dosyada yok: taban yoksa uydurulmaz
    out.append(Dosya("para_birimi_hic_yok", "csv", _csv([[UST], *s]).encode("utf-8"), "para birimi yok, kuruluş tabanı da yok", kabul=[], bekleyen=4, para=None, taban=None, acilis=None, kapanis=None, neden="currency_unknown"))
    out.append(Dosya("para_birimi_yok_taban_try_varsayim", "csv", _csv([[UST], *s]).encode("utf-8"), "para birimi dosyada yok, kuruluş tabanı TRY: kabul, 'varsayım' diye işaretli", para=None, taban="TRY"))

    # 14. boş ekstre: başlık + devreden bakiye, hareket yok
    out.append(Dosya("bos_ekstre_hareket_yok", "csv", _csv([*_ust(), ["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"]]).encode("utf-8"), "hareket yok", kabul=[], acilis=None, kapanis=None))

    # 15. yeniden eskiye sıra, bakiyeli
    s = [["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for (t, k, a), b in reversed(list(zip(HAREKETLER, BAKIYELER, strict=True))):
        s.append([gg(t), a, tr(k), tr(b)])
    out.append(Dosya("yeniden_eskiye_sira_bakiyeli", "csv", _csv(_ust() + s).encode("utf-8"), "en yeni satır üstte, bakiyeli"))


    # 15b. yeniden eskiye, xlsx, Borç/Alacak sayı hücreleri (0 olan boş yerine yazılı), başlık bloğunda IBAN
    s2 = [[x[0] if x else None] for x in _ust()] + [["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"]]
    for (t, k, a), b in reversed(list(zip(HAREKETLER, BAKIYELER, strict=True))):
        s2.append([gg(t), a, (-k / 100) if k < 0 else 0, (k / 100) if k > 0 else 0, b / 100])
    out.append(Dosya("yeniden_eskiye_borc_alacak_xlsx_sayi", "xlsx", _xlsx(s2), "xlsx, en yeni üstte, Borç/Alacak sayı hücresi, boş yerine 0"))

    # 12b. USD hesabı, nokta ondalıklı ve virgüllü binlikli sayılar, para birimi başlık bloğunda
    s = [["Date", "Description", "Amount", "Balance"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t, "/"), a, en(k, True), en(b, True)])
    out.append(Dosya("doviz_hesabi_usd_nokta_ondalik", "csv", _csv([["Account Currency: USD"], [f"IBAN: {IBAN}"], *s], ",", True).encode("utf-8"), "USD hesap, 1,250.50 biçimi, gg/aa/yyyy", para="USD"))

    # 16. altbilgi çeşitleri
    s = [["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"]]
    for (t, k, a), b in zip(HAREKETLER, BAKIYELER, strict=True):
        s.append([gg(t), a, tr(-k) if k < 0 else "", tr(k) if k > 0 else "", tr(b)])
    s += [[], ["", "Toplam Borç", tr(cikis), "", ""], ["", "Toplam Alacak", "", tr(giris), ""], ["Genel Toplam", "", tr(cikis), tr(giris), ""],
          ["Kapanış Bakiyesi", "", "", "", tr(KAPANIS)], ["Sayfa 1 / 1"], ["Bu belge bilgi amaçlıdır."]]
    out.append(Dosya("altbilgi_toplam_ve_kapanis", "csv", _csv(_ust() + s).encode("utf-8"), "Toplam Borç/Alacak, Genel Toplam, Kapanış Bakiyesi, sayfa no"))

    # 17. başlık adı değişkeleri (tek işaretli)
    for i, (tarih_b, acik_b, tutar_b, bak_b) in enumerate([
        ("Tarih/Saat", "İşlem Açıklaması", "İşlem Tutarı (TL)", "Bakiye (TL)"),
        ("İşlem Tarihi", "Hareket Açıklaması", "Hareket Tutarı", "Kalan Bakiye"),
        ("TARİH", "AÇIKLAMA", "TUTAR", "BAKİYE"),
        ("Tarih", "Açıklama / Detay", "Tutar TL", "Bakiye TL"),
        ("İşlem Tarihi", "Detay", "Tutar", "Bakiye"),
    ]):
        s = [[tarih_b, "Dekont No", acik_b, tutar_b, bak_b]]
        for n, ((t, k, a), b) in enumerate(zip(HAREKETLER, BAKIYELER, strict=True)):
            s.append([gg(t) + (" 10:15:00" if i == 0 else ""), f"D{n:04d}", a, tr(k), tr(b)])
        out.append(Dosya(f"baslik_adi_degiskesi_{i + 1}", "csv", _csv(_ust() + s).encode("utf-8"), f"başlıklar: {tarih_b} / {acik_b} / {tutar_b} / {bak_b}"))

    # 18. satır içinde okunamayan tutar: yalnız o satır bekler
    s = [["Tarih", "Açıklama", "Tutar", "Bakiye"]]
    for n, ((t, k, a), b) in enumerate(zip(HAREKETLER, BAKIYELER, strict=True)):
        s.append([gg(t), a, "1.2x0,50" if n == 1 else tr(k), tr(b)])
    out.append(Dosya("okunamayan_tutar_satiri", "csv", _csv(_ust() + s).encode("utf-8"), "tek işaretli sütunda bir tutar okunamaz: işaret kuralı kanıtlanamaz, dosya bekler (küçük dosya)",
                     kabul=[], bekleyen=4, kapanis=None, acilis=None, neden="direction_file_unknown"))


    # 18b. Borç/Alacak sütunlarında bir hücre okunamaz: yalnız o satır bekler (yön sütunun adından gelir), kalanlar kabul
    s = [["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"]]
    for n, ((t, k, a), b) in enumerate(zip(HAREKETLER, BAKIYELER, strict=True)):
        borc = "1.2x0,50" if n == 1 else (tr(-k) if k < 0 else "")
        s.append([gg(t), a, borc, tr(k) if k > 0 else "", tr(b)])
    out.append(Dosya("okunamayan_borc_hucresi", "csv", _csv(_ust() + s).encode("utf-8"), "Borç/Alacak: bir hücre okunamaz; 4 satırlık dosyada zincir kanıtlanamaz, dosya bekler (büyük dosya: bkz. test_ekstre_tek_bozuk_satir)",
                     kabul=[], bekleyen=4, kapanis=None, acilis=None, neden="direction_file_unknown"))

    # 21. MT940 (SWIFT müşteri ekstresi): TRY, çok satırlı :86:, ve USD hesabı
    def mt940(para: str, ac: int, hareket: list[tuple[str, int, str]], kap: int) -> str:
        satir = [":20:STMT0001", f":25:{IBAN}", ":28C:00001/001", f":60F:C260316{para}{ac // 100},{ac % 100:02d}"]
        for t, k, a in hareket:
            yy = t[2:4] + t[5:7] + t[8:10]
            satir += [f":61:{yy}{yy[2:]}{'C' if k > 0 else 'D'}{abs(k) // 100},{abs(k) % 100:02d}NTRFNONREF//BNK{abs(k)}", f":86:{a}", "FT26076 Havale/EFT"]
        satir += [f":62F:C260319{para}{kap // 100},{kap % 100:02d}", "-"]
        return "\r\n".join(satir) + "\r\n"
    out.append(Dosya("mt940_try_cok_satirli_86", "sta", mt940("TRY", ACILIS, HAREKETLER, KAPANIS).encode("utf-8"), "MT940, TRY, :86: iki satır"))
    out.append(Dosya("mt940_usd_hesabi", "sta", mt940("USD", ACILIS, HAREKETLER, KAPANIS).encode("utf-8"), "MT940, USD hesabı: para birimi :60F:'den", para="USD"))
    yanlis = mt940("TRY", ACILIS, HAREKETLER, KAPANIS + 1)
    out.append(Dosya("mt940_kapanis_tutmuyor", "sta", yanlis.encode("utf-8"), "MT940: açılış + hareketler != :62F: kapanış (1 kuruş): kapanış doğrulanmaz, söylenir", kapanis=None))

    # 19. gün/ay sırası kanıtlanamayan eğik çizgili tarih (hepsi 1-12)
    h2 = [("2026-03-02", 500_000, "Alfa Ltd tahsilat"), ("2026-03-04", -125_050, "Beta AS odeme")]
    s = [["Tarih", "Açıklama", "Tutar"]] + [[f"{t[8:]}/{t[5:7]}/{t[:4]}", a, tr(k)] for t, k, a in h2]
    out.append(Dosya("tarih_gun_ay_belirsiz", "csv", _csv([["Para Birimi: TRY"], *s]).encode("utf-8"), "02/03/2026: gün/ay kanıtsız, satırlar bekler",
                     kabul=[], bekleyen=2, acilis=None, kapanis=None, neden="date_ambiguous"))

    # 20. Logo/Mikro tarzı muhasebe (e-Defter benzeri) CSV: hesap kodu 102, Borç/Alacak, B/A'lı bakiye, genel toplam
    s = [["Tarih", "Fiş No", "Hesap Kodu", "Hesap Adı", "Açıklama", "Borç", "Alacak", "Bakiye"]]
    for n, ((t, k, a), b) in enumerate(zip(HAREKETLER, BAKIYELER, strict=True)):
        s.append([gg(t), f"M{n:05d}", "102.01.001", "BANKALAR - ORNEK BANKA TL", a, tr(k) if k > 0 else "", tr(-k) if k < 0 else "", tr(b) + " B"])
    s.append(["", "", "", "", "GENEL TOPLAM", tr(giris), tr(cikis), ""])
    out.append(Dosya("muhasebe_muavin_102_borc_alacak", "csv", _csv(s).encode("cp1254"), "muavin dökümü: 102 Bankalar, Borç = giriş, bakiye 'B' ekli", acilis=None, kapanis=None))
    return out


def manifest(d: list[Dosya]) -> str:
    return json.dumps({x.kimlik: {"dosya": f"{x.kimlik}.{x.uzanti}", "aciklama": x.aciklama} for x in d}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def yaz() -> None:
    KLASOR.mkdir(parents=True, exist_ok=True)
    d = dosyalar()
    for x in d:
        (KLASOR / f"{x.kimlik}.{x.uzanti}").write_bytes(x.veri)
    (KLASOR / "manifest.json").write_text(manifest(d), encoding="utf-8")


if __name__ == "__main__":
    yaz()
