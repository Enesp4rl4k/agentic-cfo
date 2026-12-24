"""The board deck and the SWOT say "no data" for what nobody measured: not 0, not "none found", not a strength."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.board_deck_agent import run_board_deck_agent
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.swot_agent import _extract_swot, run_swot_from_context
from app.agents.ceo.synthesis_agent import (
    _condense_financial_summary,
    _condense_hr_summary,
    _condense_tech_summary,
)

PNL = {"revenue": 1_000_000, "net_income": 120_000, "net_margin": 0.12, "gross_margin": 0.45, "currency": "TRY"}
CTO = {
    "infra": {"total_cost_cents": 200_000, "waste_estimate_cents": 10_000},
    "tech_debt": {"debt_score": 3.0},
    "incidents": {"mttr_hours": 1.5},
    "velocity": {"avg_velocity": 35, "velocity_trend": "up"},
    "cto_summary": {"overall_health_score": 4.0},
}
NOT_ASSESSED = "Çapraz alan riskleri değerlendirilmedi"


async def deck(cfo: dict[str, Any] | None, cto: dict[str, Any] | None, **state: Any) -> dict[str, Any]:
    result = await run_board_deck_agent({
        "job_id": "j", "period": "2026-06", "company_name": "Örnek",
        "financial_summary": _condense_financial_summary(cfo) if cfo else {},
        "tech_summary": _condense_tech_summary(cto) if cto else {},
        "cross_risks": [], **state,
    }, DEFAULT_CEO_RUN_CONFIG)  # type: ignore[typeddict-item]
    assert result.ok, result.detail
    out: dict[str, Any] = result.patch["board_deck"]
    return out


def metric(board: dict[str, Any], slide: int, label: str) -> dict[str, Any]:
    return next(m for m in board["slides"][slide - 1]["key_metrics"] if m["label"] == label)


def line(board: dict[str, Any], label: str) -> str:
    return next(ln for ln in board["one_page_summary"].splitlines() if label in ln)


# ── technology figures ───────────────────────────────────────────────────────

async def test_a_cto_run_without_incidents_still_gets_a_deck():
    """MTTR null in a present tech summary raised a TypeError, and the whole deck was lost."""
    board = await deck({"pnl": PNL}, {**CTO, "incidents": None})
    assert metric(board, 3, "MTTR")["value"] == "Veri yok"
    assert line(board, "MTTR").endswith("Veri yok")
    assert metric(board, 3, "Teknik Borç")["value"] == "3.0/10"


@pytest.mark.parametrize("cto", [None, {"velocity": CTO["velocity"], "cto_summary": CTO["cto_summary"]}])
async def test_unmeasured_technology_figures_are_not_zeros(cto):
    board = await deck({"pnl": PNL}, cto)
    for label in ("Teknik Borç", "MTTR"):
        assert metric(board, 3, label)["value"] == "Veri yok"
        assert line(board, label).endswith("Veri yok")


async def test_a_cto_result_without_a_score_is_not_the_healthiest_one():
    board = await deck({"pnl": PNL}, {"tech_debt": {"debt_score": 3.0}})
    assert metric(board, 1, "Teknoloji Sağlığı")["value"] == "—"
    assert "ölçülmedi" in line(board, "Sağlık Skoru")


async def test_measured_technology_figures_stay_zeros_included():
    board = await deck({"pnl": PNL}, {**CTO, "tech_debt": {"debt_score": 0.0}, "incidents": {"mttr_hours": 0.0}})
    assert metric(board, 3, "Teknik Borç")["value"] == "0.0/10"
    assert metric(board, 3, "MTTR")["value"] == "0.0s"
    assert line(board, "MTTR").endswith("0.0 saat")


@pytest.mark.parametrize("cto", [
    pytest.param(None, id="no CTO result"),
    pytest.param({**CTO, "velocity": None}, id="no sprint data"),
])
async def test_an_unmeasured_velocity_trend_is_not_flat(cto):
    assert metric(await deck({"pnl": PNL}, cto), 3, "Hız Trendi")["value"] == "Veri yok"


async def test_a_measured_velocity_trend_is_shown():
    assert metric(await deck({"pnl": PNL}, CTO), 3, "Hız Trendi")["value"] == "Up"


async def test_the_technology_slide_claims_no_data_it_does_not_have():
    without = (await deck({"pnl": PNL}, None))["slides"][2]["narrative"]
    assert "mevcut" not in without and "ölçülmedi" in without
    said = {**CTO, "cto_summary": {"overall_health_score": 4.0, "narrative": "Altyapı israfı azaldı."}}
    assert (await deck({"pnl": PNL}, said))["slides"][2]["narrative"] == "Altyapı israfı azaldı."


# ── the 12-month forecast against today's revenue ────────────────────────────

def base_forecast(net: int | None) -> dict[str, Any]:
    return {"scenarios": {"base": {"twelve_month_net": net}}}


@pytest.mark.parametrize("cfo", [
    pytest.param({"pnl": PNL}, id="no forecast"),
    pytest.param({"pnl": PNL, "forecast": base_forecast(None)}, id="null forecast"),
    pytest.param({"pnl": {}, "forecast": base_forecast(500_000)}, id="no revenue"),
    pytest.param({"pnl": {**PNL, "revenue": 0}, "forecast": base_forecast(500_000)}, id="revenue 0: no ratio"),
    pytest.param(None, id="no CFO result"),
])
async def test_a_comparison_missing_a_side_is_not_a_percentage(cfo):
    assert metric(await deck(cfo, CTO), 2, "12 Aylık Tahmin")["sub"] == "vs. Cari: Veri yok"


@pytest.mark.parametrize(("net", "said"), [(1_100_000, "+10.0%"), (1_000_000, "0.0%"), (0, "-100.0%")])
async def test_a_comparison_with_both_sides_stays_zero_included(net, said):
    board = await deck({"pnl": PNL, "forecast": base_forecast(net)}, CTO)
    assert metric(board, 2, "12 Aylık Tahmin")["sub"] == f"vs. Cari: {said}"


# ── cross-domain risks ───────────────────────────────────────────────────────

@pytest.mark.parametrize(("cto", "state"), [
    pytest.param(None, {}, id="one domain only"),
    pytest.param(CTO, {"cross_risks": None}, id="the risk step left nothing"),
    pytest.param({**CTO, "cto_summary": {"overall_health_score": None}}, {}, id="the second domain read nothing"),
])
async def test_risks_nobody_assessed_are_not_reported_as_none(cto, state):
    board = await deck({"pnl": PNL}, cto, **state)
    assert metric(board, 1, "Çapraz Riskler")["value"] == "Değerlendirilmedi"
    assert NOT_ASSESSED in board["slides"][0]["narrative"]
    assert board["slides"][3]["subtitle"] == "Değerlendirilmedi"
    assert board["slides"][3]["narrative"].startswith(NOT_ASSESSED)
    assert NOT_ASSESSED in board["one_page_summary"]
    assert "riski yok" not in board["one_page_summary"]


async def test_an_assessment_that_found_nothing_says_so():
    board = await deck({"pnl": PNL}, CTO)
    assert metric(board, 1, "Çapraz Riskler")["value"] == "0"
    assert "tespit edilmemiştir" in board["slides"][3]["narrative"]
    assert "Tespit edilen çapraz alan riski yok." in board["one_page_summary"]


async def test_found_risks_are_listed():
    board = await deck({"pnl": PNL}, CTO, cross_risks=[{"title": "R", "severity": "critical"}])
    assert metric(board, 1, "Çapraz Riskler")["value"] == "1"
    assert board["slides"][3]["subtitle"] == "1 Kritik + 0 Yüksek Risk"


# ── margins ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("pnl", [
    pytest.param({**PNL, "net_income": None, "net_margin": None, "gross_margin": None}, id="null"),
    pytest.param({}, id="no P&L"),
])
async def test_a_margin_nobody_computed_is_not_zero(pnl):
    board = await deck({"pnl": pnl, "cashflow": {"net_change": 5}}, CTO)
    assert metric(board, 2, "Brüt Marj")["value"] == "Veri yok"
    assert metric(board, 2, "Net Marj")["value"] == "Veri yok"
    assert metric(board, 1, "Net Gelir")["sub"] == "Veri yok"
    opening = board["slides"][0]["narrative"]
    assert "hesaplanmadı" in opening and "negatif" not in opening and "0.0%" not in opening
    assert line(board, "Brüt Marj").endswith("Veri yok")
    assert "marj: veri yok" in line(board, "Net Gelir")


async def test_computed_margins_stay_zero_included():
    board = await deck({"pnl": {**PNL, "net_income": 0, "net_margin": 0.0}}, CTO)
    assert metric(board, 2, "Net Marj")["value"] == "0.0%"
    assert metric(board, 2, "Brüt Marj")["value"] == "45.0%"
    assert "(0.0% net marj)" in board["slides"][0]["narrative"]


# ── SWOT ─────────────────────────────────────────────────────────────────────

def texts(swot: dict[str, list[dict[str, Any]]]) -> str:
    return " | ".join(item["text"] for items in swot.values() for item in items)


def test_no_turnover_data_is_not_a_low_turnover():
    hr = _condense_hr_summary({"headcount": {"total_headcount": 5}})
    swot = _extract_swot({}, {"overall_health_score": 2.0}, None, hr, None, None, None)
    assert "devir hizi" not in texts(swot)
    assert "istikrar" not in texts(swot)  # the opportunity that also stood on it


@pytest.mark.parametrize(("rate", "said"), [(0.0, "Dusuk personel"), (0.05, "Dusuk personel"), (0.3, "Yuksek personel")])
def test_a_measured_turnover_is_still_judged(rate, said):
    swot = _extract_swot({}, {"overall_health_score": 2.0}, None, {"annual_turnover_rate": rate}, None, None, None)
    assert said in texts(swot)
    assert ("istikrar" in texts(swot)) is (rate < 0.15)


def test_a_cto_result_without_a_score_is_not_a_strength():
    tech = _condense_tech_summary({"tech_debt": {"debt_score": 3.0}})
    assert "teknoloji riski" not in texts(_extract_swot({}, tech, None, None, None, None, None))


async def test_domains_that_measured_nothing_add_nothing_to_the_swot():
    result = await run_swot_from_context(
        pnl={"currency": "TRY"}, forecast={}, chro_data={"total_headcount": 5}, cto_data={"_source": "x"},
        cmo_data={"note": "x"}, coo_data={"note": "x"}, use_llm=False,
    )
    assert result["ok"]
    assert result["swot_matrix"] == {"strengths": [], "weaknesses": [], "opportunities": [], "threats": []}
