"""Writes the two-account text PDF the bulk-currency journey uploads, with the repo's own fixture generator.

Usage: python e2e/support/pdf_statement.py <out.pdf>

Two accounts of one bank statement, each under an IBAN title that names no currency, each with its own balance chain. It is the
generator `backend/tests/fixtures/ekstre_sekil_sinamasi/uret.py` and the same file shape the backend test
(`backend/tests/test_toplu_para_birimi_ucdan_uca.py`) uploads, so the browser and the API test read one file. Needs PyMuPDF, which the
backend requirements already install.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

URET = Path(__file__).resolve().parents[3] / "backend" / "tests" / "fixtures" / "ekstre_sekil_sinamasi" / "uret.py"
IBAN_1 = "IBAN: TR330006100519786457841326"
IBAN_2 = "IBAN: TR320010009999901234567890"


def main(out: Path) -> None:
    spec = importlib.util.spec_from_file_location("ekstre_sekil_uret_e2e", URET)
    assert spec and spec.loader
    uret = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(uret)
    satirlar = uret._metin_satirlari([(IBAN_1, uret.HAREKET, uret.ACILIS), (IBAN_2, uret.HAREKET_USD, uret.ACILIS_USD)], True)
    out.parent.mkdir(parents=True, exist_ok=True)
    uret.yaz_pdf_satir(out, satirlar)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
