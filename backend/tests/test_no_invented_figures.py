"""A figure derived from a constant nobody measured does not reach a report: it is computed from the rows it needs, or
the report says "Veri yok"."""
from __future__ import annotations

import io
from typing import Any

import pytest

from app.agents.tr_vertical import _board_deck_from
from app.services.board_deck_pdf import BoardDeckPDFBuilder, BoardDeckPDFExporter
from tests.api_helpers import bellek_istemcisi
from tests.test_ceo_money_units import company_with_report, store_job


def pdf_text(data: bytes) -> str:
    import pymupdf

    return " ".join("".join(p.get_text() for p in pymupdf.open(stream=io.BytesIO(data), filetype="pdf")).split())


def _kpis(pnl: dict[str, Any], **sections: dict[str, Any]) -> str:
    text = pdf_text(BoardDeckPDFExporter.generate_pdf_bytes(
        pnl=pnl, cashflow=sections.get("cashflow", {}), forecast={}, company_name="A", period="2026-05"))
    return text


BASE = {"currency": "TRY", "revenue": 1_000_000_00, "net_income": 100_000_00}


def test_ebitda_is_not_a_multiple_of_net_income():
    text = _kpis(BASE)
    assert "115,000" not in text      # 100 000 x 1.15
    assert "FAVÖK" in text and "Veri yok" in text


@pytest.mark.parametrize(("extra", "shown"), [
    ({"ebitda": 0}, "0.00"),                                              # a stated zero is a zero
    ({"ebitda": 250_000_00}, "250,000.00"),
    ({"gross_profit": 600_000_00, "total_opex": 420_000_00}, "180,000.00"),
    ({"gross_profit": 600_000_00, "operating_expenses": 420_000_00}, "180,000.00"),
])
def test_ebitda_is_the_stated_or_the_computable_one(extra, shown):
    text = _kpis({**BASE, "gross_margin": 0.6, **extra})
    assert shown in text and "115,000" not in text


def test_a_deck_of_missing_figures_says_so_and_praises_nothing():
    text = _kpis({"currency": "TRY"})
    assert "gelir hedeflerine uyum" not in text
    assert "0.00" not in text and "%0.0" not in text and "%100.0" not in text
    assert text.count("Veri yok") >= 8


# ── The board deck PDF a user downloads ───────────────────────────────────────

async def test_the_downloaded_deck_carries_no_kri_score_nobody_measured():
    """The score was the pipeline's own confidence x 10: 10.0 for every stored report."""
    from app.agents.risk.gercek_kri import gercek_kri

    async with bellek_istemcisi() as client:
        headers, org_id, report = await company_with_report(client)
        await store_job(client, org_id, report)
        r = await client.post("/api/v1/advanced/board-deck-pdf", json={"job_id": "job-1"}, headers=headers)
        assert r.status_code == 200, r.text
        text = pdf_text(r.content)
    _, posture = gercek_kri(report["pnl"], report["forecast"], None)
    counts = posture["counts"]
    assert f"Score {posture['kri_score']} — red {counts['red']}, amber {counts['amber']}, green {counts['green']}" in text
    assert "Score 10.0" not in text


async def test_the_downloaded_deck_of_a_report_without_a_margin():
    async with bellek_istemcisi() as client:
        headers, org_id, report = await company_with_report(client)
        report["pnl"].update(net_margin=None, revenue=None)
        await store_job(client, org_id, report)
        r = await client.post("/api/v1/advanced/board-deck-pdf", json={"job_id": "job-1"}, headers=headers)
        assert r.status_code == 200, r.text
        text = pdf_text(r.content)
    assert "0.0%" not in text and "Veri yok" in text
    assert "50" not in text.split("Executive Summary")[0].split("Company Health:")[1], text


@pytest.mark.parametrize(("margin", "health"), [(0.2, 80), (0.05, 65), (0.0, 50), (-0.05, 50), (-0.2, 30), (None, None)])
def test_the_health_of_the_deck_is_read_from_a_known_margin(margin, health):
    deck = _board_deck_from("A", "2026-05", {"pnl": {"net_margin": margin}}, None)  # type: ignore[arg-type]
    assert deck["health_score"] == health
    assert BoardDeckPDFBuilder().build_pdf(deck)[:4] == b"%PDF"


@pytest.mark.parametrize("pnl", [{}, {"net_margin": None}, {"revenue": 0, "net_income": -5_000_00, "net_margin": 0.0}])
def test_a_deck_without_a_margin_states_no_health(pnl):
    """With no revenue the pipeline writes a margin of 0.0, which was scored as 50 "watch"."""
    deck = _board_deck_from("A", "2026-05", {"pnl": pnl}, None)  # type: ignore[arg-type]
    assert deck["health_score"] is None and deck["health_label"] is None
    text = pdf_text(BoardDeckPDFBuilder().build_pdf(deck))
    assert "Company Health: Veri yok" in text and "0.0%" not in text


# ── The CEO synthesis and its deck ────────────────────────────────────────────

async def _deck(client, cross: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    from app.services.company_context import get_company_context, save_company_context

    headers, org_id, report = await company_with_report(client)
    async with client._maker() as db:
        ctx = await get_company_context(org_id, db)
        for role, result in (cross or {}).items():
            setattr(ctx, f"last_{role}_result", result)
        await save_company_context(ctx, db)
    r = await client.post("/api/v1/ceo/synthesize", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"], report


async def test_the_scenarios_of_the_deck_are_the_forecasts():
    """They were the base forecast x 1.20 and x 0.80, beside a report that holds its own scenarios."""
    from app.core.currency_totals import fmt_compact

    async with bellek_istemcisi() as client:
        data, report = await _deck(client)
    shown = {m["label"]: m for s in data["board_deck"]["slides"] for m in s.get("key_metrics", [])}
    for label, name in (("Iyimser Senaryo", "optimistic"), ("Kötümser Senaryo", "pessimistic")):
        net = report["forecast"]["scenarios"][name]["twelve_month_net"]
        assert shown[label]["value"] == fmt_compact(net, "TRY")
        assert "20%" not in str(shown[label])


async def test_a_risk_without_a_measured_cost_states_none():
    """0.5 % of revenue per 4 hours of recovery, a tenth of the breached share, 5 % of revenue: nobody measured those."""
    cross = {
        "cto": {"cto_summary": {}, "incidents": {"total_incidents": 3, "mttr_hours": 8.0, "sla_breach_pct": 50.0}},
        "coo": {"coo_summary": {}, "sla": {"sla_breach_rate": 0.5, "sla_compliance": 0.5}},
        "risk": {"risk_summary": {"enterprise_risk_score": 5.0}, "register": {"unmitigated_critical": [{}, {}]}},
    }
    async with bellek_istemcisi() as client:
        data, _ = await _deck(client, cross)
    risks = {r["risk_id"]: r for r in data["cross_risks"]}
    for risk_id in ("cross-mttr-revenue", "cross-coo-sla-revenue"):
        assert risks[risk_id]["financial_impact_cents"] == 0, risk_id
    assert "/month in churn" not in str(risks)


def test_a_first_response_nobody_wrote_is_unknown():
    """It was a tenth of the resolution time."""
    from app.agents.coo.sla_agent import _compute_sla_metrics, _parse_sla_csv

    head = "ticket_id,priority,created_at,resolved_at"
    rows = "\nT1,p1,2026-05-01 09:00:00,2026-05-01 19:00:00\n"
    unknown = _compute_sla_metrics(_parse_sla_csv(head + rows))
    assert unknown["avg_response_time_hours"] is None and unknown["sla_compliance"] is not None
    written = _compute_sla_metrics(_parse_sla_csv(
        head + ",response_time_hours\nT1,p1,2026-05-01 09:00:00,2026-05-01 19:00:00,0.5\n"))
    assert written["avg_response_time_hours"] == 0.5
