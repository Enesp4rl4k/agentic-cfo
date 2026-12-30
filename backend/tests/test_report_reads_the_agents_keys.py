"""The unified report, the chat prompt and the semantic layer read the figures under the names the agents write them.

Every result here comes from the real pipeline of the role, stored in the company record.
"""
from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio

from app.agents.chro.orchestrator import run_chro_pipeline
from app.agents.cmo.orchestrator import run_cmo_pipeline
from app.agents.coo.orchestrator import run_coo_pipeline
from app.agents.risk.orchestrator import run_risk_pipeline
from app.api.chat import _build_agent_system_prompt
from app.services.company_context import get_company_context
from app.services.context_persist import _serialize_result, persist_agent_completion
from app.services.semantic import projectors
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_agents.test_chro_pipeline import ATTRITION_CSV, COMPENSATION_CSV, HEADCOUNT_CSV
from tests.test_agents.test_cmo_pipeline import CAMPAIGN_CSV, COHORT_CSV, FUNNEL_CSV
from tests.test_agents.test_coo_pipeline import SLA_CSV
from tests.test_agents.test_risk_pipeline import LOSS_CSV, REGISTER_CSV

NO_DATA = "Veri yok"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def results() -> dict[str, dict[str, Any]]:
    raw = {
        "cmo": await run_cmo_pipeline("j", campaign_csv=CAMPAIGN_CSV, funnel_csv=FUNNEL_CSV, cohort_csv=COHORT_CSV),
        "coo": await run_coo_pipeline("j", sla_csv=SLA_CSV),
        "chro": await run_chro_pipeline(HEADCOUNT_CSV, ATTRITION_CSV, COMPENSATION_CSV),
        "risk": await run_risk_pipeline(REGISTER_CSV, LOSS_CSV, ""),
    }
    return {role: _serialize_result(dict(r)) for role, r in raw.items()}


async def report_of(client, stored: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The metrics of each section of GET /reports/unified/summary."""
    headers, org_id, _ = await kullanici(client, "a@a.com")
    async with client._maker() as db:
        for role, result in stored.items():
            await persist_agent_completion(org_id, role, result, db, trigger_auto_chain=False, approved=True)
        assert (await get_company_context(org_id, db)).last_cmo_result
    r = await client.get("/api/v1/reports/unified/summary", headers=headers)
    assert r.status_code == 200, r.text
    return {s["section"].split(" ")[0]: s.get("metrics") or {} for s in r.json()["data"]["sections"]}


async def test_the_unified_report_shows_the_measured_figures(client):
    stored = await results()
    shown = await report_of(client, stored)
    cmo, coo, chro, risk = shown["CMO"], shown["COO"], shown["CHRO"], shown["Risk"]

    assert cmo["blended_cac"] == "67"                      # 16 500 spent / 245 conversions
    assert cmo["ltv_cac_ratio"] == f"{stored['cmo']['cohorts']['ltv_cac_ratio']:.2f}x" != "0.00x"
    assert cmo["retention_30d"] == "%46.2"
    assert coo["sla_breach"] == f"%{stored['coo']['sla']['sla_breach_rate'] * 100:.1f}"
    assert chro["hr_score"] == f"{stored['chro']['chro_summary']['chro_health_score']:.1f}/10"
    assert chro["departures"] == "5"
    assert chro["avg_salary"] == "145K"                    # 1 160 000 / 8
    assert chro["below_market_pct"] == "%0.0"              # counted: none of the compared salaries is under the market
    assert "tahmini" in chro["cost_of_attrition"] and "375K" in chro["cost_of_attrition"]
    assert risk["risk_score"] == f"{stored['risk']['risk_summary']['enterprise_risk_score']:.1f}/10"
    assert risk["risk_level"] == stored["risk"]["risk_summary"]["risk_posture_tr"]


async def test_what_no_agent_measured_is_no_data_and_not_zero(client):
    empty = {
        "cmo": {"cmo_summary": {}, "campaigns": {"overall_cac_cents": 0, "total_conversions": 0}},
        "coo": {"coo_summary": {}, "sla": {"sla_breach_rate": 0.0, "sla_compliance": None}},
        "chro": {"chro_summary": {}, "headcount": {"total_headcount": 3, "avg_salary": 0}},
        "risk": {"risk_summary": {"enterprise_risk_score": None, "risk_posture": "no_data"}},
        "cto": {"cto_summary": {"overall_health_score": None}, "incidents": {"total_incidents": 2, "mttr_hours": None}},
    }
    shown = await report_of(client, empty)
    for section, keys in {
        "CMO": ("blended_cac", "ltv_cac_ratio", "overall_roas", "total_spend", "retention_30d"),
        "COO": ("sla_breach", "ops_score"),
        "CHRO": ("hr_score", "departures", "cost_of_attrition", "avg_salary", "below_market_pct"),
        "Risk": ("risk_score", "risk_level"),
        "CTO": ("health_score", "infra_cost", "infra_waste", "mttr_hours"),
    }.items():
        for key in keys:
            assert shown[section][key] == NO_DATA, (section, key, shown[section][key])


async def test_the_chat_prompt_states_the_same_figures():
    stored = await results()
    prompt = _build_agent_system_prompt("all", {f"last_{r}_result": v for r, v in stored.items()}, "A")
    summary = stored["risk"]["risk_summary"]
    for line in (
        "CAC: 67",
        f"LTV/CAC: {stored['cmo']['cohorts']['ltv_cac_ratio']:.2f}x",
        f"SLA İhlal Oranı: %{stored['coo']['sla']['sla_breach_rate'] * 100:.1f}",
        f"İK Sağlık Skoru: {stored['chro']['chro_summary']['chro_health_score']:.1f}/10",
        "Ayrılan: 5",
        "Ortalama Maaş: 145,000",
        f"Risk Skoru (0 iyi, 10 kötü): {summary['enterprise_risk_score']:.1f}/10",
        summary["top_risks"][0]["title"],
    ):
        assert line in prompt, (line, prompt)
    assert "/100" not in prompt


async def test_the_chat_prompt_says_what_is_missing():
    prompt = _build_agent_system_prompt("all", {
        "last_risk_result": {"risk_summary": {"enterprise_risk_score": None}},
        "last_coo_result": {"coo_summary": {"overall_ops_score": 0.0}, "sla": {"sla_compliance": None, "sla_breach_rate": 0.0}},
    }, "A")
    assert f"Risk Skoru (0 iyi, 10 kötü): {NO_DATA}" in prompt
    assert f"SLA İhlal Oranı: {NO_DATA}" in prompt
    assert "Operasyon Skoru (0 iyi, 10 kötü): 0.0/10" in prompt      # a measured zero is a figure


async def test_the_semantic_layer_reads_them_too():
    stored = await results()
    points = {p.metric_id: p.value for p in [
        *projectors.project_from_coo(stored["coo"]), *projectors.project_from_risk(stored["risk"]),
    ]}
    assert points["ops.sla_breach_rate"] == pytest.approx(stored["coo"]["sla"]["sla_breach_rate"])
    assert points["risk.overall_score"] == stored["risk"]["risk_summary"]["enterprise_risk_score"]
