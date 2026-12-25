"""`/advanced/temporal/auto-record` reads the company context as the object it is; `ctx.get` made every call a 500."""
from __future__ import annotations

from sqlalchemy import select

from app.models.temporal_event import TemporalAnalysisEvent
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_ceo_money_units import company_with_report

URL = "/api/v1/advanced/temporal/auto-record"


async def _events(client) -> list[TemporalAnalysisEvent]:
    async with client._maker() as db:
        return list((await db.execute(select(TemporalAnalysisEvent))).scalars())


async def test_the_stored_cfo_report_is_recorded():
    async with bellek_istemcisi() as client:
        headers, _, _report = await company_with_report(client)
        r = await client.post(URL, json={"agent": "cfo", "period": "2026-06"}, headers=headers)
        assert r.status_code == 200 and r.json()["ok"], r.text
        [event] = await _events(client)
    assert "200000" in str(event.metrics) and "20000000" not in str(event.metrics)   # lira, as the report states it


async def test_an_agents_figures_come_from_its_summary():
    from app.services.company_context import get_company_context, save_company_context

    async with bellek_istemcisi() as client:
        headers, org_id, _ = await kullanici(client, "a@a.com")
        async with client._maker() as db:
            ctx = await get_company_context(org_id, db)
            ctx.last_cto_result = {"min_confidence": 0.9, "cto_summary": {"overall_health_score": 4.0}}
            await save_company_context(ctx, db)
        r = await client.post(URL, json={"agent": "cto", "period": "2026-06"}, headers=headers)
        assert r.json() == {"ok": True, "event_id": r.json().get("event_id"), "metrics_recorded": 1}, r.text


async def test_a_company_without_an_analysis_records_nothing():
    async with bellek_istemcisi() as client:
        headers, _, _ = await kullanici(client, "a@a.com")
        r = await client.post(URL, json={"agent": "cfo", "period": "2026-06"}, headers=headers)
        assert r.status_code == 200 and r.json()["ok"] is False
        assert await _events(client) == []
