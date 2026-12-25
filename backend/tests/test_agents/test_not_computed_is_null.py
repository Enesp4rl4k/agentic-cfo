"""A figure nobody computed reaches the page as null, a real zero stays 0 (resilience audit P1).

`report_agent._build_dashboard_json` used to fill every field with `.get(..., 0)`: an upload with only invoices
showed "net cash change ₺0" as if it were a result. The agents now say `computed: false` (the convention the
forecast scenarios already had) and the dashboard turns the figures of such a section into None.
"""
from __future__ import annotations

import pytest

from app.agents.cashflow_agent import _classify_cashflow
from app.agents.pnl_agent import _compute_pnl
from app.agents.report_agent import _build_dashboard_json
from app.services.dashboard_contract import figure, section_computed

PNL_KEYS = ("revenue", "cogs", "gross_profit", "gross_margin", "ebitda", "ebitda_margin", "net_income", "net_margin")
CF_KEYS = ("operating", "investing", "financing", "net_change")


def _income(cents: int, currency: str = "TRY") -> dict:
    return {"type": "income", "category": "revenue", "amount_cents": cents, "currency": currency,
            "transaction_date": "2026-01-10"}


def _expense(cents: int, category: str = "rent") -> dict:
    return {"type": "expense", "category": category, "amount_cents": cents, "currency": "TRY",
            "transaction_date": "2026-01-12"}


def _state(txs: list[dict], cash_txs: list[dict] | None = None) -> dict:
    return {
        "pnl": _compute_pnl(txs, "TRY"),
        "cashflow": _classify_cashflow(txs if cash_txs is None else cash_txs, "TRY"),
        "forecast": {},
        "transactions": txs,
    }


def test_agents_flag_a_result_built_from_no_rows():
    pnl = _compute_pnl([], "TRY")
    cf = _classify_cashflow([], "TRY")
    assert pnl["computed"] is False and pnl["not_computed_reason"]
    assert cf["computed"] is False and cf["not_computed_reason"]
    # The calculation itself is untouched: the sums are still the sums of nothing.
    assert pnl["revenue"] == 0 and cf["net_change"] == 0


def test_only_another_currency_is_not_a_zero_pnl():
    pnl = _compute_pnl([_income(5_000, "USD")], "TRY")
    assert pnl["computed"] is False


def test_invoices_only_cashflow_is_null_but_pnl_is_computed():
    invoices = [_income(100_000), _expense(40_000)]
    out = _build_dashboard_json(_state(invoices, cash_txs=[]))
    assert out["cashflow"]["computed"] is False
    assert out["cashflow"]["not_computed_reason"]
    for key in CF_KEYS:
        assert out["cashflow"][key] is None, key
    assert out["pnl"]["computed"] is True
    assert out["pnl"]["revenue"] == 1000.0
    kpi = {k["label"]: k["value"] for k in out["kpis"]}
    assert kpi["Net Cash Flow"] is None and kpi["Revenue"] == 1000.0


def test_nothing_to_add_up_makes_every_pnl_figure_null():
    out = _build_dashboard_json(_state([]))
    assert out["pnl"]["computed"] is False
    for key in PNL_KEYS:
        assert out["pnl"][key] is None, key


def test_a_real_zero_stays_zero():
    # Rows exist and add up to exactly nothing: income 500 and an equal cost of goods.
    txs = [_income(50_000), _expense(50_000, "cogs")]
    out = _build_dashboard_json(_state(txs))
    assert out["pnl"]["computed"] is True
    assert out["pnl"]["gross_profit"] == 0.0 and out["pnl"]["cogs"] == 500.0
    assert out["pnl"]["gross_margin"] == 0.0
    assert out["cashflow"]["net_change"] == 0.0 and out["cashflow"]["computed"] is True


def test_a_margin_without_revenue_is_null_but_the_amounts_are_real():
    out = _build_dashboard_json(_state([_expense(30_000)]))
    assert out["pnl"]["revenue"] == 0.0 and out["pnl"]["net_income"] == -300.0
    for key in ("gross_margin", "ebitda_margin", "net_margin"):
        assert out["pnl"][key] is None, key


def test_a_key_the_agent_never_wrote_is_null_not_zero():
    out = _build_dashboard_json({"pnl": {"revenue": 100, "computed": True}, "cashflow": {"operating": 5}})
    assert out["pnl"]["cogs"] is None and out["cashflow"]["investing"] is None


def test_a_scenario_that_was_not_projected_has_no_figure():
    forecast = {"scenarios": {
        "base": {"label": "Baz", "twelve_month_net": 0, "computed": False, "not_computed_reason": "yok", "months": []},
        "pessimistic": {"label": "K", "twelve_month_net": 0, "computed": True, "months": [{"net": 0}]},
    }}
    state = _state([_income(1000)])
    state["forecast"] = forecast
    scenarios = _build_dashboard_json(state)["forecast"]["scenarios"]
    assert scenarios["base"]["twelve_month_net"] is None and scenarios["base"]["computed"] is False
    assert scenarios["pessimistic"]["twelve_month_net"] == 0.0  # projected, and the projection is zero


@pytest.mark.parametrize("section, expect", [
    ({"computed": False, "revenue": 0.0}, None),
    ({"revenue": 0.0}, 0.0),
    ({"revenue": None}, None),
    ({"revenue": True}, None),
    (None, None),
])
def test_figure_reader(section, expect):
    assert figure(section, "revenue") == expect


def test_older_payload_without_the_flag_counts_as_computed():
    assert section_computed({"revenue": 1.0}) is True and section_computed({"computed": False}) is False


async def test_the_agents_write_the_reason_as_the_narrative_not_a_comment_on_zeros():
    from app.agents.cashflow_agent import run_cashflow
    from app.agents.pnl_agent import run_pnl

    usd_only = {"transactions": [_income(5_000, "USD")], "base_currency": "TRY"}
    pnl = (await run_pnl(usd_only, None)).patch["pnl"]  # type: ignore[arg-type]
    assert pnl["computed"] is False and pnl["narrative"] == pnl["not_computed_reason"]

    invoices_only = {"transactions": [_income(5_000)], "base_currency": "TRY", "ledger_view": {"cash": []}}
    cf = (await run_cashflow(invoices_only, None)).patch["cashflow"]  # type: ignore[arg-type]
    assert cf["computed"] is False and cf["narrative"] == cf["not_computed_reason"]
    out = _build_dashboard_json({"pnl": pnl, "cashflow": cf, "transactions": usd_only["transactions"]})
    assert out["cashflow"]["narrative"] == cf["not_computed_reason"] and out["cashflow"]["net_change"] is None


# ── Everything that reads the stored dashboard tolerates a null ─────────────────

def _dashboard_with_nulls() -> dict:
    return _build_dashboard_json(_state([_income(100_000), _expense(40_000)], cash_txs=[]))


def test_chat_context_says_not_computed_never_none_or_zero():
    from app.agents.chat_agent import _build_financial_context

    text = _build_financial_context(_dashboard_with_nulls(), [])
    assert "Net Change: hesaplanmadı" in text and "Operating: hesaplanmadı" in text
    assert "None" not in text
    assert "Revenue: " in text and "Revenue: hesaplanmadı" not in text  # what was computed is still said

    empty = _build_financial_context(_build_dashboard_json(_state([])), [])
    assert "Revenue: hesaplanmadı" in empty and "(hesaplanmadı)" in empty and "None" not in empty


def test_company_chat_prompt_tolerates_null_margins():
    from app.api.chat import _build_agent_system_prompt

    dash = _build_dashboard_json(_state([_expense(30_000)]))  # revenue 0: margins are null
    prompt = _build_agent_system_prompt("all", {"last_cfo_result": dash}, "Acme")
    assert "Brüt Marj: hesaplanmadı" in prompt and "None" not in prompt
    assert "Gelir: " in prompt


def test_excel_export_says_not_computed_instead_of_listing_zeros():
    import os
    import tempfile

    from app.services.exporters import ExcelReportExporter

    state = _state([_income(100_000)], cash_txs=[])
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "r.xlsx")
        ExcelReportExporter().export(state["pnl"], state["cashflow"], {}, path)
        import openpyxl

        ws = openpyxl.load_workbook(path)["Nakit Akışı"]
        rows = list(ws.iter_rows(min_row=2, max_row=7))
        # No number and no zero: the cell is empty and the note beside it says why ("hesaplanamadı: <neden>").
        assert [r[1].value for r in rows] == [None] * 6
        assert all(str(r[2].value).startswith("hesaplanamadı: ") for r in rows)


def test_executive_pdf_html_and_unified_report_show_no_figure_not_zero():
    from app.services.executive_report_pdf import _build_html
    from app.services.unified_report import _fmt_lira, _pct

    html = _build_html(_build_dashboard_json(_state([])), "Acme", "2026-01", "now")
    assert "₺0" not in html and "%0.0" not in html and "None" not in html
    assert _fmt_lira(None, "TRY") == _pct(None) == "Veri yok"
    assert _fmt_lira(0.0, "TRY") == "₺0"  # a real zero is still a zero


def test_benchmark_and_sensitivity_refuse_a_null_instead_of_comparing_zero():
    import asyncio

    from fastapi import HTTPException

    from app.api import benchmark
    from app.api.benchmark import get_metric_benchmark

    dash = _build_dashboard_json(_state([_expense(30_000)]))  # no revenue: gross margin is null

    async def fake_pnl(job_id, db):
        return dash["pnl"]

    orig = benchmark._get_pnl
    benchmark._get_pnl = fake_pnl
    try:
        with pytest.raises(HTTPException) as err:
            asyncio.run(get_metric_benchmark("j", "gross_margin", "default", job=None, db=None))  # type: ignore[arg-type]
        assert err.value.status_code == 422
    finally:
        benchmark._get_pnl = orig


def test_a_section_that_computed_nothing_is_not_graded_as_a_too_short_narrative():
    """Its narrative is the reason it is missing; scoring that as analysis would hold every invoice-only run."""
    from app.agents.orchestrator import _update_reflection

    assert _update_reflection({}, "cashflow", "Nakit akışı hesaplanmadı.", {"computed": False}) == {}
    scored = _update_reflection({}, "cashflow", "Nakit akışı hesaplanmadı.", {"computed": True})
    assert "cashflow" in scored["reflection_scores"]
