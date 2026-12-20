"""Pilot rehearsal 7, finding 2: statement PDFs (bordered table, plain text) read, and never stop the analysis.

d11: a bordered reportlab table, one cell per line in the PDF text (empty cells leave no line), IBAN with a wrong
checksum -> its 24 digits were read as an amount of 99000620000000000070001200 kuruş: `TypeError: Integer exceeds
64-bit range` when the graph state was saved (LangGraph checkpoint), "Logo Tiger" was named for the Borç / Alacak words.
By hand (opening 64.750,00 as its own row, then +12.950,00 -3.237,50 -8.096,99 +19.425,00 -4.856,25):
in 32.375,00; out 16.190,74; closing 80.934,26.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.parsers.direction import parse_money
from app.parsers.lines import _first_amount
from app.parsers.registry import ParserRegistry
from app.services.ingest.pdf_hucre import hucreleri_satira_topla

reportlab = pytest.importorskip("reportlab")

IBAN_BOZUK = "TR990006200000000000700012"      # 24 digits, ISO 7064 checksum does not hold
SATIRLAR = [
    ("01.12.2026", "Devir", "", "64.750,00", "64.750,00"),
    ("01.12.2026", "P1-1", "", "12.950,00", "77.700,00"),
    ("02.12.2026", "P1-2", "3.237,50", "", "74.462,50"),
    ("03.12.2026", "P1-3", "8.096,99", "", "66.365,51"),
    ("04.12.2026", "P1-4", "", "19.425,00", "85.790,51"),
    ("05.12.2026", "P1-5", "4.856,25", "", "80.934,26"),
]
BASLIK = ("Tarih", "Aciklama", "Borc", "Alacak", "Bakiye")


def tablo_pdf(yol: Path, satirlar: list[tuple[str, ...]] = SATIRLAR) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

    st = getSampleStyleSheet()["Normal"]
    t = Table([BASLIK, *satirlar])
    t.setStyle([("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0))])
    SimpleDocTemplate(str(yol), pagesize=A4).build([
        Paragraph("KUZEY TEST HESABI - Hesap Ekstresi", st), Paragraph(f"IBAN: {IBAN_BOZUK}", st),
        Paragraph("Para Birimi: TL", st), Spacer(1, 12), t,
    ])


def duz_metin_pdf(yol: Path) -> None:
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(yol))
    y = 800
    for satir in ("KUZEY TEST HESABI", f"IBAN: {IBAN_BOZUK}", "Para Birimi: TL", "Tarih Aciklama Borc Alacak Bakiye"):
        c.drawString(40, y, satir)
        y -= 16
    for d, aciklama, borc, alacak, bakiye in SATIRLAR:
        c.drawString(40, y, f"{d}  {aciklama}  " + (f"{borc}  " if borc else f"{alacak}  ") + bakiye)
        y -= 16
    c.save()


async def oku_pdf(yol: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban(_org: Any) -> str | None:
        return "TRY"

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban)
    sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": "pdf", "job_id": "j"}, AgentRunConfig())
    p = sonuc.patch or {}
    kabul, bekleyen = list(p.get("transactions") or []), list(p.get("held_transactions") or [])
    return {
        "patch": p, "kabul": kabul, "bekleyen": bekleyen, "ok": sonuc.ok,
        "giris": sum(r["amount_cents"] for r in kabul if r["type"] == "income"),
        "cikis": sum(r["amount_cents"] for r in kabul if r["type"] == "expense"),
    }


def kontrol_noktasina_yazilir(patch: dict[str, Any]) -> None:
    """The graph state is saved with LangGraph's serializer: this is what raised before."""
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    JsonPlusSerializer().dumps_typed(patch)


@pytest.mark.parametrize("yap", [tablo_pdf, duz_metin_pdf], ids=["kenarlikli-tablo", "duz-metin"])
async def test_ekstre_pdf_okunur_yonu_bakiye_zinciri_verir_ve_durum_kaydedilir(yap, tmp_path, monkeypatch):
    yol = tmp_path / "ekstre.pdf"
    yap(yol)
    s = await oku_pdf(yol, monkeypatch)
    kontrol_noktasina_yazilir(s["patch"])
    assert (s["giris"], s["cikis"]) == (3_237_500, 1_619_074)
    assert all(r["category"] for r in s["kabul"])      # the `transactions.category` column is NOT NULL: the last step failed on this
    assert [r["description"] for r in s["kabul"]] == ["P1-1", "P1-2", "P1-3", "P1-4", "P1-5"]
    assert not any(r.get("amount_cents", 0) > 10**12 for r in s["bekleyen"])
    if yap is tablo_pdf:
        # the columns are read by position (ingest.pdf_tablo): the "Devir" line is recognised as the carried opening balance, the
        # way a CSV's is (counted and listed, never a movement); nothing waits
        assert s["bekleyen"] == []
        c = s["patch"]["ingest_counts"]
        assert c["pdf_yolu"] == "sutun" and c["summary_skipped"] == 1 and [x["description"] for x in c["summary_lines"]] == ["Devir"]
    else:
        # plain text keeps no columns: the opening line is asked (one question), never counted; nothing else waits
        assert [r["description"] for r in s["bekleyen"]] == ["Devir"]


async def test_devirsiz_ilk_satir_yonsuz_bekler_tahmin_edilmez(tmp_path, monkeypatch):
    yol = tmp_path / "devirsiz.pdf"
    tablo_pdf(yol, SATIRLAR[1:])
    s = await oku_pdf(yol, monkeypatch)
    kontrol_noktasina_yazilir(s["patch"])
    # The columns are known (read by position, `ingest.pdf_tablo`): the bordered table is a Borç/Alacak table like an XLSX one. The first
    # row has no balance before it, but the four after it verify that Borç = out and Alacak = in, so it is booked by its column
    # (exactly what the same table as XLSX does). Totals equal the truth: in 12.950,00 + 19.425,00; out 3.237,50 + 8.096,99 + 4.856,25.
    assert s["bekleyen"] == []
    assert [r["description"] for r in s["kabul"]] == ["P1-1", "P1-2", "P1-3", "P1-4", "P1-5"]
    assert (s["giris"], s["cikis"]) == (3_237_500, 1_619_074)
    assert s["patch"]["ingest_counts"]["pdf_yolu"] == "sutun"


def test_bozuk_iban_rakamlari_tutar_degildir():
    # a number that cannot be a 64-bit kuruş count is an identifier: no amount, not a crash at checkpoint time
    assert parse_money("99000620000000000070001200") is None
    assert parse_money("12.950,00") == (1_295_000, False)
    assert _first_amount(f"IBAN: {IBAN_BOZUK}") == 0


def test_genel_ekstre_logo_tiger_diye_taninmaz_erp_dosyasi_taninir():
    metin = "Tarih Aciklama Borc Alacak Bakiye\n01.12.2026  Devir  64.750,00  64.750,00\n02.12.2026  X  12.950,00  77.700,00\n"
    assert ParserRegistry.detect(metin).bank_id == "genel_ekstre"
    assert ParserRegistry.detect("BORÇ;ALACAK;BAKİYE").bank_id == "logo_tiger"       # the ERP export keeps its parser
    assert ParserRegistry.detect("Tarih;Aciklama;Borc;Alacak;Bakiye\n01.12.2026;X;;12,00;12,00\n").bank_id != "genel_ekstre"


def test_hucre_toplama_tablo_olmayan_metne_dokunmaz():
    duz = "FATURA\n01.12.2026\nMal bedeli\n1.200,00\nToplam\n1.200,00\n"
    assert hucreleri_satira_topla(duz) == duz
    hucre = "Tarih\nAciklama\nBorc\nAlacak\nBakiye\n01.12.2026\nA\n5,00\n9,00\n02.12.2026\nB\n1,00\n8,00\n"
    assert hucreleri_satira_topla(hucre).splitlines() == [
        "Tarih  Aciklama  Borc  Alacak  Bakiye", "01.12.2026  A  5,00  9,00", "02.12.2026  B  1,00  8,00",
    ]


def test_a_direction_settled_from_the_balance_chain_brings_its_category():
    """The plain-text PDF's rows reach the ledger with a direction read off the balance: their category is not left empty."""
    from app.services.ingest.kategori_tamamla import fill_categories

    rows = [{"type": "income", "category": None, "description": "SATIS"}, {"type": "expense", "category": None, "description": "KIRA"},
            {"type": None, "category": None, "description": "?"}, {"type": "expense", "category": "tax_payment", "description": "VERGI"}]
    fill_categories(rows)
    assert rows[0]["category"] and rows[1]["category"]
    assert rows[2]["category"] is None            # direction still unknown: chosen once a person gives it
    assert rows[3]["category"] == "tax_payment"   # a category already there is never replaced
