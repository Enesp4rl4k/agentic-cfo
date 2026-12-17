"""One question for a statement file whose rows have no currency of their own: "Bu dosyadaki 27 satır TRY mi?".

A sheet with no currency column holds every row for its currency (`currency_unknown`, or `currency_unreadable` with
"satırlar: TRY" when the sheet itself mentions a currency somewhere: `ingest.hold.resolve_currency`). Asking row by row
is 27 identical questions; confirming the company currency used to promise to release them and did not, because the
rows carried another reason code. The file is asked once, here:

* the question exists for a run whose waiting rows are held for the currency alone (rows with another open question keep
  that question; they get the currency now and keep waiting);
* the sheet's own mention decides what may be answered: one currency mentioned -> that one is offered, and no other
  can be chosen against the sheet; none mentioned -> the confirmed company currency is offered when there is one and the
  person picks otherwise; TWO OR MORE mentioned -> no one-click answer exists, the rows stay for row by row;
* the answer is one transaction: every row's currency is a recorded decision of that person (`HELD_ROW_RESOLUTION`,
  note "dosya para birimi: TRY", `decided_by` = the person), the rows are released together and a run that waited for
  nothing else completes (`held_rows.resolve_uncommitted`).

It does not confirm the company currency: that is its own decision (`base_currency`).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob
from app.services import held_rows
from app.services.ingest.currencies import is_currency_code
from app.services.ingest.hold import CURRENCY_UNKNOWN, CURRENCY_UNREADABLE, row_reasons
from app.services.ledger_base import confirmed_base_of

SHEET_PREFIX = "satırlar:"


class AnswerError(ValueError):
    """The answer cannot be applied; nothing was written."""


def sheet_mentions(payload: dict[str, Any]) -> set[str] | None:
    """The currencies the row's sheet writes elsewhere ("satırlar: TRY/USD"), an empty set when it writes none, None when the
    row is held for a currency question this file question does not answer (another reading of the currency)."""
    reasons = payload.get("hold_reasons") or []
    if CURRENCY_UNREADABLE in reasons:
        raw = str(payload.get("currency_unreadable") or "")
        if not raw.startswith(SHEET_PREFIX):
            return None
        return {c for c in raw[len(SHEET_PREFIX):].strip().split("/") if c}
    return set() if CURRENCY_UNKNOWN in reasons else None


def _eligible(rows: list[Any]) -> list[tuple[Any, set[str]]]:
    return [(r, m) for r in rows if (m := sheet_mentions(r.payload)) is not None]


async def list_questions(db: AsyncSession, org_id: str) -> list[dict[str, Any]]:
    """One entry per waiting file whose rows wait for their currency."""
    by_job: dict[str, list[Any]] = {}
    for row in await held_rows.pending_rows(db, org_id):
        by_job.setdefault(row.job_id, []).append(row)
    base = await confirmed_base_of(db, org_id)
    out: list[dict[str, Any]] = []
    for job_id, rows in by_job.items():
        eligible = _eligible(rows)
        if not eligible:
            continue
        mentioned = sorted({c for _, m in eligible for c in m})
        job = await db.get(AnalysisJob, job_id)
        out.append({
            "job_id": job_id,
            "filename": job.filename if job is not None else None,
            "rows": len(eligible),
            "mentioned": mentioned,
            "answerable": len(mentioned) <= 1,
            "suggested": mentioned[0] if len(mentioned) == 1 else base,
            "fixed": len(mentioned) == 1,   # the sheet names it: no other currency may be chosen
        })
    return out


async def answer_file(db: AsyncSession, org_id: str, user_id: str, job_id: str, currency: str) -> dict[str, Any]:
    """Apply one currency to every row of the file waiting for it. One transaction; commits."""
    code = currency.strip().upper()
    if not is_currency_code(code):
        raise AnswerError("Para birimi geçerli üç harfli bir kod olmalıdır.")
    eligible = _eligible(await held_rows.pending_rows(db, org_id, job_id=job_id))
    if not eligible:
        raise held_rows.UnknownRows(job_id)
    mentioned = {c for _, m in eligible for c in m}
    if len(mentioned) > 1:
        raise AnswerError(
            f"Bu dosya birden çok para birimi anıyor ({', '.join(sorted(mentioned))}); tek cevap verilemez. "
            "Satırları tek tek düzeltin."
        )
    if mentioned and mentioned != {code}:
        raise AnswerError(f"Dosyada {next(iter(mentioned))} anılıyor; satırlar başka bir para birimiyle kabul edilemez.")
    note = f"dosya para birimi: {code}"
    release: list[str] = []
    fixes: dict[str, dict[str, Any]] = {}
    waiting: dict[str, dict[str, Any]] = {}
    for row, _ in eligible:
        fix = {"currency": code}
        after = held_rows.apply_corrections(row.payload, fix)
        if row_reasons(after):
            waiting[row.id] = after       # another question is still open: it keeps waiting, with the currency filled
        else:
            release.append(row.id)
            fixes[row.id] = fix
    await held_rows.update_waiting(db, org_id, user_id, waiting, note)
    result, jobs = await held_rows.resolve_uncommitted(
        db, org_id, user_id=user_id, release=True, ids=release, corrections=fixes, note=note,
    ) if release else ({"resolved": 0, "blocked": [], "already_resolved": 0, "balance_proof": []}, set())
    await db.commit()
    result["still_waiting"] = await held_rows.pending_count(db, org_id)
    result["still_waiting_in_file"] = await held_rows.pending_count(db, org_id, job_id)
    result["ledger"] = await held_rows.append_released(db, jobs)
    return result
