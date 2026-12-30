"""The CEO result a page reload reads from the company context carries the SWOT and the domains it judged."""
from __future__ import annotations

from app.agents.orchestration.auto_chain import _run_ceo_synthesis
from app.services.company_context import get_company_context
from tests.test_ceo_money_units import client, company_with_report  # noqa: F401


async def test_synthesize_answers_and_stores_the_swot(client):  # noqa: F811
    headers, org_id, _ = await company_with_report(client)
    answered = (await client.post("/api/v1/ceo/synthesize", headers=headers)).json()["data"]
    assert answered["swot"]["strengths"][0]["text"].startswith("Güçlü net kâr marjı: %60.0")
    assert answered["swot_domains"] == ["cfo"]
    reloaded = (await client.get(f"/api/v1/context/{org_id}", headers=headers)).json()
    stored = (reloaded.get("data") or reloaded)["last_ceo_result"]
    assert (stored["swot"], stored["swot_domains"]) == (answered["swot"], answered["swot_domains"])


async def test_the_synthesis_after_an_analysis_stores_it_too(client):  # noqa: F811
    _, org_id, _ = await company_with_report(client)
    async with client._maker() as db:
        ctx = await get_company_context(org_id, db)
        ctx.last_ceo_result = None
        await _run_ceo_synthesis(org_id, ctx, db)
        stored = (await get_company_context(org_id, db)).last_ceo_result
    assert stored["swot_domains"] == ["cfo"]
    assert stored["swot"]["strengths"]
