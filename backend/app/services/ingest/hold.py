"""Which extracted rows may enter the books now, and which wait for a person.

The principle: when data is missing or uncertain the system says so and asks; it
never fills the gap with a default that then looks like a fact.

**Currency.** A row's currency is, in this order: what the row states, what the
document states (`_detect_currency`), else the organisation's base currency —
but only one an owner/admin CONFIRMED (a stored default is not a choice), and
marked `currency_assumed` so it stays visible — else unknown, and an unknown
currency holds the row. A currency the row states is known, whatever it is: a
foreign-currency line is admitted with its own currency, not held for differing.

**The unit of a hold.** A row whose confidence is unknown (None) or below the
bar, whose currency, direction, amount or date is unknown, waits. Rows that belong to one document (same
`document_id`) are held or released together: the two sides of one invoice must
not be split between the books and the review queue. A row with no document is
its own unit. The rest proceed: one weak row no longer holds the whole upload.
"""
from __future__ import annotations

from typing import Any

from app.core.dates import parse_transaction_date
from app.core.row_confidence import needs_review, parse_confidence
from app.services.ingest.ana_surum_para_birimi import ana_surum_para_birimi
from app.services.ingest.cells import _detect_currency
from app.services.ingest.readers import KAYNAK_OKUNAMADI

CONFIDENCE_UNKNOWN = "confidence_unknown"
CONFIDENCE_LOW = "confidence_low"
CURRENCY_UNKNOWN = "currency_unknown"
CURRENCY_UNREADABLE = "currency_unreadable"   # the source STATED a currency that cannot be read: never the base currency
DIRECTION_UNKNOWN = "direction_unknown"
# The whole file's direction could not be placed (app.parsers.direction): one question for the file.
DIRECTION_FILE = "direction_file_unknown"
AMOUNT_UNREADABLE = "amount_unreadable"
DATE_UNREADABLE = "date_unreadable"
SHEET_CONFLICT = "sheet_conflict"   # one workbook, several accounts / currencies / overlapping sheets: nothing is merged silently
DUE_DATE_UNREADABLE = "due_date_unreadable"   # a due date (vade) the file wrote and nobody could read
DATE_AMBIGUOUS = "date_ambiguous"   # 02/03/2026 and nothing in the file says day-first or month-first: asked, never guessed
AMOUNT_ZERO = "amount_zero"
LINE_UNREADABLE = "line_unreadable"
AMOUNT_UNCERTAIN = "amount_uncertain"
MALFORMED_ROW = "malformed_row"
SUMMARY_SUSPECT = "summary_suspect"   # looks like a total / carried-balance line but carries an amount
BALANCE_MISMATCH = "balance_mismatch"   # this row's balance step does not reconcile
OUTSIDE_CHAIN = "balance_outside_chain"   # no balance, in a statement whose other rows have one: nothing checks it
WITH_DOCUMENT = "document_held_together"
# The first row's amount is its own balance: a carried opening balance or a real first movement; nobody can tell (acilis_satiri).
CHAIN_END = "balance_chain_start"   # the row at the end of the balance chain: nothing to compare its balance with
OPENING_QUESTION = {"income": "opening_or_deposit", "expense": "opening_or_withdrawal", None: "opening_or_movement"}


def resolve_currency(
    rows: list[dict[str, Any]], raw_text: str, base_currency: str | None
) -> None:
    """Give each row without a currency the document's, else the confirmed base's (assumed). In place."""
    kaynak_yok = raw_text == KAYNAK_OKUNAMADI   # the stored original could not be read: no document-level evidence at all
    stated = None if kaynak_yok else _detect_currency(raw_text)
    for row in rows:
        # A statement sheet's currency is that sheet's own (rows.py `_sayfa_para_birimi`): the document text is not a
        # source for it, so a sheet that states none goes to the base currency (assumed) or waits.
        sheet_only = row.pop("currency_sheet_only", False)
        tokens = row.pop("currency_cell_tokens", None)
        row.pop("currency_from_cell", None)
        if str(row.get("currency") or "").strip() or row.get("currency_unreadable"):
            continue
        if tokens and set(tokens) != {base_currency}:
            # Other rows of this sheet write a currency in their amount cell and this one writes none: it cannot be
            # told whether it shares it or the base currency (master guessed the cell's, the base would guess the
            # other), so it waits. Only when every written currency IS the base currency is the base currency safe.
            row["currency"], row["currency_unreadable"] = None, f"satırlar: {'/'.join(tokens)}"[:20]
            row["raw_text"] = f"{row.get('raw_text', '')}{chr(10)}[para birimi] bu satır yazmıyor, sayfada {'/'.join(tokens)} anılıyor: belirsiz"
            continue
        if stated and not sheet_only:
            row["currency"] = stated
        elif orakel := _orakel_celiskisi(row, raw_text, base_currency):
            # ORACLE GUARD: the main branch read ANOTHER currency from this document's text, or from this row's own text
            # (`ana_surum_para_birimi`), or the stored original could not be read: the assumption is not accepted, the
            # row waits. It is asked whether or not a company currency is known. Without one, a DOCUMENT-level verdict (or an
            # unreadable original) makes the row `currency_unreadable`, which confirming the company currency does NOT release
            # (a `currency_unknown` row would be released in that currency); only the row's OWN text is left to
            # `held_rows.fill_currency`, which asks the same question against the currency being confirmed. The oracle never
            # sets a currency.
            row["currency"], row["currency_unreadable"] = None, f"belge: {orakel}"[:20]
            row["raw_text"] = f"{row.get('raw_text', '')}{chr(10)}[para birimi] belge/satır metni: {orakel}, taban {base_currency or 'yok'}: belirsiz"
        elif base_currency:
            row["currency"] = base_currency
            row["currency_assumed"] = True
        else:
            row["currency"] = None


def _orakel_celiskisi(row: dict[str, Any], raw_text: str, base_currency: str | None) -> str | None:
    """What stops an assumed currency: the original unreadable, or the main branch reading another currency than the base
    from the document's text or from this row's own text. None when nothing does."""
    if raw_text == KAYNAK_OKUNAMADI:
        return "okunamadı"
    # The row's own text is compared with a base currency that exists: with none, the row waits as `currency_unknown`
    # and `held_rows.fill_currency` asks the same question against the currency being confirmed, so either order
    # of "upload" and "confirm the company currency" holds the same rows.
    for metin in (raw_text, str(row.get("raw_text") or "") if base_currency else ""):
        if (orakel := ana_surum_para_birimi(metin)) and orakel != base_currency:
            return orakel
    return None


def row_reasons(row: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    confidence = parse_confidence(row.get("confidence"))
    if confidence is None:
        reasons.append(CONFIDENCE_UNKNOWN)
    elif needs_review(confidence):
        reasons.append(CONFIDENCE_LOW)
    if row.get("currency_unreadable"):
        reasons.append(CURRENCY_UNREADABLE)
    elif not str(row.get("currency") or "").strip():
        reasons.append(CURRENCY_UNKNOWN)
    if row.get("amount_uncertain"):
        reasons.append(AMOUNT_UNCERTAIN)
    if row.get("line_unreadable"):
        reasons.append(LINE_UNREADABLE)
    if row.get("zero_amount"):
        reasons.append(AMOUNT_ZERO)
    if row.get("malformed_row"):
        reasons.append(MALFORMED_ROW)
    if row.get("summary_suspect"):
        reasons.append(SUMMARY_SUSPECT)
    elif row.get("balance_mismatch"):
        reasons.append(BALANCE_MISMATCH)
    if row.get("outside_chain"):
        reasons.append(OUTSIDE_CHAIN)
    if row.get("opening_question"):
        reasons.append(OPENING_QUESTION.get(row.get("type"), OPENING_QUESTION[None]))
    if row.get("direction_file"):
        reasons.append(DIRECTION_FILE)
    elif row.get("type") not in ("income", "expense") and not row.get("balance_mismatch") and not row.get("outside_chain"):
        reasons.append(CHAIN_END if row.get("chain_end") and not row.get("opening_question") else DIRECTION_UNKNOWN)  # income or expense is never assumed
    if "amount_cents" in row and row["amount_cents"] is None:
        reasons.append(AMOUNT_UNREADABLE)
    # A date nobody could read is not "today": the row waits (and so stays out of
    # every total) until a person gives it a date.
    if row.get("sheet_conflict"):
        reasons.append(SHEET_CONFLICT)
    if row.get("due_date_unreadable"):
        reasons.append(DUE_DATE_UNREADABLE)
    if row.get("date_ambiguous"):
        reasons.append(DATE_AMBIGUOUS)
    elif parse_transaction_date(row.get("transaction_date"))[1]:
        reasons.append(DATE_UNREADABLE)
    return reasons


def split_uncertain(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(accepted, held). Held rows carry `hold_reasons`; a document is never split."""
    reasons = [row_reasons(r) for r in rows]
    held_documents = {
        r.get("document_id") for r, why in zip(rows, reasons, strict=True)
        if why and r.get("document_id")
    }
    accepted: list[dict[str, Any]] = []
    held: list[dict[str, Any]] = []
    for row, why in zip(rows, reasons, strict=True):
        if not why and row.get("document_id") in held_documents:
            why = [WITH_DOCUMENT]
        if why:
            held.append({**row, "hold_reasons": why})
        else:
            accepted.append(row)
    return accepted, held
