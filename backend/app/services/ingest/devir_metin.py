"""A carried-over opening balance in a text-read statement (a PDF read as lines) is recognised by the SAME function as in a table.

`acilis_satiri.devir_satirlari` says which rows are a carry-over ("Devir Bakiye", "Önceki dönem bakiyesi" ...: the amount is the row's own
balance, nothing moved) and which first rows may be one (asked). A table reader skips the first kind; a text reader used to turn both into a
question. Now the first kind is set aside the same way: its balance still starts the chain (its amount is hidden from the arithmetic), and
the line leaves the rows with its reason, counted among the skipped lines. The second kind stays a question, as in a table.
"""
from __future__ import annotations

from typing import Any

from app.parsers.acilis_satiri import OPENING_REASON, devir_satirlari, tr_para
from app.services.ingest.okuma import ReadLedger


def acilis_isaretle(transactions: list[dict[str, Any]], ayir: bool, zincirler: list[list[int]] | None = None) -> None:
    """Mark the carry-over rows (`opening_balance`; their amount is hidden from the chain) and the rows that may be one (`opening_question`).
    Without `ayir` (the rows cannot be removed afterwards: a document, not a statement) a carry-over is asked as before.
    `zincirler`: the row positions of each account's own chain (metin_gruplari); a carry-over starts ITS chain. Default: one chain."""
    opening: set[int] = set()
    ask: set[int] = set()
    for chain in zincirler if zincirler is not None else [list(range(len(transactions)))]:
        o, a = devir_satirlari(
            [str(r.get("description") or "") for r in transactions], [r.get("amount_cents") for r in transactions],
            [r.get("balance_cents") for r in transactions], [r.get("transaction_date") for r in transactions], chain,
        )
        opening |= o
        ask |= a
    for i in ask | (set() if ayir else opening):
        transactions[i]["opening_question"] = True
    for i in opening if ayir else ():
        transactions[i].update({"opening_balance": True, "opening_amount_cents": transactions[i].get("amount_cents"), "amount_cents": None})


def acilis_ayir(rows: list[dict[str, Any]], satirlar: list[Any], ledger: ReadLedger) -> tuple[list[dict[str, Any]], list[Any]]:
    """`rows` and the parser's lines (aligned 1:1) without the carry-over rows; each is counted as a skipped line with its reason.
    The file's one direction question, written on the first row, moves to the first row that is left."""
    keep = [i for i, r in enumerate(rows) if not r.get("opening_balance")]
    if len(keep) == len(rows):
        return rows, satirlar
    for i, r in enumerate(rows):
        if r.get("opening_balance"):
            at_an_end = not keep or i < keep[0] or i > keep[-1]
            if at_an_end and r.get("balance_cents") is not None:
                ledger.opening_balances.append(r["balance_cents"])
            amount = r.pop("opening_amount_cents", None) or 0
            ledger.skip_summary(str(r.get("description") or ""), str(r.get("transaction_date") or "")[:10], OPENING_REASON.format(amount=tr_para(amount)))
    question = rows[0].pop("direction_question", None) if rows and rows[0].get("opening_balance") else None
    kept_rows = [rows[i] for i in keep]
    if question is not None and kept_rows:
        kept_rows[0]["direction_question"] = question
    ledger.emitted = len(kept_rows)
    return kept_rows, [satirlar[i] for i in keep]
