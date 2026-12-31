"""Tek komut: `python -m tests.karne [--cikti KLASOR] [--vaka AD ...] [--dosyalar]` (backend klasöründen).

Ağ yok, model yok, geliştirici veritabanına dokunmaz: her şey çıktı klasörünün altında kalır.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m tests.karne", description=__doc__.splitlines()[0])
    ap.add_argument("--cikti", type=Path, default=Path(".gecici/karne"), help="karne.json ve karne.md buraya")
    ap.add_argument("--vaka", nargs="*", help="yalnız bu vakalar")
    ap.add_argument("--dosyalar", action="store_true", help="üretilen kurgu ekstreleri de çıktı klasörüne yaz")
    ns = ap.parse_args()
    cikti = ns.cikti.resolve()
    cikti.mkdir(parents=True, exist_ok=True)
    # app.config ilk kullanımda okunur: bunlar uygulama içe aktarılmadan önce.
    os.environ["DATABASE_URL_OVERRIDE"] = f"sqlite+aiosqlite:///{(cikti / 'karne.db').as_posix()}"
    os.environ["USE_SQLITE"] = "true"
    os.environ["LANGGRAPH_CHECKPOINT"] = "memory"

    import pytest

    from tests.karne import kosucu

    secilen = [v for v in kosucu.tum_vakalar() if not ns.vaka or v.kimlik in ns.vaka]
    if not secilen:
        print("vaka bulunamadı", file=sys.stderr)
        return 2
    if ns.dosyalar:
        for v in secilen:
            (cikti / "dosyalar").mkdir(exist_ok=True)
            (cikti / "dosyalar" / f"{v.kimlik}.{v.dosya_adi.rsplit('.', 1)[-1]}").write_bytes(v.veri)

    async def kos() -> list[dict]:
        out = []
        for i, v in enumerate(secilen, 1):
            print(f"[{i}/{len(secilen)}] {v.kimlik}", file=sys.stderr, flush=True)
            with pytest.MonkeyPatch.context() as mp:
                out.append(await kosucu.olc(v, cikti, mp))
        return out

    sonuclar = asyncio.run(kos())
    kosucu.yaz(sonuclar, cikti)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(kosucu.markdown(sonuclar))
    print(f"JSON: {cikti / 'karne.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
