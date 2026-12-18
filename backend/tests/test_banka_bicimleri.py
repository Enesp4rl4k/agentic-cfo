"""Bir pilot müşterinin yükleyeceği ilk gerçek ekstre doğru okunsun: banka dışa aktarımı BİÇİMLERİ (kurgusal dosyalar).

Dosyalar `tests/banka_bicim_ornekleri.py` içinde tanımlıdır (aynı dört hareket, uydurma şirketler, yuvarlak tutarlar) ve
`tests/fixtures/banka_bicimleri/` altına yazılıdır. Hiçbiri gerçek bir bankanın dosyası değildir: banka adı taşıyanlar yalnız
bilinen düzen özelliklerini taklit eder (bkz. docs/pilot/banka-bicimleri.md).

Her dosya için, yükleme hattının gerçek girişinden (`run_data_ingestion`, ağ yok, LLM yok, Redis yok) geçince:
  - her para satırı doğru işaret, kuruş ve tarihle kabul edilir (altbilgi/toplam satırı hareket sayılmaz);
  - para birimi dosyadan gelir; dosyada yoksa sessizce konmaz;
  - açılış + hareketler = kapanış (kuruşu kuruşuna) ve ekstrenin kendi bakiye zinciri bunu doğrular;
  - emin olunamayan satır bekler, nedeniyle; satır sayımı tutar.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.services.bank_balance import closing_balance, statement_extent
from tests import banka_bicim_ornekleri as O
from tests.banka_bicim_ornekleri import Dosya

DOSYALAR = {d.kimlik: d for d in O.dosyalar()}


async def oku(d: Dosya, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban(_org: Any) -> str | None:
        return d.taban

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban)
    yol = tmp_path / f"ekstre.{d.uzanti}"
    yol.write_bytes(d.veri)
    sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": d.uzanti, "job_id": "j"}, AgentRunConfig())
    p = sonuc.patch or {}
    return {"ok": sonuc.ok, "detay": sonuc.detail or "", "kabul": list(p.get("transactions") or []),
            "bekleyen": list(p.get("held_transactions") or []), "sayim": p.get("ingest_counts") or {}}


def isaretli(r: dict[str, Any]) -> int:
    return r["amount_cents"] if r["type"] == "income" else -r["amount_cents"]


def nedenler(r: dict[str, Any]) -> set[str]:
    out = set(r.get("hold_reasons") or [])
    if isinstance(r.get("direction_file"), dict) and r["direction_file"].get("reason"):
        out.add(str(r["direction_file"]["reason"]))
    return out


GENEL = sorted(k for k, d in DOSYALAR.items() if d.uzanti != "sta")
MT940 = sorted(k for k, d in DOSYALAR.items() if d.uzanti == "sta")


@pytest.mark.parametrize("kimlik", GENEL)
async def test_ekstre_bicimi_dogru_okunur(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    d = DOSYALAR[kimlik]
    s = await oku(d, tmp_path, monkeypatch)
    kabul, bekleyen = s["kabul"], s["bekleyen"]
    # 1. her para satırı doğru tarih, işaret ve kuruşla; fazladan (toplam/altbilgi) satır yok
    assert sorted((str(r["transaction_date"])[:10], isaretli(r)) for r in kabul) == sorted(d.kabul), (kimlik, kabul, bekleyen, s["detay"])
    # 2. emin olunamayanlar bekler, nedeniyle
    assert len(bekleyen) == d.bekleyen, (kimlik, bekleyen)
    for r in bekleyen:
        assert nedenler(r), f"{kimlik}: bekleyen satırın nedeni yok"
        if d.neden:
            assert any(d.neden in n for n in nedenler(r)), (kimlik, nedenler(r))
    # 3. satır sayımı tutar: kayıp satır yok
    assert not s["sayim"].get("unaccounted"), (kimlik, s["sayim"])
    # 4. para birimi: dosyada yazan, yoksa sessizce konmuş olmaz (varsayım işaretli)
    for r in kabul:
        if d.para:
            assert r["currency"] == d.para, (kimlik, r)
        else:
            assert r.get("currency_assumed") or not r.get("currency"), (kimlik, r)
    # 5. açılış + hareketler = kapanış; ekstrenin bakiye zinciri bunu doğrular
    if d.kapanis is not None and not bekleyen:
        net = sum(isaretli(r) for r in kabul)
        assert d.acilis + net == d.kapanis
        kap = closing_balance(kabul)
        assert kap is not None and kap["balance_cents"] == d.kapanis, (kimlik, kap)
        gen = statement_extent(kabul)
        assert gen is not None and gen["opening_cents"] == d.acilis, (kimlik, gen)
    # 6. açıklama korunur (çok satırlı açıklamanın ilk satırı dahil)
    adlar = {t: a for t, _, a in O.HAREKETLER}
    for r in kabul:
        ilk = adlar[str(r["transaction_date"])[:10]]
        assert ilk.split()[1] in str(r.get("description") or "") or "ÖĞÜŞİ" in str(r.get("description")), (kimlik, r.get("description"))


def test_fixture_dosyalari_uretecle_ayni() -> None:
    """Diskteki fixture'lar üreteçle aynı: elle değiştirilmiş dosya olmaz (xlsx hücre değerleriyle karşılaştırılır)."""
    def hucreler(b: bytes) -> list[list[Any]]:
        wb = load_workbook(io.BytesIO(b), data_only=True)
        return [[c.value for c in row] for ws in wb for row in ws.iter_rows()]

    for d in DOSYALAR.values():
        yol = O.KLASOR / f"{d.kimlik}.{d.uzanti}"
        assert yol.exists(), f"{yol.name} yok: `python tests/banka_bicim_ornekleri.py` çalıştırın"
        if d.uzanti == "xlsx":
            assert hucreler(yol.read_bytes()) == hucreler(d.veri), yol.name
        else:
            assert yol.read_bytes().replace(b"\r\n", b"\n") == d.veri.replace(b"\r\n", b"\n"), yol.name   # git may store CRLF as LF
    assert (O.KLASOR / "manifest.json").read_text(encoding="utf-8") == O.manifest(list(DOSYALAR.values()))


# ── MT940: yükleme önizlemesi yolundan (aynı tablo okuyucu, mutabakat ayrı) ──────────────────────────────────────

@pytest.fixture
def _taban_yok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", yok)


@pytest.mark.parametrize("kimlik", MT940)
async def test_mt940_bicimi_dogru_okunur(kimlik: str, _taban_yok: None) -> None:
    from app.api.veri_onizleme import onizle
    from app.services.ingest.ekle import Sahip

    d = DOSYALAR[kimlik]
    p = (await onizle(None, Sahip(None, "u"), [(f"e.{d.uzanti}", d.veri)]))["dosyalar"][0]["onizleme"]
    assert p["sayilar"]["kabul"] == 4 and p["sayilar"]["bekleyen"] == 0, p["sayilar"]
    assert [(r["yon"], r["tutar_kurus"]) for r in p["ornek"]] == [("income" if k > 0 else "expense", abs(k)) for _, k, _ in O.HAREKETLER]
    assert [str(r["tarih"])[:10] for r in p["ornek"]] == [t for t, _, _ in O.HAREKETLER]
    assert p["para"]["kodlar"] == {d.para: 4} and p["para"]["varsayilan_uygulanan"] == 0
    (m,) = p["mutabakat"]
    if d.kapanis is not None:
        assert (m["durum"], m["acilis"], m["kapanis"]) == ("tutuyor", "1000.00", "5999.75")
    else:      # kapanış bakiyesi 1 kuruş farklı yazılmış: düzeltilmez, farkıyla söylenir
        assert m["durum"] == "tutmuyor" and m["fark"] == "0.01", m
        assert "mutabakat_tutmuyor" in {u["kod"] for u in p["uyarilar"]}


# ── ayırıcı seçimi: mantıksal kayıtlar üzerinden ─────────────────────────────────────────────────────────────

def test_ayirici_tirnak_ici_satir_sonu_ve_ayraci_saymaz() -> None:
    from app.services.sheet_child import ayirici

    metin = 'Tarih;Açıklama;Tutar\r\n16.03.2026;"Alfa; tahsilat\r\nikinci, satır, 1.250,50";5.000,00\r\n17.03.2026;Beta;-1.250,50\r\n'
    assert ayirici(metin) == ";"


def test_ayirici_kapanmayan_tirnak_dosyayi_yutmaz() -> None:
    from app.services.sheet_child import ayirici

    metin = 'Tarih;Açıklama;Tutar\r\n16.03.2026;5" boru;5.000,00\r\n17.03.2026;Beta;-1.250,50\r\n18.03.2026;Gamma;-750,00\r\n'
    assert ayirici(metin) == ";"
