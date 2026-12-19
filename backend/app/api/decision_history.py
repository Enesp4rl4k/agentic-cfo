"""Karar geçmişi: the company's decisions, what each was about, what was shown, and what the records show since.

GET /decision-history              newest first; filters kind, decided_by, since, until (exclusive), q (counterparty
                                   or title), currency, state (known | undetermined); paged by limit / offset
GET /decision-history/digest       one business month: counts by kind, how many have a later fact, amounts per currency
GET /decision-history/export       the same filtered list as `format=csv` or `format=xlsx`
GET /decision-history/{id}         one decision: before / after, the supersede chain, the later facts

An extension of `/decision-records` (same table, same per-kind read rule `DECISION_READ`), not a parallel log: kinds the
caller's role may not read are left out, never an error. Open to owner, admin, cfo, smmm and analyst
(`require_contributor`); a viewer is refused and no route here is in `VIEWER_READ_ROUTES`. It claims nothing about
cause: a later fact is a dated record, "state" is not a success flag. Nothing here writes.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import (
    ensure_tenant,
    may_read_decision_kind,
    readable_decision_kinds,
    require_contributor,
)
from app.api.contract import Envelope
from app.core.clock import business_month, business_today
from app.core.http_headers import content_disposition
from app.database import get_db
from app.models.decision import Decision
from app.models.user import User
from app.services import decision_history as hist
from app.services.acting_role import acting_role
from app.services.decision_history_export import build_csv, build_xlsx

router = APIRouter()

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_NO_ORG = "Bu işlem için bir şirket gerekli."


class Subject(BaseModel):
    item_id: str | None
    counterparty: str | None
    title: str | None
    direction: str | None
    amount_cents: int | None
    currency: str | None
    amount_kind: str | None


class Fact(BaseModel):
    type: str
    at: datetime
    on: str
    amount_cents: int | None
    currency: str | None
    to_date: str | None
    by: str | None


class HistoryRow(BaseModel):
    id: str
    decided_at: datetime
    decided_by: str | None
    decided_via: str
    rule_id: str | None
    kind: str
    outcome: str
    outcome_text: str | None = None  # the badge's word when the stored outcome is not what the person chose ("Devir bakiyesi")
    target_type: str
    target_id: str
    subject: Subject
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    before_lines: list[str] = []  # the snapshot in plain Turkish, one "Alan: değer" per line (what the screen shows)
    after_lines: list[str] = []
    shown_text: str | None
    shown_week_start: str | None
    question: str | None = None  # what was asked (in words) and the choice made; None for a kind that asks nothing
    answer: str | None = None
    state: str
    facts: list[Fact]
    supersedes_id: str | None
    superseded_by_id: str | None


class ChainEntry(BaseModel):
    id: str
    decided_at: datetime
    decided_by: str | None
    decided_via: str
    outcome: str
    reason: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    before_lines: list[str] = []
    after_lines: list[str] = []
    current: bool


class HistoryDetail(HistoryRow):
    reason: str | None
    chain: list[ChainEntry]


class HistoryMeta(BaseModel):
    total: int
    limit: int
    offset: int
    truncated: bool


class KindCount(BaseModel):
    kind: str
    count: int
    known: int


class AmountLine(BaseModel):
    currency: str
    direction: str
    amount_cents: int
    item_count: int


class Digest(BaseModel):
    month: str
    total: int
    known: int
    by_kind: list[KindCount]
    amounts: list[AmountLine]
    truncated: bool


class HistoryList(Envelope[list[HistoryRow]]):
    meta: HistoryMeta  # type: ignore[assignment]  # narrows the envelope's free-form meta


async def _context(user: User, db: AsyncSession) -> tuple[str, str | None]:
    if not user.org_id:
        raise HTTPException(400, _NO_ORG)
    return str(user.org_id), await acting_role(db, user)


def _aware(value: datetime | None) -> datetime | None:
    return value if value is None or value.tzinfo else value.replace(tzinfo=UTC)


def _filters(
    role: str | None, *, kind: str | None, decided_by: str | None, since: datetime | None, until: datetime | None,
    q: str | None, currency: str | None, state: str | None,
) -> hist.Filters:
    if kind is not None and not may_read_decision_kind(role, kind):
        raise HTTPException(403, "Bu türdeki karar kayıtlarını görme yetkiniz yok.")
    return hist.Filters(
        kinds=readable_decision_kinds(role), kind=kind, decided_by=decided_by, since=_aware(since), until=_aware(until),
        q=q.strip() if q and q.strip() else None, currency=currency, state=state,
    )


class _Params:
    """The filters every list-shaped route takes, in one place (the list and the export must agree)."""

    def __init__(
        self,
        kind: str | None = Query(default=None, max_length=40),
        decided_by: str | None = Query(default=None, max_length=36),
        since: datetime | None = None,
        until: datetime | None = None,
        q: str | None = Query(default=None, max_length=hist.MAX_QUERY_CHARS),
        currency: str | None = Query(default=None, pattern=r"^[A-Za-z]{3}$"),
        state: str | None = Query(default=None, pattern=r"^(known|undetermined)$"),
    ) -> None:
        self.values = {"kind": kind, "decided_by": decided_by, "since": since, "until": until, "q": q,
                       "currency": currency, "state": state}


@router.get("/decision-history", response_model=HistoryList, responses={403: {"description": "A viewer, or a kind the role may not read."}})
async def list_history(
    params: _Params = Depends(),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_contributor),
    db: AsyncSession = Depends(get_db),
) -> HistoryList:
    org_id, role = await _context(user, db)
    rows, total, truncated = await hist.history_page(db, org_id, _filters(role, **params.values), limit=limit, offset=offset)
    return HistoryList(data=[HistoryRow(**r) for r in rows], meta=HistoryMeta(total=total, limit=limit, offset=offset, truncated=truncated))


@router.get("/decision-history/digest", response_model=Envelope[Digest])
async def month_digest(
    month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    user: User = Depends(require_contributor),
    db: AsyncSession = Depends(get_db),
) -> Envelope[Digest]:
    org_id, role = await _context(user, db)
    month = month or business_month()
    start, end = hist.month_bounds(month)
    rows, truncated = await hist.history_all(db, org_id, hist.Filters(kinds=readable_decision_kinds(role), since=start, until=end))
    return Envelope(data=Digest(month=month, truncated=truncated, **hist.digest_of(rows)))


async def _names(db: AsyncSession, rows: list[dict[str, Any]]) -> dict[str, str]:
    ids = sorted({r["decided_by"] for r in rows if r["decided_by"]})
    if not ids:
        return {}
    found = (await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all()
    return {str(i): n for i, n in found if n}


@router.get("/decision-history/export", responses={200: {"content": {"text/csv": {}, _XLSX: {}}}})
async def export_history(
    params: _Params = Depends(),
    file_format: str = Query(default="csv", alias="format", pattern=r"^(csv|xlsx)$"),
    user: User = Depends(require_contributor),
    db: AsyncSession = Depends(get_db),
) -> Response:
    org_id, role = await _context(user, db)
    rows, truncated = await hist.history_all(db, org_id, _filters(role, **params.values))
    names = await _names(db, rows)
    stamp = business_today().strftime("%Y%m%d")
    if file_format == "xlsx":
        body, media = build_xlsx(rows, names, truncated=truncated), _XLSX
    else:
        body, media = build_csv(rows, names), "text/csv; charset=utf-8"
    return Response(content=body, media_type=media, headers={
        "Content-Disposition": content_disposition(f"karar-gecmisi-{stamp}.{file_format}"), "Cache-Control": "private, no-store",
    })


@router.get("/decision-history/{decision_id}", response_model=Envelope[HistoryDetail], responses={404: {"description": "Not found."}})
async def history_detail(
    decision_id: str,
    user: User = Depends(require_contributor),
    db: AsyncSession = Depends(get_db),
) -> Envelope[HistoryDetail]:
    org_id, role = await _context(user, db)
    row = await db.get(Decision, decision_id)
    if row is None:
        raise HTTPException(404, "Kayıt bulunamadı.")
    ensure_tenant(user, org_id=row.org_id)  # another company's decision answers exactly like a missing one
    found = await hist.history_detail(db, org_id, decision_id, readable_decision_kinds(role))
    if found is None:
        raise HTTPException(404, "Kayıt bulunamadı.")  # another company's, an unreadable kind and a missing id look alike
    return Envelope(data=HistoryDetail(**found))
