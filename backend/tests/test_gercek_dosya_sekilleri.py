"""Pilotun ilk günü: bir ön muhasebe aracından ya da bankadan inen dosyanın GERÇEK yükleme yolundan (`tani` + `run_data_ingestion`)
geçtiğinde dürüst sonucu: doğru okunan satırlar, nedeniyle bekleyen satırlar, ya da sade Türkçe bir ret.

Dosyalar `tests/fixtures/gercek_dosya_sekilleri/` altındadır (üreteç `uret.py`, kaynak ve doğrulanan/varsayılan ayrımı README.md).
Hepsi KURGUDUR; hiçbiri gerçek bir aracın dosyası diye sunulmaz. Beklenen sonuçlar koddan değil, dosyayı yazarken verilen
değerlerden (uret.py: 3 hareket, 1.250,00 giriş / 7.500,00 çıkış / 3.480,50 giriş) elle yazıldı.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.core import tdhp
from app.parsers.direction import is_summary_phrase
from app.services.ingest import schemas as S
from app.services.ingest.mizan import mizan_oku
from app.services.ingest.recognize import KESIN, TANINMADI, tabloyu_sec, tani

KLASOR = Path(__file__).parent / "fixtures" / "gercek_dosya_sekilleri"
HAREKETLER = [("2026-11-03", 125_000, "income"), ("2026-11-04", 750_000, "expense"), ("2026-11-05", 348_050, "income")]
BANKA = (KESIN, S.BANKA_EKSTRESI)

# dosya -> (tanıma durumu, tür, ozet'te geçmesi gerekenler)
TANIMA: dict[str, tuple[str, str | None, tuple[str, ...]]] = {
    "banka_csv_cp1254_sonda_eksi.csv": (*BANKA, ()),
    "banka_xlsx_ust_blok_toplam.xlsx": (*BANKA, ()),
    "banka_xlsx_kaymis_cok_satirli.xlsx": (*BANKA, ()),
    "banka_xlsx_metin_hucreler.xlsx": (*BANKA, ()),
    "banka_xlsx_iki_satirli_baslik.xlsx": (*BANKA, ()),
    "banka_html_xls.xls": (*BANKA, ()),
    "banka_pdf_metin.pdf": (KESIN, "finansal_belge", ()),
    "banka_pdf_bilinmeyen_banka.pdf": (KESIN, "finansal_belge", ()),
    "luca_fatura_aktarim_sablonu.csv": (TANINMADI, None, ("tutar", "e-Fatura XML", "Excel (.xlsx)")),
    "satis_faturalari_listesi.xlsx": (TANINMADI, None, ("ön muhasebe", "Excel (.xlsx)")),
    "luca_fis_aktarim.xlsx": (TANINMADI, None, ("Fiş", "mizan değildir")),
    "luca_mizan_ust_baslik_toplam.xlsx": (KESIN, S.MIZAN, ()),
    "muavin_borc_alacak_bakiye.csv": (*BANKA, ()),
    "cari_ekstre_borc_alacak_bakiye.csv": (*BANKA, ()),
    "gider_listesi_tutar_isaretsiz.csv": (*BANKA, ()),
}

# dosya -> (kabul edilen (tarih, kuruş, yön) satırları, bekleyen satır sayısı, bekleme nedenlerinden biri)
OKUMA: dict[str, tuple[list[tuple[str, int, str]], int, str]] = {
    "banka_csv_cp1254_sonda_eksi.csv": (HAREKETLER, 0, ""),
    "banka_xlsx_ust_blok_toplam.xlsx": (HAREKETLER, 0, ""),
    "banka_xlsx_kaymis_cok_satirli.xlsx": (HAREKETLER, 0, ""),
    "banka_xlsx_metin_hucreler.xlsx": (HAREKETLER, 0, ""),
    # Tutar iki satırlı başlığın altında: yarısı okunamaz. Hiçbiri kabul edilmez, kayıp yok (4 satır = 4 bekleyen).
    "banka_xlsx_iki_satirli_baslik.xlsx": ([], 4, "amount_unreadable"),
    # Borç/Alacak + hesap kodu 102 (banka): borç = para girişi (muavin), bakiye zinciri de bunu söyler.
    "muavin_borc_alacak_bakiye.csv": ([("2026-11-03", 125_000, "income"), ("2026-11-04", 750_000, "expense"),
                                       ("2026-11-05", 348_050, "income"), ("2026-11-06", 12_050, "expense")], 0, ""),
    # Yönü gösteren hiçbir şey yok (cari ekstre: kimin defteri?; gider listesi: işaretsiz tutar): tahmin edilmez.
    "cari_ekstre_borc_alacak_bakiye.csv": ([], 2, "direction_file_unknown"),
    "gider_listesi_tutar_isaretsiz.csv": ([], 2, "direction_file_unknown"),
    # PDF: ayrıştırıcı satırları okur ama yön/para birimi doğrulanamaz: hepsi bekler, Excel/CSV önerilir.
    "banka_pdf_metin.pdf": ([], 3, "direction_file_unknown"),
    # Adı bilinmeyen bankanın düz metin PDF'i sütunlarından tanınır (genel_ekstre): yönü ve tutarı bakiye zinciri
    # KANITLAYAN satırlar okunur (11.250,00 → 3.750,00 → 7.230,50); zincirin öncesi olmayan ilk satır bekler.
    "banka_pdf_bilinmeyen_banka.pdf": ([("2026-11-04", 750_000, "expense"), ("2026-11-05", 348_050, "income")],
                                       1, "balance_chain_start"),   # the chain's first row: its own reason since #302 (was the generic direction_unknown)
}


async def _calistir(ad: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, taban: str | None = "TRY") -> tuple[Any, list[dict[str, Any]], list[dict[str, Any]]]:
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban_para(_org: Any) -> str | None:
        return taban

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_para)
    yol = tmp_path / ad
    yol.write_bytes((KLASOR / ad).read_bytes())
    sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": yol.suffix.lstrip("."), "job_id": "j"}, AgentRunConfig())
    patch = sonuc.patch or {}
    return sonuc, list(patch.get("transactions") or []), list(patch.get("held_transactions") or [])


def test_every_fixture_has_a_stated_outcome():
    dosyalar = {p.name for p in KLASOR.iterdir() if p.suffix not in (".py", ".md")}
    assert dosyalar == set(TANIMA)
    assert set(OKUMA) <= set(TANIMA)
    assert (KLASOR / "README.md").read_text(encoding="utf-8").count("|") > 40   # her dosya için kaynak/doğrulama satırı


@pytest.mark.parametrize("ad", sorted(TANIMA))
def test_recognition_verdict_and_plain_turkish_message(ad: str):
    durum, tur, parcalar = TANIMA[ad]
    t = tani((KLASOR / ad).read_bytes(), ad)
    assert (t.durum, t.tur) == (durum, tur)
    for parca in parcalar:
        assert parca in t.ozet, t.ozet
    if durum == TANINMADI:
        assert t.satir_sayisi == 0 or t.tur is None   # reddedilen dosyadan satır çıkmaz


@pytest.mark.asyncio
@pytest.mark.parametrize("ad", sorted(OKUMA))
async def test_rows_are_read_exactly_or_held_with_a_reason(ad: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    beklenen, bekleyen_sayisi, neden = OKUMA[ad]
    sonuc, kabul, bekleyen = await _calistir(ad, tmp_path, monkeypatch)
    assert [(str(r["transaction_date"])[:10], r["amount_cents"], r["type"]) for r in kabul] == beklenen
    assert len(bekleyen) == bekleyen_sayisi
    assert all(r.get("hold_reasons") or r.get("direction_file") for r in bekleyen)
    if neden:
        assert any(neden in (r.get("hold_reasons") or []) or neden == (r.get("direction_file") or {}).get("reason") for r in bekleyen)
    # varsayılan para birimi sessiz değil: onaylı taban para birimi konduysa satır bunu söyler
    assert all(r["currency"] == "TRY" and (r.get("currency_assumed") or ad.startswith("banka_csv")) for r in kabul)
    if ad.endswith(".pdf"):
        assert "Excel (.xlsx) ya da CSV" in sonuc.detail
    sayim = (sonuc.patch or {}).get("ingest_counts")
    if sayim:
        assert sayim["unaccounted"] == 0


@pytest.mark.asyncio
async def test_without_a_confirmed_base_currency_a_statement_that_does_not_say_one_waits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _, kabul, bekleyen = await _calistir("banka_xlsx_ust_blok_toplam.xlsx", tmp_path, monkeypatch, taban=None)
    assert kabul == [] and len(bekleyen) == 3
    assert all("currency_unknown" in r["hold_reasons"] for r in bekleyen)


@pytest.mark.asyncio
async def test_a_statement_that_states_its_currency_needs_no_base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _, kabul, bekleyen = await _calistir("banka_csv_cp1254_sonda_eksi.csv", tmp_path, monkeypatch, taban=None)
    assert len(kabul) == 3 and not bekleyen and {r["currency"] for r in kabul} == {"TRY"}
    assert not any(r.get("currency_assumed") for r in kabul)


@pytest.mark.asyncio
async def test_an_html_table_named_xls_is_read_as_the_table_it_is(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _sonuc, kabul, bekleyen = await _calistir("banka_html_xls.xls", tmp_path, monkeypatch)
    # The table is read (three rows, amounts to the kuruş); the file does not say which way money moved, so none is booked.
    assert not kabul and sorted(r["amount_cents"] for r in bekleyen) == [125000, 348050, 750000]
    assert all(r["hold_reasons"] == ["direction_file_unknown"] for r in bekleyen)


def test_the_mizan_is_previewed_not_booked_and_its_total_row_is_not_an_account():
    ad = "luca_mizan_ust_baslik_toplam.xlsx"
    ozet = mizan_oku(tabloyu_sec((KLASOR / ad).read_bytes(), ad, S.MIZAN))
    assert [h.kod for h in ozet.hesaplar] == ["100", "102", "320", "600"]
    assert ozet.dengeli is True and ozet.bakiye_dengeli is True
    assert ozet.gelir_tablosu["gelir_kurus"] == 2_300_000
    assert ozet.donem is None   # başlık satırlarındaki dönem uydurulmaz


@pytest.mark.parametrize("etiket", ["TOPLAM GİRİŞ", "Toplam Çıkış", "Toplam Borç", "TOPLAM ALACAK", "Dönem Toplamı", "Total Debit"])
def test_a_totals_label_alone_is_a_summary_line(etiket: str):
    assert is_summary_phrase(etiket)


@pytest.mark.parametrize("etiket", ["Toplam fatura ödemesi", "Toplam Giriş Sigorta A.Ş.", "Total Wireless"])
def test_a_transaction_that_merely_starts_with_a_totals_word_is_not_a_summary_line(etiket: str):
    assert not is_summary_phrase(etiket)


@pytest.mark.parametrize(("kod", "borc", "alacak", "beklenen"), [
    ("102.01", 1_000, 0, ("income", 1_000)),     # banka hesabının borcu: para girdi
    ("100", 0, 500, ("expense", 500)),           # kasanın alacağı: para çıktı
    ("320", 700, 0, ("expense", 700)),           # satıcıya ödeme: kural değişmedi
    ("120", 0, 900, ("income", 900)),            # alıcıdan tahsilat: kural değişmedi
])
def test_a_cash_or_bank_account_reads_debit_as_money_in_and_other_balance_sheet_accounts_as_before(kod, borc, alacak, beklenen):
    assert tdhp.hareket(tdhp.hesap(kod), borc, alacak) == beklenen
