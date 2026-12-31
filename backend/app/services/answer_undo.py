"""Take a person's row answer back: the question waits again and every figure is what it was before the answer.

Two answers can be taken back here, the same way an account answer can (`account_identity.undo`):

- a held row's answer (`held_rows.resolve_uncommitted`): released, released with a correction (the direction among them),
  or rejected. The row keeps what it was before the answer and the `Transaction` the answer wrote
  (`held_rows.UNANSWERED`, `TRANSACTION_KEY`), so undo deletes that transaction and what the ledger wrote for it, puts the
  row back as it was and reads the statement's balance chain again (`balance_reverify`, a function of the rows alone);
- the answer to "is this row the same as another upload's?" (`duplicate_resolution.settle_resolution`): the row goes back
  to `possible_duplicate`, out of the totals, and the open item the answer wrote (keep) is removed again.

Nothing is guessed: an answer that cannot be taken back exactly is REFUSED with the reason (`UndoRefused`), and nothing is
written. The decision history keeps both: the answer is superseded by a `withdrawn` decision, never deleted. No commit.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.invoice_identity import open_item_key
from app.models.analysis_job import AnalysisJob
from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import DecidedVia, Decision, DecisionKind
from app.models.held_transaction import PENDING, REJECTED, RELEASED, HeldTransaction
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.transaction import Transaction
from app.services.decisions import list_decisions, record_decision
from app.services.held_rows import TRANSACTION_KEY, UNANSWERED

ROW_OUTCOMES = ("released", "corrected_released", "rejected")
DUPLICATE_OUTCOMES = ("kept_separate", "same_document")


class UndoRefused(ValueError):
    """The answer cannot be taken back (exactly); nothing was written."""


async def _standing(db: AsyncSession, org_id: str, kind: DecisionKind, decision_id: str, outcomes: tuple[str, ...]) -> Decision:
    rows, _ = await list_decisions(db, org_id, kind=kind.value, current_only=True, limit=500)
    found = next((d for d in rows if d.id == decision_id and d.outcome in outcomes), None)
    if found is None:
        raise UndoRefused("Geri alınacak bir yanıt bulunamadı (başka bir şirkete ait ya da zaten geri alınmış).")
    return found


async def _withdraw(db: AsyncSession, org_id: str, user_id: str, d: Decision, target_type: str) -> None:
    await record_decision(
        db, org_id=org_id, kind=DecisionKind(d.kind), target_type=target_type, target_id=d.target_id,
        outcome="withdrawn", decided_via=DecidedVia.HUMAN, decided_by=user_id, reason="yanıt geri alındı",
        evidence_refs=list(d.evidence_refs or []), before={"answer": d.outcome}, after=None, supersedes_id=d.id,
    )


async def _rows_released_the_run(db: AsyncSession, org_id: str, job_id: str) -> bool:
    return (await db.execute(
        select(Decision.id).where(
            Decision.org_id == org_id, Decision.kind == DecisionKind.HELD_RUN_RELEASE.value,
            Decision.target_id == job_id, Decision.reason == "rows_released",
        ).limit(1)
    )).first() is not None


async def _take_from_ledger(db: AsyncSession, org_id: str, job_id: str, tx: Transaction) -> None:
    """Delete what the ledger wrote for the transaction (its row and its open item); refuse when money is tied to it."""
    from app.services.ledger import SOURCE_FINGERPRINT, record_ids
    from app.services.ledger_documents import job_transactions, load_aliases

    usable, _ = record_ids(org_id, await job_transactions(db, job_id), await load_aliases(db, org_id))
    for record_id, mine in usable:
        if mine.id != tx.id:
            continue
        row = (await db.execute(select(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.source_type == SOURCE_FINGERPRINT,
            CanonicalTransaction.source_record_id == record_id,
        ))).scalar_one_or_none()
        if row is None or row.source_job_id != job_id:
            continue  # another upload's row stands for this money: the answer wrote none of its own
        item = (await db.execute(select(OpenItem).where(
            OpenItem.org_id == org_id, OpenItem.document_id == open_item_key(record_id), OpenItem.source_job_id == job_id,
        ))).scalar_one_or_none()
        tied = (await db.execute(select(OpenItemMatch.id).where(
            (OpenItemMatch.ledger_row_id == row.id) | (OpenItemMatch.open_item_id == (item.id if item else "-")),
        ).limit(1))).first()
        decided = (await db.execute(select(Decision.id).where(
            Decision.org_id == org_id, Decision.kind == DecisionKind.DUPLICATE_RESOLUTION.value, Decision.target_id == row.id,
        ).limit(1))).first()
        decided = decided or await _group_decided(db, org_id, str(row.id))
        if tied or (item is not None and item.paid_cents) or decided:
            raise UndoRefused("Bu satıra bağlı bir banka eşleşmesi ya da başka bir karar var; önce onu geri alın.")
        if item is not None:
            await db.execute(delete(OpenItem).where(OpenItem.id == item.id))
        await db.execute(delete(CanonicalTransaction).where(CanonicalTransaction.id == row.id))


async def _reset_upload_counts(db: AsyncSession, job_id: str) -> None:
    """"What did this upload add?" (the job's `ledger` record, rewritten by every append) says what the ledger holds of it now:
    the rows it wrote that count, and those that wait as possible duplicates. The record is a description of the upload,
    not a figure of any total."""
    from sqlalchemy import func

    job = await db.get(AnalysisJob, job_id)
    meta = dict(job.result_metadata or {}) if job is not None else {}
    if job is None or not isinstance(meta.get("ledger"), dict):
        return
    mine = dict((await db.execute(
        select(CanonicalTransaction.ledger_status, func.count()).where(CanonicalTransaction.source_job_id == job_id)
        .group_by(CanonicalTransaction.ledger_status)
    )).all())
    meta["ledger"] = {**meta["ledger"], "new": int(mine.get("active", 0)), "already": 0, "possible_duplicate": int(mine.get("possible_duplicate", 0))}
    job.result_metadata = meta


async def undo_row_answer(db: AsyncSession, org_id: str, user_id: str, decision_id: str) -> dict[str, Any]:
    """Put a held row's answer back to the question. No commit. Raises `UndoRefused`."""
    d = await _standing(db, org_id, DecisionKind.HELD_ROW_RESOLUTION, decision_id, ROW_OUTCOMES)
    row = await db.get(HeldTransaction, d.target_id)
    rejected = d.outcome == "rejected"
    if row is None or row.org_id != org_id or row.status != (REJECTED if rejected else RELEASED):
        raise UndoRefused("Bu satır artık bu yanıtın durumunda değil; geri alınamaz.")
    original = row.payload.get(UNANSWERED)
    if not isinstance(original, dict):
        raise UndoRefused("Bu yanıt eski bir sürümde kaydedildi; satırın önceki hali yok, geri alınamaz.")
    if not rejected:
        from app.services.held_direction_flip import MARK

        if row.payload.get(MARK):
            raise UndoRefused("Bu satır dosyanın yön yanıtıyla serbest kaldı; dosyanın yanıtını değiştirin.")
        if await _rows_released_the_run(db, org_id, row.job_id):
            raise UndoRefused("Bu yanıt, dosyanın tamamlanmasını sağladı; dosyanın tamamını reddedebilirsiniz.")
        tx = await db.get(Transaction, row.payload.get(TRANSACTION_KEY) or "")
        if tx is None or tx.job_id != row.job_id:
            raise UndoRefused("Bu yanıtın yazdığı kayıt bulunamadı; geri alınamaz.")
        await _take_from_ledger(db, org_id, row.job_id, tx)
        await db.delete(tx)
        await db.flush()
    if not rejected:
        await _reset_upload_counts(db, row.job_id)
    row.status, row.payload, row.resolved_at, row.resolved_by = PENDING, dict(original), None, None
    await db.flush()
    if (upload := await db.get(AnalysisJob, row.job_id)) is not None and "ledger" in (upload.result_metadata or {}):
        from app.services.eski_okuma import uygula

        # A row an earlier upload had booked counts again only while the answer stands.
        if changed := await uygula(db, upload):
            meta = dict(upload.result_metadata or {})
            upload.result_metadata = {**meta, "ledger": {**meta["ledger"], **changed}}
    await _withdraw(db, org_id, user_id, d, "held_transaction")
    from app.services.balance_reverify import reverify

    job = await db.get(AnalysisJob, row.job_id)
    proof = await reverify(db, org_id, {row.job_id: [d.id]}) if job is not None else []
    return {"withdrawn": 1, "kind": "held_row", "balance_proof": proof}


async def _group_decided(db: AsyncSession, org_id: str, row_id: str) -> bool:
    """A standing one-answer-for-many-rows decision (`duplicate_resolution.settle_group`) names this row."""
    rows, _ = await list_decisions(db, org_id, kind=DecisionKind.DUPLICATE_RESOLUTION.value, current_only=True, limit=500)
    return any(row_id in ((d.after or {}).get("batch") or {}) for d in rows)


async def _put_row_back(db: AsyncSession, user_id: str, row_id: str, org_id: str, *, keep: bool, effect: Any) -> None:
    """One row of a "same row as another upload?" answer goes back to the question. Raises `UndoRefused`."""
    from app.services.ledger_documents import (
        ACTIVE,
        EXCLUDED,
        POSSIBLE_DUPLICATE,
        MatchedMoney,
        drop_open_item,
    )

    row = await db.get(CanonicalTransaction, row_id)
    if row is None or str(row.org_id) != org_id or row.ledger_status != (ACTIVE if keep else EXCLUDED):
        raise UndoRefused("Bu kayıt artık bu yanıtın durumunda değil; geri alınamaz.")
    if keep:
        if effect == "opened":
            try:
                await drop_open_item(db, row, user_id)
            except MatchedMoney as exc:
                raise UndoRefused("Bu belgeye onaylı bir banka eşleşmesi bağlı; önce eşleşmeyi geri alın.") from exc
        elif effect != "unchanged":
            raise UndoRefused("Bu yanıtın açık kalem etkisi kayıtlı değil; geri alınamaz.")
    elif effect != "unchanged":
        raise UndoRefused("Bu yanıt bir açık kalemi kaldırmıştı; geri alınamaz.")
    row.ledger_status = POSSIBLE_DUPLICATE


async def undo_duplicate_answer(db: AsyncSession, org_id: str, user_id: str, decision_id: str) -> dict[str, Any]:
    """Put a "same row as another upload?" answer back to the question. No commit. Raises `UndoRefused`.

    An answer given for several rows at once (`duplicate_resolution.settle_group`) is ONE decision and goes back as one:
    every row or none (a refusal on any row writes nothing: the caller rolls the transaction back), then ONE `withdrawn`
    decision, so no half state is ever visible."""
    d = await _standing(db, org_id, DecisionKind.DUPLICATE_RESOLUTION, decision_id, DUPLICATE_OUTCOMES)
    keep = d.outcome == "kept_separate"
    batch = (d.after or {}).get("batch")
    if isinstance(batch, dict) and batch:
        for row_id, effect in batch.items():
            await _put_row_back(db, user_id, str(row_id), org_id, keep=keep, effect=effect)
        await db.flush()
        await _withdraw(db, org_id, user_id, d, "ledger_rows")
        return {"withdrawn": 1, "kind": "duplicate", "rows": len(batch)}
    await _put_row_back(db, user_id, d.target_id, org_id, keep=keep, effect=(d.after or {}).get("open_item"))
    await db.flush()
    await _withdraw(db, org_id, user_id, d, "ledger_row")
    return {"withdrawn": 1, "kind": "duplicate"}
