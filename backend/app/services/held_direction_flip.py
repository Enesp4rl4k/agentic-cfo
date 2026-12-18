"""Sahip bir dosyanın yön sorusunu cevapladıktan SONRA cevabını değiştirirse: kalemler çoğalmaz, yönleri döner.

İlk cevap satırları işlem, defter satırı ve (fatura listesinde) açık kalem yapar. Aynı cevap tekrar gelirse hiçbir şey
değişmez (çift tık, eski sekme). Başka bir cevap gelirse aynı kayıtlar yerinde çevrilir: işlem türü, defter satırının yönü
ve anahtarı, açık kalemin yönü ve anahtarı. Yeni kayıt açılmaz, eskisi silinmez; kayıtların kimlikleri (karar geçmişi,
"aradım" işaretleri) aynı kalır.

Çevrilmez (hiçbir şey değişmeden reddedilir): kalemlerden biriyle eşleşmiş ödeme ya da ödenmiş tutar varsa (para yanlış
tarafa yazılmış olurdu), yeni anahtar başka bir kayıtla çakışırsa (çift sayılırdı). Dosyanın satırları tek tek düzeltilecekse
("mixed") yanıt verilmiş dosyada bu seçilemez.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.invoice_identity import open_item_key
from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import DecidedVia, Decision, DecisionKind
from app.models.held_transaction import RELEASED, HeldTransaction
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.transaction import Transaction
from app.services.account_scope import scope_of_job, stamp
from app.services.decisions import record_decision
from app.services.ledger import record_ids as _record_ids
from app.services.ledger_documents import load_aliases

MARK = "answered_file"   # a released row's payload keeps which file question settled it, and what each reading was

REFUSED_MONEY = (
    "Bu dosyanın faturalarından biriyle eşleşmiş bir ödeme var; yönü şimdi değiştirmek parayı yanlış tarafa yazardı. "
    "Önce eşleşmeyi geri alın."
)
REFUSED_CLASH = (
    "Yönü değiştirince bu dosyadaki bir fatura, defterde zaten bulunan başka bir kayıtla aynı olur; çift sayılmaması için "
    "değiştirilmedi."
)
REFUSED_MIXED = "Bu dosya zaten yanıtlandı; satırları tek tek düzeltmek için ilgili işlemi kendi sayfasından düzeltin."


class FlipRefused(ValueError):
    """The answer cannot be changed now; nothing was changed."""


@dataclass
class Settled:
    """What a released file row became: the transaction, its ledger row and its open item."""
    held: HeldTransaction
    tx: Transaction
    old_key: str
    new_key: str = ""


async def released_rows(db: AsyncSession, org_id: str, job_id: str, file_key: str) -> list[HeldTransaction]:
    rows = (await db.execute(
        select(HeldTransaction).where(
            HeldTransaction.org_id == org_id, HeldTransaction.job_id == job_id, HeldTransaction.status == RELEASED,
        ).order_by(HeldTransaction.id)
    )).scalars().all()
    return [r for r in rows if (r.payload.get(MARK) or {}).get("key") == file_key]


async def last_answer(db: AsyncSession, org_id: str, file_key: str) -> Decision | None:
    rows = (await db.execute(
        select(Decision).where(
            Decision.org_id == org_id, Decision.kind == DecisionKind.FILE_DIRECTION_ANSWER.value,
            Decision.target_id == file_key,
        ).order_by(Decision.decided_at.desc(), Decision.id.desc())
    )).scalars().all()
    return rows[0] if rows else None


async def _settled(db: AsyncSession, org_id: str, rows: list[HeldTransaction]) -> list[Settled]:
    """Each released row with its transaction (same job, document, amount and side), claimed once."""
    aliases = await load_aliases(db, org_id)
    txs = list((await db.execute(select(Transaction).where(Transaction.job_id.in_({r.job_id for r in rows})))).scalars())
    for job_id in {t.job_id for t in txs}:      # each row's key carries its statement's account, as the ledger wrote it
        stamp([t for t in txs if t.job_id == job_id], await scope_of_job(db, job_id))
    out: list[Settled] = []
    for row in rows:
        p = row.payload
        tx = next((t for t in txs if t.document_id == p.get("document_id") and t.amount_kurus == p.get("amount_cents")
                   and t.type == p.get("type") and all(t is not s.tx for s in out)), None)
        if tx is None:
            continue
        keys, _ = _record_ids(org_id, [tx], aliases)
        if keys:
            out.append(Settled(row, tx, keys[0][0]))
    return out


async def flip(
    db: AsyncSession, org_id: str, user_id: str, job_id: str, file_key: str, answer: str, new_type_of: Any,
) -> dict[str, Any]:
    """Change the answer of a file already answered. One transaction; the caller commits. `new_type_of(mark, answer)`."""
    rows = await released_rows(db, org_id, job_id, file_key)
    aliases = await load_aliases(db, org_id)
    wanted = {r.id: new_type_of({"direction_file": r.payload[MARK]}, answer) for r in rows}   # each row has its own reading
    if None in wanted.values():
        raise FlipRefused(REFUSED_MIXED)
    todo = [s for s in await _settled(db, org_id, rows) if s.tx.type != wanted[s.held.id]]
    for s in todo:
        s.tx.type = wanted[s.held.id]
        s.new_key = _record_ids(org_id, [s.tx], aliases)[0][0][0]
    keys = {s.new_key for s in todo} - {s.old_key for s in todo}
    if keys:
        taken = (await db.execute(select(CanonicalTransaction.id).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.source_record_id.in_(keys)))).first()
        if taken is not None:
            raise FlipRefused(REFUSED_CLASH)
    for s in todo:
        await _move(db, org_id, s, wanted[s.held.id])
    for r in rows:
        r.payload = {**r.payload, "type": wanted[r.id]}
    return {"flipped": len(todo), "answer": answer}


async def _move(db: AsyncSession, org_id: str, s: Settled, new_type: str) -> None:
    """Turn the ledger row and the open item of one transaction to the other side, in place."""
    from app.services.ingest.rows import _yukleyenin_kategorisi

    item = (await db.execute(select(OpenItem).where(
        OpenItem.org_id == org_id, OpenItem.document_id == open_item_key(s.old_key)))).scalar_one_or_none()
    if item is not None:
        matches = (await db.execute(select(OpenItemMatch).where(OpenItemMatch.open_item_id == item.id))).scalars().all()
        if item.paid_cents or any(m.status == "confirmed" for m in matches):
            raise FlipRefused(REFUSED_MONEY)
        await db.execute(delete(OpenItemMatch).where(OpenItemMatch.open_item_id == item.id))   # proposals were made for the other side
        item.direction = "receivable" if new_type == "income" else "payable"
        item.document_id = open_item_key(s.new_key)
    s.tx.category = _yukleyenin_kategorisi(str(s.held.payload.get("category_hint") or ""), str(s.tx.description or ""), new_type)
    ledger = (await db.execute(select(CanonicalTransaction).where(
        CanonicalTransaction.org_id == org_id, CanonicalTransaction.source_record_id == s.old_key))).scalar_one_or_none()
    if ledger is not None:
        ledger.direction, ledger.source_record_id, ledger.category = new_type, s.new_key, s.tx.category


async def record_flip(db: AsyncSession, org_id: str, user_id: str, job_id: str, file_key: str, answer: str,
                      earlier: Decision, flipped: int) -> None:
    await record_decision(
        db, org_id=org_id, kind=DecisionKind.FILE_DIRECTION_ANSWER, target_type="statement_file", target_id=file_key,
        outcome=answer, decided_via=DecidedVia.HUMAN, decided_by=user_id,
        evidence_refs=[{"type": "analysis_job", "id": job_id}],
        before={"answer": earlier.outcome}, after={"answer": answer, "flipped": flipped, "changed": True},
        supersedes_id=earlier.id,
    )
