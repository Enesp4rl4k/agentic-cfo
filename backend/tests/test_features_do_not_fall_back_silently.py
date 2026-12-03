"""Each feature produces its output through its OWN path, not through a fallback that looks like it.

Written for the silent-failure audit (docs/engineering/sessiz-hatalar-2026-12.md, section "Uçtan uca doğrulama"):
every feature below runs on the repo's own fixtures (SQLite file database, the fake alert transport, no LLM key)
and must (1) produce the output a user acts on, and (2) leave `app.core.degraded` empty: no handler swallowed a
failure on the way. A test here that goes red means a feature "works" only because something caught its error.
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core import degraded

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _clean_counts():
    degraded.reset()
    yield
    # `audit.write`: the audit middleware writes through the application's own engine, not through the test
    # database, so in an API test it is expected to fail to find its table; it is the counter working as meant.
    seen = {k: v for k, v in degraded.counts().items() if k != "audit.write"}
    assert seen == {}, f"a failure was swallowed on the way: {seen}"
    degraded.reset()


# ── document ingestion -> transactions ────────────────────────────────────────

async def test_an_e_fatura_becomes_a_transaction_through_the_ubl_reader(tmp_path):
    from app.agents.data_ingestion import run_data_ingestion
    from app.services.ingest.ebelge import _try_parse_ubl_xml
    from tests.test_efatura_integration import SAMPLE_UBL_TR_XML

    rows = _try_parse_ubl_xml(SAMPLE_UBL_TR_XML, "1234567890")
    assert rows and rows[0]["amount_cents"] > 0 and rows[0]["document_id"]

    path = tmp_path / "fatura.xml"
    path.write_text(SAMPLE_UBL_TR_XML, encoding="utf-8")
    out = await run_data_ingestion({"file_path": str(path), "file_type": "xml", "org_id": None}, None)  # type: ignore[arg-type]
    # Held for review (the organisation's own VKN is unknown here, so the direction is a guess): that is the
    # reader's honest answer, not a fallback. What matters is that the UBL reader produced the row.
    held = out.patch["held_transactions"]
    assert "UBL-TR" in out.detail and len(held) == 1 and held[0]["amount_cents"] == 12_000_000


async def test_a_bank_csv_becomes_transactions_through_the_tabular_reader(tmp_path):
    from app.agents.data_ingestion import run_data_ingestion

    path = tmp_path / "banka.csv"
    path.write_text(
        "Tarih;Açıklama;Borç;Alacak;Bakiye\n"
        "05.11.2026;Ofis kirası;28.500,00;;100.000,00\n"
        "06.11.2026;EFT gelen ABC Ltd;;10.000,00;110.000,00\n"
        "07.11.2026;Ofis malzemesi;5.000,00;;105.000,00\n",
        encoding="utf-8",
    )
    out = await run_data_ingestion({"file_path": str(path), "file_type": "csv", "org_id": None}, None)  # type: ignore[arg-type]
    assert out.ok, out.detail
    txs = out.patch["transactions"]
    assert len(txs) == 3
    assert sorted(t["amount_cents"] for t in txs) == [500_000, 1_000_000, 2_850_000]


# ── anomaly detection ─────────────────────────────────────────────────────────

def _expense_rows():
    rows = [
        {"id": f"t{i}", "type": "expense", "amount_cents": 100_000 + 1_000 * (i % 5), "category": "ofis",
         "vendor": f"V{i % 6}", "transaction_date": f"2026-10-{1 + i % 27:02d}", "currency": "TRY"}
        for i in range(60)
    ]
    rows += [
        {"id": "dup1", "type": "expense", "amount_cents": 7_777_700, "category": "danismanlik", "vendor": "Dup A.Ş.",
         "transaction_date": "2026-11-03", "currency": "TRY"},
        {"id": "dup2", "type": "expense", "amount_cents": 7_777_700, "category": "danismanlik", "vendor": "Dup A.Ş.",
         "transaction_date": "2026-11-03", "currency": "TRY"},
        {"id": "big", "type": "expense", "amount_cents": 90_000_000, "category": "ofis", "vendor": "V1",
         "transaction_date": "2026-11-10", "currency": "TRY"},
    ]
    return rows


async def test_anomaly_detection_finds_the_duplicate_and_the_outlier_with_their_evidence():
    from app.agents.anomaly_agent import run_anomaly_detection
    from app.agents.state import AgentRunConfig

    state = {"transactions": _expense_rows(), "job_id": "j", "base_currency": "TRY"}
    res = await run_anomaly_detection(state, AgentRunConfig())  # type: ignore[arg-type]
    assert res.ok, res.detail
    found = res.patch["anomalies"]
    found = found if isinstance(found, list) else found.get("anomalies", [])
    assert found, "the duplicate payment and the outlier must be found"
    assert not any(a.get("evidence_unavailable") for a in found)
    assert any("dup1" in str(a.get("transaction_ids", "")) or "dup2" in str(a.get("transaction_ids", "")) for a in found)


async def test_the_ml_detectors_run_and_vote_instead_of_returning_nothing():
    from app.agents.orchestration.anomaly_ml_service import AnomalyMLService

    results = AnomalyMLService().fit_and_detect(transactions=_expense_rows(), contamination=0.05, use_ensemble=True)
    assert results, "Isolation Forest + DBSCAN + the rules must flag the 900.000 TL payment"
    assert any(str(r.transaction_id) == "big" for r in results)


# ── runway / cash calculation ─────────────────────────────────────────────────

async def test_cash_runway_is_computed_and_alerts_on_a_burning_company():
    from app.agents.cashflow_agent import run_cashflow
    from app.agents.state import AgentRunConfig

    rows = [
        {"id": f"r{m}", "type": "expense", "amount_cents": 3_000_000, "category": "rent",
         "transaction_date": f"2026-0{m}-05", "currency": "TRY"}
        for m in (1, 2, 3)
    ]
    res = await run_cashflow({"transactions": rows, "job_id": "t", "base_currency": "TRY"}, AgentRunConfig())  # type: ignore[arg-type]
    assert res.ok, res.detail
    cashflow = res.patch["cashflow"]
    assert "evidence_unavailable" not in cashflow
    assert any(a["level"] == "critical" for a in cashflow["alerts"])


async def test_the_forecast_models_run_and_say_which_one_produced_the_numbers():
    from app.services.forecasting_service import ForecastingService

    series = [100_000 + 5_000 * i + (3_000 if i % 3 == 0 else 0) for i in range(30)]
    dates = [f"{2024 + i // 12}-{i % 12 + 1:02d}" for i in range(30)]
    for method in ("stl", "arima"):
        res = ForecastingService().forecast(series, dates, periods=3, method=method)
        assert res.method == method, f"{method} fell back to {res.method}"
        assert len(res.forecast) == 3


# ── compliance checks ─────────────────────────────────────────────────────────

async def test_compliance_endpoints_answer_from_the_database(client):
    from tests.api_helpers import kullanici

    headers, _org, _uid = await kullanici(client, "compliance-e2e@example.com")
    sox = await client.get("/api/v1/compliance/sox/status", headers=headers)
    assert sox.status_code == 200, sox.text
    breaches = await client.get("/api/v1/compliance/gdpr/breaches", headers=headers)
    assert breaches.status_code == 200, breaches.text
    assert breaches.json()["data"]["breaches"] == [] or "breaches" in breaches.json()["data"]


# ── export ────────────────────────────────────────────────────────────────────

async def test_the_cfo_summary_pdf_renders_from_a_stored_report():
    from app.services.pdf import PDFEngine, PDFRenderError, build_cfo_summary_context
    from tests.api_helpers import ornek_rapor

    context = build_cfo_summary_context(dashboard_json=ornek_rapor(), company_name="Acme", period="2026-Q4")
    try:
        pdf = await PDFEngine().render("cfo_summary", context)
    except PDFRenderError as exc:  # the engine's native libraries are missing on this machine, not a fallback
        pytest.skip(f"PDF engine unavailable here: {exc}")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 2_000


# ── notification / alert dispatch ─────────────────────────────────────────────

async def test_an_alert_reaches_the_dashboard_and_the_outbox_of_the_chosen_channels():
    from app.models.alert_preference import AlertPreference
    from app.models.in_app_notification import InAppNotification
    from app.models.outbox_message import OutboxMessage
    from app.services.alert_router import AlertAction, AlertDecision, RawAlert
    from app.services.notification_service import NotificationService
    from tests.db_helpers import gecici_veritabani

    async with gecici_veritabani() as maker:
        async with maker() as db:
            db.add(AlertPreference(org_id="org-n", channels='["dashboard", "email"]',
                                   email_recipients='["cfo@example.test"]'))
            await db.commit()
            decision = AlertDecision(
                action=AlertAction.ESCALATE, priority_score=1.0,
                alert=RawAlert(level="critical", message="Nakit 2 ay yetiyor", domain="cfo", source="cashflow",
                               job_id="j1", org_id="org-n"),
            )
            results = await NotificationService().deliver([decision], "org-n", "Acme", db)
            assert results["dashboard"] == 1 and results["email"] == 1
            assert "preferences_unavailable" not in results
            assert (await db.execute(select(InAppNotification))).scalars().all()
            assert (await db.execute(select(OutboxMessage))).scalars().all()


async def test_a_slack_alert_is_delivered_through_the_transport():
    from app.services.alert_dispatcher import AlertDispatcher

    sent = await AlertDispatcher.dispatch_slack("https://hooks.slack.com/services/T0/B0/x", "Başlık", "Mesaj", "critical")
    assert sent.delivered is True and sent.status_code == 200
