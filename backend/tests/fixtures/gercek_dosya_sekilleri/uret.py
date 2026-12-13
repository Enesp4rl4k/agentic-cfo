"""Bu klasördeki sentetik dosyaları üretir (`python uret.py`). Şirketler, kişiler ve IBAN'lar KURGUDUR.

Her dosyanın hangi herkese açık kaynağa dayandığı ve neyin doğrulandığı README.md'dedir; kaynağı olmayan düzen
"varsayım" diye etiketlidir ve gerçek bir aracın dosyası diye sunulmaz.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF: yalnız bu üreteçte, metin PDF'i yazmak için
from openpyxl import Workbook

KLASOR = Path(__file__).resolve().parent
IBAN = "TR33 0006 1005 1978 6457 8413 26"   # kurgusal
HAREKET = [  # (tarih, saat, açıklama, tutar (+giriş / -çıkış), dekont)
    (datetime(2026, 11, 3, 14, 32), "HAVALE GELEN Kurgu Yazilim Ltd", 1250.00, "D001"),
    (datetime(2026, 11, 4, 9, 5), "KIRA ODEMESI Ornek Gayrimenkul", -7500.00, "D002"),
    (datetime(2026, 11, 5, 16, 40), "POS TAHSILAT", 3480.50, "D003"),
]
ACILIS = 10000.00


def tr(n: float) -> str:
    s = f"{abs(n):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def bakiyeler() -> list[float]:
    b, out = ACILIS, []
    for _tarih, _ac, t, _no in HAREKET:
        b += t
        out.append(b)
    return out


def yaz_csv(ad: str, satirlar: list[str], kodlama: str = "cp1254") -> None:
    (KLASOR / ad).write_bytes(("\r\n".join(satirlar) + "\r\n").encode(kodlama))


def ust_blok() -> list[list[object]]:
    return [["ÖRNEK TEST TİCARET A.Ş. (KURGU)"], ["Hesap Hareketleri"], ["IBAN", IBAN],
            ["Dönem", "01.11.2026 - 30.11.2026"], []]


def banka_xlsx_ust_blok_toplam() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Hesap Hareketleri"
    for r in ust_blok():
        ws.append(r)
    ws.merge_cells("A1:F1")
    ws.append(["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"])
    b = ACILIS
    for (d, ac, t, _), bk in zip(HAREKET, bakiyeler(), strict=True):
        b = bk
        ws.append([d, ac, abs(t) if t < 0 else None, t if t > 0 else None, bk])
        ws.cell(ws.max_row, 1).number_format = "dd.mm.yyyy hh:mm"
    ws.append(["TOPLAM", None, 7500.00, 4730.50, None])
    ws.append(["Kapanış Bakiyesi", None, None, None, b])
    wb.save(KLASOR / "banka_xlsx_ust_blok_toplam.xlsx")


def banka_xlsx_kaymis_cok_satirli() -> None:
    """Tablo B4'ten başlar, başlıkta bölünmez boşluk, açıklamada satır sonu, altta GİRİŞ/ÇIKIŞ toplam satırları."""
    wb = Workbook()
    ws = wb.active
    ws.append([])
    ws.append([None, "ÖRNEK TEST TİCARET A.Ş. (KURGU)"])
    ws.append([])
    ws.append([None, "Tarih\u00a0", "Açıklama\u00a0", "Borç", "Alacak", "Bakiye"])
    for (d, ac, t, _), bk in zip(HAREKET, bakiyeler(), strict=True):
        ws.append([None, d.strftime("%d.%m.%Y"), ac + "\nREF: " + d.strftime("%H%M"), abs(t) if t < 0 else None,
                   t if t > 0 else None, bk])
    ws.append([None, "TOPLAM GİRİŞ", None, None, 4730.50, None])
    ws.append([None, "TOPLAM ÇIKIŞ", None, 7500.00, None, None])
    wb.save(KLASOR / "banka_xlsx_kaymis_cok_satirli.xlsx")


def banka_xlsx_iki_satirli_baslik() -> None:
    wb = Workbook()
    ws = wb.active
    for r in ust_blok():
        ws.append(r)
    ws.append(["Tarih", "Açıklama", "Tutar", None, "Bakiye"])
    ws.append([None, None, "Borç", "Alacak", None])
    ws.merge_cells(start_row=6, start_column=3, end_row=6, end_column=4)
    for (d, ac, t, _), bk in zip(HAREKET, bakiyeler(), strict=True):
        ws.append([d.strftime("%d.%m.%Y"), ac, abs(t) if t < 0 else None, t if t > 0 else None, bk])
    wb.save(KLASOR / "banka_xlsx_iki_satirli_baslik.xlsx")


def banka_xlsx_metin_hucreler() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["Tarih", "Açıklama", "Tutar", "Bakiye"])
    for (d, ac, t, _), bk in zip(HAREKET, bakiyeler(), strict=True):
        ws.append([d.strftime("%d.%m.%Y"), ac, ("-" if t < 0 else "") + tr(t), tr(bk)])
    wb.save(KLASOR / "banka_xlsx_metin_hucreler.xlsx")


def banka_csv_cp1254_sonda_eksi() -> None:
    sat = ["ÖRNEK TEST TİCARET A.Ş. (KURGU) - HESAP EKSTRESİ", f"IBAN;{IBAN}", "Dönem;01.11.2026 - 30.11.2026",
           "Hesap Para Birimi;TL", "", "İşlem Tarihi;Dekont No;Açıklama;Tutar;Bakiye"]
    for (d, ac, t, no), bk in zip(HAREKET, bakiyeler(), strict=True):
        sat.append(f"{d:%d.%m.%Y %H:%M};{no};{ac};{tr(t)}{'-' if t < 0 else ''};{tr(bk)}")
    yaz_csv("banka_csv_cp1254_sonda_eksi.csv", sat)


def banka_html_xls() -> None:
    govde = "".join(f"<tr><td>{d:%d.%m.%Y}</td><td>{ac}</td><td>{tr(t)}</td></tr>" for d, ac, t, _ in HAREKET)
    (KLASOR / "banka_html_xls.xls").write_text(
        f"<html><body><table><tr><th>Tarih</th><th>Açıklama</th><th>Tutar</th></tr>{govde}</table></body></html>",
        encoding="utf-8")


def banka_pdf_metin(ad: str = "banka_pdf_metin.pdf", banka: str = "ENPARA.COM") -> None:
    doc = fitz.open()
    sayfa = doc.new_page()
    satirlar = [f"{banka} - HESAP HAREKETLERI (KURGU)", f"IBAN: {IBAN}", "Hesap No: 12345678", "",
                "Tarih  Aciklama  Tutar  Bakiye"]
    for (d, ac, t, _), bk in zip(HAREKET, bakiyeler(), strict=True):
        satirlar.append(f"{d:%d.%m.%Y} {ac} {'-' if t < 0 else ''}{tr(t)} {tr(bk)}")
    for i, s in enumerate(satirlar):
        sayfa.insert_text((40, 60 + 16 * i), s, fontname="helv", fontsize=10)
    doc.set_metadata({})
    doc.save(KLASOR / ad, deflate=False, no_new_id=True)


def luca_fatura_aktarim() -> None:
    yaz_csv("luca_fatura_aktarim_sablonu.csv", [
        "TARIH,FT.NO,AÇIKLAMA,TOPLAM,MATRAH8,KDV8,MATRAH18,KDV18",
        "03.11.2026,A001,Kurgu Yazilim Hizmeti,1180.00,0,0,1000.00,180.00",
        "05.11.2026,A002,Ornek Gida Satisi,1080.00,1000.00,80.00,0,0"])


def luca_fis_aktarim() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["Fiş No", "Fiş Tarihi", "Hesap Kodu", "Açıklama", "Borç", "Alacak"])
    ws.append([1, datetime(2026, 11, 3), "102.01", "Havale gelen", 1250.0, 0])
    ws.append([1, datetime(2026, 11, 3), "120.01", "Havale gelen", 0, 1250.0])
    ws.append([2, datetime(2026, 11, 4), "770.01", "Kira", 7500.0, 0])
    ws.append([2, datetime(2026, 11, 4), "102.01", "Kira", 0, 7500.0])
    wb.save(KLASOR / "luca_fis_aktarim.xlsx")


def mizan_ust_baslik_toplam() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["ÖRNEK TEST TİCARET A.Ş. (KURGU)"])
    ws.append(["01.01.2026 - 30.11.2026 MİZAN"])
    ws.append([])
    ws.append(["Hesap Kodu", "Hesap Adı", "Borç", "Alacak", "Borç Bakiye", "Alacak Bakiye"])
    ws.append(["100", "KASA", 5000.0, 2000.0, 3000.0, 0])
    ws.append(["102", "BANKALAR", 90000.0, 50000.0, 40000.0, 0])
    ws.append(["320", "SATICILAR", 10000.0, 30000.0, 0, 20000.0])
    ws.append(["600", "YURT İÇİ SATIŞLAR", 0, 23000.0, 0, 23000.0])
    ws.append(["TOPLAM", None, 105000.0, 105000.0, 43000.0, 43000.0])
    wb.save(KLASOR / "luca_mizan_ust_baslik_toplam.xlsx")


def muavin_ve_cari() -> None:
    yaz_csv("muavin_borc_alacak_bakiye.csv", [
        "Hesap Kodu;Hesap Adı;Tarih;Fiş No;Fiş Türü;Açıklama;Borç;Alacak;Bakiye",
        "102.01;ÖRNEK BANKA;03.11.2026;1;Mahsup;Havale gelen;1.250,00;0,00;11.250,00",
        "102.01;ÖRNEK BANKA;04.11.2026;2;Mahsup;Kira;0,00;7.500,00;3.750,00",
        "102.01;ÖRNEK BANKA;05.11.2026;3;Tahsil;POS tahsilat;3.480,50;0,00;7.230,50",
        "102.01;ÖRNEK BANKA;06.11.2026;4;Tediye;Kargo;0,00;120,50;7.110,00"])
    yaz_csv("cari_ekstre_borc_alacak_bakiye.csv", [
        "Tarih;Belge No;Açıklama;Borç;Alacak;Bakiye",
        "03.11.2026;FT-001;Satış faturası;1.180,00;0,00;1.180,00",
        "10.11.2026;TH-001;Tahsilat;0,00;1.180,00;0,00"])
    yaz_csv("gider_listesi_tutar_isaretsiz.csv", [
        "Tarih;Açıklama;Tutar;Tedarikçi;Kategori",
        "03.11.2026;Ofis kırtasiye;450,00;Kurgu Kırtasiye;Ofis",
        "04.11.2026;Kargo;120,50;Ornek Kargo;Lojistik"])


def satis_faturalari_listesi() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["Fatura No", "Fatura Tarihi", "Cari Ünvan", "Matrah", "KDV", "Genel Toplam", "Para Birimi", "Vade Tarihi"])
    ws.append(["A001", datetime(2026, 11, 3), "Kurgu Müşteri Ltd.", 1000.0, 180.0, 1180.0, "TRY", datetime(2026, 12, 3)])
    ws.append(["A002", datetime(2026, 11, 5), "Örnek Müşteri A.Ş.", 1000.0, 80.0, 1080.0, "TRY", datetime(2026, 12, 5)])
    wb.save(KLASOR / "satis_faturalari_listesi.xlsx")


if __name__ == "__main__":
    banka_pdf_metin("banka_pdf_bilinmeyen_banka.pdf", "KURGU KATILIM BANKASI")
    for f in (banka_xlsx_ust_blok_toplam, banka_xlsx_kaymis_cok_satirli, banka_xlsx_iki_satirli_baslik, banka_xlsx_metin_hucreler,
              banka_csv_cp1254_sonda_eksi, banka_html_xls, banka_pdf_metin, luca_fatura_aktarim, luca_fis_aktarim,
              mizan_ust_baslik_toplam, muavin_ve_cari, satis_faturalari_listesi):
        f()
