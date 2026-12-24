"""Every CEO route shows the amounts of the CFO report it stands on.

A stored CFO report is in lira, a running CFO pipeline in kuruş. The condenser of the CEO layer reads kuruş; the routes
that start from the stored report gave it lira, so a 200 000 TL revenue was shown as 2 000 TL.
"""
from __future__ import annotations

import io
from typing import Any

import pytest
import pytest_asyncio

from app.agents.ceo.orchestrator import _run_cfo_from_transactions
from app.agents.report_agent import _build_dashboard_json
from app.core.currency_totals import fmt_compact
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.report import Report, ReportFormat
from app.post_completion import cfo_chain_result
from app.services.company_context import get_company_context
from app.services.context_persist import persist_agent_completion
from tests.api_helpers import bellek_istemcisi, kullanici

TRANSACTIONS = [
    {"amount_cents": 100_000_00, "type": "revenue", "date": "2026-05-04", "transaction_date": "2026-05-04"},
    {"amount_cents": 40_000_00, "type": "expense", "category": "rent", "date": "2026-05-20",
     "transaction_date": "2026-05-20"},
    {"amount_cents": 100_000_00, "type": "revenue", "date": "2026-06-04", "transaction_date": "2026-06-04"},
    {"amount_cents": 40_000_00, "type": "expense", "category": "rent", "date": "2026-06-20",
     "transaction_date": "2026-06-20"},
]
# The direction in a column of its own: a statement that needs no confirmation.
CSV = "date,description,amount,type,category,currency\n" + "".join(
    f"{t['date']},Client Payment,{t['amount_cents'] / 100:.2f},income,sales,TRY\n" if t["type"] == "revenue"
    else f"{t['date']},Office Rent,-{t['amount_cents'] / 100:.2f},expense,rent,TRY\n" for t in TRANSACTIONS
)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def stored_report() -> dict[str, Any]:
    """The report the CFO pipeline writes for these rows: lira."""
    report = _build_dashboard_json(await _run_cfo_from_transactions("j", TRANSACTIONS))  # type: ignore[arg-type]
    assert report["pnl"]["revenue"] == 200_000 and report["pnl"]["net_income"] == 120_000
    return report


async def company_with_report(client) -> tuple[dict[str, str], str, dict[str, Any]]:
    headers, org_id, _ = await kullanici(client, "a@a.com")
    assert org_id
    report = await stored_report()
    async with client._maker() as db:
        await persist_agent_completion(
            org_id, "cfo", {**cfo_chain_result("j", {"dashboard_json": report}),
                          "logs": [{"step": "pnl", "ok": True, "confidence": 0.95}]}, db, trigger_auto_chain=False,
        )
    return headers, org_id, report


def assert_amounts_of(result: dict[str, Any], report: dict[str, Any]) -> None:
    """The summary, the slides and the one-pager carry the report's amounts, in the report's currency."""
    pnl, flow = report["pnl"], report["cashflow"]
    forecast = report["forecast"]["scenarios"]["base"]["twelve_month_net"]
    months = flow["monthly_series"]
    burn = sum(m["out"] for m in months) / len(months) / 100   # the series is kuruş in the stored report too
    fin = result["financial_summary"]
    assert (fin["revenue_cents"], fin["net_income_cents"]) == (pnl["revenue"] * 100, pnl["net_income"] * 100)
    assert fin["cash_flow_net_cents"] == flow["net_change"] * 100
    assert fin["forecast_base_12m_cents"] == pytest.approx(forecast * 100)
    assert fin["net_margin"] == pnl["net_margin"]

    shown = {m["label"]: m["value"] for s in result["board_deck"]["slides"] for m in s.get("key_metrics", [])}
    text = {ln.split(":")[0].strip(" •"): ln for ln in result["board_deck"]["one_page_summary"].splitlines()}
    for label, amount in (("Gelir", pnl["revenue"]), ("Net Gelir", pnl["net_income"]),
                          ("12 Aylık Tahmin", forecast), ("Aylık Kullanım", burn)):
        assert shown[label] == fmt_compact(amount, pnl["currency"])
        assert fmt_compact(amount, pnl["currency"]) in text[label]
    assert shown["İşletme CF"] == fmt_compact(flow["net_change"], pnl["currency"])


async def test_synthesize_from_the_stored_report(client):
    headers, org_id, report = await company_with_report(client)
    r = await client.post("/api/v1/ceo/synthesize", headers=headers)
    assert r.status_code == 200, r.text
    assert_amounts_of(r.json()["data"], report)
    async with client._maker() as db:
        stored = (await get_company_context(org_id, db)).last_ceo_result
    assert stored
    assert_amounts_of(stored, report)


async def test_the_synthesis_after_an_analysis(client):
    from app.agents.orchestration.auto_chain import _run_ceo_synthesis

    _, org_id, report = await company_with_report(client)
    async with client._maker() as db:
        ctx = await get_company_context(org_id, db)
        ctx.last_ceo_result = None   # else the hour's pause between two syntheses holds it
        await _run_ceo_synthesis(org_id, ctx, db)
        stored = (await get_company_context(org_id, db)).last_ceo_result
    assert stored
    assert_amounts_of(stored, report)


async def test_analyze_from_transactions(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    r = await client.post("/api/v1/ceo/analyze", json={"transactions": TRANSACTIONS}, headers=headers)
    assert_amounts_of(r.json()["data"], await stored_report())


async def test_analyze_from_an_uploaded_file(client, tmp_path):
    from app.agents.orchestrator import run_cfo_pipeline

    headers, org_id, user_id = await kullanici(client, "a@a.com")
    path = tmp_path / "ekstre.csv"
    path.write_text(CSV, encoding="utf-8")
    report = dict(await run_cfo_pipeline(job_id="j-report", file_path=str(path), file_type="csv"))["dashboard_json"]
    assert report["pnl"]["revenue"] == 200_000
    async with client._maker() as db:
        db.add(AnalysisJob(id="job-1", org_id=org_id, user_id=user_id, file_path=str(path), file_type="csv",
                           filename="ekstre.csv", status=JobStatus.COMPLETED))
        await db.commit()
    r = await client.post("/api/v1/ceo/analyze-from-job/job-1", json={}, headers=headers)
    assert r.status_code == 200, r.text
    assert_amounts_of(r.json()["data"], report)


async def test_the_unified_report(client):
    headers, _, report = await company_with_report(client)
    r = await client.post("/api/v1/ceo/synthesize", headers=headers)
    built = (await client.get("/api/v1/reports/unified/summary", headers=headers)).json()["data"]
    pnl = report["pnl"]
    revenue = fmt_compact(pnl["revenue"], pnl["currency"])
    assert built["executive_summary"]["headline_revenue"] == revenue
    cfo = next(s for s in built["sections"] if s["section"].startswith("CFO"))
    assert cfo["metrics"]["revenue"] == revenue
    assert cfo["metrics"]["net_income"] == fmt_compact(pnl["net_income"], pnl["currency"])
    ceo = next(s for s in built["sections"] if s["section"].startswith("CEO"))
    assert revenue in ceo["board_deck_summary"], r.text


@pytest.mark.parametrize("route", ["from-org", "from-job"])
async def test_the_swot_routes(client, route):
    """The SWOT states ratios only: the report's margin, whatever unit its amounts are in."""
    headers, org_id, report = await company_with_report(client)
    await store_job(client, org_id, report)
    body = {"org_id": org_id} if route == "from-org" else {"job_id": "job-1"}
    r = await client.post(f"/api/v1/swot/{route}", json={**body, "use_llm": False}, headers=headers)
    texts = [i["text"] for i in r.json()["matrix"]["strengths"]]
    assert f"Güçlü net kâr marjı: %{report['pnl']['net_margin'] * 100:.1f}" in texts


async def store_job(client, org_id: str, report: dict[str, Any]) -> None:
    async with client._maker() as db:
        db.add(AnalysisJob(id="job-1", org_id=org_id, file_path="x.csv", file_type="csv", filename="x.csv",
                           status=JobStatus.COMPLETED))
        db.add(Report(job_id="job-1", report_type="full", report_format=ReportFormat.JSON, data=report))
        await db.commit()


async def test_the_board_deck_pdf(client):
    """The PDF buttons of the CEO page."""
    import pymupdf

    headers, org_id, report = await company_with_report(client)
    await store_job(client, org_id, report)
    r = await client.post("/api/v1/advanced/board-deck-pdf", json={"job_id": "job-1"}, headers=headers)
    assert r.status_code == 200, r.text
    text = "".join(page.get_text() for page in pymupdf.open(stream=io.BytesIO(r.content), filetype="pdf"))
    assert "200,000.00" in text and "2,000.00" not in text.replace("200,000.00", ""), text


async def test_the_saving_on_the_technology_slide_is_in_the_unit_of_the_waste():
    """Waste 50 000, tolerated 5 % of 200 000 = 10 000: a saving of 40 000, which was written as 4.0M (kuruş)."""
    from app.agents.ceo.board_deck_agent import run_board_deck_agent
    from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG

    tech = {"overall_health_score": 4.0, "infra_cost_cents": 200_000_00, "infra_waste_cents": 50_000_00}
    result = await run_board_deck_agent({"job_id": "j", "tech_summary": tech}, DEFAULT_CEO_RUN_CONFIG)
    metrics = {m["label"]: m for m in result.patch["board_deck"]["slides"][2]["key_metrics"]}
    assert metrics["Cloud Israfı"]["sub"] == "Tasarruf: 40000 azalması"
