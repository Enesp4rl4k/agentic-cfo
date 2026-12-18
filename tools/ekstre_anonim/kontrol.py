"""Özgün dosya ile anonim dosyayı ÜRÜNÜN KENDİ okuyucusundan (`run_data_ingestion`) geçirip sonuçları karşılaştırır.

Ağ yok, model yok, Redis yok: okuyucunun model çağrısı ve kuruluş para birimi araması boş yanıtla değiştirilir. Okuyucu
`backend/` altındadır ve bağımlılıkları kuruluysa çalışır; kurulu değilse karşılaştırma ATLANIR ve bu açıkça söylenir.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[2] / "backend"


class OkuyucuYok(RuntimeError):
    """Ürünün okuyucusu yüklenemedi (bağımlılıklar kurulu değil)."""


def _hazirla(backend: Path) -> None:
    if not (backend / "app").is_dir():
        raise OkuyucuYok(f"{backend} altında 'app' yok")
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    # Okuyucu hiçbir zaman geliştiricinin kendi veritabanına dokunmamalı: atılabilir bir dosya
    os.environ.setdefault("DATABASE_URL_OVERRIDE", f"sqlite+aiosqlite:///{Path(tempfile.gettempdir()) / 'ekstre_anonim_kontrol.db'}")
    os.environ.setdefault("USE_SQLITE", "true")
    os.environ.setdefault("LLM_DATA_MODE", "off")
    os.environ.setdefault("LANGGRAPH_CHECKPOINT", "memory")


async def _oku(yol: Path) -> dict[str, Any]:
    from unittest import mock

    from app.agents.data_ingestion import run_data_ingestion
    from app.agents.state import AgentRunConfig
    from app.services.bank_balance import closing_balance, statement_extent

    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban_yok(_org: Any) -> str | None:
        return None

    with mock.patch("app.agents.data_ingestion._extract_transactions_with_llm", model_yok), \
            mock.patch("app.services.org_identity.own_base_currency", taban_yok):
        sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": yol.suffix.lstrip("."), "job_id": "kontrol"}, AgentRunConfig())
    p = sonuc.patch or {}
    kabul, bekleyen = list(p.get("transactions") or []), list(p.get("held_transactions") or [])

    def imzali(r: dict[str, Any]) -> int:
        return int(r["amount_cents"]) if r.get("type") == "income" else -int(r["amount_cents"])

    nedenler: Counter[str] = Counter()
    for r in bekleyen:
        for n in {*(r.get("hold_reasons") or []), *([r["direction_file"]["reason"]] if isinstance(r.get("direction_file"), dict) and r["direction_file"].get("reason") else [])}:
            nedenler[str(n)] += 1
    kap = closing_balance(kabul) if kabul else None
    gen = statement_extent(kabul) if kabul else None
    net = sum(imzali(r) for r in kabul)
    sayim = {k: v for k, v in (p.get("ingest_counts") or {}).items() if isinstance(v, int) and not isinstance(v, bool)}
    return {
        "ok": bool(sonuc.ok),
        "kabul": len(kabul), "bekleyen": len(bekleyen), "satir": len(kabul) + len(bekleyen),
        "yon": dict(Counter(str(r.get("type")) for r in kabul)),
        "nedenler": dict(nedenler),
        "sayim": sayim,
        "bakiye_kaniti": kap is not None,
        "acilis_kapanis_tutar": bool(gen and "opening_cents" in gen and gen["opening_cents"] + net == gen["closing_cents"]),
        "kapanis": kap["balance_cents"] if kap else None,
        "acilis": gen.get("opening_cents") if gen else None,
        "gelir_toplami": sum(int(r["amount_cents"]) for r in kabul if r.get("type") == "income"),
        "gider_toplami": sum(int(r["amount_cents"]) for r in kabul if r.get("type") != "income"),
        "tarihler": sorted(str(r.get("transaction_date"))[:10] for r in kabul),
    }


def oku(yol: Path, backend: Path = BACKEND) -> dict[str, Any]:
    _hazirla(backend)
    try:
        return asyncio.run(_oku(yol))
    except ImportError as e:
        raise OkuyucuYok(f"ürünün okuyucusu yüklenemedi ({e}); backend bağımlılıklarını kurun (pip install -r backend/requirements.txt)") from e


def karsilastir(girdi: Path, cikti: Path, *, olcek_bir: bool, gun: int, backend: Path = BACKEND) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    """(girdi sonucu, çıktı sonucu, farklar). Fark yoksa liste boş."""
    a, b = oku(girdi, backend), oku(cikti, backend)
    fark: list[str] = []
    for ad, aciklama in (("ok", "okuma başarısı"), ("satir", "satır sayısı"), ("kabul", "kabul edilen satır"), ("bekleyen", "bekleyen (soru) satır"),
                         ("yon", "yön dağılımı (giriş/çıkış)"), ("nedenler", "bekletme nedenleri"), ("bakiye_kaniti", "bakiye kanıtı var mı"),
                         ("acilis_kapanis_tutar", "açılış + hareketler = kapanış")):
        if a[ad] != b[ad]:
            fark.append(f"{aciklama}: girdi {a[ad]}  çıktı {b[ad]}")
    for ad in sorted(set(a["sayim"]) | set(b["sayim"])):
        if a["sayim"].get(ad, 0) != b["sayim"].get(ad, 0):
            fark.append(f"satır sayımı '{ad}': girdi {a['sayim'].get(ad, 0)}  çıktı {b['sayim'].get(ad, 0)}")
    if olcek_bir:
        for ad, aciklama in (("kapanis", "kapanış bakiyesi"), ("acilis", "açılış bakiyesi"), ("gelir_toplami", "gelir toplamı"), ("gider_toplami", "gider toplamı")):
            if a[ad] != b[ad]:
                fark.append(f"{aciklama}: girdi {a[ad]}  çıktı {b[ad]}")
    if gun == 0 and a["tarihler"] != b["tarihler"]:
        fark.append("tarihler farklı")
    return a, b, fark
