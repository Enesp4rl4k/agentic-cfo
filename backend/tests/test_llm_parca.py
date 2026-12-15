"""A statement from a bank with no parser of its own is read by the model in parts: nothing past a cut disappears unsaid."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import app.agents.data_ingestion as di
from app.agents.data_ingestion import run_data_ingestion
from app.services.ingest import llm_parca
from app.services.ingest.llm_parca import MAKS_PARCA, PARCA_UZUNLUGU, parcala

pytestmark = pytest.mark.real_currency

NL = chr(10)


def _satirlar(adet: int) -> str:
    return NL.join(f"{1 + n % 28:02d}.03.2026 ODEME NO {n:05d} {1000 + n} TL {'x' * 40}" for n in range(adet)) + NL


def test_parcala_loses_nothing_and_respects_the_limit():
    metin = _satirlar(900) + "y" * (PARCA_UZUNLUGU * 2 + 5)
    parcalar = parcala(metin)
    assert "".join(parcalar) == metin
    assert all(len(p) <= PARCA_UZUNLUGU for p in parcalar)
    assert len(parcalar) > 3


@pytest.fixture(autouse=True)
def _model_reading_is_on(monkeypatch):
    # The platform default is off now; these tests cover the model-read path with it switched on.
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_data_mode", "masked")


async def _ingest(monkeypatch, tmp_path: Path, metin: str, bos_parcalar: frozenset[int] = frozenset()):
    cagrilar: list[str] = []

    async def sahte_model(raw_text: str, settings: Any) -> list[dict[str, Any]]:
        n = len(cagrilar)
        cagrilar.append(raw_text)
        if n in bos_parcalar:
            return []
        return [
            {"date": satir[:10], "amount": 1500, "type": "expense", "description": satir.split()[3], "confidence": 0.95, "currency": "TRY"}
            for satir in raw_text.splitlines() if satir[:2].isdigit()
        ]

    async def temel(org_id: str | None) -> str | None:
        return "TRY"

    f = tmp_path / "ekstre.txt"
    f.write_text(metin, encoding="utf-8")   # no delimiter: no table, no bank parser
    monkeypatch.setattr(di, "_extract_transactions_with_llm", sahte_model)
    monkeypatch.setattr(di, "_read_csv", lambda p: Path(p).read_text(encoding="utf-8"))
    monkeypatch.setattr("app.services.org_identity.own_base_currency", temel)
    out = await run_data_ingestion({"file_path": str(f), "file_type": "csv", "org_id": "o1"}, None)  # type: ignore[arg-type]
    return out, cagrilar


@pytest.mark.asyncio
async def test_long_statement_is_read_whole_and_says_nothing_is_missing(monkeypatch, tmp_path):
    metin = _satirlar(400)
    assert 1 < len(parcala(metin)) <= MAKS_PARCA
    out, cagrilar = await _ingest(monkeypatch, tmp_path, metin)
    assert len(cagrilar) == len(parcala(metin))
    assert len(out.patch["transactions"]) + len(out.patch.get("held_transactions") or []) == 400
    assert not out.patch.get("pages_not_read")


@pytest.mark.asyncio
async def test_statement_over_the_limit_says_how_much_was_read(monkeypatch, tmp_path):
    metin = _satirlar(1500)
    assert len(parcala(metin)) > MAKS_PARCA
    out, cagrilar = await _ingest(monkeypatch, tmp_path, metin)
    assert len(cagrilar) == MAKS_PARCA
    notice = out.patch["pages_not_read"][0]["pages"][0]
    assert notice["state"] == "hold" and "yalnızca ilk %" in notice["tr"] and "okunmadı" in notice["tr"]
    assert out.needs_review is True
    assert "Okunamayan bölümler" in out.detail
    read = len(out.patch["transactions"]) + len(out.patch.get("held_transactions") or [])
    assert read < 1500   # the rows past the limit are NOT there, and the notice above says so
    assert (out.patch.get("balance_proof") or {}).get("state") != "verified"


@pytest.mark.asyncio
async def test_a_part_the_model_returned_nothing_for_is_said(monkeypatch, tmp_path):
    out, _ = await _ingest(monkeypatch, tmp_path, _satirlar(400), bos_parcalar=frozenset({1}))
    notice = out.patch["pages_not_read"][0]["pages"][0]
    assert notice["state"] == "hold" and "2. bölümünden" in notice["tr"]
    assert out.needs_review is True


def test_module_has_no_silent_slice():
    assert "[:8000]" not in Path(di.__file__).read_text(encoding="utf-8")
    assert llm_parca.MAKS_PARCA * llm_parca.PARCA_UZUNLUGU > 8000
