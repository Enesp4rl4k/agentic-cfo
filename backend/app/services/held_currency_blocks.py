"""One currency per account block for a text PDF whose rows were held as "birden çok hesap" (`ingest.metin_cok_hesap`).

Such a file holds every row that names no currency (`sheet_conflict` + `currency_unreadable`, "birden çok hesap"). Choosing
row by row is dozens of identical questions, so the person chooses once per BLOCK, the account blocks the file's own evidence
cut (`ingest.metin_blok_kimligi`: titles, a mid-file opening balance), or once for the WHOLE FILE when no blocks can be told
apart (said plainly: every row gets the same currency).

The rules this module keeps:

* the system proposes, the person decides: nothing is applied until `answer_group` is called with a currency the person chose;
  no currency is suggested or defaulted, and an unanswered group changes no row;
* the chain check comes first: the rows of the chosen group are read as one account's balance chain (`bank_balance.assess`, the
  check the ingest and the other answers use). A chain that does not hold, rows that lack a direction, an amount or a date, or a
  question other than the currency still open on a row: the group stays held, nothing is written, and the reason is plain;
* a group is its own account: groups are answered one by one, each with its own chain, and are never added together;
* every row is a recorded decision of that person (`HELD_ROW_RESOLUTION`, note "toplu para birimi: ..."), the rows are released
  together in one transaction, and the answer is taken back like a single row's: `undo` withdraws each of those decisions
  (`answer_undo.undo_row_answer`), all or none.

It does not confirm the company currency: that is its own decision (`base_currency`).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dates import parse_transaction_date
from app.models.analysis_job import AnalysisJob
from app.models.decision import Decision, DecisionKind
from app.services import answer_undo, held_rows
from app.services.bank_balance import assess
from app.services.ingest.currencies import is_currency_code
from app.services.ingest.hold import CURRENCY_UNREADABLE, SHEET_CONFLICT, row_reasons
from app.services.ingest.metin_cok_hesap import KOD

NOTE = "toplu para birimi"
_ASKED = {CURRENCY_UNREADABLE, SHEET_CONFLICT}


class AnswerError(ValueError):
    """The answer cannot be applied; nothing was written. The message is for the person."""


def _mine(payload: dict[str, Any]) -> bool:
    """A row held because the file shows several accounts and names no currency for it."""
    return CURRENCY_UNREADABLE in (payload.get("hold_reasons") or []) and payload.get("currency_unreadable") == KOD


def _no(payload: dict[str, Any]) -> int:
    block = payload.get("hesap_blogu")
    return int(block["no"]) if isinstance(block, dict) and isinstance(block.get("no"), int) else 0


def _complete(p: dict[str, Any]) -> bool:
    amount = p.get("amount_cents")
    return (
        p.get("type") in ("income", "expense") and isinstance(amount, int) and not isinstance(amount, bool)
        and bool(p.get("transaction_date")) and not parse_transaction_date(p["transaction_date"])[1]
    )


def check_chain(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """Does the group hold together as ONE account's balance chain? {"state": "ok" | "unchecked" | "broken", "reason": plain Turkish}.

    "unchecked": the file prints no balance for these rows, so there is no chain to contradict; it is said so, never "ok"."""
    other = sum(1 for p in payloads if set(row_reasons(p)) - _ASKED)
    if other:
        return {"state": "broken", "reason": (
            f"Bu bölümde para biriminden başka bir sorusu olan {other} satır var (yön, tutar, tarih ya da bakiye). "
            "Önce onları aşağıda tek tek yanıtlayın."
        )}
    if lacking := sum(1 for p in payloads if not _complete(p)):
        return {"state": "broken", "reason": f"{lacking} satırın yönü, tutarı ya da tarihi belli değil; bakiyeler kontrol edilemiyor."}
    if not any(p.get("balance_cents") is not None for p in payloads):
        return {"state": "unchecked", "reason": "Bu satırlarda bakiye yazmıyor; bakiyelerle doğrulanamadı."}
    ordered = sorted(payloads, key=lambda p: int(p.get("file_pos") or 0))
    proof = assess([{**p, "currency": None} for p in ordered], None, recheck=True)
    if proof.get("single_row"):
        return {"state": "unchecked", "reason": "Bölümde tek satır var; bakiyelerle doğrulanamadı."}
    if proof["state"] in ("verified", "weak"):
        return {"state": "ok", "reason": None}
    detail = f" ({proof['reason']})" if proof.get("reason") else ""
    return {"state": "broken", "reason": (
        f"Bu bölümdeki bakiyeler birbirini tutmuyor; satırlar tek bir hesaba ait görünmüyor{detail}. "
        "Para birimi seçilmedi, satırlar bekliyor."
    )}


def _groups(rows: list[Any]) -> dict[int, list[Any]]:
    out: dict[int, list[Any]] = {}
    for r in rows:
        if _mine(r.payload):
            out.setdefault(_no(r.payload), []).append(r)
    return dict(sorted(out.items()))


def _describe(no: int, rows: list[Any]) -> dict[str, Any]:
    dates = sorted(str(r.payload.get("transaction_date") or "")[:10] for r in rows if r.payload.get("transaction_date"))
    names = [str((r.payload.get("hesap_blogu") or {}).get("ad") or "") for r in rows]
    ordered = sorted(rows, key=lambda r: int(r.payload.get("file_pos") or 0))
    return {
        "no": no,
        "title": next((n for n in names if n), None),
        "rows": len(rows),
        "first_date": dates[0] if dates else None,
        "last_date": dates[-1] if dates else None,
        "samples": [str(r.payload.get("description") or "")[:80] for r in ordered[:3]],
        "chain": check_chain([r.payload for r in rows]),
    }


async def list_questions(db: AsyncSession, org_id: str) -> list[dict[str, Any]]:
    """One entry per waiting file with such rows; `whole_file`: no blocks could be told apart (one group, number 0)."""
    by_job: dict[str, list[Any]] = {}
    for row in await held_rows.pending_rows(db, org_id):
        by_job.setdefault(row.job_id, []).append(row)
    out: list[dict[str, Any]] = []
    for job_id, rows in by_job.items():
        groups = _groups(rows)
        if not groups:
            continue
        job = await db.get(AnalysisJob, job_id)
        out.append({
            "job_id": job_id,
            "filename": job.filename if job is not None else None,
            "whole_file": set(groups) == {0},
            "groups": [_describe(no, g) for no, g in groups.items()],
        })
    return out


async def answer_group(db: AsyncSession, org_id: str, user_id: str, job_id: str, group_no: int, currency: str) -> dict[str, Any]:
    """Apply one currency the person chose to every row of one group. One transaction; commits. Raises `AnswerError` / `UnknownRows`."""
    code = currency.strip().upper()
    if not is_currency_code(code):
        raise AnswerError("Para birimi geçerli üç harfli bir kod olmalıdır.")
    pending = await held_rows.pending_rows(db, org_id, job_id=job_id)
    rows = _groups(pending).get(group_no)
    if not rows:
        raise held_rows.UnknownRows(job_id)
    chain = check_chain([r.payload for r in rows])
    if chain["state"] == "broken":
        raise AnswerError(str(chain["reason"]))
    note = f"{NOTE}: {code} (" + ("dosyanın tamamı" if group_no == 0 else f"{group_no}. bölüm") + ")"
    fixes: dict[str, dict[str, Any]] = {}
    staged: dict[str, dict[str, Any]] = {}
    for row in rows:
        fixes[row.id] = {"currency": code}
        after = dict(row.payload)
        after.pop(SHEET_CONFLICT, None)     # the person said which currency; the "several accounts" doubt is what they answered
        after["hold_reasons"] = [r for r in after.get("hold_reasons", []) if r != SHEET_CONFLICT]
        staged[row.id] = after
    result, jobs = await held_rows.resolve_uncommitted(
        db, org_id, user_id=user_id, release=True, ids=list(fixes), corrections=fixes, staged=staged, note=note,
    )
    if result["resolved"] != len(rows) or result["blocked"]:
        await db.rollback()
        raise AnswerError("Satırların hepsi kabul edilemedi; hiçbir satır değişmedi. Satırları tek tek yanıtlayın.")
    ids = (await db.execute(
        select(Decision.id).where(
            Decision.org_id == org_id, Decision.kind == DecisionKind.HELD_ROW_RESOLUTION.value,
            Decision.target_id.in_(list(fixes)), Decision.reason == note, Decision.outcome.in_(answer_undo.ROW_OUTCOMES),
        ).order_by(Decision.decided_at, Decision.id)
    )).scalars().all()
    await db.commit()
    result["decision_ids"] = list(ids)
    result["currency"] = code
    result["chain"] = chain
    result["still_waiting"] = await held_rows.pending_count(db, org_id)
    result["still_waiting_in_file"] = await held_rows.pending_count(db, org_id, job_id)
    result["ledger"] = await held_rows.append_released(db, jobs)
    # Said plainly to the person: the rows are released, but the figures move only when the ledger took the file in (a run
    # completes when its LAST waiting row is answered, exactly as for rows answered one by one; `held_run`).
    result["figures_updated"] = job_id in result["ledger"]
    return result


async def undo(db: AsyncSession, org_id: str, user_id: str, decision_ids: list[str]) -> dict[str, Any]:
    """Take a group answer back: every row's answer is withdrawn, or none is. Commits."""
    for did in decision_ids:
        found = await db.get(Decision, did)
        if found is None or str(found.org_id) != org_id or not str(found.reason or "").startswith(NOTE):
            raise AnswerError("Geri alınacak bir toplu para birimi yanıtı bulunamadı.")
    try:
        for did in decision_ids:
            await answer_undo.undo_row_answer(db, org_id, user_id, did)
    except answer_undo.UndoRefused as exc:
        await db.rollback()
        raise AnswerError(str(exc)) from exc
    await db.commit()
    return {"undone": len(decision_ids)}
