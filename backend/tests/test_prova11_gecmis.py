"""Prova 11 bulgu 2 and 7: the decision history says what the person chose, in their words; no "belirsiz" for a known basis.

The audit table at the bottom lists every answer a person gives and the sentence the history writes for it.
"""

from __future__ import annotations

import pytest

from app.services.decision_history_question import outcome_text, question_answer
from app.services.decision_snapshot_labels import snapshot_lines
from app.services.held_rows import _snapshot
from app.services.ingest.recognize import DUZ_YAZI_METNI
from tests.test_ingest import tani


def _held(reason: str) -> dict:
    """The decision's `before` exactly as `resolve_uncommitted` writes it for a held row."""
    return _snapshot({"amount_cents": 4_829_600, "currency": "TRY", "type": "income", "transaction_date": "2026-12-02", "hold_reasons": [reason]})


@pytest.mark.parametrize(("reason", "words"), [
    ("opening_or_deposit", "Devir bakiyesi olarak işaretlendi; gelir sayılmadı"),
    ("opening_or_withdrawal", "Devir bakiyesi olarak işaretlendi; gider sayılmadı"),
    ("opening_or_movement", "Devir bakiyesi olarak işaretlendi; hareket sayılmadı"),
])
def test_the_opening_balance_answer_is_written_as_the_choice_not_as_a_rejection(reason, words):
    question, answer = question_answer("held_row_resolution", "rejected", None, _held(reason))
    assert answer == words
    assert question.startswith("Bu satır dönem başı devir bakiyesi mi")
    assert "Reddedildi" not in answer and "Hayır" not in answer


def test_the_badge_word_of_an_opening_balance_answer_is_not_rejected():
    assert outcome_text("held_row_resolution", "rejected", _held("opening_or_withdrawal")) == "Devir bakiyesi"
    assert outcome_text("held_row_resolution", "rejected", _held("amount_uncertain")) is None
    assert outcome_text("held_row_resolution", "released", _held("opening_or_deposit")) is None
    assert outcome_text("settlement_match", "rejected", None) is None


def test_a_rejected_row_with_another_reason_keeps_its_plain_words():
    assert question_answer("held_row_resolution", "rejected", None, _held("date_unreadable"))[1] == "Hayır: toplamlara girmedi"
    assert question_answer("held_row_resolution", "rejected", None, None)[1] == "Hayır: toplamlara girmedi"


def test_a_row_released_as_a_real_movement_is_still_a_yes():
    assert question_answer("held_row_resolution", "released", {"type": "income"}, _held("opening_or_deposit"))[1] == "Evet: toplamlara girdi · Yön: Gelir"


@pytest.mark.parametrize(("basis", "word"), [("known", "Kanıtlı"), ("assumed", "Varsayıma dayanıyor")])
def test_a_known_basis_is_never_written_as_belirsiz(basis, word):
    assert snapshot_lines({"state": "verified", "basis": basis}) == [f"Dayanak: {word}"]


def test_a_basis_nobody_named_is_still_said_as_unknown_rather_than_as_its_code():
    assert snapshot_lines({"basis": "zzz_new_code"}) == ["Dayanak: belirsiz"]


def test_plain_text_gets_one_short_refusal_with_the_way_out():
    t = tani("Toplantı notları, bugün konuştuk. Kira artışı konusunda, mali müşavirle görüşülecek\nYarın banka aranacak\n".encode(), "notlar.txt")
    assert t.ozet == DUZ_YAZI_METNI and len(t.ozet) < 330
    assert "Excel" in t.ozet and "Cari" not in t.ozet and ".." not in t.ozet


# The audit: (kind, outcome, before, after) -> what the history writes. A person's choice is never written as its opposite.
AUDIT = [
    ("held_row_resolution", "released", None, {"type": "expense"}, "Evet: toplamlara girdi · Yön: Gider"),
    ("held_row_resolution", "corrected_released", None, {"type": "income"}, "Evet, düzeltilerek: toplamlara girdi · Yön: Gelir"),
    ("held_row_resolution", "rejected", _held("amount_uncertain"), None, "Hayır: toplamlara girmedi"),
    ("held_row_resolution", "rejected", _held("opening_or_deposit"), None, "Devir bakiyesi olarak işaretlendi; gelir sayılmadı"),
    ("duplicate_resolution", "kept_separate", None, None, "Hayır, ayrı bir kayıt: toplamlarda sayıldı"),
    ("duplicate_resolution", "same_document", None, None, "Evet, aynı kayıt: ikinci kez sayılmadı"),
    ("duplicate_resolution", "same_document", None, {"rows": 5}, "Evet, aynı kayıtlar: 5 satır ikinci kez sayılmadı"),
    ("duplicate_resolution", "kept_separate", None, {"rows": 5}, "Hayır, ayrı kayıtlar: 5 satır toplamlarda sayıldı"),
    ("account_identity", "same", None, None, "Aynı hesap: tek hesap sayıldı"),
    ("account_identity", "different", None, None, "Farklı hesaplar: bakiyeleri ayrı hesap olarak sayıldı"),
    ("own_transfer", "confirm", None, None, "Evet, kendi hesaplarım arasında aktarım: iki satır da toplamlara girmedi"),
    ("own_transfer", "reject", None, None, "Hayır, aktarım değil: satırlar toplamlarda sayıldı"),
    ("settlement_match", "confirmed", None, None, "Evet, ödeme bu kalemi kapattı: kalem haftalardan çıkarıldı"),
    ("settlement_match", "rejected", None, None, "Hayır, ödeme bu kalemle ilgili değil: kalem haftalarda sayılmaya devam ediyor"),
    ("base_currency_confirmation", "TRY", None, None, "TRY olarak onaylandı"),
    ("file_direction_answer", "only_income", None, None, "Hepsi gelir"),
    ("file_direction_answer", "mixed", None, None, "Karışık"),
]


@pytest.mark.parametrize(("kind", "outcome", "before", "after", "words"), AUDIT)
def test_audit_every_answer_type_has_its_own_words(kind, outcome, before, after, words):
    assert question_answer(kind, outcome, after, before)[1] == words
