"""A row whose direction was settled AFTER the parser read it gets its category then.

A parser that cannot see the direction of a line (a plain-text PDF with one amount column) hands the row over with no type, so
`_statement_to_transactions` leaves its category empty ("chosen once a person gives the direction"). `settle_rows` can then
settle the direction from the statement's own balance chain; the category has to follow, or the row reaches the ledger with
nothing in a column that cannot be empty (the whole analysis failed with an `IntegrityError` on the last step)."""
from __future__ import annotations

from typing import Any

from app.services.ingest.categories import _guess_category


def fill_categories(transactions: list[dict[str, Any]]) -> None:
    """Same rule as a row whose direction was known at the start: the description decides within the direction's categories."""
    for tx in transactions:
        if tx.get("category") is None and tx.get("type") in ("income", "expense"):
            tx["category"] = _guess_category(str(tx.get("description") or ""), tx["type"])
