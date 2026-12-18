"""Pilot rehearsal 5 (2026-12-18), finding 7: a one-row statement that opens on another statement's closing balance."""
from __future__ import annotations

from app.services.bank_accounts import _records, latest_statement
from app.services.bank_balance import assess, single_row

ROW = {"transaction_date": "2026-12-17", "amount_cents": 700_000, "type": "income", "balance_cents": 6_500_000, "currency": "TRY"}


def _job(job_id: str, name: str, closing: int, opening: int, proof: dict, *, start="2026-12-12", end="2026-12-17", basis="assumed"):
    meta = {"closing_balance": {"date": end, "balance_cents": closing} if basis else None,
            "statement_extent": {"start": start, "end": end, "opening_cents": opening, "closing_cents": closing} if basis else None,
            "balance_proof": {"basis": basis, "currency": "TRY", "identity": "iban:TR33", "points": {end: closing}, **proof}}
    return (job_id, name, meta)


def test_a_one_row_statement_keeps_the_row_it_states_and_says_it_cannot_chain():
    proof = assess([ROW], {}, identity="iban:TR33")
    assert proof["basis"] is None and proof["reason"] == "tek satırlı ekstre: bakiye zinciri kurulamıyor"
    assert proof["single_row"] == {"date": "2026-12-17", "balance_cents": 6_500_000, "opening_cents": 5_800_000}


def test_a_row_whose_direction_nobody_stated_is_not_kept():
    assert single_row([{**ROW, "type": None}]) is None
    assert single_row([{**ROW, "direction_from_balance": True}]) is None
    assert single_row([{**ROW, "hold_reasons": ["sign_unconfirmed"]}]) is None
    assert single_row([ROW, ROW]) is None


def _jobs(single_opening: int):
    first = _job("a", "ek-a.csv", 5_800_000, 6_000_000, {}, start="2026-12-12", end="2026-12-17")
    solo = ("b", "ek-b.csv", {"balance_proof": {
        "basis": None, "has_balances": True, "currency": "TRY", "identity": "iban:TR33", "reason": "tek satırlı ekstre: bakiye zinciri kurulamıyor",
        "single_row": {"date": "2026-12-17", "balance_cents": 6_500_000, "opening_cents": single_opening}}})
    return [first, solo]


def test_the_one_row_statement_opening_on_the_proven_closing_balance_gives_the_same_day_balance():
    proven, excluded = _records(_jobs(5_800_000))
    assert excluded == []
    picked, note = latest_statement(proven)
    assert (picked["filename"], picked["balance_cents"], note) == ("ek-b.csv", 6_500_000, None)
    assert picked["basis"] == "assumed" and "ek-a.csv" in picked["reason"]


def test_a_one_row_statement_that_opens_on_nothing_proven_stays_out_with_its_reason():
    proven, excluded = _records(_jobs(5_700_000))
    assert [p["filename"] for p in proven] == ["ek-a.csv"]
    assert [(e["filename"], e["reason"]) for e in excluded] == [("ek-b.csv", "tek satırlı ekstre: bakiye zinciri kurulamıyor")]
