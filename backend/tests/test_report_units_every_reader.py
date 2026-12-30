"""The readers of a stored CFO report show that report's amounts (lira), not 1/100 of them and not a zero.

The report is written by the CFO pipeline from TRANSACTIONS; each reader is asked through its own route.
"""
from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio

from app.agents.ceo.orchestrator import _run_cfo_from_transactions
from app.agents.report_agent import _build_dashboard_json
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.report import Report, ReportFormat
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_ceo_money_units import TRANSACTIONS, company_with_report, store_job


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _report_of(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return _build_dashboard_json(await _run_cfo_from_transactions("j", rows))  # type: ignore[arg-type]


async def _add_job(client, org_id: str, job_id: str, report: dict[str, Any] | None) -> None:
    async with client._maker() as db:
        db.add(AnalysisJob(id=job_id, org_id=org_id, file_path="x.csv", file_type="csv", filename="x.csv",
                           status=JobStatus.COMPLETED))
        if report is not None:
            db.add(Report(job_id=job_id, report_type="full", report_format=ReportFormat.JSON, data=report))
        await db.commit()


def _year_later(rows: list[dict[str, Any]], factor: int = 2) -> list[dict[str, Any]]:
    """The same months a year later, revenue times `factor`."""
    return [{**r, "date": r["date"].replace("2026", "2027"),
             "transaction_date": r["transaction_date"].replace("2026", "2027"),
             "amount_cents": r["amount_cents"] * (factor if r["type"] == "revenue" else 1)} for r in rows]


# ── POST /comparison/multi-period (the period comparison page) ────────────────

async def _compare(client, headers, *jobs: str) -> dict[str, Any]:
    r = await client.post("/api/v1/comparison/multi-period", json={"job_ids": list(jobs)}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def test_the_period_comparison_shows_the_two_reports(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    first, second = await _report_of(TRANSACTIONS), await _report_of(_year_later(TRANSACTIONS))
    await _add_job(client, org_id, "job-a", first)
    await _add_job(client, org_id, "job-b", second)

    data = await _compare(client, headers, "job-b", "job-a")
    assert [p["revenue"] for p in data["periods"]] == [200_000, 400_000]
    assert [p["net_income"] for p in data["periods"]] == [120_000, 320_000]
    assert [p["operating_cf"] for p in data["periods"]] == [r["cashflow"]["operating"] for r in (first, second)]
    assert [p["net_cf"] for p in data["periods"]] == [r["cashflow"]["net_change"] for r in (first, second)]
    assert [p["opex_total"] for p in data["periods"]] == [80_000, 80_000]
    assert [p["transaction_count"] for p in data["periods"]] == [4, 4]
    assert [p["date_from"][:4] for p in data["periods"]] == ["2026", "2027"]
    revenue = next(c for c in data["changes"] if c["metric"] == "revenue")
    assert (revenue["absolute_change"], revenue["pct_change"]) == (200_000, 100.0)


async def test_a_figure_a_report_lacks_is_missing_in_the_comparison(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    second = await _report_of(_year_later(TRANSACTIONS))
    second["pnl"].update(ebitda=None, ebitda_margin=None, net_income=None, net_margin=None)
    second["cashflow"] = {}
    await _add_job(client, org_id, "job-a", await _report_of(TRANSACTIONS))
    await _add_job(client, org_id, "job-b", second)

    data = await _compare(client, headers, "job-a", "job-b")
    late = data["periods"][1]
    for key in ("ebitda", "ebitda_margin", "net_income", "net_margin", "operating_cf", "net_cf", "ending_cash"):
        assert late[key] is None, key
    assert {c["metric"]: c["direction"] for c in data["changes"]}["net_income"] == "na"
    assert "Nakit akışı kötüleşiyor" not in " ".join(data["recommendations"])


async def test_an_analysis_without_a_report_is_not_compared_as_zeros(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    await _add_job(client, org_id, "job-a", await _report_of(TRANSACTIONS))
    await _add_job(client, org_id, "job-b", None)
    r = await client.post("/api/v1/comparison/multi-period", json={"job_ids": ["job-a", "job-b"]}, headers=headers)
    assert r.status_code == 422, r.text


async def test_periods_in_two_currencies_are_not_compared(client):
    headers, org_id, _ = await kullanici(client, "a@a.com")
    second = await _report_of(_year_later(TRANSACTIONS))
    second["pnl"]["currency"] = "USD"
    await _add_job(client, org_id, "job-a", await _report_of(TRANSACTIONS))
    await _add_job(client, org_id, "job-b", second)
    r = await client.post("/api/v1/comparison/multi-period", json={"job_ids": ["job-a", "job-b"]}, headers=headers)
    assert r.status_code == 422 and "para birim" in str(r.json()["error"]), r.text


# ── /benchmark ────────────────────────────────────────────────────────────────

def _per_employee(report: dict[str, Any]) -> list[float]:
    return [i["company_value"] for i in report["items"] if i["metric"] == "turkey_revenue_per_employee"]


async def test_the_benchmark_of_the_company_record(client):
    headers, org_id, _ = await company_with_report(client)
    r = await client.post("/api/v1/benchmark/from-org", json={"org_id": org_id}, headers=headers)
    assert r.status_code == 200, r.text
    values = {i["metric"]: i["company_value"] for i in r.json()["data"]["report"]["items"]}
    assert values["saas_net_margin"] == 0.6


@pytest.mark.parametrize(("change", "chro", "expected"), [
    ({}, {"total_headcount": 4}, [3_000_000]),
    ({}, {"annual_turnover_rate": 0.1}, []),                     # nobody said how many people
    ({"period_days": 61}, {"total_headcount": 4}, []),           # two months are not a year
    ({"currency": "USD"}, {"total_headcount": 4}, []),           # the table is in lira
])
async def test_revenue_per_employee_is_the_reports_lira(client, change, chro, expected):
    headers, _, _ = await kullanici(client, "a@a.com")
    pnl = {"currency": "TRY", "revenue": 12_000_000, "net_margin": 0.2, "period_days": 365, **change}
    r = await client.post("/api/v1/benchmark/compare", json={"pnl": pnl, "chro_data": chro}, headers=headers)
    assert r.status_code == 200, r.text
    assert _per_employee(r.json()["data"]["report"]) == expected


# ── POST /multidomain-cf/tech (the what-if panel) ─────────────────────────────

@pytest.mark.parametrize("source", ["company", "job"])
async def test_the_what_if_stands_on_the_reports_revenue(client, source):
    """200 000 lira over the report's TWO months is 100 000 a month; 10 % of it over 12 months is 120 000 lira."""
    body: dict[str, Any] = {"one_time_invest_try": 1000, "velocity_gain_pct": 0.1, "horizon_months": 12}
    if source == "company":
        headers, _, _ = await company_with_report(client)
    else:
        headers, org_id, _ = await kullanici(client, "a@a.com")
        await store_job(client, org_id, await _report_of(TRANSACTIONS))
        body["job_id"] = "job-1"
    r = await client.post("/api/v1/multidomain-cf/tech", json=body, headers=headers)
    assert r.status_code == 200, r.text
    base = next(s for s in r.json()["scenarios"] if s["multiplier"] == 1.0)
    upside = [e["key_metrics"]["revenue_upside_try"] for e in base["domain_effects"]
              if "revenue_upside_try" in e["key_metrics"]]
    assert upside == [120_000]


# ── The evidence an agent attaches to its own figures ─────────────────────────

async def test_the_evidence_amounts_are_the_transactions_amounts():
    """`evidence_builder` reads the running pipeline (kuruş): its / 100 is right."""
    state: Any = await _run_cfo_from_transactions("j", TRANSACTIONS)
    evidence = state["pnl"]["_evidence"]
    assert evidence, state["pnl"]
    text = str(evidence)
    assert "100,000" in text or "100000" in text or "200,000" in text or "200000" in text, text


# ── The one-page CFO PDF ──────────────────────────────────────────────────────

async def test_the_cfo_summary_pdf(client):
    from app.services.pdf import build_cfo_summary_context

    report = await _report_of(TRANSACTIONS)
    context = build_cfo_summary_context(report)
    assert context["revenue"] == "₺200.0K" or "200" in context["revenue"]
    assert "80" in context["pnl"]["opex"] and "{" not in context["pnl"]["opex"], context["pnl"]["opex"]
    assert context["cash_flow"] != "—"
