# ruff: noqa: F811
"""Prova 4, bulgu 4: a file whose direction was asked and answered ends with figures, not an empty P&L.

Every row of such a file waits, so the run computed its P&L over nothing and saved that. The answer released the rows
and completed the run, but the saved dashboard stayed empty ("Analiz tamamlandı, sonuç çıkmadı"). The continuation
(`review_continuation.devam_et`) now recomputes the file's figures from its file, with the person's answers applied,
before it builds the company view. The run is called directly: no queue and no broker is involved.
"""
from __future__ import annotations

import pytest
import pytest_asyncio

from app.models.analysis_job import AnalysisJob
from tests.api_helpers import kullanici
from tests.test_ingest_no_silent_defaults import NL, _upload, ortam  # noqa: F401

pytestmark = pytest.mark.real_currency

STATEMENT = NL.join([
    "Tarih;Açıklama;Tutar;Para Birimi",
    "01.03.2026;Kira;1.500,00;TRY",
    "02.03.2026;Elektrik;250,00;TRY",
]) + NL


@pytest_asyncio.fixture
async def env(ortam):
    yield ortam


async def _dashboard_pnl(client, headers, job_id: str) -> dict:
    res = await client.get(f"/api/v1/dashboard/{job_id}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["data"].get("pnl") or {}


async def test_the_answered_file_gets_its_figures_when_the_continuation_runs(env, monkeypatch):
    from app.services.review_continuation import devam_et

    client, tmp_path = env
    headers, org_id, _ = await kullanici(client, "p4a@x.com")
    job_id, _ = await _upload(client, tmp_path, monkeypatch, [], org_id, content=STATEMENT, name="ekstre.csv")
    asked = (await client.get("/api/v1/held-rows/file-questions", headers=headers)).json()["data"]["files"]
    assert len(asked) == 1
    assert (await client.get(f"/api/v1/dashboard/{job_id}", headers=headers)).status_code == 404   # held: no figures yet

    res = await client.post("/api/v1/held-rows/file-direction", headers=headers, json={
        "job_id": job_id, "file_key": asked[0]["file_key"], "answer": "sign_inverted",
    })
    assert res.status_code == 200, res.text

    out = await devam_et(job_id)
    assert out.get("ok") is True, out

    pnl = await _dashboard_pnl(client, headers, job_id)
    assert pnl.get("computed") is True, pnl
    assert pnl["net_income"] == -1750.0          # two expenses, 1.500 + 250, as the person answered
    async with client._maker() as db:
        job = await db.get(AnalysisJob, job_id)
        assert job.status == "completed"
        assert (job.result_metadata.get("review") or {}).get("devam") == "tamam"
    # asked once, answered once: the recompute does not ask again
    assert (await client.get("/api/v1/held-rows/file-questions", headers=headers)).json()["data"]["files"] == []
