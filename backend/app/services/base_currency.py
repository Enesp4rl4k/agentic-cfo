"""The company currency: the one function that confirms it.

The stored `Organization.base_currency` is only a column default until a person says it is theirs. Confirming is a
decision (owner or admin, recorded with before and after): the same function serves the API
(`POST /org/base-currency`) and the demo seed, so a company that is "confirmed" is confirmed the same way
wherever it came from, with a decision record, and never by writing the column.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision import DecidedVia, DecisionKind
from app.models.organization import Organization
from app.services import held_rows
from app.services.decisions import record_decision
from app.services.ingest.currencies import is_currency_code
from app.services.ledger_base import rows_left_out_by_change


class InvalidCurrency(ValueError):
    """The code is not a three-letter currency code."""


class ChangeNeedsAcknowledgement(Exception):
    """Existing ledger rows would leave the headline: a person has to say they know."""

    def __init__(self, was: str | None, code: str, rows_left_out: int) -> None:
        super().__init__(f"{rows_left_out} rows would leave the {code} totals")
        self.was, self.code, self.rows_left_out = was, code, rows_left_out


async def confirm_base_currency(
    db: AsyncSession, org: Organization, *, user_id: str, currency: str, acknowledge_change: bool = False,
) -> dict[str, Any]:
    """Confirm `currency` as the company currency, in one transaction (committed here).

    The confirmation, the currency filled on the rows that waited for it, the rows released by it and the
    decisions for each. Rows previously admitted as `currency_assumed` keep the currency they were stored with;
    they are returned in `assumed_for_review`, never rewritten.
    """
    code = currency.strip().upper()
    if not is_currency_code(code):
        raise InvalidCurrency(code)
    was, left_out = await rows_left_out_by_change(db, org.id, code)
    if left_out and not acknowledge_change:
        raise ChangeNeedsAcknowledgement(was, code, left_out)
    before = {"currency": org.base_currency, "confirmed": org.base_currency_confirmed_at is not None}
    org.base_currency = code
    org.base_currency_confirmed_at = datetime.now(UTC)
    org.base_currency_confirmed_by = user_id
    await record_decision(
        db, org_id=org.id, kind=DecisionKind.BASE_CURRENCY_CONFIRMATION, target_type="organization",
        target_id=org.id, outcome=code, decided_via=DecidedVia.HUMAN, decided_by=user_id,
        before=before, after={"currency": code, "confirmed": True, **({"acknowledged_rows_left_out": left_out} if left_out else {})},
    )
    released, jobs = await held_rows.fill_currency(db, org.id, user_id, code)
    review = await held_rows.assumed_under_other_currency(db, org.id, code)
    await db.commit()
    released["ledger"] = await held_rows.append_released(db, jobs)
    return {"currency": code, "confirmed": True, "released": released, "assumed_for_review": review}
