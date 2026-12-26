"""Each SWOT rule reads a field an agent writes, and the list of assessed domains says which rules had a figure."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents.ceo.orchestrator import run_ceo_pipeline
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.swot_from_results import run_swot_from_results
from app.agents.risk.orchestrator import run_risk_pipeline

RULES_ONLY = replace(DEFAULT_CEO_RUN_CONFIG, use_llm=False)
UP, DOWN, FLAT = range(20, 32, 2), range(32, 20, -2), [20] * 6
SLA = "ticket_id,priority,status,response_time_hours,resolution_time_hours\n"
STAFF = "name,level,department,salary,bonus_pct,equity_shares,benefits,market_salary\n"


def sprints(points: Any) -> str:
    return "sprint,planned,completed\n" + "".join(f"S{i},{p},{p}\n" for i, p in enumerate(points))


async def swot(**inputs: str) -> tuple[str, list[str]]:
    inputs = {"sprint_csv": sprints(FLAT), **inputs}
    result = await run_ceo_pipeline(job_id="j", run_config=RULES_ONLY, **inputs)  # type: ignore[arg-type]
    return texts(result["swot_matrix"]), result["swot_domains"]


def texts(matrix: dict[str, list[dict[str, Any]]]) -> str:
    return " | ".join(f"{part}: {item['text']}" for part, items in matrix.items() for item in items)


@pytest.mark.parametrize(("points", "said"), [
    (UP, "strengths: Artan muhendislik velocity"), (DOWN, "weaknesses: Dusen muhendislik velocity"), (FLAT, None),
])
async def test_the_velocity_trend(points, said):
    text, _ = await swot(sprint_csv=sprints(points))
    assert (said in text) if said else ("velocity" not in text)


async def test_five_sprints_have_no_trend_to_judge():
    text, _ = await swot(sprint_csv=sprints(list(UP)[:5]))
    assert "velocity" not in text


async def test_cloud_waste():
    billing = "service,cost,environment,date\n" + "".join(
        f"ec2-{env},{cost},{env},2026-0{m}-01\n" for m in (5, 6) for env, cost in (("prod", 1000), ("staging", 9000)))
    text, domains = await swot(cloud_billing_csv=billing)
    assert "opportunities: Altyapi israf optimizasyon firsati" in text
    assert "cto" in domains


@pytest.mark.parametrize(("hours", "said"), [(500, "weaknesses: Dusuk SLA uyumu: %0"), (0.1, "strengths: Yuksek SLA uyumu: %100")])
async def test_sla(hours, said):
    text, domains = await swot(sla_csv=SLA + "".join(f"T{i},p1,resolved,{hours},{hours}\n" for i in range(4)))
    assert said in text
    assert "coo" in domains


async def test_sla_with_no_resolved_ticket_is_not_full_compliance():
    text, domains = await swot(sla_csv=SLA + "T1,p1,open,,\n")
    assert "SLA" not in text and "coo" not in domains


async def test_a_resolved_ticket_without_times_is_not_a_kept_one():
    text, domains = await swot(sla_csv=SLA + "T1,p1,resolved,,\n")
    assert "SLA" not in text and "coo" not in domains


async def test_salaries_below_the_market():
    rows = "".join(f"A{i},mid,eng,{pay},0,0,0,100000\n" for i, pay in enumerate([50000, 50000, 100000, 100000]))
    text, domains = await swot(compensation_csv=STAFF + rows)
    assert "weaknesses: Piyasa maaşı bilinen 4 çalışanın 2 tanesinin maaşı piyasanın altında" in text
    assert "chro" in domains


async def test_salaries_without_a_market_figure_are_not_judged():
    text, domains = await swot(compensation_csv=STAFF + "A,mid,eng,50000,0,0,0,\n")
    assert "maaş" not in text and "chro" not in domains


async def test_customer_churn():
    cohorts = "cohort,users,retention_30d,retention_90d,ltv,cac\n2026-05,100,0.7,0.5,100,50\n"
    text, domains = await swot(cohort_csv=cohorts)
    assert "threats: Yuksek musteri kayip orani: aylik %30.0" in text
    assert "cmo" in domains


def context(**results: Any) -> Any:
    names = ("cfo", "cto", "cmo", "coo", "chro", "risk", "compliance")
    stored = {f"last_{n}_result": results.get(n) for n in names}
    cto = {"cto_summary": {"overall_health_score": 5.0, "score_scale": "risk_0_10"}}
    return SimpleNamespace(**{**stored, "last_cto_result": cto}, company_name="Ö")


async def test_the_risk_register_and_compliance():
    register = "risk,category,likelihood,impact,status,mitigation\n" + "".join(
        f"R{i},operational,5,5,open,\n" for i in range(4))
    risk = dict(await run_risk_pipeline(register_csv=register, loss_csv="", kri_csv=""))
    built = await run_swot_from_results(
        context(risk=risk, compliance={"violations": {"total_violations": 3, "open_violations": 2}}), use_llm=False)
    text = texts(built["swot_matrix"])
    assert "threats: Azaltma önlemi olmayan 4 yüksek/kritik risk" in text
    assert "threats: 2 açık uyumluluk ihlali" in text
    assert built["swot_domains"] == ["cto", "risk", "compliance"]


async def test_a_risk_result_without_its_register_is_not_judged():
    built = await run_swot_from_results(context(risk={"risk_summary": {"enterprise_risk_score": 9}}), use_llm=False)
    assert built["swot_domains"] == ["cto"]
