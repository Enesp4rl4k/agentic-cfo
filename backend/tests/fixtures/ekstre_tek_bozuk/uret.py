"""Tek bozuk satırlı eski Excel (.xls) fixture'larını üretir (xlwt gerekir, ÇALIŞMA ZAMANI bağımlılığı DEĞİL):

    pip install xlwt==1.3.0 && python tests/fixtures/ekstre_tek_bozuk/uret.py

Hepsi KURGUSAL. Üretilen dosyalar repoya konur; testler yalnız onları okur.
"""
from __future__ import annotations

import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KOK))
from tests.banka_dosya_ornek import xls_yaz
from tests.ekstre_tek_bozuk_ornek import TURLER, dosya_satirlari

if __name__ == "__main__":
    hedef = Path(__file__).resolve().parent
    (hedef / "temiz.xls").write_bytes(xls_yaz(dosya_satirlari("borc_alacak")))
    for tur in TURLER:
        (hedef / f"{tur}.xls").write_bytes(xls_yaz(dosya_satirlari("borc_alacak", tur)))
    print("ok")
