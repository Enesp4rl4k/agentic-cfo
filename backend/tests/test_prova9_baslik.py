"""Prova 9, bulgu 1 ve 2: tek kalem girilince rahatlatıcı başlık gelmez; başlık ve kutu aynı değerden gelir.

Rakamlar elle yazıldı (lira). Saat testte 2026-11-25'e sabit (`tests/conftest.py`).
"""
from __future__ import annotations

from datetime import date

import pytest_asyncio

from app.services.cash_radar import compute_cash_radar
from app.services.essential_obligations import (
    essential_category,
    missing_essentials,
    missing_phrase_tr,
)
from app.services.monday_sentences import _generate_deterministic_sentences
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement_meta as _stmt
from tests.radar_helpers import upload
from tests.test_cash_radar import _purchase as _alis
from tests.test_cash_radar import _sale as _satis
from tests.test_cash_radar import _upload as _belge

ANCHOR = date(2026, 11, 25)
IBAN_A = "iban:TR640006200012345678901234"


@pytest_asyncio.fixture
async def radar_client():
    async with bellek_istemcisi() as c:
        yield c


async def _radar_with(client, email: str, *rows):
    _, org_id, _ = await kullanici(client, email)
    await upload(client, org_id, meta=_stmt("2026-09-01", "2026-11-24", 1_000_00, 100_000_00, identity=IBAN_A), filename="a.csv")
    if rows:
        await _belge(client, org_id, *rows)
    async with client._maker() as db:
        return await compute_cash_radar(db, org_id, anchor_date=ANCHOR)


def test_the_essential_categories_are_read_from_the_ledgers_own_keyword_rules():
    assert essential_category("Ahmet Bey", "Ofis kirası Aralık") == "rent"
    assert essential_category("Personel", "Aralık maaş ödemesi") == "payroll"
    assert essential_category("Vergi Dairesi", "KDV tahakkuk") == "tax"
    assert essential_category("SGK", "Aralık primi") == "tax"
    assert essential_category("Tedarikci Ltd", "e-Fatura F-1") is None
    assert missing_phrase_tr(["rent", "payroll", "tax"]) == "kira, maaş ve vergi"
    assert missing_phrase_tr(["tax"]) == "vergi" and missing_phrase_tr([]) == ""


async def test_one_entered_payment_does_not_clear_the_not_entered_warning(radar_client):
    radar = await _radar_with(radar_client, "p9a@example.com", _alis("F-9", 18_000_00, "2026-12-02"))
    assert radar.entered_items == 1 and radar.verdict["state"] == "clear"
    assert radar.missing_essentials == ["rent", "payroll", "tax"]
    assert radar.verdict["evidence"] == "partial" and radar.verdict["missing"] == ["rent", "payroll", "tax"]


async def test_one_entered_invoice_does_not_clear_the_not_entered_warning(radar_client):
    radar = await _radar_with(radar_client, "p9b@example.com", _satis("F-1", 25_000_00, "2026-12-03"))
    assert radar.entered_items == 1 and radar.verdict["evidence"] == "partial"
    assert radar.missing_essentials == ["rent", "payroll", "tax"]


async def test_each_category_leaves_the_missing_list_only_when_an_item_of_it_is_entered(radar_client):
    kira = _alis("K-1", 20_000_00, "2026-12-01", vendor="Ofis Kirasi A.S.")
    radar = await _radar_with(radar_client, "p9c@example.com", kira)
    assert radar.missing_essentials == ["payroll", "tax"] and radar.verdict["evidence"] == "partial"


async def test_with_rent_payroll_and_tax_entered_the_evidence_is_entered(radar_client):
    rows = (
        _alis("K-1", 20_000_00, "2026-12-01", vendor="Ofis Kirasi A.S."),
        _alis("M-1", 90_000_00, "2026-12-05", vendor="Personel Maas Odemesi"),
        _alis("V-1", 30_000_00, "2026-12-08", vendor="Vergi Dairesi KDV tahakkuk"),
    )
    radar = await _radar_with(radar_client, "p9d@example.com", *rows)
    assert radar.missing_essentials == [] and radar.verdict["evidence"] == "entered" and radar.verdict["missing"] == []


async def test_nothing_entered_is_history_with_everything_missing(radar_client):
    radar = await _radar_with(radar_client, "p9e@example.com")
    assert radar.verdict["evidence"] == "history" and radar.missing_essentials == ["rent", "payroll", "tax"]


def test_the_verdict_with_no_word_on_the_missing_list_is_not_reassuring():
    from app.services.radar_verdict import cash_verdict

    class _Opening:
        as_of, age_days, stale = "2026-11-24", 1, False

    told_nothing = cash_verdict(100_000_00, _Opening(), None, 3)
    assert told_nothing["evidence"] == "partial" and told_nothing["missing"] == ["rent", "payroll", "tax"]
    assert cash_verdict(100_000_00, _Opening(), None, 3, [])["evidence"] == "entered"


def test_the_monday_briefing_names_what_is_missing_and_never_says_no_action_is_needed():
    base = {
        "net_change_cents": 0, "end_balance_cents": 610_490_35, "starting_cash_cents": 610_490_35, "approaching_title": "",
        "approaching_amount_cents": 0, "approaching_date": None, "action_title": "", "action_detail": "", "action_amount_cents": 0,
    }
    s1, _, s3 = _generate_deterministic_sentences(**base, missing_essentials=("rent", "payroll", "tax"))
    assert "kira, maaş ve vergi girilmedi" in s1 and "Radardaki kalemlere göre bu hafta kasada büyük bir hareket görünmüyor" not in s1
    assert "Radardaki kalemlerle bu hafta nakit açığı görünmüyor" not in s3 and "kira, maaş ve vergi girilmedi" in s3
    _, _, s3_tax = _generate_deterministic_sentences(**base, missing_essentials=("tax",))
    assert "vergi girilmedi" in s3_tax and "kira" not in s3_tax


def test_missing_essentials_reads_any_payable_like_object():
    class P:
        def __init__(self, c, d):
            self.counterparty, self.description = c, d

    assert missing_essentials([P("X", "Aralık kirası")]) == ["payroll", "tax"]


# --- bulgu 2: the lowest week is its own value -----------------------------------------------------------------

async def test_the_gap_names_both_the_first_week_below_zero_and_the_week_of_the_lowest_balance(radar_client):
    # 1.000,00 lira: a 1.200,00 payment in week 2 (-200,00), another 500,00 in week 5: the lowest end balance is -700,00 in week 5.
    _, org_id, _ = await kullanici(radar_client, "p9f@example.com")
    await upload(radar_client, org_id, meta=_stmt("2026-09-01", "2026-11-24", 500_00, 1_000_00, identity=IBAN_A), filename="a.csv")
    await _belge(radar_client, org_id, _alis("T-1", 1_200_00, "2026-12-03"), _alis("T-2", 500_00, "2026-12-24"))
    async with radar_client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
    gap = radar.shortfall
    assert gap is not None and gap.week == 2 and gap.shortfall_cents == 700_00
    assert gap.lowest_week == 5
    lowest = min(radar.weeks, key=lambda w: w.end_balance_cents)
    assert lowest.week == gap.lowest_week and -lowest.end_balance_cents == gap.shortfall_cents
    assert (lowest.start_date, lowest.end_date) == (gap.lowest_week_start, gap.lowest_week_end)
    assert radar.weeks[gap.week - 1].end_balance_cents == -200_00  # week 2 is NOT the lowest figure
    box = next(a for a in gap.actions if a["type"] == "financing")
    assert "2. haftada başlıyor" in box["detail"] and "5. haftanın sonunda" in box["detail"]


async def test_the_api_carries_the_lowest_week(radar_client):
    headers, org_id, _ = await kullanici(radar_client, "p9g@example.com")
    await upload(radar_client, org_id, meta=_stmt("2026-09-01", "2026-11-24", 500_00, 1_000_00, identity=IBAN_A), filename="a.csv")
    await _belge(radar_client, org_id, _alis("T-1", 1_200_00, "2026-12-03"), _alis("T-2", 500_00, "2026-12-24"))
    resp = await radar_client.get("/api/v1/ledger/cash-radar", headers=headers)
    body = resp.json()["data"]
    assert resp.status_code == 200, body
    assert body["shortfall"]["week"] == 2 and body["shortfall"]["lowest_week"] == 5


def test_a_gap_action_of_a_later_week_is_not_called_this_weeks_item():
    base = {
        "net_change_cents": 0, "end_balance_cents": 48_626_00, "starting_cash_cents": 48_626_00, "approaching_title": "",
        "approaching_amount_cents": 0, "approaching_date": None, "action_title": "Kira ödemesi",
        "action_detail": "7. haftadaki ₺11.458,00 ödemesi o haftanın en büyük çıkışı.", "action_amount_cents": 11_458_00,
    }
    later = " ".join(_generate_deterministic_sentences(**base, action_week=7))
    assert "bu haftanın kalemi değil" in later and "Bu hafta radarda öne çıkan kalem" not in later
    now = " ".join(_generate_deterministic_sentences(**base, action_week=1))
    assert "Bu hafta radarda öne çıkan kalem" in now
