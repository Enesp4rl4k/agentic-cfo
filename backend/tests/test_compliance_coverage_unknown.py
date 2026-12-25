"""Without a regulation list there is no coverage: it was 0 %, and a critical risk came out of it."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.synthesis_agent import _condense_compliance_summary, _detect_cross_risks
from app.agents.compliance.orchestrator import node_compliance_summary
from app.agents.compliance.regulations_agent import _compute_regulations_metrics

FIN = {"revenue_cents": 1_000_000_00, "net_margin": 0.2}
VIOLATIONS = {"total_violations": 1, "open_violations": 1, "critical_open": 0, "remediation_rate": 90.0}
EMPTY_LISTS = [pytest.param(None, id="not uploaded"), pytest.param(_compute_regulations_metrics([]), id="no row read")]


def _coverage_risks(state: dict[str, Any]) -> list[dict[str, Any]]:
    risks = _detect_cross_risks(FIN, {}, compliance=_condense_compliance_summary(state))
    return [r for r in risks if r["risk_id"] == "cross-compliance-coverage-revenue"]


@pytest.mark.parametrize("regulations", EMPTY_LISTS)
def test_no_list_no_coverage_no_risk(regulations):
    state = {"violations": VIOLATIONS, "regulations": regulations}
    condensed = _condense_compliance_summary(state)
    assert condensed["compliance_coverage_pct"] is None
    assert condensed["compliance_coverage_note"] == "uyum verisi yüklenmedi"
    assert _coverage_risks(state) == []


def test_a_measured_zero_is_still_a_critical_risk():
    state = {"regulations": {"total_requirements": 4, "compliance_coverage_pct": 0.0}}
    assert _condense_compliance_summary(state)["compliance_coverage_note"] is None
    assert [r["severity"] for r in _coverage_risks(state)] == ["critical"]


@pytest.mark.parametrize("regulations", EMPTY_LISTS)
async def test_the_compliance_text_says_the_data_is_missing(regulations, monkeypatch):
    from app.platform import model_gateway

    async def _no_ai(**_: Any) -> str:
        raise RuntimeError("no AI here")

    monkeypatch.setattr(model_gateway, "complete_text", _no_ai)
    state = {"job_id": "j", "company_name": "A", "violations": VIOLATIONS, "regulations": regulations}
    summary = (await node_compliance_summary(state, {}))["compliance_summary"]  # type: ignore[arg-type, typeddict-item]
    assert "Mevzuat kapsamı: uyum verisi yüklenmedi." in summary["narrative"] and "%0" not in summary["narrative"]
    assert "regulations" not in summary["component_scores"]
