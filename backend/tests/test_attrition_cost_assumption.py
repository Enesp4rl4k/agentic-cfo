"""The replacement cost is 75 000 a head by assumption: every text that shows the total says so."""
from __future__ import annotations

from app.agents.chro.attrition_agent import _build_attrition_alerts
from app.services.agent_figures import ASSUMED_REPLACEMENT_COST_TRY, REPLACEMENT_COST_NOTE
from app.services.unified_report import _build_chro_section


def test_the_note_states_the_amount_in_use():
    assert f"{ASSUMED_REPLACEMENT_COST_TRY:,}".replace(",", ".") in REPLACEMENT_COST_NOTE


def test_the_alert_and_the_report_state_it():
    cost = 20 * ASSUMED_REPLACEMENT_COST_TRY * 100
    [alert] = _build_attrition_alerts({"replaced_rate": 1.0, "estimated_replacement_cost": cost})
    assert "tahmini — varsayım: kişi başı 75.000 TL" in alert["message"]
    report = _build_chro_section({"attrition": {"total_departures": 20, "estimated_replacement_cost": cost}})
    assert REPLACEMENT_COST_NOTE in report["metrics"]["cost_of_attrition"]
