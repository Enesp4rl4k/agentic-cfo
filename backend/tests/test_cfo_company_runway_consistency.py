"""/cfo and the cash radar answer the same runway question with the same answer (pilot audit, finding 7).

The audit's company A: a bank statement (closing balance 116,500.00, three months whose net is
+38,000 - 42,000 - 12,000) and an invoice list uploaded after it. The radar said "yaklaşık 21,8 ay";
/cfo said "Üst üste 0 tam ay var ... nakit pisti hesaplanmadı", because the alert it showed was the
one written into the LAST FILE's own analysis (an invoice list has no complete bank months), not the
company's. The company's runway is the radar's (`company_runway`); a file's own runway is not said
as the company's.
"""
from __future__ import annotations

import pytest_asyncio
from sqlalchemy import select

from app.agents.forecast_agent import _build_forecast_alerts
from app.core import clock
from app.models.analysis_job import AnalysisJob
from app.models.report import Report, ReportFormat, ReportType
from app.services.runway import compute_runway, runway_alert
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement_meta, upload

CLOSING = 116_500_00
STATEMENT_ROWS = [
    {"transaction_date": "2026-01-15", "amount_cents": 38_000_00, "type": "income", "category": "revenue",
     "description": "tahsilat"},
    {"transaction_date": "2026-02-15", "amount_cents": 42_000_00, "type": "expense", "category": "other_expense",
     "description": "gider şubat"},
    {"transaction_date": "2026-03-15", "amount_cents": 12_000_00, "type": "expense", "category": "other_expense",
     "description": "gider mart"},
]
INVOICE_ROWS = [
    {"transaction_date": "2026-03-01", "amount_cents": 60_000_00, "type": "income", "category": "revenue",
     "document_id": "F-1", "description": "e-Fatura F-1: Müşteri AŞ", "counterparty": "Müşteri AŞ"},
    {"transaction_date": "2026-03-02", "amount_cents": 24_000_00, "type": "expense", "category": "cogs",
     "document_id": "F-2", "description": "e-Fatura F-2: Tedarikçi Ltd", "counterparty": "Tedarikçi Ltd"},
]


@pytest_asyncio.fixture
async def client():
    # the statement closes 2026-03-31; today is three days later, so its balance is current (an old one is no runway)
    with clock.pinned(clock.parse_instant("2026-04-03T10:00:00Z")):
        async with bellek_istemcisi() as c:
            yield c


async def _store_file_analysis(client, job_id: str) -> None:
    """What the pipeline wrote for the invoice list: its own forecast, runway block and alerts."""
    opening = {  # the company's balance reaches the file's run, its months do not
        "balance_cents": CLOSING, "as_of": "2026-03-31", "age_days": 3, "stale": False, "stale_after_days": 7,
        "filename": "ekstre.pdf", "basis": "known", "basis_note": None, "accounts": [], "excluded": [],
    }
    months = [{"month": m, "in": 0, "out": 0, "net": 0, "complete": False} for m in ("2026-03",)]
    block = compute_runway(opening, {"monthly_series": months}, "TRY")
    scenarios = {k: {"label": k, "runway_months": None, "twelve_month_net": 0, "months": []}
                 for k in ("optimistic", "base", "pessimistic")}
    forecast = {"scenarios": scenarios, "runway": block,
                "alerts": _build_forecast_alerts(scenarios, block, limited_history=True)}
    assert "Üst üste 0 tam ay var" in block["message"]  # the sentence the audit saw on /cfo
    async with client._maker() as db:
        db.add(Report(job_id=job_id, report_type=ReportType.FULL, report_format=ReportFormat.JSON,
                      data={"pnl": {"revenue": 60_000}, "cashflow": {"alerts": []}, "forecast": forecast}))
        await db.commit()


async def _company_a(client, tag: str, closing: int = CLOSING):
    headers, org_id, _ = await kullanici(client, f"{tag}@example.com")
    await upload(client, org_id, *STATEMENT_ROWS, filename="ekstre.pdf",
                 meta=statement_meta("2026-01-01", "2026-03-31", closing + 16_000_00, closing))
    invoice_job = await upload(client, org_id, *INVOICE_ROWS, filename="faturalar.csv")
    await _store_file_analysis(client, invoice_job)
    return headers, org_id, invoice_job


async def test_cfo_runway_status_and_months_are_the_radars(client):
    headers, _, job_id = await _company_a(client, "a1")
    radar = (await client.get("/api/v1/ledger/cash-radar", headers=headers)).json()["data"]["runway"]
    top = (await client.get(f"/api/v1/alerts/top/{job_id}", headers=headers)).json()["data"]

    assert (radar["status"], radar["runway_months"]) == ("computed", 21.8)
    mine = top["company_runway"]
    assert (mine["status"], mine["runway_months"]) == (radar["status"], radar["runway_months"])
    assert mine["opening_cash_cents"] == radar["opening_cash_cents"] == CLOSING
    assert "21,8 ay" in mine["line"]


async def test_the_files_own_runway_is_not_said_as_the_companys(client):
    headers, _, job_id = await _company_a(client, "a2")
    top = (await client.get(f"/api/v1/alerts/top/{job_id}", headers=headers, params={"limit": 10})).json()["data"]
    said = " ".join(a["message"] for a in top["top_alerts"])
    assert "Üst üste 0 tam ay" not in said and "nakit pisti hesaplanmadı" not in said
    # 21,8 months is no alert (the radar raises none either): /cfo does not invent one from the file.
    assert [a for a in top["top_alerts"] if a["source"] == "runway"] == []


async def test_a_short_company_runway_is_one_alert_and_it_is_the_radars_sentence(client):
    headers, _, job_id = await _company_a(client, "a6", closing=10_000_00)
    radar = (await client.get("/api/v1/ledger/cash-radar", headers=headers)).json()["data"]["runway"]
    top = (await client.get(f"/api/v1/alerts/top/{job_id}", headers=headers, params={"limit": 10})).json()["data"]
    assert radar["status"] == "computed" and radar["level"] in ("warning", "critical")
    alerts = [a for a in top["top_alerts"] if a["source"] == "runway"]
    assert len(alerts) == 1 and alerts[0]["level"] == radar["level"]
    assert alerts[0]["message"] == runway_alert(radar)["message"]  # the radar's block, worded by the same function
    assert top["company_runway"]["runway_months"] == radar["runway_months"]


async def test_a_company_without_a_proven_balance_is_told_so_not_given_a_files_runway(client):
    headers, org_id, _ = await kullanici(client, "a3@example.com")
    job_id = await upload(client, org_id, *INVOICE_ROWS, filename="faturalar.csv")
    await _store_file_analysis(client, job_id)
    top = (await client.get(f"/api/v1/alerts/top/{job_id}", headers=headers)).json()["data"]
    assert top["company_runway"]["status"] == "no_balance"
    assert top["company_runway"]["runway_months"] is None
    assert "Kasa bakiyesi bilinmiyor" in top["company_runway"]["message"]
    assert all("Üst üste 0 tam ay" not in a["message"] for a in top["top_alerts"])


async def test_another_companys_job_is_still_not_readable(client):
    _, _, job_id = await _company_a(client, "a4")
    other, _, _ = await kullanici(client, "a5@example.com")
    res = await client.get(f"/api/v1/alerts/top/{job_id}", headers=other)
    assert res.status_code == 404
    async with client._maker() as db:
        assert (await db.execute(select(AnalysisJob).where(AnalysisJob.id == job_id))).scalar_one()
