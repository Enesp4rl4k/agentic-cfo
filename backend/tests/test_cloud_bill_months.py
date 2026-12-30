"""A cloud bill of several months: its total is not a month's, and the 60 % behind the waste is said wherever it shows."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.board_deck_agent import run_board_deck_agent
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.strategic_priorities_agent import _build_priorities_from_risks
from app.agents.ceo.synthesis_agent import _condense_tech_summary, _detect_cross_risks
from app.agents.cto.infra_agent import (
    _build_infra_alerts,
    _compute_infra_metrics,
    _parse_billing_csv,
)

SHORT_RUNWAY = {"cash_runway_months": 2.0, "runway_basis": "known", "runway_proven": True, "monthly_burn_cents": 100_000_00}


def _bill(*months: str, staging: int = 30_000, prod: int = 70_000) -> dict[str, Any]:
    rows = "".join(f"{m},staging-db,{staging}\n{m},prod-api,{prod}\n" for m in months)
    return _compute_infra_metrics(_parse_billing_csv("date,service,cost\n" + rows))


QUARTER = ("2026-01-31", "2026-02-28", "2026-03-31")


def test_three_months_are_divided_by_three():
    """30 000 a month on staging: 18 000 a month reducible. It was written as 54,000/month."""
    infra = _bill(*QUARTER)
    assert infra["months_billed"] == 3
    assert (infra["total_cost_cents"], infra["cost_monthly_cents"]) == (300_000_00, 100_000_00)
    assert (infra["waste_estimate_cents"], infra["waste_monthly_cents"]) == (54_000_00, 18_000_00)
    assert infra["waste_items"][0]["reason"] == "Üretim dışı ortam harcaması: 30,000 (aylık)"
    message = _build_infra_alerts(infra)[0]["message"]
    assert "18,000 (aylık, tahmini, varsayım: %60)" in message and "54,000" not in message


def test_the_monthly_threshold_is_compared_with_a_month():
    """2 000 a month is under the 5 000 a month that asks for a review, however many months the bill holds."""
    assert _bill(*QUARTER, staging=2_000)["waste_items"] == []


@pytest.mark.parametrize("dates", [("",), ("31.01.2026", "28.02.2026"), ("2026-01-31", "")])
def test_an_unknown_month_leaves_no_monthly_amount(dates):
    infra = _bill(*dates)
    assert infra["months_billed"] is None and infra["cost_monthly_cents"] is None and infra["waste_monthly_cents"] is None
    said = " ".join(a["message"] for a in _build_infra_alerts(infra))
    assert "fatura dönemi toplamı" in said and "aylık" not in said


async def _deck(tech: dict[str, Any], priorities: list[dict[str, Any]]) -> dict[str, Any]:
    result = await run_board_deck_agent(  # type: ignore[arg-type]
        {"job_id": "j", "financial_summary": SHORT_RUNWAY, "tech_summary": tech, "strategic_priorities": priorities},
        DEFAULT_CEO_RUN_CONFIG)
    return result.patch["board_deck"]


@pytest.mark.parametrize(("dates", "amount", "basis"), [
    (QUARTER, "18", "aylık, tahmini, varsayım: %60"),
    (("",), "18", "fatura dönemi toplamı, tahmini, varsayım: %60"),
])
async def test_the_ceo_layer_says_the_period_and_the_assumption(dates, amount, basis):
    tech = _condense_tech_summary({"infra": _bill(*dates)})
    risk = next(r for r in _detect_cross_risks(SHORT_RUNWAY, tech) if r["risk_id"] == "cross-infra-cash-runway")
    assert f"{amount},000 ({basis})" in risk["recommended_action"] and "months" not in risk["recommended_action"]
    priority = next(p for p in _build_priorities_from_risks([], SHORT_RUNWAY, tech) if p["owner_role"] == "CTO")
    assert f"{amount},000 ({basis})" in priority["title"]

    deck = await _deck(tech, [priority])
    for slide, label in ((2, "Cloud Israfı"), (5, "Cloud Tasarrufu Potansiyeli")):
        shown = {m["label"]: m for m in deck["slides"][slide]["key_metrics"]}[label]
        assert shown["value"] == f"{amount}K ({basis})"
        assert "Pisti" not in shown.get("sub", "")
    assert {m["label"]: m for m in deck["slides"][2]["key_metrics"]}["Cloud Israfı"]["sub"].startswith("Tasarruf: 13000")
    assert f"{amount}K ({basis})" in deck["one_page_summary"]


def test_the_chat_and_the_report_say_it_too():
    from app.agents.chat_agent import _build_executive_context
    from app.services.chat_role_lines import cto_lines
    from app.services.unified_report import _build_cto_section

    cto = {"infra": _bill(*QUARTER)}
    chat = _build_executive_context(cto_result=cto)
    assert "300,000 (total of the billed period)" in chat and "/month" not in chat and "varsayım: %60" in chat
    assert "varsayım: %60" in "\n".join(cto_lines(cto))
    assert _build_cto_section(cto)["metrics"]["infra_waste"] == "18K (aylık, tahmini, varsayım: %60)"
