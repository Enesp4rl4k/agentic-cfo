"""
P&L Agent — Skill 2 of 5.

Responsibility: Compute the Profit & Loss statement from extracted transactions.
Calculates: Revenue, COGS, Gross Profit, OpEx breakdown, EBITDA, Net Income.
Also asks GPT-4o for a CFO-level narrative summary.

done_when: state['pnl'] contains revenue, gross_profit, net_income (all integers in cents).
"""
from __future__ import annotations

import logging
from typing import Any

from app.agents.state import AgentRunConfig, CFOState, SkillResult
from app.config import get_settings
from app.core import degraded
from app.core.currency_totals import (
    DEFAULT_BASE,
    currency_note,
    fmt_amount,
    foreign_summaries,
    normalise,
    split_by_currency,
)
from app.core.tdhp import BILANCO_KATEGORILERI
from app.services.job_state import step_failed_message
from app.services.telemetry import trace_agent

logger = logging.getLogger(__name__)

PNL_NOT_COMPUTED_REASON = (
    "Gelir tablosu hesaplanmadı: ana para biriminde gelir ya da gider satırı yok. "
    "Eksik olan veri: gelir ve gider hareketleri (fatura, ekstre ya da defter kaydı)."
)


def _fmt(cents: int, currency: str | None = None) -> str:
    """Kuruş as an amount labelled with the figures' own currency; bare when none is known."""
    return fmt_amount(cents / 100, currency, 2)


def _monthly_buckets(transactions: list[dict[str, Any]], tx_type: str) -> dict[str, int]:
    """
    Group transaction amounts by YYYY-MM month key.
    Returns {month_str: total_cents}.
    """
    from collections import defaultdict
    buckets: dict[str, int] = defaultdict(int)
    for t in transactions:
        if t.get("type") != tx_type:
            continue
        date_raw = t.get("transaction_date") or t.get("date") or ""
        month = str(date_raw)[:7]  # "YYYY-MM"
        if month:
            buckets[month] += t.get("amount_cents", 0)
    return dict(sorted(buckets.items()))


def _covered_days(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    """The dated span the figures rest on: first day, last day and the days between (both included).

    A margin of one day's rows is not a margin of the company; whoever reads the figure needs to know how long a
    stretch it covers. Rows without a readable date add nothing to the span (None when no row has one)."""
    from datetime import date

    days: list[date] = []
    for t in transactions:
        raw = str(t.get("transaction_date") or t.get("date") or "")[:10]
        try:
            days.append(date.fromisoformat(raw))
        except ValueError:
            continue
    if not days:
        return {"period_start": None, "period_end": None, "period_days": None}
    first, last = min(days), max(days)
    return {
        "period_start": first.isoformat(),
        "period_end": last.isoformat(),
        "period_days": (last - first).days + 1,
    }


def _compute_trend(monthly: dict[str, int]) -> dict[str, Any]:
    """
    Compute MoM and YoY trends from monthly bucketed data.
    Returns trend dict with percentage changes.
    """
    if not monthly:
        return {}

    months = sorted(monthly.keys())
    latest_month = months[-1]
    latest_val = monthly[latest_month]

    # MoM: compare to previous month
    mom_pct: float | None = None
    if len(months) >= 2:
        prev_val = monthly[months[-2]]
        if prev_val:
            mom_pct = round((latest_val - prev_val) / abs(prev_val) * 100, 2)

    # YoY: compare to same month last year
    yoy_pct: float | None = None
    if latest_month and len(latest_month) == 7:
        year, month_num = int(latest_month[:4]), int(latest_month[5:])
        prev_year_month = f"{year - 1}-{month_num:02d}"
        if monthly.get(prev_year_month):
            yoy_pct = round(
                (latest_val - monthly[prev_year_month]) / abs(monthly[prev_year_month]) * 100, 2
            )

    # 3-month average
    last_3 = [monthly[m] for m in months[-3:]]
    avg_3m = sum(last_3) // len(last_3) if last_3 else 0

    return {
        "monthly_series": [{"month": m, "amount": v} for m, v in monthly.items()],
        "latest_month": latest_month,
        "mom_change_pct": mom_pct,
        "yoy_change_pct": yoy_pct,
        "avg_last_3m": avg_3m,
        "trend_direction": (
            "up" if mom_pct and mom_pct > 2 else
            "down" if mom_pct and mom_pct < -2 else
            "stable"
        ),
    }


def _compute_pnl(
    transactions: list[dict[str, Any]],
    base_currency: str | None = None,
    foreign_totals: list[dict[str, Any]] | None = None,
    base_state: str | None = None,
) -> dict[str, Any]:
    """Pure calculation — no LLM, no I/O.

    Only `base_currency` rows (default TRY) are summed: amounts in another currency are not
    the same unit and are never added in. Each other currency is reported as its own
    sub-total in `other_currencies` (`foreign_totals` when the pipeline already took those
    rows out, else computed from the rows given). Margins and trends are therefore base-only.

    Balance-sheet movements (`tax_payment`, `transfer`) are cash, not profit: a
    KDV payment or a loan drawn is neither an expense nor revenue. They stay in
    the transactions for the cash flow and are left out here.
    """
    base = normalise(base_currency) or DEFAULT_BASE
    everything = transactions
    transactions, other = split_by_currency(transactions, base)
    foreign = foreign_summaries(everything, everything, base) if other else list(foreign_totals or [])
    transactions = [t for t in transactions if t.get("category") not in BILANCO_KATEGORILERI]
    income_txs = [t for t in transactions if t.get("type") == "income"]
    expense_txs = [t for t in transactions if t.get("type") == "expense"]

    revenue = sum(t.get("amount_cents", 0) for t in income_txs)
    cogs = sum(t.get("amount_cents", 0) for t in expense_txs if t.get("category") == "cogs")
    gross_profit = revenue - cogs
    gross_margin = round(gross_profit / revenue, 4) if revenue else 0.0

    opex_categories = ["salary", "rent", "utilities", "marketing", "technology", "other_expense"]
    opex_by_category = {
        cat: sum(t.get("amount_cents", 0) for t in expense_txs if t.get("category") == cat)
        for cat in opex_categories
    }
    total_opex = sum(opex_by_category.values())

    ebitda = gross_profit - total_opex
    ebitda_margin = round(ebitda / revenue, 4) if revenue else 0.0

    tax = sum(t.get("amount_cents", 0) for t in expense_txs if t.get("category") == "tax")
    loan_payments = sum(t.get("amount_cents", 0) for t in expense_txs if t.get("category") == "loan")
    net_income = ebitda - tax - loan_payments
    net_margin = round(net_income / revenue, 4) if revenue else 0.0

    # S1-1: MoM / YoY trend analysis
    revenue_trend = _compute_trend(_monthly_buckets(transactions, "income"))
    expense_trend = _compute_trend(_monthly_buckets(transactions, "expense"))

    return {
        "revenue": revenue,
        "cogs": cogs,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "opex": opex_by_category,
        "total_opex": total_opex,
        "ebitda": ebitda,
        "ebitda_margin": ebitda_margin,
        "tax": tax,
        "loan_payments": loan_payments,
        "net_income": net_income,
        "net_margin": net_margin,
        "total_expenses": cogs + total_opex + tax + loan_payments,
        "transaction_count": len(transactions),
        # How long a stretch of dates these figures cover (see `_covered_days`).
        **_covered_days(income_txs + expense_txs),
        # No row to add up (only another currency, or only balance-sheet movements): the zeros above are
        # not a result. Same convention as the forecast scenarios; the dashboard turns the figures into null.
        "computed": bool(income_txs or expense_txs),
        "not_computed_reason": None if (income_txs or expense_txs) else PNL_NOT_COMPUTED_REASON,
        # The figures above are in `currency` only; every other currency is its own line.
        "currency": base,
        "other_currencies": foreign,
        "base_state": base_state,
        "currency_note": currency_note(base, foreign, "profit", base_state),
        # S1-1: trend analysis
        "revenue_trend": revenue_trend,
        "expense_trend": expense_trend,
        "revenue_mom_pct": revenue_trend.get("mom_change_pct"),
        "revenue_yoy_pct": revenue_trend.get("yoy_change_pct"),
        "revenue_trend_direction": revenue_trend.get("trend_direction", "stable"),
    }


async def _generate_cfo_narrative(
    pnl: dict[str, Any],
    settings,
    sector: str = "default",
    state: dict[str, Any] | None = None,
) -> str:
    """
    Generate CFO narrative using structured output + ContextBuilder.
    Falls back to template if LLM key is not configured.
    Returns plain text string for backward compatibility with pipeline.
    """
    from app.services.context_builder import get_context_builder
    from app.services.llm_structured import get_pnl_narrative

    # Build benchmark context string
    benchmark_lines: str | None = None
    pnl_with_benchmark = dict(pnl)
    try:
        from app.services.benchmark import get_benchmark_engine
        engine = get_benchmark_engine()
        bm = engine.build_full_comparison(pnl, sector=sector)
        # An unverified table never reaches the model: it would write "below the sector
        # median" as if a source said so.
        metrics = (bm.get("metrics") or {}) if bm.get("verified") else {}
        bm_parts = []
        for metric, data in metrics.items():
            if "company_value" in data and "benchmark" in data:
                bm_parts.append(
                    f"{metric}: şirket %{data['company_value']*100:.1f} "
                    f"vs medyan %{data['benchmark']['median']*100:.1f} "
                    f"({data.get('percentile_position', '')})"
                )
        if bm_parts:
            benchmark_lines = "; ".join(bm_parts)
            pnl_with_benchmark["_benchmark_context"] = benchmark_lines
    except Exception:
        pass

    # Use ContextBuilder to assemble token-budgeted prompt context
    if state is not None:
        ctx = get_context_builder(budget=4096)
        context_result = ctx.build_pnl_context(
            state={**state, "pnl": pnl},
            sector=sector,
            benchmark_lines=benchmark_lines,
        )
        # Attach context metadata for observability
        pnl_with_benchmark["_context_tokens"] = context_result.token_count
        pnl_with_benchmark["_context_truncated"] = context_result.truncated

    narrative = await get_pnl_narrative(pnl_with_benchmark, settings)
    return narrative.to_text()


@trace_agent("pnl_agent")
async def run_pnl(state: CFOState, config: AgentRunConfig) -> SkillResult:
    """P&L Skill. done_when: state['pnl']['net_income'] is an integer."""
    transactions = state.get("transactions", [])
    if not transactions and not state.get("foreign_totals"):
        return SkillResult(ok=False, detail="No transactions available for P&L calculation.", halt=True)

    try:
        settings = get_settings()
        pnl = _compute_pnl(
            transactions, state.get("base_currency"), state.get("foreign_totals"), state.get("base_state"))
        # Nothing was computed: the sentence says so, a model is not asked to comment on zeros.
        narrative = pnl["not_computed_reason"] if not pnl["computed"] else await _generate_cfo_narrative(
            pnl, settings, state=state)
        pnl["narrative"] = narrative
        # What the revenue and expense are made of, and what may count twice (`revenue_split`): only the company
        # view (ledger) knows it; an upload's own analysis reads one file and has no open invoices to split.
        if parts := (state.get("ledger_view") or {}).get("parts"):
            pnl.update(
                revenue_parts=parts["income"], expense_parts=parts["expense"],
                double_count=parts["double_count"], double_count_at_most=parts["at_most"], may_be_paid=parts["may_be_paid"],
            )

        confidence = 0.95 if pnl["revenue"] > 0 else 0.50
        pnl["_confidence"] = confidence

        # S3-2: Attach evidence chain (transaction IDs + formula + audit trail)
        try:
            from app.services.evidence_builder import get_evidence_builder
            pnl = get_evidence_builder().attach_pnl_evidence(pnl, transactions)
        except Exception as ev_exc:
            degraded.soft_fail("pnl.evidence", ev_exc, propagate_programming=False)
            pnl["evidence_unavailable"] = True

        return SkillResult(
            ok=True,
            patch={"pnl": pnl},
            confidence=confidence,
            detail=(
                f"P&L computed: revenue={_fmt(pnl['revenue'], pnl.get('currency'))}, "
                f"net_income={_fmt(pnl['net_income'], pnl.get('currency'))}, "
                f"net_margin={pnl['net_margin']*100:.1f}%"
            ),
        )
    except Exception:
        logger.exception("P&L agent failed for job=%s", state.get("job_id"))
        return SkillResult(ok=False, detail=step_failed_message("Kâr-zarar"), halt=True)
