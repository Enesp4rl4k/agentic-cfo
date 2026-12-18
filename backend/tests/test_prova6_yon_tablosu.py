"""Pilot rehearsal 6, direction table: the small statements the rehearsal fed in keep behaving as it reported.

(inflow, outflow, rows waiting) are the rehearsal's hand totals; a file it reported as held must keep booking nothing,
and a correct one must not start asking (no new question from the carry-over rule). u3b / u14 are in
test_prova6_acilis_satiri.py.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_prova6_acilis_satiri import oku

YON = Path(__file__).parent / "fixtures" / "prova6" / "yon"
# file prefix -> (inflow kuruş, outflow kuruş, waiting rows); a held file books nothing, so its totals are 0
BEKLENEN = {
    "u1-": (1_955_500, 977_946, 0), "u2-": (0, 0, 5), "u3a-": (2_026_500, 1_013_453, 0), "u4-": (248_900, 248_900, 0),
    "u5-": (2_133_000, 1_066_713, 0), "u6-": (0, 0, 5), "u7-": (0, 0, 5), "u8-": (0, 0, 3), "u9-": (0, 0, 4),
    "u10-": (0, 0, 5), "u11-": (938_400, 821_335, 1), "u12-": (1_190_750, 428_670, 0), "u13-": (0, 0, 5),
    "u15-": (0, 0, 2), "u16-": (0, 0, 3), "u18-": (0, 0, 2), "u19-": (156_700, 156_700, 0),
}


@pytest.mark.parametrize("onek", sorted(BEKLENEN))
async def test_yon_tablosu_davranisi_degismedi(onek, tmp_path, monkeypatch):
    dosya = next(YON.glob(f"{onek}*.csv"))
    s = await oku(dosya.read_bytes(), tmp_path, monkeypatch)
    assert (s["giris"], s["cikis"], len(s["bekleyen"])) == BEKLENEN[onek], dosya.name
    assert not any("opening_or" in r for h in s["bekleyen"] for r in h.get("hold_reasons", [])), "no new carry-over question"
