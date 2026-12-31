"""`POST /swot/from-job` builds the SWOT from the stored report of the caller's analysis; the CEO page's button uses it.

The loader read `Report.format` and `row.content`, attributes the model does not have, and its broad handler turned
the error into "no report": the route answered 404 for every analysis there was.
"""
from __future__ import annotations

from typing import Any

import pytest_asyncio

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.report import Report, ReportFormat, ReportType
from tests.api_helpers import bellek_istemcisi, kullanici, ornek_rapor


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def a_job(client, org_id: str, report: dict[str, Any] | None) -> str:
    async with client._maker() as db:
        job = AnalysisJob(filename="m.csv", file_path="/m.csv", file_type="csv", org_id=org_id, status=JobStatus.COMPLETED)
        db.add(job)
        await db.flush()
        if report is not None:
            db.add(Report(job_id=job.id, report_type=ReportType.FULL, report_format=ReportFormat.JSON, data=report))
        await db.commit()
        return str(job.id)


async def from_job(client, headers, job_id: str):
    return await client.post("/api/v1/swot/from-job", json={"job_id": job_id, "use_llm": False}, headers=headers)


async def test_the_stored_report_becomes_a_swot(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    r = await from_job(client, headers, await a_job(client, org_id, ornek_rapor()))
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    assert [i["text"] for i in r.json()["matrix"]["strengths"]] == ["Güçlü net kâr marjı: %20.0"]


async def test_a_report_without_figures_says_so_and_claims_nothing(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    body = (await from_job(client, headers, await a_job(client, org_id, {"pnl": None, "cashflow": {"net_change": 5}}))).json()
    assert body["ok"] is False
    assert not any(body["matrix"].values())


async def test_no_report_and_someone_elses_analysis_are_404(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    _, other_org, _ = await kullanici(client, "b@b.com")
    assert (await from_job(client, headers, await a_job(client, org_id, None))).status_code == 404
    assert (await from_job(client, headers, await a_job(client, other_org, ornek_rapor()))).status_code == 404


async def test_a_job_number_sent_to_analyze_yields_no_swot(client):
    """What the button used to send: `/swot/analyze` takes figures, ignores the number and answers 200 with nothing."""
    headers, org_id, _ = await kullanici(client, "a@a.com")
    job_id = await a_job(client, org_id, ornek_rapor())
    r = await client.post("/api/v1/swot/analyze", json={"job_id": job_id, "org_id": org_id}, headers=headers)
    assert r.status_code == 200
    assert r.json()["ok"] is False and "swot" not in r.json()
    assert not any(r.json()["matrix"].values())
