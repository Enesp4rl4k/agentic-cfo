"""Shared scaffolding for API tests that need a real app on an in-memory DB.

The same client fixture, sign-up helper and sample report were copied into
each new test file, and the copies were enough to fail the pull request's
duplication gate. One definition here; each file keeps a three-line fixture
that names it.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from httpx import ASGITransport, AsyncClient

from tests.db_helpers import gecici_veritabani

PAROLA = "StrongPassword123!"


@asynccontextmanager
async def bellek_istemcisi() -> AsyncIterator[AsyncClient]:
    """The app on a fresh schema; `client._maker` opens sessions on it."""
    from app.database import get_db
    from app.main import app

    async with gecici_veritabani() as maker:
        async def _override():
            async with maker() as session:
                yield session

        app.dependency_overrides[get_db] = _override
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                c._maker = maker  # type: ignore[attr-defined]
                # The name older API tests seed through.
                c._test_sessionmaker = maker  # type: ignore[attr-defined]
                yield c
        finally:
            # What the requests spawned (the audit row, an auto-chain) ends here, before the database and the test's
            # event loop go: a task still inside `AsyncSession.close()` when the loop closed was cancelled there, and
            # the pool logged "Exception during reset or similar" and left the connection to the garbage collector.
            await arka_plan_bitsin()
            app.dependency_overrides.clear()


async def kullanici(
    client: AsyncClient, email: str, *, attach_org: bool = True, role: str = "owner",
) -> tuple[dict[str, str], str | None, str]:
    """Register, optionally attach a fresh organisation, sign in.

    Returns (auth headers, org id or None, user id). The login comes after the
    org is attached so the token carries it.
    """
    from sqlalchemy import select

    from app.models.organization import Organization
    from app.models.user import User

    await client.post("/api/v1/auth/register",
                      json={"email": email, "password": PAROLA, "full_name": "T"})
    async with client._maker() as db:  # type: ignore[attr-defined]
        user = (await db.execute(select(User).where(User.email == email))).scalar_one()
        if role != "analyst":
            user.role = role
        org_id: str | None = None
        if attach_org:
            org = Organization(name=email, slug=email.split("@")[0])
            db.add(org)
            await db.flush()
            user.org_id = org.id
            org_id = org.id
        user_id = user.id
        await db.commit()
    token = (await client.post("/api/v1/auth/login",
                               json={"email": email, "password": PAROLA})).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}, org_id, user_id


def ornek_rapor(*, runway: float = 9.5) -> dict[str, Any]:
    """A stored full report in production shape.

    The stored report is LIRA (report_agent._fmt divides the pipeline's
    cents); load_pnl_cashflow_forecast converts money to kuruş, so assertions
    on derived figures read kuruş.
    """
    return {
        "pnl": {
            "currency": "TRY",
            "revenue": 12_000_000,
            "total_opex": 8_000_000,
            "net_margin": 0.2,
            "opex": {"salary": 4_000_000, "rent": 1_000_000},
        },
        # Twelve months of records: what a "12-month" figure rests on (decision_packet.FULL_YEAR_MONTHS).
        "cashflow": {
            "net_change": 500_000,
            "monthly_series": [{"month": f"2025-{m:02d}", "net": 41_666} for m in range(1, 13)],
        },
        "forecast": {
            "scenarios": {
                "base": {"runway_months": runway, "twelve_month_net": 3_000_000},
            }
        },
    }


async def arka_plan_bitsin(zaman_asimi: float = 5.0) -> None:
    """Wait for tasks started with app.core.background.spawn.

    A continuation spawned by one test otherwise outlives it and lands in the
    next test's stand-ins — which is how an approval test turned flaky.
    """
    import asyncio

    from app.core.background import _RUNNING

    bekleyen = [t for t in list(_RUNNING) if not t.done()]
    if bekleyen:
        await asyncio.wait(bekleyen, timeout=zaman_asimi)


def by_number(column: Any, number: str) -> Any:
    """`column` holds this invoice number, bare or inside an `inv:<side>:<party>:<number>` key (G23)."""
    from sqlalchemy import or_

    return or_(column == number, column.like(f"inv:_:%:{number}"))


async def emailed_token(client: AsyncClient, kind: str, email: str) -> str:
    """The one-time token in the newest `kind` e-mail the outbox holds for `email`.

    A token is never stored in the clear, so the outbox row that carries the link is the only
    place a test can read it from (until the row is delivered and its body removed)."""
    import re

    from sqlalchemy import select

    from app.models.outbox_message import OutboxMessage

    async with client._maker() as db:  # type: ignore[attr-defined]
        rows = (
            await db.execute(
                select(OutboxMessage)
                .where(OutboxMessage.kind == kind, OutboxMessage.recipient == email)
                .order_by(OutboxMessage.created_at.desc())
            )
        ).scalars().all()
    assert rows, f"no {kind} e-mail queued for {email}"
    found = re.search(r"token=([0-9a-f]{64})", rows[0].body)
    assert found, "the e-mail carries no token"
    return found.group(1)


def no_company_erased(monkeypatch: Any) -> None:
    """Every company is live for the tombstone check a Redis writer makes (`redis_write_allowed`). That check reads
    the application's own database engine, which a test with a database of its own does not point it at."""
    from app.services.privacy import tombstone

    async def _live(_org_id: str | None) -> bool:
        return False

    monkeypatch.setattr(tombstone, "org_erased_now", _live)
