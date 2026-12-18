"""The figures of a run whose every row waited for a person, computed once the answers have booked the rows.

Lives beside `post_completion` (above the services: it may run the pipeline); `services/review_continuation` calls it
the way it calls `continue_after_completion`.
"""
from __future__ import annotations

from typing import Any


def _as_pipeline_row(tx: Any) -> dict[str, Any]:
    """A booked row of the job in the shape the pipeline's own ingestion produces (see `company_view._as_transaction`)."""
    return {
        "amount_cents": tx.amount_kurus, "currency": tx.currency, "type": tx.type, "category": tx.category,
        "account_code": tx.account_code, "description": tx.description, "vendor": tx.vendor,
        "transaction_date": tx.transaction_date.date().isoformat(),
    }


async def figures_from_released_rows(db: Any, job: Any) -> dict[str, Any]:
    """The run's own figures, computed from the rows the person's answers booked, and saved as its report.

    The pipeline runs over the job's rows as a ledger view does (`post_completion._analyse_ledger`), so the P&L, the
    cash flow and the forecast are the same code over the same kind of rows, with the answers applied; nothing is read
    from the file again (the file's rows would be held again: a sign answer is remembered only for the same account).
    When the run books no money row (an open-item list), nothing is computed and the run says so as before."""
    import uuid

    from app.agents import orchestrator
    from app.core.currency_totals import foreign_summaries, split_by_currency
    from app.models.report import Report, ReportFormat, ReportType
    from app.services.bank_accounts import proven_balance, proven_statements
    from app.services.ledger_base import effective_base_of
    from app.services.ledger_documents import CASH, DOCUMENT, basis_of, job_transactions

    org_id = str(job.org_id)
    booked = [t for t in await job_transactions(db, job.id) if basis_of(t) != DOCUMENT]
    if not booked:
        return {"ok": True, "neden": "paraya dönüşen satır yok"}
    effective = await effective_base_of(db, org_id)
    base = effective.run_currency
    profit_all = [_as_pipeline_row(t) for t in booked]
    cash_all = [_as_pipeline_row(t) for t in booked if basis_of(t) == CASH]
    profit, _ = split_by_currency(profit_all, base)
    cash, _ = split_by_currency(cash_all, base)
    result = await orchestrator.run_cfo_pipeline(
        job_id=str(uuid.uuid4()),      # its own id: it must not resume this job's checkpoint
        file_path="", file_type="ledger", org_id=org_id,
        ledger_view={"profit": profit, "cash": cash, "base_currency": base,
                     "foreign": foreign_summaries(profit_all, cash_all, base), "base_state": effective.state, "parts": None},
        opening_cash=await proven_balance(db, org_id),
        statement_extents=await proven_statements(db, org_id),
    )
    dashboard = result.get("dashboard_json")
    if not dashboard:
        return {"ok": True, "neden": "rakamlar hesaplanamadı"}
    db.add(Report(job_id=job.id, report_type=ReportType.FULL, report_format=ReportFormat.JSON, data=dashboard))
    await db.commit()
    return {"ok": True, "neden": "rakamlar yanıtlarla hesaplandı"}
