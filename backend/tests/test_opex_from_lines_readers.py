"""The stored report keeps operating expenses line by line and has no `total_opex`: the sector comparison and the
sensitivity screen read the missing total as 0, so a company that spends 40 % of its income "spent" none of it."""
from __future__ import annotations

from typing import Any

import openpyxl
import pytest
import pytest_asyncio

from app.services.benchmark import BenchmarkEngine
from app.services.exporters import DashboardExporter, ExcelReportExporter
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_ceo_money_units import store_job
from tests.test_no_invented_figures import _kpis

# In lira, as `report_agent` stores it: no total_opex, no tax, no loan_payments.
STORED: dict[str, Any] = {
    "computed": True, "currency": "TRY", "revenue": 1_000_000.0, "cogs": 300_000.0, "gross_profit": 700_000.0,
    "gross_margin": 0.7, "ebitda": 300_000.0, "ebitda_margin": 0.3, "net_income": 250_000.0, "net_margin": 0.25,
    "opex": {"salary": 250_000.0, "rent": 150_000.0},
}
UNREADABLE = {**STORED, "opex": {"salary": 250_000.0, "rent": None}}   # one line was not computed: no total to state


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _company(client, pnl: dict[str, Any]) -> dict[str, str]:
    headers, org_id, _ = await kullanici(client, "a@a.com")
    await store_job(client, org_id, {"pnl": pnl})
    return headers


async def test_the_sector_comparison_adds_up_the_expense_lines(client):
    headers = await _company(client, STORED)
    full = await client.get("/api/v1/benchmark/job-1", headers=headers)
    assert full.json()["data"]["metrics"]["opex_to_revenue"]["company_value"] == 0.4
    one = await client.get("/api/v1/benchmark/job-1/metric/opex_to_revenue", headers=headers)
    assert one.json()["data"]["company_value"] == 0.4


async def test_an_expense_that_cannot_be_added_up_is_missing_not_zero(client):
    headers = await _company(client, UNREADABLE)
    data = (await client.get("/api/v1/benchmark/job-1", headers=headers)).json()["data"]
    row = data["metrics"]["opex_to_revenue"]
    assert (row["company_value"], row["percentile_position"], row["interpretation"]) == (None, None, "")
    assert row["benchmark"]["p50"] > 0
    assert (await client.get("/api/v1/benchmark/job-1/metric/opex_to_revenue", headers=headers)).status_code == 422
    r = await client.post("/api/v1/analysis/job-1/sensitivity/variable", json={"variable": "opex_change_pct"}, headers=headers)
    assert r.status_code == 422


async def test_a_report_without_income_is_compared_on_nothing(client):
    """A null margin was compared with a number: the whole panel was a 500."""
    headers = await _company(client, {**STORED, "revenue": 0.0, "gross_margin": None, "net_margin": None, "ebitda_margin": None})
    r = await client.get("/api/v1/benchmark/job-1", headers=headers)
    assert r.status_code == 200, r.text
    assert {m["company_value"] for m in r.json()["data"]["metrics"].values()} == {None}
    assert "overall_label" not in r.json()["data"]


def test_a_high_expense_ratio_is_not_a_good_position():
    """The other three metrics are margins. Read the same way, expenses of 90 % scored as the best quarter."""
    def score(opex: float) -> float:
        return BenchmarkEngine().build_full_comparison({**STORED, "opex": {"rent": opex}})["overall_score"]

    assert score(900_000.0) < score(10_000.0)
    row = BenchmarkEngine().compare_to_benchmark("opex_to_revenue", 0.9)
    assert row["interpretation"] == row["recommendation"] == ""     # the sentences are written for "higher is better"


async def test_the_sensitivity_screen_starts_from_the_reports_own_result(client):
    headers = await _company(client, STORED)
    r = await client.post("/api/v1/analysis/job-1/sensitivity/variable",
                          json={"variable": "opex_change_pct", "change_range": [-10, 0, 10]}, headers=headers)
    # 400 000 of expenses: 10 % is 40 000. The 50 000 between EBITDA and net income (tax, loans) stays as it is.
    assert [x["net_income"] for x in r.json()["data"]["results"]] == [290_000, 250_000, 210_000]
    m = await client.post("/api/v1/analysis/job-1/sensitivity/matrix", json={
        "row_variable": "headcount_change_pct", "col_variable": "pricing_change_pct", "row_range": [0, 10], "col_range": [0],
    }, headers=headers)
    assert m.json()["data"]["matrix"] == [[250_000], [225_000]]


def test_the_pipelines_own_shape_keeps_its_tax_and_loans():
    from app.agents.sensitivity_agent import baseline

    raw = {**STORED, "total_opex": 400_000, "tax": 20_000, "loan_payments": 30_000}
    assert baseline(raw) == raw
    assert baseline({**STORED, "net_income": None}) is None


KURUS = {**STORED, **{k: int(STORED[k] * 100) for k in ("revenue", "cogs", "gross_profit", "net_income")},
         "opex": {"salary": 250_000_00, "rent": 150_000_00}}


def test_the_exports_add_up_the_lines(tmp_path):
    path = str(tmp_path / "r.xlsx")
    ExcelReportExporter().export(KURUS, {}, {}, path)
    rows = {r[0].value: r[1].value for r in openpyxl.load_workbook(path).worksheets[0].iter_rows() if len(r) > 1}
    assert -400_000 in rows.values()
    assert DashboardExporter.build_dashboard_dict(KURUS, {}, {})["pnl"]["operating_expenses"] == 400_000_00


@pytest.mark.parametrize("extra", [{}, {"operating_expenses": None}])
def test_the_board_pdf_adds_up_the_lines(extra):
    pnl = {k: v for k, v in KURUS.items() if k != "ebitda"}
    text = _kpis({**pnl, **extra})
    assert "400,000.00" in text and "%40.0" in text, text
    assert "300,000.00" in text      # EBITDA = 700 000 - 400 000
