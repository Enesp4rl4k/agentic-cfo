"""Eski Excel (.xls, BIFF8) fixture'larını üretir. Çalıştırmak için xlwt gerekir (ÇALIŞMA ZAMANI bağımlılığı DEĞİL):

    pip install xlwt==1.3.0 && python tests/fixtures/banka_dosya/uret.py

Üretilen dosyalar repoya konur; testler yalnız onları okur (xlrd ile, sheet_child içinde). Hepsi KURGUSAL, gerçek banka
dosyası değil.
"""
from __future__ import annotations

import io
import sys
from datetime import datetime
from pathlib import Path

import xlwt

KOK = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KOK))
from tests.banka_dosya_ornek import ACILIS, HAREKETLER, satirlar, xls_yaz


def sayisal() -> bytes:
    """Tarihler gerçek tarih hücresi, tutarlar gerçek sayı hücresi (metin değil); üstte ve altta açıklama satırları."""
    wb = xlwt.Workbook(encoding="utf-8")
    ws = wb.add_sheet("Hareketler")
    ws.write(0, 0, "Hesap Para Birimi: TRY")
    ws.write(1, 0, "Hesap Sahibi: ÖRNEK TİCARET LTD. ŞTİ.")
    for j, h in enumerate(["Tarih", "Açıklama", "Tutar", "Bakiye"]):
        ws.write(3, j, h)
    tarih = xlwt.easyxf(num_format_str="DD.MM.YYYY")
    bakiye = ACILIS
    for i, (d, a, t) in enumerate(HAREKETLER, start=4):
        bakiye += t
        ws.write(i, 0, datetime(d.year, d.month, d.day), tarih)
        ws.write(i, 1, a)
        ws.write(i, 2, float(t))
        ws.write(i, 3, float(bakiye))
    ws.write(4 + len(HAREKETLER) + 1, 0, "TOPLAM")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


if __name__ == "__main__":
    hedef = Path(__file__).resolve().parent
    (hedef / "banka_xls_ust_alt.xls").write_bytes(xls_yaz(satirlar("borc_alacak")))
    (hedef / "banka_xls_sayisal.xls").write_bytes(sayisal())
    print("ok")
