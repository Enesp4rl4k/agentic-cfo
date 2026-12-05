"""Örnek şirket ekstrelerini üretir (CLI). Mantık `app/services/demo_ornek_ekstre.py` içindedir.

Kullanım (backend dizininden):
    python scripts/ornek_ekstre_uret.py                      # ../demo/ornek_sirket/ içine yazar (sabit tarihli örnek)
    python scripts/ornek_ekstre_uret.py --bitis 2027-02-28   # farklı dönem sonu
    python scripts/ornek_ekstre_uret.py --cikti /tmp/x       # başka klasöre
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.demo_ornek_ekstre import VARSAYILAN_BITIS, VARSAYILAN_KLASOR, yaz


def main() -> int:
    ap = argparse.ArgumentParser(description="Örnek şirket ekstreleri (deterministik)")
    ap.add_argument("--bitis", type=date.fromisoformat, default=VARSAYILAN_BITIS, help="dönemin son günü (YYYY-AA-GG)")
    ap.add_argument("--cikti", type=Path, default=VARSAYILAN_KLASOR)
    args = ap.parse_args()
    for yol in yaz(args.cikti, args.bitis):
        print(yol)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
