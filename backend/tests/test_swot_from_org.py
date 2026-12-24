"""`POST /swot/from-org` builds the SWOT from the stored results of the caller's company.

The loader called `get_company_context(org_id)` and then `.get()` on the object it returns; the broad handler turned
the AttributeError into "no data", so the route answered 404 for every company.
"""
from __future__ import annotations

from typing import Any

import pytest_asyncio

from app.post_completion import cfo_chain_result
from app.services.company_context import CompanyContext, save_company_context
from tests.api_helpers import bellek_istemcisi, kullanici, ornek_rapor


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def store(client, org_id: str, **results: Any) -> None:
    async with client._maker() as db:
        await save_company_context(CompanyContext(org_id=org_id, **results), db)


async def from_org(client, headers, org_id: str):
    return await client.post("/api/v1/swot/from-org", json={"org_id": org_id, "use_llm": False}, headers=headers)


def texts(body: dict[str, Any]) -> list[str]:
    return [item["text"] for items in body["matrix"].values() for item in items]


async def test_the_stored_results_become_a_swot(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    await store(client, org_id, last_cfo_result=cfo_chain_result("j-1", {"dashboard_json": ornek_rapor()}),
                last_cto_result={"tech_debt": {"debt_score": 8.0}, "cto_summary": {"overall_health_score": 8.0}})
    r = await from_org(client, headers, org_id)
    assert r.status_code == 200, r.text
    assert "Güçlü net kâr marjı: %20.0" in texts(r.json())
    assert "Yuksek teknik borc: 8.0/10" in texts(r.json())


async def test_no_stored_result_and_another_company_are_404(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    _, other, _ = await kullanici(client, "b@b.com")
    assert (await from_org(client, headers, org_id)).status_code == 404
    await store(client, other, last_cfo_result=ornek_rapor())
    assert (await from_org(client, headers, other)).status_code == 404
