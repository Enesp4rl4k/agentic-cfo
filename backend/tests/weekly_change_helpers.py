"""Two simulated weeks for "Geçen haftadan bu yana ne değişti": last Monday's picture is written down, then the week
happens (a payment, a new statement, a promise, a decision) and the clock moves to the next Monday."""
from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.clock import pinned
from app.models.decision import DecidedVia, DecisionKind
from app.models.held_transaction import HeldTransaction
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.services import decisions
from app.services.cash_radar import compute_cash_radar
from app.services.radar_forecast_log import record_forecast
from tests.radar_helpers import statement_meta, upload

IST = ZoneInfo("Europe/Istanbul")
WEEK_A = datetime(2026, 12, 7, 8, tzinfo=IST).astimezone(UTC)   # Monday, the picture the owner saw
WEEK_B = datetime(2026, 12, 14, 9, tzinfo=IST).astimezone(UTC)  # the next Monday
URL = "/api/v1/briefing/weekly-change"
TL_ACCOUNT = "iban:TR000001"  # the lira account both of the company's lira statements are of


async def add_item(client, org_id: str, n: int, **over: Any) -> str:
    fields: dict[str, Any] = {
        "org_id": org_id, "direction": "receivable", "instrument": "invoice", "document_id": f"inv-{n}",
        "counterparty": f"Musteri {n}", "amount_cents": 10_000_00, "paid_cents": 0, "currency": "TRY",
        "issue_date": date(2026, 11, 1), "due_date": date(2026, 12, 30), "status": "open",
    }
    fields.update(over)
    async with client._maker() as db:
        row = OpenItem(**fields)
        db.add(row)
        await db.commit()
        return row.id


async def settle(client, org_id: str, item_id: str, paid_on: date) -> None:
    """A confirmed bank movement pays the item in full (written at the pinned instant)."""
    async with client._maker() as db:
        item = await db.get(OpenItem, item_id)
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item_id, ledger_row_id=f"row-{item_id}",
                             amount_cents=item.amount_cents, method="test", status="confirmed", matched_on=paid_on))
        item.paid_cents, item.status = item.amount_cents, "settled"
        await db.commit()


async def write_picture(client, org_id: str, day: date) -> None:
    async with client._maker() as db:
        await record_forecast(db, org_id, await compute_cash_radar(db, org_id, anchor_date=day), today=day)
        await db.commit()


async def decide(client, org_id: str, user_id: str, target: str) -> str:
    async with client._maker() as db:
        row = await decisions.record_decision(
            db, org_id=org_id, kind=DecisionKind.OWNER_STATEMENT, target_type="open_item", target_id=target,
            outcome="chased", decided_via=DecidedVia.HUMAN, decided_by=user_id)
        await db.commit()
        return row.id


async def held_row(client, org_id: str, job_id: str) -> None:
    async with client._maker() as db:
        db.add(HeldTransaction(job_id=job_id, org_id=org_id, row_key="k1", payload={"hold_reasons": ["x"]}))
        await db.commit()


async def last_week(client, org_id: str) -> dict[str, str]:
    """Monday 7 December: a statement to 6 December (TRY 100.000), a receivable that falls due and is then paid,
    one that is promised for 12 December, a payable and one that is paid late; the picture is written down."""
    ids: dict[str, str] = {}
    with pinned(WEEK_A, tick=False):
        ids["old_job"] = await upload(
            client, org_id, {"amount_cents": 100_000_00, "transaction_date": "2026-12-06", "type": "income"},
            meta=statement_meta("2026-11-07", "2026-12-06", 90_000_00, 100_000_00, identity=TL_ACCOUNT), filename="eski-ekstre.csv")
        ids["paid"] = await add_item(client, org_id, 1, due_date=date(2026, 12, 10))             # will be paid in week B
        ids["promised"] = await add_item(client, org_id, 2, due_date=date(2026, 12, 11))         # promised 12 Dec, never paid
        ids["falls_due"] = await add_item(client, org_id, 3, due_date=date(2026, 12, 9))         # falls due in week B
        ids["payable_paid_early"] = await add_item(client, org_id, 4, direction="payable", due_date=date(2026, 12, 12))
        ids["payable_far"] = await add_item(client, org_id, 5, direction="payable", due_date=date(2026, 12, 30))
        await write_picture(client, org_id, date(2026, 12, 7))
    return ids


async def this_week(client, org_id: str, ids: dict[str, str], user_id: str) -> None:
    """Between the two Mondays: a payment on 10 December, a payment dated 5 December that only now reached us, a new
    statement to 13 December, a USD statement, a new invoice that was already overdue, a row waiting, a decision."""
    with pinned(WEEK_B, tick=False):
        await settle(client, org_id, ids["paid"], date(2026, 12, 10))
        await settle(client, org_id, ids["payable_paid_early"], date(2026, 12, 5))
        ids["new_job"] = await upload(
            client, org_id, {"amount_cents": 20_000_00, "transaction_date": "2026-12-13", "type": "income"},
            meta=statement_meta("2026-12-07", "2026-12-13", 100_000_00, 120_000_00, identity=TL_ACCOUNT), filename="yeni-ekstre.csv")
        ids["usd_job"] = await upload(client, org_id, meta=statement_meta("2026-12-08", "2026-12-12", 1_000_00, 5_000_00, currency="USD", identity="iban:TR000002"),
            filename="dolar.csv")
        ids["late_invoice"] = await add_item(client, org_id, 6, due_date=date(2026, 12, 8))     # learned now, due before
        ids["decision"] = await decide(client, org_id, user_id, ids["promised"])
        await held_row(client, org_id, ids["new_job"])
