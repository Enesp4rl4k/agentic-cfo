"""A question typed by the user → the company's own stored report → the amount on the screen, to the kuruş."""
from __future__ import annotations

import logging
from typing import Any

import pytest

from app.services import nl_simulation_bridge as bridge
from app.services.company_context import CompanyContext
from app.services.nl_simulation_bridge import SIMULATION_FAILED_MESSAGE, NLSimulationBridge
from app.services.report_units import StoredCfoReport, stored_report_to_kurus

SERIES = [{"month": f"2026-{m:02d}", "in": 1, "out": 1, "net": 0} for m in (1, 2, 3)]
# Lira, as the database and the company context hold it. No `total_opex`: the stored report has none.
STORED: dict[str, Any] = {
    "pnl": {"currency": "TRY", "revenue": 3_000_000.0, "net_margin": 0.2,
            "opex": {"rent": 300_000.33, "salary": 934_567.56}},
    "cashflow": {"net_change": 90_000.0, "monthly_series": SERIES},
    "forecast": {"scenarios": {"base": {"runway_months": None}}},
}
# (300.000,33 + 934.567,56) = 1.234.567,89; / 3 months × 20 % × 12 months = 987.654,312 → 987.654,31
CUT_KURUS, CUT_TEXT = 98_765_431, "₺987.654,31"


def company(monkeypatch, cfo: dict[str, Any] | None, **others: Any) -> None:
    async def load(org_id: str, db: Any = None) -> CompanyContext:
        return CompanyContext(org_id=org_id, last_cfo_result=cfo, **others)

    monkeypatch.setattr("app.services.company_context.get_company_context", load)


@pytest.mark.parametrize("query", ["Giderleri %20 azaltırsak ne olur?", "giderleri yüzde 20 azalt"])
@pytest.mark.parametrize("nested", [True, False])
async def test_the_cut_of_a_lira_report_to_the_kurus(monkeypatch, query, nested):
    company(monkeypatch, {"dashboard": STORED, "pnl": None} if nested else STORED)
    result = await NLSimulationBridge().process(query, "org-1")
    assert result.error is None and result.simulation_result is not None, result.answer
    assert result.simulation_result["base_net_impact"] == CUT_KURUS
    assert CUT_TEXT in result.answer


async def test_a_kurus_report_gives_the_same_amount():
    kurus = stored_report_to_kurus(StoredCfoReport(STORED))
    assert kurus["pnl"]["opex"]["rent"] == 30_000_033
    result = await NLSimulationBridge().process("Giderleri %20 azaltırsak ne olur?", "org-1", context=dict(kurus))
    assert result.simulation_result and result.simulation_result["base_net_impact"] == CUT_KURUS
    assert CUT_TEXT in result.answer


async def test_the_named_expense_line_is_the_one_cut(monkeypatch):
    company(monkeypatch, STORED)
    # 300.000,33 / 3 × 20 % × 12 = 240.000,264 → 240.000,26
    result = await NLSimulationBridge().process("Kira maliyetini %20 düşürürsek?", "org-1")
    assert "₺240.000,26" in result.answer
    two = await NLSimulationBridge().process("Kira ve personel giderlerini %20 azaltırsak?", "org-1")
    assert two.simulation_result is None and "gider kalemi" in two.answer


@pytest.mark.parametrize(("query", "answer_has"), [
    ("Giderleri %20 azaltırsak personel etkilenir mi?", CUT_TEXT),       # the target is what stands before the verb
    ("Tüm giderleri %20 azaltırsak?", CUT_TEXT),
    ("Seyahat giderlerini %20 azaltırsak?", "Hangi gider"),              # not a line of the report: never the total
    ("Pazarlama giderlerini %20 azaltırsak?", "'Pazarlama' gider kalemi"),
])
async def test_a_cut_never_lands_on_a_line_nobody_named(monkeypatch, query, answer_has):
    company(monkeypatch, STORED)
    result = await NLSimulationBridge().process(query, "org-1")
    assert answer_has in result.answer
    assert (result.simulation_result is not None) is (answer_has == CUT_TEXT)


async def test_marketing_and_people_answers_carry_one_net_amount(monkeypatch):
    company(monkeypatch, STORED, last_chro_result={"total_headcount": 20, "avg_monthly_salary_try": 50_000})
    ads = await NLSimulationBridge().process(
        "Pazarlama bütçesini ayda 100.000 TL artırırsak ne olur, ROAS 3?", "org-1")
    assert "₺2.400.000,00" in ads.answer and "6.000.000" not in ads.answer
    # −2 people: saved 1.470.000, lost 1.000.000 × 10 % × 2 × 10 = 2.000.000 → −530.000
    out = await NLSimulationBridge().process("2 kişi işten çıkarırsak ne olur?", "org-1")
    assert out.extracted_params["count"] == -2
    assert "-2 kişi" in out.answer and "-₺530.000,00" in out.answer and "varsayım" in out.answer


async def test_a_question_that_can_be_read_two_ways_is_asked(monkeypatch):
    company(monkeypatch, STORED)
    result = await NLSimulationBridge().process("Pazarlama bütçesini 1,500 TL artırırsak, ROAS 3?", "org-1")
    assert result.simulation_result is None and result.error is None
    assert "1,500" in result.answer and "?" in result.answer
    people = await NLSimulationBridge().process("5-10 kişi işe alsak ne olur?", "org-1")
    assert people.simulation_result is None and "kişi" in people.answer


async def test_missing_company_data_is_named(monkeypatch):
    company(monkeypatch, None)
    result = await NLSimulationBridge().process("Giderleri %20 azaltırsak?", "org-1")
    assert result.simulation_result is None and "eksik" in result.answer and "gider kalemleri" in result.answer
    company(monkeypatch, {**STORED, "cashflow": {}})
    no_months = await NLSimulationBridge().process("Giderleri %20 azaltırsak?", "org-1")
    assert no_months.simulation_result is None and "kaç ay" in no_months.answer


async def test_a_failed_read_is_a_failure_not_missing_data(monkeypatch, caplog):
    async def down(org_id: str, db: Any = None) -> CompanyContext:
        raise ConnectionError("db down")

    monkeypatch.setattr("app.services.company_context.get_company_context", down)
    result = await NLSimulationBridge().process("Giderleri %20 azaltırsak?", "org-1")
    assert result.error == SIMULATION_FAILED_MESSAGE == result.answer
    # Only the bridge's own records: `caplog` sees every logger in the process, and an ERROR from elsewhere (SQLAlchemy's
    # pool reporting a connection an earlier test left open) would pass this check without the bridge having logged.
    errors = [r for r in caplog.records if r.name == bridge.logger.name and r.levelno >= logging.ERROR]
    assert errors


async def test_a_programming_error_is_not_swallowed(monkeypatch):
    async def broken(org_id: str, db: Any = None) -> Any:
        return object()

    monkeypatch.setattr("app.services.company_context.get_company_context", broken)
    with pytest.raises(AttributeError):
        await NLSimulationBridge().process("Giderleri %20 azaltırsak?", "org-1")


async def test_the_chain_reaction_gets_monthly_lira_of_the_real_months(monkeypatch):
    """The cascade engine divides a period by 12 itself; the bridge hands it the month's figure instead."""
    company(monkeypatch, STORED)
    seen: dict[str, Any] = {}
    from app.services import cascade_simulator

    real = cascade_simulator.get_cascade_simulator

    def spy(**kwargs: Any) -> Any:
        sim = real(**kwargs)
        seen.update(revenue=sim.monthly_revenue, opex=sim.monthly_opex)
        return sim

    monkeypatch.setattr(cascade_simulator, "get_cascade_simulator", spy)
    result = await NLSimulationBridge().process("Gelir %30 düşerse ne olur?", "org-1")
    assert result.simulation_result is not None, result.answer
    assert seen["revenue"] == pytest.approx(1_000_000) and seen["opex"] == pytest.approx(411_522.63)
