"""Cheques (çek) and promissory notes (senet): what the owner says they hold or owe, shown next to what the bank shows.

An entry is an `OpenItem` whose `instrument` is `cheque` or `promissory_note` (the column and the cash radar
already know both values; nothing wrote them until now). The radar reads open items of every instrument, so an
entry here moves the radar the way an invoice does: it is not counted twice and it is not hidden.

What is kept is the OWNER'S STATEMENT, not a proof: the entry is recorded in the decision record
(`DecisionKind.OWNER_STATEMENT`, target `cek_senet`, never `open_item`: the receivable chase mark uses that target
and its standing-decision chain must stay its own). It is append-only: a cancellation is a new decision with a
reason that supersedes the entry, and the item leaves the radar. There is no edit; cancel and enter again.

Status is derived from data only and never predicts: a cheque past its day with no confirmed bank movement is
"vadesi geçti, bankada eşleşen hareket yok", not "karşılıksız". A bank match counts only when it is confirmed.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise
from app.models.decision import DecidedVia, Decision, DecisionKind
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.services import decisions

CHEQUE = "cheque"
NOTE = "promissory_note"
INSTRUMENTS = (CHEQUE, NOTE)
DIRECTIONS = ("receivable", "payable")
TARGET_TYPE = "cek_senet"
ENTERED = "entered"
CANCELLED = "cancelled"
ID_PREFIX = "cek:"
MAX_TEXT = 200
MAX_REASON = 300
MATCHED_SHOWN_FOR_DAYS = 90

# Status codes (the screen words them; none of them is a prediction).
NOT_DUE = "not_due"
DUE_TODAY = "due_today"
OVERDUE_UNMATCHED = "overdue_unmatched"
MATCHED = "matched"
NO_DUE_DATE = "no_due_date"

# Groups, by due day against today.
G_OVERDUE = "overdue"
G_THIS_WEEK = "this_week"
G_NEXT_30 = "next_30_days"
G_LATER = "later"
G_UNDATED = "undated"
G_MATCHED = "matched"


class EntryRefused(Exception):
    """The entry or the cancellation cannot be made; `detail` is the sentence for the owner."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def _clean(text: str | None, limit: int, what: str) -> str | None:
    value = (text or "").strip() or None
    if value is not None and len(value) > limit:
        raise EntryRefused(f"{what} en çok {limit} karakter olabilir.")
    return value


def _description(bank: str | None, number: str | None, note: str | None) -> str | None:
    parts = [p for p in (f"Banka: {bank}" if bank else None, f"No: {number}" if number else None, note) if p]
    return " · ".join(parts) or None


async def _standing(db: AsyncSession, org_id: str, item_id: str) -> Decision | None:
    rows, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type=TARGET_TYPE, target_id=item_id,
        current_only=True, limit=1,
    )
    return rows[0] if rows else None


async def create_entry(
    db: AsyncSession, *, org_id: str, user_id: str, instrument: str, direction: str, counterparty: str,
    amount_cents: int, currency: str, due_date: date, today: date,
    bank: str | None = None, number: str | None = None, note: str | None = None,
) -> OpenItem:
    """Record a cheque or note the owner states they hold (receivable) or gave (payable). Does not commit."""
    if instrument not in INSTRUMENTS or direction not in DIRECTIONS:
        raise EntryRefused("Tür çek ya da senet, yön aldığımız ya da verdiğimiz olmalı.")
    name = _clean(counterparty, 300, "Cari adı")
    code = normalise(currency)
    if not name:
        raise EntryRefused("Cari adı gerekli.")
    if amount_cents <= 0:
        raise EntryRefused("Tutar sıfırdan büyük olmalı.")
    if len(code) != 3 or not code.isalpha():
        raise EntryRefused("Para birimi üç harfli kod olmalı (örn. TRY); sistem bir para birimi varsaymaz.")
    bank = _clean(bank, MAX_TEXT, "Banka")
    number = _clean(number, MAX_TEXT, "Çek/senet no")
    note = _clean(note, MAX_TEXT, "Not")
    item = OpenItem(
        id=str(uuid.uuid4()), org_id=org_id, direction=direction, instrument=instrument,
        document_id=f"{ID_PREFIX}{uuid.uuid4()}", counterparty=name, description=_description(bank, number, note),
        amount_cents=amount_cents, paid_cents=0, currency=code,
        # The bank matcher only looks at money on or after this day (less three): a cheque is not honoured before
        # its written day in practice, so the entry day, or the due day if earlier, is the earliest it looks.
        issue_date=min(today, due_date), due_date=due_date, status="open", created_at=datetime.now(UTC),
    )
    db.add(item)
    await db.flush()
    await decisions.record_decision(
        db, org_id=org_id, kind=DecisionKind.OWNER_STATEMENT, target_type=TARGET_TYPE, target_id=item.id,
        outcome=ENTERED, decided_via=DecidedVia.HUMAN, decided_by=user_id, reason=note,
        evidence_refs=[{"type": "open_item", "id": item.id}],
        after={
            "verification": "owner_stated", "instrument": instrument, "direction": direction,
            "counterparty": name, "amount_cents": amount_cents, "currency": code,
            "due_date": due_date.isoformat(), "bank": bank, "number": number,
        },
    )
    return item


async def cancel_entry(db: AsyncSession, *, user_id: str, item: OpenItem, reason: str) -> None:
    """Take an owner-entered cheque or note out of the books, with a reason. Does not commit.

    Only an entry made here can be cancelled (an item from an invoice is not this screen's to remove), and not
    one a bank movement is matched to or proposed for: undo or answer that first, so money never stays matched to
    a document that is gone.
    """
    text = _clean(reason, MAX_REASON, "Gerekçe")
    if not text:
        raise EntryRefused("İptal için kısa bir gerekçe yazın.")
    if item.instrument not in INSTRUMENTS or not item.document_id.startswith(ID_PREFIX):
        raise EntryRefused("Yalnızca buradan girilen çek ve senetler iptal edilebilir.")
    org_id = str(item.org_id)
    live = (await db.execute(
        select(OpenItemMatch.id).where(OpenItemMatch.open_item_id == item.id, OpenItemMatch.status != "rejected")
    )).first()
    if live is not None:
        raise EntryRefused("Bu kayıtla ilgili bankada eşleşen ya da önerilen bir hareket var; önce o eşleşmeyi yanıtlayın.")
    prior = await _standing(db, org_id, item.id)
    if prior is None or prior.outcome != ENTERED:
        raise EntryRefused("Bu kayıt zaten iptal edilmiş.")
    snapshot = dict(prior.after or {})
    await decisions.record_decision(
        db, org_id=org_id, kind=DecisionKind.OWNER_STATEMENT, target_type=TARGET_TYPE, target_id=item.id,
        outcome=CANCELLED, decided_via=DecidedVia.HUMAN, decided_by=user_id, reason=text,
        evidence_refs=[{"type": "open_item", "id": item.id}], before=snapshot,
        after={"verification": "owner_stated", "cancelled": True}, supersedes_id=prior.id,
    )
    await db.execute(delete(OpenItemMatch).where(OpenItemMatch.open_item_id == item.id))  # only rejected ones remain
    await db.delete(item)
    await db.flush()


def group_of(item: OpenItem, today: date, matched: bool) -> str:
    if matched:
        return G_MATCHED
    if item.due_date is None:
        return G_UNDATED
    days = (item.due_date - today).days
    if days < 0:
        return G_OVERDUE
    if days <= 6:
        return G_THIS_WEEK
    return G_NEXT_30 if days <= 30 else G_LATER


def status_of(item: OpenItem, today: date, matched: bool) -> str:
    if matched:
        return MATCHED
    if item.due_date is None:
        return NO_DUE_DATE
    if item.due_date > today:
        return NOT_DUE
    return DUE_TODAY if item.due_date == today else OVERDUE_UNMATCHED


async def list_view(db: AsyncSession, org_id: str, today: date) -> dict[str, Any]:
    """Every open cheque and note, and those a confirmed bank movement closed in the last 90 days."""
    items = (await db.execute(
        select(OpenItem).where(OpenItem.org_id == org_id, OpenItem.instrument.in_(INSTRUMENTS))
        .order_by(OpenItem.due_date.is_(None), OpenItem.due_date, OpenItem.created_at)
    )).scalars().all()
    ids = [i.id for i in items]
    matches = (await db.execute(
        select(OpenItemMatch.open_item_id, OpenItemMatch.status, OpenItemMatch.matched_on)
        .where(OpenItemMatch.org_id == org_id, OpenItemMatch.open_item_id.in_(ids))
    )).all() if ids else []
    confirmed: dict[str, date] = {}
    proposed: set[str] = set()
    for item_id, status, day in matches:
        if status == "confirmed":
            confirmed[item_id] = max(day, confirmed.get(item_id, day))
        elif status == "proposed":
            proposed.add(item_id)
    horizon = today - timedelta(days=MATCHED_SHOWN_FOR_DAYS)

    rows: list[dict[str, Any]] = []
    for item in items:
        matched = item.status == "settled" and item.id in confirmed
        if item.status == "settled" and not (matched and confirmed[item.id] >= horizon):
            continue  # settled without a confirmed movement, or long ago: not this screen's business
        rows.append({
            "id": item.id,
            "instrument": item.instrument,
            "direction": item.direction,
            "counterparty": item.counterparty,
            "description": item.description,
            "amount_cents": item.amount_cents - item.paid_cents if not matched else item.amount_cents,
            "currency": item.currency,
            "due_date": item.due_date.isoformat() if item.due_date else None,
            "status": status_of(item, today, matched),
            "group": group_of(item, today, matched),
            "matched_on": confirmed[item.id].isoformat() if matched else None,
            "has_proposed_match": item.id in proposed and not matched,
            "owner_stated": item.document_id.startswith(ID_PREFIX),
            "cancellable": item.document_id.startswith(ID_PREFIX) and item.id not in proposed and item.id not in confirmed,
        })
    return {"today": today.isoformat(), "items": rows, "totals": totals_by_currency(rows)}


def totals_by_currency(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What is still to pay or collect, per direction and per currency; a total never crosses currencies."""
    sums: dict[tuple[str, str], list[int]] = {}
    for r in rows:
        if r["status"] == MATCHED:
            continue
        slot = sums.setdefault((r["direction"], normalise(r["currency"])), [0, 0])
        slot[0] += 1
        slot[1] += r["amount_cents"]
    return [
        {"direction": d, "currency": c, "count": n, "amount_cents": total}
        for (d, c), (n, total) in sorted(sums.items())
    ]
