"""A people pipeline that read nobody has no score. It used to state 5.0/10: a base risk of 3 and two penalties on nobody."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.synthesis_agent import _condense_hr_summary
from app.agents.chro.orchestrator import node_chro_summary, run_chro_pipeline
from app.agents.orchestration.cross_domain_hub import CrossDomainHub
from app.platform import model_gateway
from app.services.agent_figures import NO_DATA, people_figures
from app.services.chat_role_lines import chro_lines
from app.services.hr_health import hr_health
from app.services.unified_report import _build_chro_section
from tests.test_agents.test_chro_pipeline import ATTRITION_CSV, COMPENSATION_CSV, HEADCOUNT_CSV

FULL = (HEADCOUNT_CSV, ATTRITION_CSV, COMPENSATION_CSV)
HEADERS = tuple(text.strip().split("\n")[0] for text in FULL)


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
    summary = result["chro_summary"]
    assert summary["chro_health_score"] is None
    assert set(summary["component_scores"].values()) == {None}
    assert (summary["top_risks"], summary["quick_wins"], summary["narrative"]) == ([], [], "")


@pytest.mark.parametrize("files", [("", "", ""), HEADERS], ids=["no file", "headers only"])
async def test_no_input_has_no_score_anywhere(files: tuple[str, str, str], asked: list[str]) -> None:
    result = await run_chro_pipeline(*files)
    assert_no_score(result)
    assert not [p for p in asked if "Toplam Çalışan" in p]   # the model is not asked to describe an empty company

    assert hr_health(result) is None and people_figures(result).health_score is None
    assert CrossDomainHub(domain_results={"chro": result}).run().health_components == []
    assert _build_chro_section(result)["metrics"]["hr_score"] == NO_DATA
    assert not [line for line in chro_lines(result) if "/10" in line]
    assert _condense_hr_summary(result)["chro_health_score"] is None


async def test_three_failed_steps_have_no_score() -> None:
    assert_no_score(dict(await node_chro_summary({"headcount": None, "attrition": None, "compensation": None}, {})))


@pytest.mark.parametrize(("files", "score"), [
    pytest.param(FULL, 6.2, id="all three"),
    pytest.param((HEADCOUNT_CSV, "", ""), 6.0, id="headcount only"),
    pytest.param(("", ATTRITION_CSV, ""), 4.2, id="departures only"),
    pytest.param(("", "", COMPENSATION_CSV), 6.0, id="pay only"),
])
async def test_a_file_with_people_scores_as_before(files: tuple[str, str, str], score: float) -> None:
    result = await run_chro_pipeline(*files)
    assert hr_health(result) == score
    assert result["chro_summary"]["narrative"]
