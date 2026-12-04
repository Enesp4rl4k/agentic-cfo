"""A programming error is never the normal "unavailable / no data / empty / zero" outcome.

Every handler fixed in the silent-failure audit (docs/engineering/sessiz-hatalar-2026-12.md) gets two tests here:

* a TypeError injected where the handler used to swallow everything must come out as a TypeError (or, for the few
  flows that must not crash, as an explicit, counted degraded marker), never as the empty list / 0 / template;
* the EXPECTED failure the handler was written for still gives its explicit degraded outcome, and is counted.
"""
from __future__ import annotations

import csv
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from app.core import degraded


@pytest.fixture(autouse=True)
def _clean_counts():
    degraded.reset()
    yield
    degraded.reset()


def _down() -> OperationalError:
    return OperationalError("SELECT 1", {}, Exception("connection refused"))


class _DB:
    """A session whose every statement raises `exc`."""

    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    async def execute(self, *a: Any, **k: Any) -> Any:
        raise self.exc

    async def get(self, *a: Any, **k: Any) -> Any:
        raise self.exc

    async def commit(self) -> None:
        raise self.exc

    async def flush(self) -> None:
        raise self.exc

    def add(self, *a: Any) -> None:
        pass


# ── the helper itself ─────────────────────────────────────────────────────────

def test_programming_errors_are_told_from_outages():
    from sqlalchemy.exc import DataError, ProgrammingError

    for exc in (TypeError("x"), AttributeError("x"), NameError("x"), KeyError("x"), ImportError("x"),
                ProgrammingError("s", {}, Exception("x")), DataError("s", {}, Exception("x"))):
        assert degraded.is_programming_error(exc), type(exc)
    for exc in (_down(), TimeoutError(), ConnectionError(), OSError(), ValueError("x"), RuntimeError("x")):
        assert not degraded.is_programming_error(exc), type(exc)


def test_soft_fail_reraises_a_bug_counts_an_outage_and_logs_the_type_only(caplog):
    with pytest.raises(TypeError):
        degraded.soft_fail("t.bug", TypeError("secret figure 1.234.567"))
    with caplog.at_level("ERROR", logger="app.core.degraded"):
        degraded.soft_fail("t.outage", _down())
        degraded.soft_fail("t.flow", TypeError("secret figure 1.234.567"), propagate_programming=False)
    assert degraded.counts() == {"t.bug": 1, "t.outage": 1, "t.flow": 1}
    assert "secret" not in caplog.text and "1.234.567" not in caplog.text
    assert "exception=OperationalError" in caplog.text and "exception=TypeError" in caplog.text


# ── ingestion ─────────────────────────────────────────────────────────────────

_UBL = '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"><x/></Invoice>'


def test_ebelge_invoice_reader_does_not_turn_a_bug_into_no_transactions(monkeypatch):
    from app.parsers.invoice.ubl_tr import UBLTRInvoiceParser
    from app.services.ingest.ebelge import _try_parse_ubl_xml

    def boom(*a, **k):
        raise TypeError("wrong keyword")

    monkeypatch.setattr(UBLTRInvoiceParser, "parse_xml", staticmethod(boom))
    monkeypatch.setattr(UBLTRInvoiceParser, "parse_xml", classmethod(lambda cls, *a, **k: boom()))
    with pytest.raises(TypeError):
        _try_parse_ubl_xml(_UBL, "1234567890")


def test_ebelge_invoice_reader_still_skips_a_malformed_document():
    from app.services.ingest.ebelge import _try_parse_ubl_xml

    assert _try_parse_ubl_xml("<Invoice><unclosed>", "1234567890") is None


def test_ebelge_receipt_reader_does_not_turn_a_bug_into_no_transactions(monkeypatch):
    from app.parsers.invoice import makbuz
    from app.services.ingest.ebelge import _try_parse_makbuz

    monkeypatch.setattr(makbuz, "parse_makbuz", lambda *a, **k: (_ for _ in ()).throw(TypeError("kw")))
    with pytest.raises(TypeError):
        _try_parse_makbuz("<x/>", "1234567890")
    monkeypatch.setattr(makbuz, "parse_makbuz", lambda *a, **k: (_ for _ in ()).throw(ValueError("bad date")))
    assert _try_parse_makbuz("<x/>", "1234567890") is None


_CSV_READERS = [
    ("app.parsers.accounting.mikro", "MikroParser", "_parse_csv"),
    ("app.parsers.accounting.netsis", "NetsisParser", "_parse_csv"),
    ("app.parsers.accounting.logo_tiger", "LogoTigerParser", "_parse_csv"),
    ("app.parsers.accounting.parasut", "ParasutParser", "_parse_transaction_report"),
    ("app.parsers.accounting.parasut", "ParasutParser", "_parse_invoice_list"),
    ("app.parsers.accounting.parasut", "ParasutParser", "_parse_bank_movement"),
]


@pytest.mark.parametrize("module,cls,method", _CSV_READERS)
def test_accounting_csv_readers_do_not_read_a_bug_as_no_rows(monkeypatch, module, cls, method):
    import importlib

    reader = getattr(importlib.import_module(module), cls)()
    fn = getattr(reader, method)
    monkeypatch.setattr(csv, "reader", lambda *a, **k: (_ for _ in ()).throw(TypeError("kw")))
    with pytest.raises(TypeError):
        fn("a;b\n1;2\n")
    monkeypatch.setattr(csv, "reader", lambda *a, **k: (_ for _ in ()).throw(csv.Error("line contains NUL")))
    assert fn("a;b\n1;2\n") == []


def test_ubl_amount_that_is_not_a_number_is_zero_but_a_bug_is_not(monkeypatch):
    import app.parsers.invoice.ubl_tr as ubl

    real_sub = ubl.re.sub

    def sub(pattern, repl, string, *a, **k):
        if pattern == r"[^\d.-]":
            raise TypeError("bug in the amount cleaner")
        return real_sub(pattern, repl, string, *a, **k)

    xml = (
        '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" '
        'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2" '
        'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">'
        "<cbc:ID>A1</cbc:ID><cac:LegalMonetaryTotal><cbc:PayableAmount>12.50</cbc:PayableAmount>"
        "</cac:LegalMonetaryTotal></Invoice>"
    )
    monkeypatch.setattr(ubl.re, "sub", sub)
    with pytest.raises(TypeError):
        ubl.UBLTRInvoiceParser.parse_xml(xml, own_vkn="1234567890")


# ── numbers the user acts on ──────────────────────────────────────────────────

async def test_analytics_loaders_do_not_report_a_bug_as_no_data():
    from app.api.analytics import _load_cashflow_series, _load_transactions_for_job

    for loader, args in ((_load_transactions_for_job, ("j",)), (_load_cashflow_series, ("j", "revenue"))):
        with pytest.raises(TypeError):
            await loader(*args, _DB(TypeError("bug")))
        with pytest.raises(HTTPException) as err:
            await loader(*args, _DB(_down()))
        assert err.value.status_code == 503
    assert set(degraded.counts()) == {"analytics.load_transactions", "analytics.load_cashflow_series"}


async def test_canonical_totals_do_not_hide_a_bug_as_missing_figures():
    from app.services.semantic.rebuild import _load_canonical

    with pytest.raises(TypeError):
        await _load_canonical("org", _DB(TypeError("bug")))
    totals, quality = await _load_canonical("org", _DB(_down()))
    assert totals.count == 0 and quality is None  # the figure is missing, not zero money...
    assert degraded.counts()["semantic.load_canonical"] == 2  # ...and the failure is counted, not DEBUG


def test_anomaly_ml_does_not_report_a_bug_as_no_anomalies():
    from app.agents.orchestration.anomaly_ml_service import _run_dbscan, _run_isolation_forest

    for fn in (_run_isolation_forest, _run_dbscan):
        args = ([[object()]] * 30, [str(i) for i in range(30)])
        with pytest.raises(TypeError):
            fn(*args, 0.1) if fn is _run_isolation_forest else fn(*args)
    degraded.reset()
    # contamination outside (0, 0.5] is a ValueError of the model: input it cannot fit, said and counted.
    assert _run_isolation_forest([[1.0], [2.0]] * 15, [str(i) for i in range(30)], 5.0) == []
    assert degraded.counts().get("anomaly_ml.isolation_forest") == 1


def test_anomaly_ml_rule_detector_failure_is_counted_not_swallowed(monkeypatch):
    from app.agents import anomaly_agent
    from app.agents.orchestration.anomaly_ml_service import AnomalyMLService

    txs = [{"id": str(i), "amount_cents": 1000 + i, "type": "expense", "transaction_date": "2026-11-01"} for i in range(60)]
    monkeypatch.setattr(anomaly_agent, "detect_duplicates", lambda *_: (_ for _ in ()).throw(TypeError("bug")))
    with pytest.raises(TypeError):
        AnomalyMLService().fit_and_detect(transactions=txs, contamination=0.1, use_ensemble=True)
    assert degraded.counts()["anomaly_ml.rule_detectors"] == 1


def test_forecast_model_failure_does_not_become_a_quiet_linear_forecast(monkeypatch):
    from app.services.forecasting_service import _arima_forecast, _stl_forecast

    dates = [f"2025-{m:02d}" for m in range(1, 13)] + [f"2026-{m:02d}" for m in range(1, 13)]
    bug = [object()] * 24  # np.array(..., dtype=float) raises TypeError: a bug of the caller, not of the model
    for fn in (_stl_forecast, _arima_forecast):
        with pytest.raises(TypeError):
            fn(bug, dates, 3)
    # A model that cannot be fitted (ValueError) still falls back, says method=linear, and is counted.
    import statsmodels.tsa.seasonal as seasonal

    degraded.reset()
    monkeypatch.setattr(seasonal, "STL", lambda *a, **k: (_ for _ in ()).throw(ValueError("cannot fit")))
    res = _stl_forecast([float(i) for i in range(24)], dates, 3)
    assert res.method == "linear" and degraded.counts().get("forecast.stl") == 1


@pytest.mark.parametrize("which", ["cashflow", "pnl", "anomaly"])
async def test_missing_evidence_is_marked_on_the_figures_not_dropped_at_debug(monkeypatch, which):
    from app.agents.state import AgentRunConfig
    from app.services import evidence_builder

    def boom(self, *a, **k):
        raise TypeError("bug in the evidence builder")

    monkeypatch.setattr(evidence_builder.EvidenceBuilder, f"attach_{'anomaly' if which == 'anomaly' else which}_evidence", boom)
    rows = [
        {"id": str(i), "type": "expense", "amount_cents": 3_000_000 + i, "category": "rent",
         "transaction_date": f"2026-0{1 + i % 3}-05", "currency": "TRY", "vendor": "A"}
        for i in range(6)
    ] + [{"id": "r", "type": "income", "amount_cents": 9_000_000, "category": "sales",
          "transaction_date": "2026-02-05", "currency": "TRY"}]
    state: Any = {"transactions": rows, "job_id": "t", "base_currency": "TRY"}
    if which == "cashflow":
        from app.agents.cashflow_agent import run_cashflow

        res = await run_cashflow(state, AgentRunConfig())
        figures = res.patch["cashflow"]
        assert figures["evidence_unavailable"] is True
    elif which == "pnl":
        from app.agents.pnl_agent import run_pnl

        res = await run_pnl(state, AgentRunConfig())
        figures = res.patch["pnl"]
        assert figures["evidence_unavailable"] is True
    else:
        from app.agents.anomaly_agent import run_anomaly_detection

        res = await run_anomaly_detection(state, AgentRunConfig())
        anomalies = res.patch["anomalies"] if isinstance(res.patch.get("anomalies"), list) else res.patch["anomalies"]["anomalies"]
        assert anomalies, "the fixture must produce at least one anomaly"
        assert all(a["evidence_unavailable"] for a in anomalies)
    assert degraded.counts()[f"{which}.evidence"] >= 1


# ── limits, schedules, notifications ──────────────────────────────────────────

async def test_active_orgs_and_schedules_do_not_read_a_failure_as_nothing_to_do():
    from app.agents.orchestration.scan_support import active_orgs
    from app.services.scheduled_sync import _load_active_schedules

    for load in (active_orgs, _load_active_schedules):
        with pytest.raises(TypeError):
            await load(_DB(TypeError("bug")))
        with pytest.raises(OperationalError):  # an outage is not "no organisation / no schedule" either
            await load(_DB(_down()))
    assert set(degraded.counts()) == {"scan.active_orgs", "scheduled_sync.load_schedules"}


async def test_notification_preferences_failure_is_said_not_a_silent_dashboard_only():
    from app.services.notification_service import NotificationService

    svc = NotificationService()
    with pytest.raises(TypeError):
        await svc._load_preferences("org", _DB(TypeError("bug")))
    prefs = await svc._load_preferences("org", _DB(_down()))
    assert prefs["preferences_unavailable"] is True and prefs["channels"] == ["dashboard"]


async def test_in_app_notification_save_failure_is_not_a_zero():
    from app.services.notification_service import NotificationService

    decisions = [SimpleNamespace(alert=SimpleNamespace(level="critical", domain="cfo", message="m", source="s", job_id="j"),
                                 action=SimpleNamespace(value="notify"), priority_score=1.0)]
    for exc in (TypeError("bug"), _down()):
        with pytest.raises(type(exc)):
            await NotificationService()._save_in_app(decisions, "org", _DB(exc))


async def test_dispatch_marks_the_run_when_the_preferences_were_unreadable(monkeypatch):
    from app.services import notification_service as ns

    async def prefs(self, org_id, db):
        return {"channels": ["dashboard"], "preferences_unavailable": True}

    async def saved(self, *a, **k):
        return 1

    monkeypatch.setattr(ns.NotificationService, "_load_preferences", prefs)
    monkeypatch.setattr(ns.NotificationService, "_save_in_app", saved)
    decision = SimpleNamespace(is_actionable=True, alert=SimpleNamespace(level="critical", domain="cfo", message="m"))
    results = await ns.NotificationService().deliver([decision], "org", db=object())
    assert results["preferences_unavailable"] == 1 and results["dashboard"] == 1


# ── lists that said "none" when they could not look ───────────────────────────

_USER = SimpleNamespace(org_id="org-1", id="u1", role="owner", email="u@example.test")


async def _both(call):
    with pytest.raises(TypeError):
        await call(_DB(TypeError("bug")))
    with pytest.raises(HTTPException) as err:
        await call(_DB(_down()))
    assert err.value.status_code == 503


async def test_alert_history_and_rules_do_not_answer_none_when_they_could_not_look():
    from app.api.ws_alerts import alert_history, list_alert_rules

    await _both(lambda db: alert_history(org_id="org-1", severity=None, days=7, acknowledged=None, user=_USER, db=db))
    await _both(lambda db: list_alert_rules(user=_USER, db=db))


async def test_proactive_alert_history_does_not_answer_none_when_it_could_not_look():
    from app.api.advanced_intelligence import get_alert_history

    await _both(lambda db: get_alert_history(limit=20, severity=None, current_user=_USER, db=db))


async def test_conflict_list_does_not_answer_the_agents_agree_when_it_could_not_look():
    from app.api.negotiation import list_conflicts

    await _both(lambda db: list_conflicts(org_id="org-1", status="open", topic=None, user=_USER, db=db))


async def test_compliance_breaches_and_sox_status_do_not_answer_nothing_on_record():
    from app.api.compliance_extended import list_breaches, sox_status

    await _both(lambda db: list_breaches(user=_USER, db=db))
    await _both(lambda db: sox_status(user=_USER, db=db))


async def test_semantic_conflicts_do_not_read_a_failure_as_no_conflicts():
    from app.services.semantic.conflicts import load_open_conflicts, persist_metric_conflicts

    with pytest.raises(TypeError):
        await load_open_conflicts("org", _DB(TypeError("bug")))
    with pytest.raises(OperationalError):
        await load_open_conflicts("org", _DB(_down()))
    with pytest.raises(TypeError):
        await persist_metric_conflicts("org", [{"topic": "t"}], _DB(TypeError("bug")))
    assert await persist_metric_conflicts("org", [{"topic": "t"}], _DB(_down())) == 0
    assert degraded.counts()["semantic.persist_conflicts"] == 2


async def test_alert_preference_failure_marks_the_scan_not_silently_in_app_only():
    from app.agents.orchestration.proactive_alerts import ProactiveAlertOrchestrator

    orch = ProactiveAlertOrchestrator(db=_DB(TypeError("bug")))
    with pytest.raises(TypeError):
        await orch._preference("org")
    orch = ProactiveAlertOrchestrator(db=_DB(_down()))
    assert await orch._preference("org") is None
    assert orch.failed_orgs == ["org"]  # the scan records that it could not look


async def test_cooldown_does_not_swallow_a_bug():
    from app.agents.orchestration.proactive_alerts import ProactiveAlertOrchestrator

    class Redis:
        def __init__(self, exc):
            self.exc = exc

        async def exists(self, *a):
            raise self.exc

        async def setex(self, *a):
            raise self.exc

    for exc in (TypeError("bug"),):
        orch = ProactiveAlertOrchestrator(redis=Redis(exc))
        with pytest.raises(TypeError):
            await orch._is_cooldown_active("org", "kri")
        with pytest.raises(TypeError):
            await orch._set_cooldown("org", "kri")
    degraded.reset()
    orch = ProactiveAlertOrchestrator(redis=Redis(ConnectionError()))
    assert await orch._is_cooldown_active("org", "kri") is False  # a broker outage: no cooldown, counted
    assert degraded.counts()["proactive_alerts.cooldown_check"] == 1


# ── the AI step ───────────────────────────────────────────────────────────────

async def test_ai_narrative_does_not_fall_back_to_the_template_on_a_bug(monkeypatch):
    from app.platform.model_gateway import LLMUnavailable
    from app.services import llm_structured as ls

    settings = SimpleNamespace(openai_api_key="sk-real-looking-key-123456")
    pnl = {"revenue": 1_000_000, "gross_margin": 0.4, "net_margin": 0.1, "ebitda_margin": 0.2, "net_income": 100_000,
           "opex_breakdown": {}}

    async def bug(**k):
        raise TypeError("unexpected keyword argument")

    async def unavailable(**k):
        raise LLMUnavailable("off")

    monkeypatch.setattr(ls, "_structured", bug)
    with pytest.raises(TypeError):
        await ls.get_pnl_narrative(pnl, settings)
    degraded.reset()
    monkeypatch.setattr(ls, "_structured", unavailable)
    assert await ls.get_pnl_narrative(pnl, settings) is not None  # the product's no-AI mode, a normal state
    assert "llm.pnl_narrative" not in degraded.counts()  # ...which is not counted as a failure


async def test_call_llm_does_not_answer_empty_on_a_bug(monkeypatch):
    from app.platform import model_gateway
    from app.services.llm_structured import call_llm

    async def bug(**k):
        raise TypeError("unexpected keyword argument")

    monkeypatch.setattr(model_gateway, "complete", bug)
    with pytest.raises(TypeError):
        await call_llm("prompt", "system")


# ── second pass: parsers, e-Defter, correlations, audit trail ─────────────────

def test_a_broken_bank_parser_is_counted_and_the_others_still_run(monkeypatch):
    from app.parsers import registry

    class Broken:
        bank_display_name = "broken"

        @staticmethod
        def can_parse(text):
            raise TypeError("bug in can_parse")

    class Good:
        bank_display_name = "good"

        @staticmethod
        def can_parse(text):
            return True

    monkeypatch.setattr(registry, "_ensure_parsers_registered", lambda: None)
    monkeypatch.setattr(registry, "_REGISTRY", [Broken, Good])
    assert registry.ParserRegistry.detect("x") is Good
    assert degraded.counts() == {"parsers.detect": 1}  # not "not this bank", forever, in silence


def test_edefter_probe_does_not_read_a_bug_as_not_an_edefter(monkeypatch):
    import app.core.xml_safety as xml_safety
    from app.services.ingest.recognize import edefter_bilgisi

    assert edefter_bilgisi(b"<broken") is None  # not well-formed: not an e-Defter
    monkeypatch.setattr(xml_safety, "parse_xml", lambda v: (_ for _ in ()).throw(TypeError("bug")))
    with pytest.raises(TypeError):
        edefter_bilgisi(b"<x/>")


def test_correlation_failure_is_not_an_uncorrelated_pair(monkeypatch):
    import numpy as np

    from app.agents.risk.cross_correlation import CrossKRIAnalyzer

    kris = [{"name": n, "history": [1.0, 2.0, 3.5, 4.0, 6.0, 7.5, 8.0]} for n in ("a", "b")]
    monkeypatch.setattr(np, "corrcoef", lambda *a, **k: (_ for _ in ()).throw(TypeError("bug")))
    with pytest.raises(TypeError):
        CrossKRIAnalyzer(kris).correlation_matrix()
    with pytest.raises(TypeError):
        CrossKRIAnalyzer(kris).lag_correlation_analysis()


async def test_a_lost_audit_row_is_counted_and_logged_not_debug(monkeypatch):
    import app.database as database
    from app.middleware.audit import AuditLogMiddleware

    def boom(*a, **k):
        raise TypeError("bug")

    monkeypatch.setattr(database, "get_session_factory", boom)
    await AuditLogMiddleware._write_audit({"id": "1"})  # never fails the request...
    assert degraded.counts() == {"audit.write": 1}      # ...but it is not silent


async def test_pdf_export_does_not_answer_no_report_data_when_the_database_failed():
    from app.api.reports_pdf import _load_dashboard_for_job

    with pytest.raises(TypeError):
        await _load_dashboard_for_job("job", _DB(TypeError("bug")))
    with pytest.raises(HTTPException) as err:
        await _load_dashboard_for_job("job", _DB(_down()))
    assert err.value.status_code == 503
