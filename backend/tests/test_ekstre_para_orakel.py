"""ORAKEL KORUMASI kanıtı: varsayılan para birimiyle kabul edilen hiçbir satır için ana dalın para birimi tespiti başka bir para birimi okumaz.

`ana_surum_para_birimi`, `origin/master`'ın `_detect_currency` işlevidir (değişmeden, 4d3f83c7). Bu dosya, derlemin TÜM fixture'ları
(ve `xlsx_statements` örnekleri) için, taban TRY ve taban YOK iken şunu doğrular:

- değişmez: `currency_assumed` ile KABUL edilmiş satır varsa, ana dalın oracle'ı belgenin metninden (`patch["raw_text"]`, ana dalın
  verdiği girdi) o para birimini ya da hiçbir şeyi okur; FARKLI bir para birimi okuyorsa satır bekler;
- `RAW_PREFIX` işareti (yerinde yeniden yazılan hücrenin ham hali) hiçbir saklanan alana, açıklamaya ya da dışa aktarıma sızmaz.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.parsers.direction import RAW_PREFIX
from app.services.ingest.ana_surum_para_birimi import ana_surum_para_birimi
from app.services.ingest.para_beyani import anmalar, baslik_beyani

TESTS = Path(__file__).resolve().parent
KLASOR = TESTS / "fixtures" / "ekstre_sentetik"
ORNEKLER = TESTS / "fixtures" / "xlsx_statements"
DOSYALAR = sorted(v["dosya"] for v in json.loads((KLASOR / "manifest.json").read_text(encoding="utf-8"))["fixtureler"].values())
DOSYALAR_2 = sorted(p.name for p in ORNEKLER.glob("*.xlsx"))


async def calistir(yol: Path, taban: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban_para(_org: Any) -> str | None:
        return taban

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_para)
    hedef = tmp_path / yol.name
    hedef.write_bytes(yol.read_bytes())
    sonuc = await run_data_ingestion({"file_path": str(hedef), "file_type": yol.suffix.lstrip("."), "job_id": "j"}, AgentRunConfig())
    patch = sonuc.patch or {}
    return patch, list(patch.get("transactions") or []), list(patch.get("held_transactions") or [])


async def _kontrol(yol: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for taban in ("TRY", None):
        patch, kabul, bekleyen = await calistir(yol, taban, tmp_path, monkeypatch)
        orakel = ana_surum_para_birimi(str(patch.get("raw_text") or ""))
        for r in kabul:
            if r.get("currency_assumed"):
                assert orakel in (None, r["currency"]), f"{yol.name} taban={taban}: varsayılan {r['currency']} ile kabul, ana dal {orakel} okurdu"
        assert RAW_PREFIX not in str({k: v for k, v in patch.items() if k != "raw_text"}), f"{yol.name} taban={taban}: ham işaret sızdı"
        assert not any(RAW_PREFIX in str(r) for r in (*kabul, *bekleyen))


@pytest.mark.parametrize("dosya", DOSYALAR)
async def test_varsayilan_para_birimiyle_kabul_ana_dalin_okudugundan_farkli_olamaz(dosya: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    await _kontrol(KLASOR / dosya, tmp_path, monkeypatch)


@pytest.mark.parametrize("dosya", DOSYALAR_2)
async def test_ornek_ekstrelerde_de_ayni_degismez(dosya: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    await _kontrol(ORNEKLER / dosya, tmp_path, monkeypatch)


def test_orakel_ana_dalin_islevidir() -> None:
    assert ana_surum_para_birimi("Hesap Para Birimi: USD") == "USD"
    assert ana_surum_para_birimi("FAST TL ödeme") == "TRY"
    assert ana_surum_para_birimi("US DOLLAR ACCOUNT") == "USD"
    assert ana_surum_para_birimi("TL ve USD ALIŞ") is None     # iki para birimi: ana dal hiçbirini söylemez


@pytest.mark.parametrize(("satir", "beyan"), [
    ("Para Birimi: EURO", "EUR"), ("Para Birimi: Dolar", "USD"), ("Para Birimi: STERLIN", "GBP"), ("Para Birimi (AVRO)", "EUR"),
    ("Para Birimi: Türk Lirası", "TRY"), ("PARA BİRİMİ: TÜRK LİRASI", "TRY"), ("Para Birimi EURO", "EUR"),
    ("US DOLLAR ACCOUNT", None), ("EURO HESABI", None), ("Hesap No: 123 Para Birimi: USD Bakiye: 1.000,00", None),
])
def test_yazi_ile_acilmis_adlar_basliktaki_siki_beyanda_taninir(satir: str, beyan: str | None) -> None:
    assert baslik_beyani(satir) == beyan


def test_yazi_ile_acilmis_adlar_koruma_belirtecinde_taninir() -> None:
    assert anmalar("US DOLLAR ACCOUNT") == {"USD"} and anmalar("EURO HESABI") == {"EUR"} and anmalar("Dolar sterlin AVRO") == {"USD", "GBP", "EUR"}
    assert anmalar("TÜRK LİRASI") == {"TRY"} and anmalar("Atatürk Cad. No 5") == set()
