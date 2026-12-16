"""A runway stated in a report or PDF is the radar's measured one, or a stored report's own figure said as such, dated.

Same dataset -> the PDF/report runway equals the radar's (`company_runway`, read through `runway_for_display`). A stored
old report is never rewritten: it renders with "bu raporun kendi girdilerine göre, <tarih>". A model's prose cannot state
another runway than the one its prompt carried.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.services.runway_claims import enforce, enforce_model, offending_claims, runway_claims
from app.services.runway_display import (
    NO_REPORT_DATE,
    STORED_LABEL,
    as_stored,
    runway_for_display,
    runway_statement,
)
from tests.test_runway_single_source import BURN, _case, _forecast

RADAR = _case(105_000_00)            # 21 months of burn, a proven balance
RUN_OWN = _case(20_000_00, 3, basis="assumed")       # the run's own inputs: 4 months, assumed
GENERATED = "2026-03-31T10:00:00+00:00"


def _dashboard(block: dict[str, Any], generated_at: str | None = GENERATED) -> dict[str, Any]:
    dash: dict[str, Any] = {
        "pnl": {"revenue": 100_000_00, "currency": "TRY", "narrative": "Gelir arttı."},
        "cashflow": {"net_change": -BURN, "monthly_series": []},
        "forecast": {**_forecast(block), "narrative": "Nakit ömrü yaklaşık 4 ay."},
        "alerts": [], "anomalies": [],
    }
    if generated_at:
        dash["generated_at"] = generated_at
    return dash


def _radar_text(block: dict[str, Any]) -> str:
    return runway_for_display({"runway": block, "scenarios": {"base": {}}}).text()


# ── same dataset: the report equals the radar ────────────────────────────────────────────────────────────────

def test_the_cfo_pdf_states_the_radars_runway() -> None:
    from app.services.pdf import build_cfo_summary_context

    ctx = build_cfo_summary_context(_dashboard(RADAR), "ACME", "2026-Q1", live_runway=RADAR)
    assert ctx["runway"].startswith(_radar_text(RADAR))
    assert "güncel nakit radarı" in ctx["runway"]
    assert STORED_LABEL not in ctx["runway"]  # same figure: no second, different one beside it


def test_the_executive_pdf_states_the_radars_runway() -> None:
    from app.services.executive_report_pdf import _build_html

    html = _build_html(_dashboard(RADAR), "ACME", "2026-Q1", "31.03.2026", live_runway=RADAR)
    assert _radar_text(RADAR) in html
    assert html.count(_radar_text(RADAR)) >= 2  # the headline and the base scenario row say the same


def test_a_differing_report_figure_is_said_beside_the_radars_with_its_date() -> None:
    from app.services.pdf import build_cfo_summary_context

    ctx = build_cfo_summary_context(_dashboard(RUN_OWN), "ACME", "2026-Q1", live_runway=RADAR)
    assert ctx["runway"].startswith(_radar_text(RADAR))
    assert f"{STORED_LABEL}, 31 Mart 2026" in ctx["runway"]
    assert _radar_text(RUN_OWN) in ctx["runway"]


def test_the_unified_report_states_the_radars_runway() -> None:
    from app.services.unified_report import _build_cfo_section

    cfo = {"forecast": _forecast(RUN_OWN), "pnl": {}, "generated_at": GENERATED}
    assert _build_cfo_section(cfo, RADAR)["metrics"]["cash_runway"].startswith(_radar_text(RADAR))


# ── a stored report is said to be that report's own figure ───────────────────────────────────────────────────

def test_a_stored_report_renders_with_its_dated_label() -> None:
    from app.services.executive_report_pdf import _build_html
    from app.services.pdf import build_cfo_summary_context

    dash = _dashboard(RUN_OWN)
    expected = as_stored(_radar_text(RUN_OWN), GENERATED)
    assert expected.endswith("bu raporun kendi girdilerine göre, 31 Mart 2026")
    assert build_cfo_summary_context(dash, "ACME")["runway"] == expected
    html = _build_html(dash, "ACME", "2026-Q1", "01.01.2027")
    assert expected in html
    assert "31 Mart 2026" in html  # the footer dates the comment texts too


def test_a_stored_report_without_a_date_says_so_and_never_uses_todays() -> None:
    from app.services.pdf import build_cfo_summary_context

    ctx = build_cfo_summary_context(_dashboard(RUN_OWN, generated_at=None), "ACME")
    assert NO_REPORT_DATE in ctx["runway"]


def test_the_stored_text_is_not_rewritten() -> None:
    dash = _dashboard(RUN_OWN)
    before = dict(dash["forecast"])
    runway_statement(dash["forecast"], GENERATED, RADAR)
    assert dash["forecast"] == before and dash["forecast"]["narrative"] == "Nakit ömrü yaklaşık 4 ay."


def test_an_unknown_stored_runway_is_dated_too() -> None:
    assert runway_statement({}, GENERATED).headline == as_stored("bilinmiyor", GENERATED)


def test_the_exporter_and_the_board_deck_state_the_runway_through_the_reader() -> None:
    from app.services.exporters import DashboardExporter

    d = DashboardExporter.build_dashboard_dict({}, {}, _forecast(RUN_OWN))
    assert d["summary"]["runway_months"] == runway_for_display(_forecast(RUN_OWN)).months
    assert STORED_LABEL in d["summary"]["runway_text"] and d["forecast"]["runway_text"] == d["summary"]["runway_text"]
    assert DashboardExporter.build_dashboard_dict({}, {}, {})["summary"]["runway_months"] == "N/A"


def test_the_report_kpi_carries_whose_figure_it_is() -> None:
    from app.agents.report_agent import _build_dashboard_json

    state: dict[str, Any] = {"pnl": {}, "cashflow": {}, "forecast": _forecast(RUN_OWN), "transactions": []}
    kpi = next(k for k in _build_dashboard_json(state)["kpis"] if k["label"] == "Cash Runway")
    assert STORED_LABEL in kpi["basis"]


# ── a model's prose ──────────────────────────────────────────────────────────────────────────────────────────

MEASURED = runway_for_display({"runway": RADAR, "scenarios": {"base": {}}})


def test_the_claims_are_read_from_sentences_about_the_runway_only() -> None:
    text = "Gelir 12 ay boyunca arttı. Nakit ömrü yaklaşık 4 ay. Pisti 3,5 aylık görüyoruz."
    assert runway_claims(text) == [4.0, 3.5]


def test_a_different_runway_is_removed_and_the_measured_sentence_stands_in() -> None:
    out = enforce("Gelir arttı. Nakit ömrü yaklaşık 4 ay. Maliyet düştü.", [MEASURED], measured=MEASURED)
    assert "4 ay" not in out and MEASURED.text() in out and "Gelir arttı." in out and "Maliyet düştü." in out


def test_the_measured_figure_to_the_displayed_rounding_stays() -> None:
    assert not offending_claims("Nakit ömrü 21 ay.", [MEASURED])
    assert not offending_claims("Nakit ömrü 21,0 ay civarında.", [MEASURED])


def test_with_no_runway_given_any_claim_is_removed() -> None:
    assert enforce("Nakit ömrü 9 ay. Satışlar arttı.", []) == "Satışlar arttı."


def test_an_unknown_runway_cannot_be_given_a_number() -> None:
    unknown = runway_for_display(_forecast(_case(None)))
    assert unknown.months is None
    assert offending_claims("Nakit pisti 6 ay.", [unknown])


@pytest.fixture
def settings() -> SimpleNamespace:
    return SimpleNamespace(openai_api_key="sk-live-looking-key-for-tests")


async def test_the_forecast_narrative_cannot_state_another_runway(monkeypatch: pytest.MonkeyPatch, settings: SimpleNamespace) -> None:
    from app.services import llm_structured as ls

    async def fake(**_: Any) -> Any:
        return ls.ForecastNarrative(
            summary="Nakit ömrü sadece 4 ay, acil önlem şart.", base_scenario_comment="Baz senaryo dengeli.",
            risks=[ls.RiskItem(risk="Nakit pisti 2 ay içinde bitiyor", severity="high")] if "severity" in ls.RiskItem.model_fields else [],
        )

    monkeypatch.setattr(ls, "_structured", fake)
    forecast = {**_forecast(RADAR), "currency": "TRY"}
    forecast["scenarios"]["base"]["computed"] = True
    result = await ls.get_forecast_narrative(forecast, settings)
    text = result.to_text()
    assert "4 ay" not in text and "2 ay" not in text
    assert runway_for_display(forecast).text() in text
    assert "Baz senaryo dengeli." in text


async def test_the_cashflow_narrative_cannot_invent_a_runway(monkeypatch: pytest.MonkeyPatch, settings: SimpleNamespace) -> None:
    from app.services import llm_structured as ls

    async def fake(**_: Any) -> Any:
        return ls.CashFlowNarrative(summary="Nakit akışı negatif.", liquidity_assessment="riskli",
                                    runway_comment="Nakit ömrü 3 ay.")

    monkeypatch.setattr(ls, "_structured", fake)
    result = await ls.get_cashflow_narrative({"operating": -1, "investing": 0, "financing": 0, "net_change": -1}, settings)
    assert "3 ay" not in result.to_text() and "Nakit akışı negatif." in result.to_text()


def test_the_structured_narrative_keeps_its_shape() -> None:
    from app.services import llm_structured as ls

    n = ls.CashFlowNarrative(summary="Nakit ömrü 3 ay. İyi.", liquidity_assessment="güvenli", runway_comment=None)
    out = enforce_model(n, [])
    assert isinstance(out, ls.CashFlowNarrative) and out.summary == "İyi." and out.runway_comment is None
