"""A monthly expense, a period's net loss and a cloud waste are three kinds of money: the deck names each, adds none."""
from __future__ import annotations

from typing import Any

from app.agents.ceo.board_deck_agent import run_board_deck_agent
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.strategic_priorities_agent import _build_priorities_from_risks

FIN = {
    "cash_runway_months": 2.0, "runway_basis": "known", "runway_proven": True, "runway_level": "critical", "runway_attention": True,
    "net_margin": -0.2, "net_income_cents": -300_000_00, "revenue_cents": 1_500_000_00, "monthly_burn_cents": 100_000_00,
}
TECH = {"infra_waste_cents": 50_000_00, "infra_cost_cents": 200_000_00}


async def _deck(priorities: list[dict[str, Any]]) -> dict[str, Any]:
    state = {"job_id": "j", "financial_summary": FIN, "tech_summary": TECH, "cross_risks": [],
             "strategic_priorities": priorities, "period": "2026-06"}
    result = await run_board_deck_agent(state, DEFAULT_CEO_RUN_CONFIG)  # type: ignore[arg-type]
    assert result.ok
    return result.patch["board_deck"]


async def test_three_kinds_of_amount_are_listed_and_never_added():
    priorities = _build_priorities_from_risks([], FIN, TECH)
    assert {p["financial_impact_cents"] for p in priorities} == {100_000_00, 300_000_00, 50_000_00}
    deck = await _deck(priorities)
    slide, page = deck["slides"][4], deck["one_page_summary"]
    for text in (slide["narrative"], page):
        assert "450" not in text and "toplam tahmini etki" not in text.lower() and "TOPLAM TAHMİNİ" not in text
        assert "(aylık gider)" in text and "(dönem net zararı)" in text and "toplanmaz" in text
    assert [p["financial_impact"] for p in slide["priorities"]] == [
        "100K (aylık gider)", "300K (dönem net zararı)", "50K (fatura dönemi toplamı, tahmini, varsayım: %60)"]


async def test_without_amounts_nothing_is_said_about_them():
    deck = await _deck([])
    assert deck["slides"][4]["narrative"] == "İlk 0 öncelik aciliyet ve mali etki ile sıralandı."
    assert "toplanmaz" not in deck["one_page_summary"]
