"""What nobody measured is missing in the OKR result: not a zero, not a failure and not a success."""
from __future__ import annotations

import re
from typing import Any

import pytest

from app.agents.ceo import okr_agent
from app.agents.ceo.okr_agent import _generate_okr_narrative, _infer_okrs, run_okr_agent
from app.agents.ceo.synthesis_agent import _condense_financial_summary, _condense_tech_summary
from app.platform import model_gateway
from app.services.pdf_export import render_board_deck_html

FIN = {
    "net_margin": 0.12, "cash_runway_months": 9.0,
    "revenue_cents": 1_000_000, "forecast_base_12m_cents": 1_100_000,
}
TECH = {
    "overall_health_score": 4.0, "score_scale": "risk_0_10", "mttr_hours": 4.0, "debt_score": 5.0, "avg_velocity": 20.0,
    "infra_waste_cents": 50_000, "infra_cost_cents": 250_000,
}
ZERO_RISK = "Sıfır kritik çapraz alan riski"


def by_id(objectives: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {o["id"]: o for o in objectives}


def key_result(objectives: list[dict[str, Any]], name: str) -> dict[str, Any]:
    return next(kr for o in objectives for kr in o["key_results"] if kr["kr"] == name)


@pytest.fixture
def prompts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The model is never called; what it would have been sent is kept."""
    sent: list[str] = []

    async def fake(**kwargs: Any) -> str:
        sent.append(kwargs["prompt"])
        return "metin"

    monkeypatch.setattr(model_gateway, "complete_text", fake)
    return sent


async def run(**state: Any) -> dict[str, Any]:
    out = await run_okr_agent({"period": "2026-06", **state}, {})
    assert out["logs"][-1].ok, out["logs"][-1].detail
    return {**out["okr_status"], "log": out["logs"][-1].detail}


# ── key results and objectives ───────────────────────────────────────────────

def test_an_objective_nobody_measured_has_no_score():
    velocity = by_id(_infer_okrs(FIN, {}, [], None))["team_velocity"]
    assert velocity["score"] is None and velocity["weighted_score"] is None
    assert velocity["overall_status"] == "not_measured"
    assert velocity["measured"] is False
    assert (velocity["measured_key_results"], velocity["total_key_results"]) == (0, 1)
    assert velocity["momentum_label"] == "unknown"
    [kr] = velocity["key_results"]
    assert kr["actual"] is None and kr["progress_pct"] is None
    assert kr["status"] == "not_measured" and kr["measured"] is False


def test_an_unmeasured_key_result_does_not_lower_its_objective():
    profit = by_id(_infer_okrs({**FIN, "cash_runway_months": None}, {}, [], None))["fin_profitability"]
    assert profit["score"] == 0.8  # 0.12 of 0.15, not half of it
    assert (profit["measured_key_results"], profit["total_key_results"]) == (1, 2)


def test_a_measured_zero_is_still_a_zero():
    velocity = by_id(_infer_okrs(FIN, {**TECH, "avg_velocity": 0.0}, [], None))["team_velocity"]
    assert velocity["score"] == 0.0 and velocity["measured"] is True
    assert velocity["overall_status"] == "off_track"


def test_a_partly_measured_objective_is_not_called_achieved():
    reliability = by_id(_infer_okrs(FIN, {**TECH, "mttr_hours": None}, [], None))["tech_reliability"]
    assert reliability["score"] == 1.0
    assert reliability["overall_status"] == "on_track"


# ── the company score ────────────────────────────────────────────────────────

async def test_the_company_score_averages_only_the_measured_objectives(prompts):
    okr = await run(financial_summary=FIN, tech_summary={}, cross_risks=[])
    # profitability 0.775 × 0.25, growth 1.0 × 0.15, over the 0.40 of weight that was measured
    assert okr["company_weighted_okr_score"] == pytest.approx((0.775 * 0.25 + 1.0 * 0.15) / 0.40, abs=1e-3)
    assert (okr["measured_objectives"], okr["total_objectives"]) == (2, 5)


async def test_a_company_that_met_everything_scores_one(prompts):
    okr = await run(
        financial_summary={**FIN, "net_margin": 0.2, "cash_runway_months": 14.0},
        tech_summary={**TECH, "mttr_hours": 1.0, "debt_score": 2.0, "avg_velocity": 45.0, "infra_waste_cents": 1},
        cross_risks=[],
    )
    assert okr["company_weighted_okr_score"] == 1.0
    assert all(o["overall_status"] == "achieved" for o in okr["objectives"])


async def test_nothing_measured_is_no_score_and_no_model_call(prompts):
    okr = await run(financial_summary={}, tech_summary={})
    assert okr["company_weighted_okr_score"] is None
    assert (okr["measured_objectives"], okr["total_objectives"]) == (0, 5)
    assert "Veri yok" in okr["narrative"] and "Veri yok" in okr["log"]
    assert "%" not in okr["narrative"] and "0%" not in okr["log"]
    assert prompts == []


# ── critical risks ───────────────────────────────────────────────────────────

def test_no_risk_data_is_not_zero_critical_risks():
    objectives = _infer_okrs(FIN, TECH, None, None)
    risk = key_result(objectives, ZERO_RISK)
    assert risk["actual"] is None and risk["status"] == "not_measured"
    assert by_id(objectives)["tech_reliability"]["score"] == 0.5  # the MTTR alone


@pytest.mark.parametrize("state", [
    pytest.param({"financial_summary": FIN, "tech_summary": TECH}, id="the risk step left nothing"),
    pytest.param({"financial_summary": FIN, "tech_summary": {}, "cross_risks": []}, id="one domain only"),
    pytest.param({"financial_summary": FIN, "tech_summary": {**TECH, "overall_health_score": None}, "cross_risks": []},
                 id="the second domain read nothing"),
    pytest.param({"financial_summary": {}, "tech_summary": TECH, "cross_risks": []}, id="no finance to cross with"),
])
async def test_zero_critical_risks_is_not_claimed_when_none_could_be_found(state, prompts):
    okr = await run(**state)
    risk = key_result(okr["objectives"], ZERO_RISK)
    assert risk["actual"] is None
    assert risk["status"] == "not_measured"
    assert by_id(okr["objectives"])["tech_reliability"]["overall_status"] != "achieved"


@pytest.mark.parametrize("state", [
    {"financial_summary": FIN, "tech_summary": TECH},
    {"financial_summary": FIN, "marketing_summary": {"overall_marketing_score": 3.0}},
    {"compliance_summary": {"overall_health_score": 90.0}, "ops_summary": {"overall_ops_score": 2.0}},
])
async def test_an_assessment_that_found_nothing_is_a_measured_zero(state, prompts):
    risk = key_result((await run(**state, cross_risks=[]))["objectives"], ZERO_RISK)
    assert risk["actual"] == 0.0 and risk["status"] == "achieved"


async def test_a_risk_that_was_found_counts_whatever_the_domains(prompts):
    risk = key_result((await run(cross_risks=[{"severity": "critical"}]))["objectives"], ZERO_RISK)
    assert risk["actual"] == 1.0 and risk["status"] == "off_track"


# ── the summaries that feed it ───────────────────────────────────────────────

def test_figures_the_summaries_fill_with_zero_are_not_results():
    """The condensers write 0 where nothing was computed; read as is, no git log means "no technical debt"."""
    fin = _condense_financial_summary({"cashflow": {"net_change": 5}})
    tech = _condense_tech_summary({"incidents": {"mttr_hours": 4.0}, "cto_summary": {"overall_health_score": 4.0}})
    objectives = _infer_okrs(fin, tech, [], None)
    for name in ("Net marj ≥ 15%", "Teknik borç skoru ≤ 4 (0–10 scale)", "Ortalama sprint hızı ≥ 40 puan"):
        assert key_result(objectives, name)["actual"] is None, name
    assert by_id(objectives)["tech_efficiency"]["score"] is None


def test_figures_the_summaries_did_compute_stay():
    fin = _condense_financial_summary({"pnl": {"net_margin": 0.0, "revenue": 10}})
    tech = _condense_tech_summary({"tech_debt": {"debt_score": 0.0}, "velocity": {"avg_velocity": 0.0}})
    objectives = _infer_okrs(fin, tech, [], None)
    assert key_result(objectives, "Net marj ≥ 15%")["actual"] == 0.0
    assert key_result(objectives, "Teknik borç skoru ≤ 4 (0–10 scale)")["status"] == "achieved"
    assert key_result(objectives, "Ortalama sprint hızı ≥ 40 puan")["progress_pct"] == 0


# ── texts ────────────────────────────────────────────────────────────────────

async def test_the_prompt_says_what_was_not_measured(prompts):
    await run(financial_summary=FIN, tech_summary={}, cross_risks=[])
    [prompt] = prompts
    assert "MTTR ≤ 2 saat (Veri yok — ölçülmedi)" in prompt
    assert "5 hedeften ölçülen: 2" in prompt and "3 ölçülmedi (veri yok)" in prompt
    assert "None" not in prompt and not re.search(r"(?<!\d)0%", prompt)


async def test_the_rule_based_text_names_the_unmeasured_objectives(monkeypatch):
    async def down(**_: Any) -> str:
        raise RuntimeError("no model")

    monkeypatch.setattr(model_gateway, "complete_text", down)
    objectives = _infer_okrs(FIN, {}, None, None)
    text = await _generate_okr_narrative(objectives, None, okr_agent._company_score(objectives), None)
    assert "Geride" not in text
    assert "Veri yok (ölçülmedi): Mühendislik Güvenilirliğini İyileştir" in text


def appendix(objectives: list[dict[str, Any]]) -> str:
    page = render_board_deck_html({"title": "Sunum", "slides": []}, {"objectives": objectives, "narrative": ""})
    return page.split("OKR Tracking", 1)[1]


def test_the_pdf_prints_no_data_instead_of_a_zero():
    text = appendix(_infer_okrs(None, None, None, None))
    assert "Veri yok" in text and "Ölçülen hedef: 0/5" in text
    assert "None" not in text and "(0%)" not in text and "width:0%" not in text
    assert "Off Track" not in text and "Achieved" not in text


def test_the_pdf_still_prints_what_was_measured():
    text = appendix(_infer_okrs({**FIN, "cash_runway_months": None}, {}, None, None))
    assert "0.12/0.15 oran (80%)" in text and "width:80%" in text
    assert "Nakit pisti ≥ 12 ay: Veri yok" in text and "Ölçülen hedef: 2/5" in text


def test_the_pdf_reads_a_result_saved_with_zeros_for_missing():
    old = [{"title": "Hız", "overall_status": "off_track", "score": 0.0, "key_results": [
        {"kr": "Sprint hızı", "actual": None, "target": 40.0, "unit": "puan", "progress_pct": 0}]}]
    text = appendix(old)
    assert "Sprint hızı: Veri yok" in text
    assert "0%" not in text and "Off Track" not in text
