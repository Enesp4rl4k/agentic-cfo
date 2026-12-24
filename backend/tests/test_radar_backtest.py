"""The forecast scorecard answers 200 for every member, with the reason when there is nothing to compare (finding 6).

It used to be a route the screen called and the server never had: the Raporlar page showed
"okunamadı" to every customer. "Nothing yet" is a tier and a sentence, never a 404.
"""
from __future__ import annotations

from datetime import date

import pytest_asyncio

from app.models.cash_radar_snapshot import CashRadarSnapshot
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import BURN, statement_meta, upload

DAY = date(2026, 3, 31)
URL = "/api/v1/pilot/radar-backtest"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _statement(client, org_id: str, closing: int = 100_000_00) -> None:
    await upload(client, org_id, *BURN, filename="ekstre.pdf",
                 meta=statement_meta("2026-01-01", "2026-03-31", closing + 90_000_00, closing))


async def _snapshot(client, org_id: str, end_balance: int, starting_cash: int | None = 90_000_00) -> None:
    from datetime import timedelta

    weeks = [{"end_date": (DAY - timedelta(days=7 * (3 - i))).isoformat(), "end_balance_cents": 0} for i in range(4)]
    weeks[3] = {"end_date": DAY.isoformat(), "end_balance_cents": end_balance}
    async with client._maker() as db:
        db.add(CashRadarSnapshot(org_id=org_id, anchor_date=DAY - timedelta(days=27),
                                 snapshot_hash="h", snapshot_json={"weeks": weeks, "starting_cash_cents": starting_cash}))
        await db.commit()


async def test_a_company_with_no_data_gets_an_answer_not_a_404(client):
    headers, _, _ = await kullanici(client, "b1@example.com")
    res = await client.get(URL, headers=headers)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["accuracy_tier"] == "NO_ACTUAL" and data["variance_cents"] is None and data["summary"]


async def test_a_proven_balance_without_an_earlier_forecast_says_so(client):
    headers, org_id, _ = await kullanici(client, "b2@example.com")
    await _statement(client, org_id)
    data = (await client.get(URL, headers=headers)).json()["data"]
    assert data["accuracy_tier"] == "NO_FORECAST_SNAPSHOT"
    assert data["actual_proven_balance_cents"] == 100_000_00 and data["projected_end_balance_cents"] is None
    assert data["target_date"] == "2026-03-31"


async def test_a_saved_forecast_is_graded_against_the_proven_balance(client):
    headers, org_id, _ = await kullanici(client, "b3@example.com")
    await _statement(client, org_id)
    await _snapshot(client, org_id, 95_000_00)
    data = (await client.get(URL, headers=headers)).json()["data"]
    assert data["projected_end_balance_cents"] == 95_000_00 and data["variance_cents"] == 5_000_00
    assert data["variance_pct"] == 5.0 and data["accuracy_tier"] == "HIGH"


async def test_a_forecast_made_without_a_starting_balance_is_not_graded_as_a_balance(client):
    headers, org_id, _ = await kullanici(client, "b6@example.com")
    await _statement(client, org_id)
    await _snapshot(client, org_id, -12_000_00, starting_cash=None)  # the week holds movement, not a balance
    data = (await client.get(URL, headers=headers)).json()["data"]
    assert data["projected_end_balance_cents"] is None and data["variance_cents"] is None
    assert data["variance_pct"] is None and data["accuracy_tier"] == "NO_FORECAST_SNAPSHOT"
    assert data["actual_proven_balance_cents"] == 100_000_00 and "başlangıç bakiyesi" in data["summary"]


async def test_a_real_zero_forecast_is_still_a_number(client):
    headers, org_id, _ = await kullanici(client, "b7@example.com")
    await _statement(client, org_id)
    await _snapshot(client, org_id, 0, starting_cash=0)
    data = (await client.get(URL, headers=headers)).json()["data"]
    assert data["projected_end_balance_cents"] == 0 and data["variance_cents"] == 100_000_00


async def test_a_large_gap_is_graded_low_and_a_zero_balance_has_no_percentage(client):
    headers, org_id, _ = await kullanici(client, "b4@example.com")
    await _statement(client, org_id)
    await _snapshot(client, org_id, 40_000_00)
    assert (await client.get(URL, headers=headers)).json()["data"]["accuracy_tier"] == "LOW"
    h2, org2, _ = await kullanici(client, "b5@example.com")
    await _statement(client, org2, closing=0)
    await _snapshot(client, org2, 10_000_00)
    zero = (await client.get(URL, headers=h2)).json()["data"]
    assert zero["accuracy_tier"] == "ZERO_ACTUAL" and zero["variance_pct"] is None


async def test_a_bad_date_or_lookback_is_a_400_or_422_and_an_analyst_may_read_a_viewer_may_not(client):
    headers, _, _ = await kullanici(client, "b6@example.com")
    assert (await client.get(URL, headers=headers, params={"anchor_date": "x"})).status_code == 400
    assert (await client.get(URL, headers=headers, params={"lookback_weeks": 99})).status_code == 422
    analyst, _, _ = await kullanici(client, "b7@example.com", role="analyst")
    assert (await client.get(URL, headers=analyst)).status_code == 200
    viewer, _, _ = await kullanici(client, "b8@example.com", role="viewer")   # the scorecard is not on the viewer's allowlist
    assert (await client.get(URL, headers=viewer)).status_code == 403


async def test_pilot_me_says_whether_the_user_is_a_platform_operator(client, monkeypatch):
    """The menu offers the pilot admin page to operators only (the routes refuse everyone else anyway)."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "platform_operator_emails", "ops@example.com")
    owner, _, _ = await kullanici(client, "owner-me@example.com")
    ops, _, _ = await kullanici(client, "ops@example.com")
    assert (await client.get("/api/v1/pilot/me", headers=owner)).json()["data"]["is_platform_operator"] is False
    assert (await client.get("/api/v1/pilot/me", headers=ops)).json()["data"]["is_platform_operator"] is True
