"""Ortak yardımcılar: bir ekstre dosyasını iki yoldan okumak (doğrudan ve yükleme sayfasının yoluyla)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.services.ingest import ekle
from app.services.ingest.recognize import tani

TESTS = Path(__file__).resolve().parent
KLASOR = TESTS / "fixtures" / "ekstre_sentetik"
ORNEKLER = TESTS / "fixtures" / "xlsx_statements"
TAM = os.environ.get("EKSTRE_TAM") == "1"   # tüm fixture'lar; varsayılan: her ailenin en küçüğü


def _aile(ad: str) -> str:
    """Ailenin adı: adın ilk parçası; `para_*` ve `sayfalar_*` (asıl riski taşıyanlar) ilk iki parçası."""
    p = ad.split("_")
    return "_".join(p[:2]) if p[0] in ("para", "sayfalar") else p[0]


# Aile başına en küçük dosyaya EK, elle seçilmiş risk örnekleri: sayfa başlığı ile hücre çelişmesi, yalnız bakiye sütununda para
# birimi, çok sayfalı (olduğu gibi tutulan) çalışma kitabı, USD önce gelen sayfa, XLSX sayfa-başlığı beyanı.
_EK = ("para_hucrede_usd_sayfa_basligi_try.csv", "para_yanlis_pozitif_sayfa_para_birimi_usd_once_4.xlsx", "banka_xlsx_aylik_iki_sayfa.xlsx")


def dosyalar() -> list[str]:
    """EKSTRE_TAM=1: her fixture. Varsayılan: her ailenin en küçük dosyası + `_EK`."""
    hepsi = sorted(v["dosya"] for v in json.loads((KLASOR / "manifest.json").read_text(encoding="utf-8"))["fixtureler"].values())
    if TAM:
        return hepsi
    en_kucuk: dict[str, str] = {}
    # hacim_* (800 satır) yalnız tam çalıştırmada: yavaş, ve yeni bir para yolu açmaz
    for d in (x for x in hepsi if not x.startswith("hacim_")):
        a = _aile(d)
        if a not in en_kucuk or (KLASOR / d).stat().st_size < (KLASOR / en_kucuk[a]).stat().st_size:
            en_kucuk[a] = d
    # her adlı banka düzeninden bir CSV ve her kodlamadan (UTF-16 LE/BE, ISO-8859-9) bir dosya
    bankalar: dict[str, str] = {}
    for d in (x for x in hepsi if x.startswith("banka_") and x.endswith(".csv")):
        b = "_".join(d.split("_")[:2])
        if b not in bankalar or (KLASOR / d).stat().st_size < (KLASOR / bankalar[b]).stat().st_size:
            bankalar[b] = d
    kodlamalar = [d for d in hepsi if d.startswith(("kodlama_utf16le", "kodlama_utf16be", "kodlama_iso88599"))][:3]
    return sorted({*en_kucuk.values(), *(e for e in _EK if e in hepsi), *bankalar.values(), *kodlamalar})


def ornekler() -> list[str]:
    """`xlsx_statements` örnekleri (her biri ayrı bir süreçte açılır, ~10 sn): varsayılan ikisi, EKSTRE_TAM=1 hepsi."""
    hepsi = sorted(p.name for p in ORNEKLER.glob("*.xlsx"))
    return hepsi if TAM else [x for x in hepsi if x in ("merged_header.xlsx", "two_sheets.xlsx")]


async def _oku(hedef: Path, monkeypatch: pytest.MonkeyPatch, taban: str | None) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban_para(_org: Any) -> str | None:
        return taban

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_para)
    sonuc = await run_data_ingestion({"file_path": str(hedef), "file_type": hedef.suffix.lstrip("."), "job_id": "j"}, AgentRunConfig())
    patch = sonuc.patch or {}
    return patch, list(patch.get("transactions") or []), list(patch.get("held_transactions") or [])


async def dogrudan(yol: Path, taban: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    hedef = tmp_path / "dogrudan" / yol.name
    hedef.parent.mkdir(exist_ok=True)
    hedef.write_bytes(yol.read_bytes())
    patch, k, b = await _oku(hedef, monkeypatch, taban)
    return {**patch, "oracle_metni": str(patch.get("raw_text") or "")}, k, b


async def yukleme(yol: Path, taban: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Dosya `ekle._finansal_ekle` (yükleme sayfası ve e-posta kutusunun girişi) ile eklenir; oluşan işin dosyası okunur."""
    from app.config import get_settings

    yakalanan: list[Any] = []

    async def is_olustur(result: Any, **_k: Any) -> Any:
        yakalanan.append(result)
        return SimpleNamespace(id=result.job_id, result_metadata=None)

    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)
    monkeypatch.setattr(ekle, "create_analysis_job", is_olustur)
    veri = yol.read_bytes()
    sonuc = await ekle._finansal_ekle(veri, yol.name, tani(veri, yol.name), ekle.Sahip(None, "u"), None)  # type: ignore[arg-type]
    if sonuc["durum"] != ekle.EKLENDI:
        pytest.skip(f"yükleme sayfası dosyayı almaz: {sonuc['mesaj']}")   # bir iş oluşmaz, karşılaştırılacak yol yok
    from app.services.ingest.readers import kaynak_metni

    patch, k, b = await _oku(Path(yakalanan[0].file_path), monkeypatch, taban)
    return {**patch, "oracle_metni": kaynak_metni(yakalanan[0].file_path, str(patch.get("raw_text") or ""))}, k, b


def imza(kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]]) -> dict[str, Any]:
    """Yoldan bağımsız sonuç: kabul edilen satırlar (tutar, tarih, para birimi, varsayım) ve bekleyenler (tutar, tarih, nedenler)."""
    return {
        "kabul": sorted((str(r.get("amount_cents")), str(r.get("transaction_date"))[:10], str(r.get("currency")), bool(r.get("currency_assumed"))) for r in kabul),
        "bekleyen": sorted((str(r.get("amount_cents")), str(r.get("transaction_date"))[:10], tuple(sorted(r.get("hold_reasons") or []))) for r in bekleyen),
    }


def azalt(kimlikler: list[str], adim: int = 4) -> list[str]:
    """Bir test grubunun varsayılan altkümesi: adın ilk `adim` parçası (boyut ve csv/xlsx sonekleri atılarak) aynı olanların en küçüğü.
    EKSTRE_TAM=1: grubun tamamı."""
    import re

    if TAM:
        return kimlikler
    manifest = json.loads((KLASOR / "manifest.json").read_text(encoding="utf-8"))["fixtureler"]
    en_kucuk: dict[str, str] = {}
    for k in kimlikler:
        a = "_".join(re.sub(r"(_(csv|xlsx|\d+))+$", "", k).split("_")[:adim])
        if a not in en_kucuk or (KLASOR / manifest[k]["dosya"]).stat().st_size < (KLASOR / manifest[en_kucuk[a]]["dosya"]).stat().st_size:
            en_kucuk[a] = k
    return sorted(en_kucuk.values())
