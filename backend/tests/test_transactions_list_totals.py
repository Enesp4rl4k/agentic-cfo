"""The transactions list says what the WHOLE job adds up to, whatever page of it was asked for.

The screen asks for one page (`limit=2000`) and summed the rows it received: a job with more rows than the page showed
"Toplam giriş / çıkış / net" of the newest 2000 only, under a count that said 2000, with nothing saying rows were left
out. The endpoint now returns the per-currency totals of every row (one grouped query, never the page) and says when
the page is not the whole list, so the screen can show both.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.transaction import Transaction
from tests.test_ledger_category_correction import _org


async def _job(client, org_id: str, user_id: str, rows: list[tuple[int, str, int, str]]) -> str:
    """rows: (day of 2026, direction, kurus, currency)."""
    async with client._maker() as db:
        job = AnalysisJob(filename="a.csv", file_path="/a.csv", file_type="csv", org_id=org_id,
                          user_id=user_id, status=JobStatus.COMPLETED)
        db.add(job)
        await db.flush()
        db.add_all([
            Transaction(job_id=job.id, amount_kurus=kurus, currency=cur, type=typ,
                        category="revenue" if typ == "income" else "other_expense", description=f"islem {i}",
                        transaction_date=datetime(2026, 1 + day // 28, 1 + day % 28, tzinfo=UTC))
            for i, (day, typ, kurus, cur) in enumerate(rows)
        ])
        await db.commit()
        return job.id


ROWS = [
    *[(d, "income", 1_000_00, "TRY") for d in range(6)],        # 6 x 1.000 TL in
    *[(d, "expense", 250_00, "TRY") for d in range(6, 10)],     # 4 x 250 TL out
    (10, "income", 9_000_00, "USD"), (11, "expense", 1_240_00, "usd"),
]
WHOLE = [
    {"currency": "TRY", "cash_in_cents": 6_000_00, "cash_out_cents": 1_000_00, "rows": 10},
    {"currency": "USD", "cash_in_cents": 9_000_00, "cash_out_cents": 1_240_00, "rows": 2},
]


@pytest.mark.asyncio
async def test_the_totals_cover_every_row_when_the_page_does_not(client):
    h, org, uid = await _org(client, "tx-totals@x.com")
    job = await _job(client, org, uid, ROWS)
    page = (await client.get(f"/api/v1/analysis/{job}/transactions", headers=h, params={"limit": 3})).json()["data"]
    assert (page["total"], len(page["transactions"]), page["truncated"]) == (12, 3, True)
    assert page["totals"] == WHOLE                    # the page holds 3 rows; the totals are the job's
    second = (await client.get(f"/api/v1/analysis/{job}/transactions", headers=h,
                               params={"limit": 3, "offset": 9})).json()["data"]
    assert second["totals"] == WHOLE and second["truncated"] is True


@pytest.mark.asyncio
async def test_a_page_that_holds_everything_is_not_truncated_and_adds_up_to_its_rows(client):
    h, org, uid = await _org(client, "tx-whole@x.com")
    job = await _job(client, org, uid, ROWS)
    data = (await client.get(f"/api/v1/analysis/{job}/transactions", headers=h)).json()["data"]
    assert (data["total"], data["truncated"], data["totals"]) == (12, False, WHOLE)
    for line in data["totals"]:                       # the same figures the screen used to add up itself
        mine = [t for t in data["transactions"] if (t["currency"] or "").upper() == line["currency"]]
        assert line["rows"] == len(mine)
        assert line["cash_in_cents"] == sum(t["amount_cents"] for t in mine if t["type"] == "income")
        assert line["cash_out_cents"] == sum(t["amount_cents"] for t in mine if t["type"] == "expense")


@pytest.mark.asyncio
async def test_a_row_without_a_currency_is_its_own_line_never_added_to_another(client):
    h, org, uid = await _org(client, "tx-nocur@x.com")
    job = await _job(client, org, uid, [(1, "income", 500_00, "TRY"), (2, "income", 700_00, "")])
    totals = (await client.get(f"/api/v1/analysis/{job}/transactions", headers=h)).json()["data"]["totals"]
    assert totals == [{"currency": "", "cash_in_cents": 700_00, "cash_out_cents": 0, "rows": 1},
                      {"currency": "TRY", "cash_in_cents": 500_00, "cash_out_cents": 0, "rows": 1}]


@pytest.mark.asyncio
async def test_an_empty_job_has_no_totals(client):
    h, org, uid = await _org(client, "tx-empty@x.com")
    job = await _job(client, org, uid, [])
    data = (await client.get(f"/api/v1/analysis/{job}/transactions", headers=h)).json()["data"]
    assert (data["total"], data["totals"], data["truncated"]) == (0, [], False)


@pytest.mark.asyncio
async def test_one_currency_written_in_two_cases_is_one_currency_for_the_headline(client):
    """`TRY` x2 + `try` x3 against `USD` x4: counted apart, the lower-case rows replaced the others and USD led."""
    h, org, uid = await _org(client, "tx-case@x.com")
    rows = [*[(d, "income", 100_00, "TRY") for d in range(2)], *[(d, "income", 100_00, "try") for d in range(2, 5)],
            *[(d, "income", 100_00, "USD") for d in range(5, 9)]]
    job = await _job(client, org, uid, rows)
    base = (await client.get(f"/api/v1/analysis/{job}/transactions", headers=h)).json()["data"]["base"]
    assert (base["state"], base["dominant"], base["present"]) == ("ambiguous", "TRY", {"TRY": 5, "USD": 4})
