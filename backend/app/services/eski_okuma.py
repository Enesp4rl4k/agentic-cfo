"""The same document read again: a line an earlier reading booked as money, and this reading asks about, leaves the totals.

An older reader booked "Devir Bakiyesi 100.000,00" as income. Uploaded again, today's reader holds that line ("carried
balance or a real movement?"), but the ledger row the first upload wrote stood on: the held list asked whether the line
counts while every figure already counted it. So when a completed reading holds a line as a possible carried balance or total,
the ledger row an earlier reading of the SAME document wrote for that very line is set aside: `excluded`, as a row a person calls
a repeat. Nothing is deleted, and each step is a recorded decision of the system with the row before and after.

  the person says "a real movement"  -> the row counts again (`RESTORED`); no second row is written
  the person says it is not one      -> it stays out
  the answer is taken back           -> it waits outside the totals again (`answer_undo`)

The row is left as it is, and counted in `eski_okuma_kalan` so that the screen says so, when changing it would undo something
settled: its month is closed, a bank match rests on it, or a person has already decided that it counts.

"The same document": every row the earlier upload wrote is in this file too, or the two files are the same bytes. The line itself
is matched by the ledger's own identity (`ledger.record_ids`: account, day, amount, direction, words). No commit.
"""
from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise
from app.models.analysis_job import AnalysisJob
from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import DecidedVia, Decision, DecisionKind
from app.models.held_transaction import RELEASED, HeldTransaction
from app.models.open_item_match import OpenItemMatch
from app.models.transaction import Transaction
from app.services.decisions import list_decisions, record_decision
from app.services.ingest.hold import SUMMARY_SUSPECT

SET_ASIDE, RESTORED = "set_aside", "restored"
AYRILAN, KALAN = "eski_okuma_ayrilan", "eski_okuma_kalan"      # keys of the job's `ledger` record; absent when zero


def _supheli(row: HeldTransaction) -> bool:
    return any(r == SUMMARY_SUSPECT or str(r).startswith("opening_or_") for r in row.payload.get("hold_reasons") or [])


def _yazilabilir(p: dict[str, Any]) -> bool:
    return bool(p.get("type") in ("income", "expense") and p.get("amount_cents") and p.get("transaction_date"))


def _ozet(row: CanonicalTransaction, status: str) -> dict[str, Any]:
    return {"ledger_status": status, "amount_cents": row.amount_cents, "currency": row.currency, "type": row.direction,
            "transaction_date": row.transaction_date.date().isoformat()}


def _dosya_ozeti(path: str | None) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest() if path else None
    except OSError:      # the upload is no longer stored
        return None


async def _ayni_belge(db: AsyncSession, job: AnalysisJob, eski_id: str | None, bu_dosya: set[str]) -> bool:
    if eski_id == job.id:
        return True         # a rerun of this very upload
    if not eski_id:
        return False
    yazdigi = set((await db.execute(
        select(CanonicalTransaction.source_record_id).where(
            CanonicalTransaction.org_id == job.org_id, CanonicalTransaction.source_job_id == eski_id)
    )).scalars())
    if yazdigi <= bu_dosya:
        return True
    eski = await db.get(AnalysisJob, eski_id)
    if eski is None or eski.org_id != job.org_id:
        return False
    bu, onceki = await asyncio.gather(*(asyncio.to_thread(_dosya_ozeti, p) for p in (job.file_path, eski.file_path)))
    return bu is not None and bu == onceki


async def _kesinlesmis(db: AsyncSession, row: CanonicalTransaction) -> bool:
    """Whether something already settled rests on the row counting: a closed month, a confirmed match, a person's decision."""
    from app.services.donem_kilidi import kilitli_donemler
    from app.services.ledger import month_of

    if month_of(row.transaction_date) in await kilitli_donemler(db, str(row.org_id)):
        return True
    if (await db.execute(select(OpenItemMatch.id).where(
        OpenItemMatch.ledger_row_id == row.id, OpenItemMatch.status == "confirmed").limit(1))).first():
        return True
    kararlar, _ = await list_decisions(
        db, str(row.org_id), kind=DecisionKind.DUPLICATE_RESOLUTION.value, current_only=True, limit=500)
    return any(d.outcome == "kept_separate" and (d.target_id == row.id or row.id in ((d.after or {}).get("batch") or {})) for d in kararlar)


async def _son_karar(db: AsyncSession, row: CanonicalTransaction) -> Decision | None:
    """This module's standing decision about the row; None when it never touched it (a row something else excluded)."""
    kararlar, _ = await list_decisions(
        db, str(row.org_id), kind=DecisionKind.EARLIER_READING.value, target_type="ledger_row", target_id=str(row.id),
        current_only=True, limit=1)
    return kararlar[0] if kararlar else None


async def _acik_aya_yaz(db: AsyncSession, row: CanonicalTransaction) -> None:
    """A row that counts again after its month was closed goes where late money goes: the first open month (`ledger.append_job`)."""
    from app.services.donem_kilidi import ilk_acik_donem, kilitli_donemler
    from app.services.ledger import month_of

    kilitli, ay = await kilitli_donemler(db, str(row.org_id)), month_of(row.transaction_date)
    if ay in kilitli:
        hedef = ilk_acik_donem(ay, kilitli)
        row.asil_tarih, row.asil_donem = row.transaction_date, ay
        row.transaction_date = datetime(int(hedef[:4]), int(hedef[5:7]), 1, tzinfo=UTC)


async def uygula(db: AsyncSession, job: AnalysisJob) -> dict[str, int]:
    """Bring the rows earlier readings wrote into line with what this reading holds, and with the answers given since."""
    from app.services.ingest.persist import build_transaction
    from app.services.ledger import SOURCE_FINGERPRINT, record_ids
    from app.services.ledger_documents import (
        ACTIVE,
        EXCLUDED,
        existing_rows,
        job_transactions,
        load_aliases,
    )

    held = [h for h in (await db.execute(
        select(HeldTransaction).where(HeldTransaction.org_id == job.org_id, HeldTransaction.job_id == job.id)
        .order_by(HeldTransaction.created_at, HeldTransaction.id).execution_options(populate_existing=True)
    )).scalars() if _supheli(h)]
    if not held:
        return {}
    from app.services.account_scope import scope_of_meta, stamp
    from app.services.held_rows import TRANSACTION_KEY

    kabul = await job_transactions(db, job.id)
    bekleyen: dict[int, HeldTransaction] = {}
    aday: list[Transaction] = []
    for h in held:
        if h.status != RELEASED and _yazilabilir(h.payload):
            tx = build_transaction(job.id, {**h.payload, "currency": h.payload.get("currency") or ""})
            bekleyen[id(tx)] = h
            aday.append(tx)
    kimlikler, _ = record_ids(
        str(job.org_id), [*kabul, *stamp(aday, scope_of_meta(job.result_metadata))], await load_aliases(db, str(job.org_id)))
    serbest = {str(h.payload.get(TRANSACTION_KEY)): h for h in held if h.status == RELEASED}
    ilgili = {rid: (tx, sahibi) for rid, tx in kimlikler if (sahibi := bekleyen.get(id(tx)) or serbest.get(str(tx.id))) is not None}
    satirlar = await existing_rows(db, str(job.org_id), list(ilgili))
    bu_dosya = {rid for rid, _ in kimlikler}
    ayrilan = kalan = 0
    for rid, row in satirlar.items():
        tx, h = ilgili[rid]
        if row.source_type != SOURCE_FINGERPRINT:
            continue
        ref = [{"type": "held_transaction", "id": str(h.id)}, {"type": "analysis_job", "id": str(job.id)}]
        if row.source_job_id and row.source_job_id != job.id:
            ref.append({"type": "analysis_job", "id": str(row.source_job_id)})
        if h.status == RELEASED:
            if row.ledger_status == EXCLUDED and (son := await _son_karar(db, row)) is not None and son.outcome == SET_ASIDE:
                once = _ozet(row, EXCLUDED)
                row.ledger_status, row.currency = ACTIVE, normalise(tx.currency) or row.currency
                await _acik_aya_yaz(db, row)
                await _yaz(db, row, RESTORED, "gerçek hareket yanıtı verildi", ref, once, _ozet(row, ACTIVE), son)
            continue
        son = await _son_karar(db, row)
        if row.ledger_status == EXCLUDED and son is not None and son.outcome == SET_ASIDE:
            ayrilan += 1        # taken out by an earlier pass over this upload: still true, still said
            continue
        if row.ledger_status != ACTIVE or (tx.currency and normalise(tx.currency) != normalise(row.currency)):
            continue
        if not await _ayni_belge(db, job, row.source_job_id, bu_dosya):
            continue
        if await _kesinlesmis(db, row):
            kalan += 1
            continue
        for m in (await db.execute(select(OpenItemMatch).where(
            OpenItemMatch.ledger_row_id == row.id, OpenItemMatch.status == "proposed"))).scalars():
            await db.delete(m)      # an unanswered proposal about money that is not in the totals asks nothing
        row.ledger_status = EXCLUDED
        await _yaz(db, row, SET_ASIDE, "belge yeniden okundu; satır devir ya da toplam satırı olabilir", ref,
                   _ozet(row, ACTIVE), _ozet(row, EXCLUDED), son)
        ayrilan += 1
    await db.flush()
    return {k: n for k, n in ((AYRILAN, ayrilan), (KALAN, kalan)) if n}


async def _yaz(
    db: AsyncSession, row: CanonicalTransaction, outcome: str, reason: str, ref: list[dict[str, str]],
    before: dict[str, Any], after: dict[str, Any], onceki: Decision | None,
) -> None:
    await record_decision(
        db, org_id=str(row.org_id), kind=DecisionKind.EARLIER_READING, target_type="ledger_row", target_id=str(row.id),
        outcome=outcome, decided_via=DecidedVia.SYSTEM, reason=reason, evidence_refs=ref, before=before, after=after,
        supersedes_id=str(onceki.id) if onceki is not None else None)
