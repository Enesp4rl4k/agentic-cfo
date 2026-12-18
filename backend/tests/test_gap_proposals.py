"""The gap card's proposals fit the kind of item they are about (`services/gap_proposals.py`, the one table).

Seen on a printed weekly summary: a payroll payment came with "vade uzatımı için tedarikçiyle görüşülebilir".
A sentence about whom to talk to is attached only to the kinds that table lists for it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import pytest

from app.services import gap_proposals as gp
from app.services.cash_radar import _actions
from tests.test_seed_demo_org import (
    _kur,
    _load,
    _veri,
    ortam,  # noqa: F401  (fixture: demo clock, storage and the in-memory app)
)

APP = Path(__file__).resolve().parents[1] / "app"


@dataclass(frozen=True)
class Row:
    instrument: str
    counterparty: str | None
    description: str | None
    amount_cents: int = 420_344_00
    expected_date: str = "2026-12-28"
    id: str = "x1"
    due_date: str = "2026-12-28"


# One outflow of every kind, as the radar names it.
OUTFLOWS = {
    gp.SUPPLIER_INVOICE: Row("invoice", "Ana Tedarikçi A.Ş.", "Alış faturası"),
    gp.PAYROLL: Row("recurring", "Personel", "Maaş ödemeleri"),
    gp.TAX: Row("tax", "GİB / SGK", "KDV (dönem 2026-11)"),
    gp.RENT: Row("recurring", "Mal Sahibi A.Ş.", "KİRA ÖDEMESİ - MERKEZ OFİS"),
    gp.LOAN: Row("recurring", "Örnek Bankası", "Kredi taksiti"),
    gp.CHEQUE_NOTE: Row("cheque", "Ana Tedarikçi A.Ş.", "Çek no 123"),
    gp.RECURRING: Row("recurring", "Aylık Abonelik Ltd.", "Abonelik"),
    gp.UNKNOWN: Row("something_else", None, None),
}


def _pay(row: Row) -> dict:
    actions = _actions(3, (-100_000_00, 3), [], [row])
    return next(a for a in actions if a["type"] != gp.FINANCING)


@pytest.mark.parametrize(("kind", "row"), OUTFLOWS.items())
def test_every_outflow_kind_is_read_from_what_the_documents_say(kind, row) -> None:
    assert gp.payable_kind(row.instrument, row.counterparty, row.description) == kind


def test_the_table_covers_every_kind_and_each_sentence_names_only_its_own_kinds() -> None:
    assert set(gp.PAYMENT_PROPOSALS) == set(gp.PAYABLE_KINDS)
    assert set(OUTFLOWS) == set(gp.PAYABLE_KINDS)
    for kind, proposal in gp.PAYMENT_PROPOSALS.items():
        assert proposal.kinds == (kind,)
    for kind, proposal in gp.COLLECTION_PROPOSALS.items():
        assert proposal.kinds == (kind,)


# A phrase about whom to talk to or about moving a payment, and the only kinds it may be shown for.
ADVICE = {"tedarikçi": {gp.SUPPLIER_INVOICE}, "vade uzatımı": {gp.SUPPLIER_INVOICE}, "banka": {gp.LOAN},
          "ertele": {gp.PAYROLL}, "görüşül": {gp.SUPPLIER_INVOICE, gp.LOAN}, "konuş": {gp.SUPPLIER_INVOICE}}


@pytest.mark.parametrize(("kind", "row"), OUTFLOWS.items())
def test_a_phrase_about_whom_to_talk_to_is_reachable_only_for_its_allowed_kinds(kind, row) -> None:
    action = _pay(row)
    text = (action["title"] + " " + action["detail"]).replace("Ana Tedarikçi", "").lower()
    for phrase, allowed in ADVICE.items():
        if phrase in text:
            assert kind in allowed, f"{phrase!r} said about a {kind}: {text}"


@pytest.mark.parametrize("kind", [k for k in OUTFLOWS if k != gp.SUPPLIER_INVOICE])
def test_no_other_kind_is_ever_sent_to_a_supplier(kind) -> None:
    action = _pay(OUTFLOWS[kind])
    assert "tedarik" not in (action["title"] + action["detail"]).lower().replace("ana tedarikçi", "")
    assert action["type"] == gp.NOTE


def test_a_salary_says_the_fact_and_never_negotiation() -> None:
    action = _pay(OUTFLOWS[gp.PAYROLL])
    assert action["title"] == "Personel ödemesi"
    assert "bu bir personel ödemesi" in action["detail"]
    assert "ertelenmesi önerilmez" not in action["detail"] and "bakın" not in action["detail"]   # a statement, not an order


def test_tax_and_cheque_get_no_deferral_advice_and_a_loan_only_the_bank() -> None:
    for kind in (gp.TAX, gp.CHEQUE_NOTE, gp.RENT):
        detail = _pay(OUTFLOWS[kind])["detail"].lower()
        assert not re.search(r"ertele|uzat|taksit|görüş", detail), detail
    assert _pay(OUTFLOWS[gp.LOAN])["detail"].endswith("bankayla görüşülebilir.")
    assert "28" in _pay(OUTFLOWS[gp.CHEQUE_NOTE])["detail"] or "2026-12-28" in _pay(OUTFLOWS[gp.CHEQUE_NOTE])["detail"]


def test_an_unknown_item_is_named_and_never_given_a_counterparty_type() -> None:
    action = _pay(Row("something_else", "Bilinmeyen Firma", None))
    assert action["title"] == "Bu haftanın en büyük çıkışı: Bilinmeyen Firma"
    assert "tedarik" not in action["detail"]
    nameless = gp.driver_sentence(Row("something_else", None, None), 3, "₺1,00")
    assert "tedarik" not in nameless


def test_a_cheque_or_note_to_be_received_is_not_asked_to_be_paid_sooner() -> None:
    rows = [Row("cheque", "Müşteri Çek", None, 900_000_00), Row("promissory_note", "Müşteri Senet", None, 800_000_00)]
    assert gp.collection_candidates(rows) == []
    invoice = Row("invoice", "Müşteri A", None, 10_000_00)
    actions = _actions(3, (-5_000_00, 3), [*rows, invoice], [])
    assert actions[0]["title"] == "Öne çekilebilecek tahsilat: Müşteri A"


def test_the_financing_line_says_it_is_the_deepest_balance_not_the_first_gap() -> None:
    action = gp.financing_action(3, 9, "₺2.690.247,00", 2_690_247_00)
    assert action["title"] == "En düşük bakiye: eksi ₺2.690.247,00"
    assert "Açık 3. haftada başlıyor" in str(action["detail"])
    assert "9. haftanın sonunda" in str(action["detail"])
    assert "kredi limiti" not in str(action["detail"])


def test_the_advice_sentences_live_only_in_the_one_table() -> None:
    """The e-mail, the screen and the print view read `Shortfall.actions`; no other file writes these sentences."""
    for phrase in ("tedarikçiyle görüşülebilir", "bankayla görüşülebilir", "bu bir personel ödemesi", "Öne çekilebilecek tahsilat"):
        found = [p.name for p in APP.rglob("*.py") if phrase in p.read_text(encoding="utf-8")]
        assert found == ["gap_proposals.py"], (phrase, found)


async def test_no_payable_of_the_demo_company_is_sent_to_a_supplier_unless_it_is_a_supplier_invoice(ortam) -> None:  # noqa: F811
    mod = _load()
    _, kimlik = await _kur(ortam, mod)
    radar = await _veri(ortam, "/ledger/cash-radar", kimlik)
    payables = [p for w in radar["weeks"] for p in w["payables"]]
    kinds = {gp.payable_kind(p["instrument"], p["counterparty"], p["description"]) for p in payables}
    assert kinds - {gp.SUPPLIER_INVOICE}, "the demo has outflows of other kinds"
    for p in payables:
        kind = gp.payable_kind(p["instrument"], p["counterparty"], p["description"])
        row = Row(p["instrument"], p["counterparty"], p["description"], p["amount_cents"], p["expected_date"])
        action = _pay(row)
        if kind != gp.SUPPLIER_INVOICE:
            said = (action["title"] + action["detail"]).replace(p["counterparty"] or "\0", "")  # a name may itself say Tedarikçi
            assert "tedarik" not in said.lower(), (p, action)
    if radar["shortfall"]:
        sentences = [radar["shortfall"]["driver"], *[a["title"] + " " + a["detail"] for a in radar["shortfall"]["actions"]]]
        assert not [s for s in sentences if "bir tedarikçiye" in s or "kredi limiti" in s]


def test_the_runway_never_calls_a_salary_or_a_tax_a_one_off() -> None:
    from app.services.runway import _one_off

    def note(description: str) -> str:
        top = {"amount_cents": 420_467_00, "date": "2026-09-30", "description": description}
        return _one_off([{"top_out": top}], 800_000_00, "TRY")

    for repeating in ("Personel maaş ödemesi", "SGK prim ödemesi", "Ofis kirası", "Kredi taksit ödemesi"):
        assert "tek seferlik" not in note(repeating), repeating
        assert "olduğu gibi hesaba katıldı" in note(repeating)
    assert "tek seferlik olabilir" in note("Makine alımı")


def test_each_tax_line_names_its_own_office() -> None:
    sgk = _pay(Row("tax", "GİB / SGK", "SGK prim ödemesi (dönem 2026-11)"))
    kdv = _pay(Row("tax", "GİB / SGK", "KDV (dönem 2026-11)"))
    muhtasar = _pay(Row("tax", "GİB / SGK", "Muhtasar beyanname (dönem 2026-11)"))
    assert sgk["title"].startswith("SGK ödemesi:")
    assert kdv["title"].startswith("GİB ödemesi:") and muhtasar["title"].startswith("GİB ödemesi:")
    assert _pay(Row("tax", "GİB / SGK", "Başka"))["title"].startswith("Vergi veya SGK ödemesi")


async def test_no_sentence_of_the_demo_company_repeats_a_word_and_none_sends_a_salary_or_tax_to_a_supplier(ortam) -> None:  # noqa: F811
    """What /nakit-radari, /bu-hafta and the PDF show is this API answer (`Shortfall.actions`); the other surfaces add no words."""
    _, kimlik = await _kur(ortam, _load())
    radar = await _veri(ortam, "/ledger/cash-radar", kimlik)
    sentences = [radar["shortfall"]["driver"]] + [a["title"] + ". " + a["detail"] for a in radar["shortfall"]["actions"]]
    for p in (p for w in radar["weeks"] for p in w["payables"]):  # every payable as the gap's largest outflow
        row = Row(p["instrument"], p["counterparty"], p["description"], p["amount_cents"], p["expected_date"])
        action = _pay(row)
        sentences += [action["title"] + ". " + action["detail"], gp.driver_sentence(row, 3, "₺1,00")]
        if gp.payable_kind(p["instrument"], p["counterparty"], p["description"]) in (gp.PAYROLL, gp.TAX):
            assert "tedarik" not in (action["title"] + action["detail"]).lower().replace((p["counterparty"] or "\0").lower(), "")
    for text in sentences:
        words = re.findall(r"[\wçğıöşüÇĞİÖŞÜ]+", text.lower())
        assert not [a for a, b in pairwise(words) if a == b and not a.isdigit()], text

