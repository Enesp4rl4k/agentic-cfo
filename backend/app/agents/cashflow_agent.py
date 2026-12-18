"""
Cash Flow Agent — Skill 3 of 5.

Responsibility: Compute the cash flow statement and detect liquidity risks.
Classifies transactions into: Operating / Investing / Financing activities.
Generates rule-based alerts when cash position is critical.

done_when: state['cashflow'] contains operating, investing, financing, net_change (cents integers).
"""
from __future__ import annotations

import logging
from typing import Any

from app.agents.narrative_guard import narrative_guard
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
from app.services.coverage import annotate_series, extents_for, next_month
from app.services.job_state import step_failed_message
from app.services.ledger import BOOK
from app.services.telemetry import trace_agent

logger = logging.getLogger(__name__)

CASHFLOW_NOT_COMPUTED_REASON = (
    "Nakit akışı hesaplanmadı: nakit hareketi yok (fatura nakit değildir). "
    "Eksik olan veri: bir banka ekstresi ya da ödeme/tahsilat kayıtları."
)

OPERATING_CATEGORIES = {
    "revenue", "cogs", "salary", "rent", "utilities",
    "marketing", "technology", "tax", "other_expense", "other_income",
}
INVESTING_CATEGORIES: set[str] = set()   # extend when asset purchases are added
FINANCING_CATEGORIES = {"loan"}


def _fmt(cents: int, currency: str | None = None) -> str:
    """Kuruş as an amount labelled with the figures' own currency; bare when none is known."""
    return fmt_amount(cents / 100, currency, 2)


def _classify_cashflow(
    transactions: list[dict[str, Any]],
    base_currency: str | None = None,
    foreign_totals: list[dict[str, Any]] | None = None,
    base_state: str | None = None,
) -> dict[str, Any]:
    """Pure calculation — classifies each transaction and sums by activity.

    Only `base_currency` rows (default TRY) are summed; another currency is its own
    sub-total in `other_currencies`, never added in (`core/currency_totals`).
    """
    base = normalise(base_currency) or DEFAULT_BASE
    everything = transactions
    transactions, other = split_by_currency(transactions, base)
    foreign = foreign_summaries(everything, everything, base) if other else list(foreign_totals or [])
    operating_in = operating_out = 0
    investing_in = investing_out = 0
    financing_in = financing_out = 0
    monthly: dict[str, dict[str, int]] = {}

    for tx in transactions:
        amount = tx.get("amount_cents", 0)
        tx_type = tx.get("type", "expense")
        category = tx.get("category", "other_expense")
        raw_date = tx.get("transaction_date")

        if raw_date:
            month_key = str(raw_date)[:7]  # "YYYY-MM"
            bucket = monthly.setdefault(month_key, {"in": 0, "out": 0})
            if tx_type == "income":
                bucket["in"] += amount
            else:
                bucket["out"] += amount

        if category in FINANCING_CATEGORIES:
            if tx_type == "income":
                financing_in += amount
            else:
                financing_out += amount
        elif category in INVESTING_CATEGORIES:
            if tx_type == "income":
                investing_in += amount
            else:
                investing_out += amount
        else:
            if tx_type == "income":
                operating_in += amount
            else:
                operating_out += amount

    operating = operating_in - operating_out
    investing = investing_in - investing_out
    financing = financing_in - financing_out
    net_change = operating + investing + financing

    monthly_series = [
        {"month": k, "in": v["in"], "out": v["out"], "net": v["in"] - v["out"]}
        for k, v in sorted(monthly.items())
    ]

    # S1-2: Cash Conversion Cycle (CCC) — proxy calculation from transaction data
    # CCC = DSO + DIO - DPO
    # DSO (Days Sales Outstanding): how long to collect receivables
    # DIO (Days Inventory Outstanding): how long inventory sits (0 for service cos)
    # DPO (Days Payable Outstanding): how long to pay suppliers
    ccc = _compute_ccc(transactions, operating_in, operating_out, base)

    return {
        "operating": operating,
        "operating_in": operating_in,
        "operating_out": operating_out,
        "investing": investing,
        "financing": financing,
        "net_change": net_change,
        "monthly_series": monthly_series,
        # No row to add up (an invoice is not cash; only another currency): the zeros above are not a result.
        # Same convention as the forecast scenarios; the dashboard turns the figures into null.
        "computed": bool(transactions),
        "not_computed_reason": None if transactions else CASHFLOW_NOT_COMPUTED_REASON,
        "currency": base,
        "other_currencies": foreign,
        "base_state": base_state,
        "currency_note": currency_note(base, foreign, "cash", base_state),
        # CCC metrics
        "dso_days": ccc["dso_days"],
        "dpo_days": ccc["dpo_days"],
        "ccc_days": ccc["ccc_days"],
        "ccc_interpretation": ccc["interpretation"],
        # The gün sayıları are a band read off transaction sizes, not measured
        # from invoice dates; anything that reports them must say so.
        "ccc_olcum": ccc.get("olcum"),
        "ccc_dayanak": ccc.get("dayanak"),
    }


def _compute_ccc(
    transactions: list[dict[str, Any]],
    total_revenue_cents: int,
    total_expenses_cents: int,
    currency: str | None = None,
) -> dict[str, Any]:
    """
    Nakit döngüsü — ölçüm değil, tahmin.

    A bank statement says when money moved, not when an invoice was issued or
    fell due, so the lag between the two cannot be measured from it. What
    follows is a band picked from the average transaction size: an average
    income over 10 000 TRY is read as invoiced B2B business (45 days), 1 000 to
    10 000 as mixed (20), below that as retail or subscription (7); the payment
    side is 30 days above a 5 000 TRY average and 15 below. The docstring here
    used to state "(AR / Revenue) × 365", a formula this function never ran and
    has no accounts-receivable balance for.

    The result carries `olcum: "tahmin"` and its basis, and the interpretation
    says so in words. `POST /analytics/working-capital` computes the real
    figures when someone supplies the balances.
    """

    if not transactions or total_revenue_cents == 0:
        return {"dso_days": None, "dpo_days": None, "ccc_days": None,
                "olcum": "veri_yok", "dayanak": None, "interpretation": "Yetersiz veri"}

    # Estimate DSO: average lag between income transactions and month start
    # As a proxy: if revenue arrives in clumps vs. uniformly → high DSO
    income_txs = [t for t in transactions if t.get("type") == "income"]
    expense_txs = [t for t in transactions if t.get("type") == "expense"
                   and t.get("category") in ("cogs", "other_expense")]

    # Simple proxy: annualized revenue / 365 gives daily revenue
    # DSO = avg days until payment collected (use 30 as baseline for invoice businesses)
    # DPO = avg days to pay suppliers

    # High-value, few transactions → higher DSO (invoice-based)
    # Low-value, many transactions → lower DSO (retail/subscription)
    n_income_txs = max(1, len(income_txs))
    avg_invoice_size = total_revenue_cents / n_income_txs
    # Heuristic: avg invoice > 10K TRY → B2B, longer DSO
    if avg_invoice_size > 10_000_00:  # 10,000 TRY in kuruş
        dso_days = 45  # B2B typical
    elif avg_invoice_size > 1_000_00:  # 1,000 TRY
        dso_days = 20  # mixed
    else:
        dso_days = 7   # retail/subscription

    # DPO proxy: how spread out are expense payments
    n_expense_txs = max(1, len(expense_txs))
    avg_expense_size = total_expenses_cents / n_expense_txs if total_expenses_cents > 0 else 0
    if avg_expense_size > 5_000_00:  # 5,000 TRY — larger supplier invoices
        dpo_days = 30
    else:
        dpo_days = 15

    ccc_days = dso_days - dpo_days  # DIO = 0 for service companies

    interpretation = (
        "Tahmini CCC negatif — tahsilat ödemeden önce geliyor" if ccc_days < 0 else
        f"Tahmini CCC {ccc_days} gün — tahsilat gecikiyor, nakit sıkışıklığı riski" if ccc_days > 45 else
        f"Tahmini CCC {ccc_days} gün"
    ) + " (ekstredeki işlem büyüklüklerinden tahmin; gerçek gün sayısı için alacak/borç bakiyesi gerekir)"

    return {
        "dso_days": dso_days,
        "dpo_days": dpo_days,
        "ccc_days": ccc_days,
        "olcum": "tahmin",
        "dayanak": (f"Ortalama tahsilat {fmt_amount(avg_invoice_size / 100, currency)}, ortalama ödeme "
                    f"{fmt_amount(avg_expense_size / 100, currency)}; gün sayıları bu büyüklüklere göre seçilen bantlar."),
        "interpretation": interpretation,
    }


def _detect_alerts(cashflow: dict[str, Any]) -> list[dict[str, str]]:
    """Rule-based alerts — no LLM required."""
    alerts: list[dict[str, str]] = []

    if cashflow["net_change"] < 0:
        alerts.append({
            "level": "warning",
            "message": f"Net nakit akışı negatif: {_fmt(cashflow['net_change'], cashflow.get('currency'))}. Nakit dengesini izleyin.",
        })

    if cashflow["operating"] < 0:
        alerts.append({
            "level": "critical",
            "message": "Faaliyet nakit akışı negatif — işletme, faaliyetlerini kendi nakit akışıyla finanse edemiyor. Acil önlem gerekiyor.",
        })

    # Only complete months count, and only when consecutive: a month the data covers in part, or
    # a skipped month, is not a month of negative cash flow.
    series = [m for m in cashflow.get("monthly_series", []) if m.get("complete") is not False]
    neg_streak = 0
    previous: str | None = None
    for entry in series:
        if previous is not None and next_month(previous) != entry["month"]:
            neg_streak = 0
        previous = entry["month"]
        if entry["net"] < 0:
            neg_streak += 1
        else:
            neg_streak = 0
        if neg_streak >= 2:
            alerts.append({
                "level": "critical",
                "message": f"Art arda 2+ ay negatif nakit akışı tespit edildi ({entry['month']} dahil). Gider kontrolü yapılmalı.",
            })
            break

    return alerts


@narrative_guard
async def _generate_cashflow_narrative(
    cashflow: dict[str, Any],
    alerts: list[dict],
    settings,
    state: dict[str, Any] | None = None,
) -> str:
    """
    Generate structured CashFlow narrative with ContextBuilder.
    Falls back to template if LLM key is not configured.
    """
    from app.services.llm_structured import get_cashflow_narrative

    cashflow_with_alerts = dict(cashflow)
    cashflow_with_alerts["alerts"] = alerts

    # Attach context metadata via ContextBuilder
    if state is not None:
        from app.services.context_builder import get_context_builder
        ctx = get_context_builder(budget=3072)
        context_result = ctx.build_cashflow_context(
            state={**state, "cashflow": cashflow_with_alerts}
        )
        cashflow_with_alerts["_context_tokens"] = context_result.token_count
        cashflow_with_alerts["_context_truncated"] = context_result.truncated

    narrative = await get_cashflow_narrative(cashflow_with_alerts, settings)
    return narrative.to_text()


@trace_agent("cashflow_agent")
async def run_cashflow(state: CFOState, config: AgentRunConfig) -> SkillResult:
    """Cash Flow Skill. done_when: state['cashflow']['net_change'] is an integer."""
    # An invoice is not cash: the ledger gives this step its own rows, and a
    # company holding only invoices has no cash movement yet, which is an answer.
    ledger = state.get("ledger_view")
    transactions = ledger["cash"] if ledger is not None else state.get("transactions", [])
    if not transactions and ledger is None and not state.get("foreign_totals"):
        return SkillResult(ok=False, detail="No transactions for cash flow analysis.", halt=True)

    try:
        settings = get_settings()
        cashflow = _classify_cashflow(
            transactions, state.get("base_currency"), state.get("foreign_totals"), state.get("base_state"))
        # Which months the rows cover whole: a month a statement only starts or ends in is not
        # a month of cash movement (and a month nothing covers is missing, not zero).
        cashflow["monthly_series"] = annotate_series(
            cashflow["monthly_series"], transactions, extents_for(state)  # type: ignore[arg-type]
        )
        alerts = _detect_alerts(cashflow)
        # Rows read from an e-Defter journal are accrual income-statement lines:
        # a sale counts when invoiced, paid or not. Classified as cash they make
        # a "cash flow" that is really profit, so the result says which it is.
        if any(t.get("basis") == "tahakkuk" for t in transactions):
            cashflow["esas"] = "tahakkuk"
            alerts.insert(0, {
                "level": "warning",
                "message": ("Bu tablo e-Defter yevmiyesinin gelir/gider kayıtlarından (tahakkuk "
                            "esası) türetildi: tahsil edilmemiş satışları ve ödenmemiş giderleri "
                            "içerir, gerçek nakit hareketi değildir. Nakit için banka ekstresini yükleyin."),
            })
        if any(t.get("ledger_basis") == BOOK for t in transactions):
            cashflow["esas"] = "tahakkuk"
            alerts.insert(0, {
                "level": "warning",
                "message": ("Banka ekstresi olmayan aylarda bu tablo muhasebe kayıtlarından "
                            "türetildi: tahsil edilmemiş satışları ve ödenmemiş giderleri "
                            "içerebilir. Gerçek nakit için banka ekstresi yükleyin."),
            })
        # Nothing was computed: the sentence says so, a model is not asked to comment on zeros.
        narrative = cashflow["not_computed_reason"] if not cashflow["computed"] else await _generate_cashflow_narrative(
            cashflow, alerts, settings, state=state)

        cashflow["alerts"] = alerts
        cashflow["narrative"] = narrative

        # Alerts are findings about the company, shown with their basis; none of them holds
        # the run (a hold asks a person about THIS upload) and bad news is not doubt.
        confidence = 0.90

        # S3-3: Attach cashflow evidence
        try:
            from app.services.evidence_builder import get_evidence_builder
            cashflow = get_evidence_builder().attach_cashflow_evidence(cashflow, transactions)
        except Exception as ev_exc:
            # The figures stand without their evidence chain, and say so (it was a DEBUG line nobody read).
            degraded.soft_fail("cashflow.evidence", ev_exc, propagate_programming=False)
            cashflow["evidence_unavailable"] = True

        return SkillResult(
            ok=True,
            patch={"cashflow": cashflow},
            confidence=confidence,
            needs_review=False,
            detail=(
                f"Cash flow: operating={_fmt(cashflow['operating'], cashflow.get('currency'))}, "
                f"net={_fmt(cashflow['net_change'], cashflow.get('currency'))}, "
                f"alerts={len(alerts)}"
            ),
        )
    except Exception:
        logger.exception("Cash flow agent failed for job=%s", state.get("job_id"))
        return SkillResult(ok=False, detail=step_failed_message("Nakit akışı"), halt=True)
