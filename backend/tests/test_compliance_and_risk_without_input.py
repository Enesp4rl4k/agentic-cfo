"""Files that measured nothing have no score: compliance read 0/100 "critical", the auto-chained risk 0.0/10 "acceptable"."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.agents.ceo.synthesis_agent import _condense_compliance_summary, _condense_risk_summary
from app.agents.compliance.orchestrator import node_compliance_summary, run_compliance_pipeline
from app.agents.orchestration import auto_chain
from app.agents.orchestration.cross_domain_hub import CrossDomainHub
from app.agents.risk.orchestrator import run_risk_pipeline
from app.platform import model_gateway
from tests.test_agents.test_compliance_pipeline import POLICIES_CSV, REGULATIONS_CSV, VIOLATIONS_CSV
from tests.test_agents.test_risk_pipeline import KRI_CSV, REGISTER_CSV

POLICY_HEADER, VIOLATION_HEADER, REGULATION_HEADER = (
    text.split("\n")[0] + "\n" for text in (POLICIES_CSV, VIOLATIONS_CSV, REGULATIONS_CSV))
NO_THRESHOLD = "kri_name,value,threshold\nNet Profit Margin,-40.0,15\nRevenue,10000000,0\n"
LOSING_MONEY = {"pnl": {"net_margin": -0.40, "revenue": 10_000_000}, "cashflow": {"operating": -4_000_000}}


@pytest.fixture(autouse=True)
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The prompts sent to the model, which never answers here."""
    prompts: list[str] = []

    async def refuse(**kwargs: Any) -> str:
        prompts.append(kwargs["prompt"])
        raise RuntimeError("no model in tests")

    monkeypatch.setattr(model_gateway, "complete_text", refuse)
    return prompts


def assert_no_score(result: dict[str, Any]) -> None:
    summary = result["compliance_summary"]
    assert summary["overall_health_score"] is None and summary["health_status"] is None
    assert summary["component_scores"] == {} and summary["narrative"] == ""
    assert summary["top_risks"] == summary["recommendations"] == summary["all_alerts"] == []


# ── Compliance ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("files", [
    pytest.param({"policy_csv": POLICY_HEADER}, id="policy header only"),
    pytest.param({"regulations_csv": REGULATION_HEADER}, id="regulation header only"),
    pytest.param({"policy_csv": POLICY_HEADER, "violations_csv": VIOLATION_HEADER,
                  "regulations_csv": REGULATION_HEADER}, id="three unfilled files"),
    pytest.param({"violations_csv": "  \n"}, id="blank violation file"),
    pytest.param({"violations_csv": "merhaba\n"}, id="not a violation list"),
    pytest.param({"violations_csv": "violation,severity,status\nVeri sızıntısı\n"}, id="no violation row could be read"),
])
async def test_nothing_measured_has_no_compliance_score(files: dict[str, str], asked: list[str]) -> None:
    result = dict(await run_compliance_pipeline(job_id="j", **files))
    assert_no_score(result)
    assert asked == []   # the model is not asked to describe a company nobody measured
    assert not (result["policies"] or {}).get("alerts")
    assert CrossDomainHub(domain_results={"compliance": result}).run().health_components == []
    assert _condense_compliance_summary(result)["overall_health_score"] is None


async def test_three_failed_steps_have_no_score() -> None:
    assert_no_score(dict(await node_compliance_summary({"policies": None, "violations": None, "regulations": None}, {})))


async def test_an_empty_list_does_not_pull_the_measured_ones_down() -> None:
    regulations = (await run_compliance_pipeline(job_id="j", regulations_csv=REGULATIONS_CSV))["compliance_summary"]
    both = (await run_compliance_pipeline(
        job_id="j", policy_csv=POLICY_HEADER, regulations_csv=REGULATIONS_CSV))["compliance_summary"]
    assert both["component_scores"] == regulations["component_scores"]
    assert both["overall_health_score"] == regulations["overall_health_score"]


async def test_a_violation_list_with_no_rows_still_reads_as_no_violations() -> None:
    """The file is there and names none. Whether that is a clean record is the owner's decision; no advice comes of it."""
    summary = (await run_compliance_pipeline(job_id="j", violations_csv=VIOLATION_HEADER))["compliance_summary"]
    assert summary["component_scores"] == {"violations": 100.0}
    assert summary["recommendations"] == []


@pytest.mark.parametrize(("files", "scores"), [
    pytest.param({"violations_csv": VIOLATIONS_CSV}, {"violations": 0.0}, id="violations"),
    pytest.param({"regulations_csv": REGULATIONS_CSV}, {"regulations": 35.5}, id="regulations"),
])
async def test_a_file_with_rows_scores_as_before(files: dict[str, str], scores: dict[str, float], asked: list[str]) -> None:
    """A measured 0 stays a critical 0."""
    summary = (await run_compliance_pipeline(job_id="j", **files))["compliance_summary"]
    assert summary["component_scores"] == scores and summary["health_status"] == "critical"
    assert summary["overall_health_score"] == next(iter(scores.values()))
    assert summary["top_risks"] and summary["recommendations"] and summary["narrative"] and asked


# ── Risk ──────────────────────────────────────────────────────────────────────

async def test_indicators_without_a_threshold_are_not_a_calm_risk(asked: list[str]) -> None:
    result = await run_risk_pipeline("", "", NO_THRESHOLD)
    summary, kris = result["risk_summary"], result["kris"]
    assert (summary["enterprise_risk_score"], summary["risk_posture"]) == (None, "no_data")
    assert summary["component_scores"]["kri"] is None
    assert (kris["total_kris"], kris["composite_kri_score"], kris["by_breach"]["green"]) == (2, None, 0)
    assert asked == [] and _condense_risk_summary(result)["composite_kri_score"] is None


async def test_they_do_not_dilute_a_measured_register() -> None:
    alone = await run_risk_pipeline(REGISTER_CSV, "", "")
    beside = await run_risk_pipeline(REGISTER_CSV, "", NO_THRESHOLD)
    assert beside["risk_summary"]["enterprise_risk_score"] == alone["risk_summary"]["enterprise_risk_score"]


async def test_indicators_with_thresholds_score_as_before() -> None:
    result = await run_risk_pipeline("", "", KRI_CSV)
    assert result["risk_summary"]["enterprise_risk_score"] == 4.0
    assert result["kris"]["by_breach"] == {"red": 1, "amber": 3, "green": 1}


async def test_the_auto_chain_stores_no_risk_it_did_not_measure(monkeypatch: pytest.MonkeyPatch, asked: list[str]) -> None:
    """A company losing 40 % was stored as 0.0/10, acceptable, over whatever risk analysis it had."""
    written: list[Any] = []

    async def write(*args: Any, **kwargs: Any) -> None:
        written.append(args)

    monkeypatch.setattr(auto_chain, "write_derived_result", write)
    ctx = SimpleNamespace(company_name="A", last_cfo_result=LOSING_MONEY)
    await auto_chain._run_risk_from_context("j", ctx, "o", None)
    assert written == [] and asked == []
