"""Haftalık özet çıktısı: the record that a week's picture was prepared for paper (print or PDF).

The sheet itself is made in the browser from the same figures `/bu-hafta` shows; nothing is generated, stored or sent
here. What is kept is the fact: who prepared it, when, and which sections were on it and which were left out, as one
`summary_prepared` row of the decision record. The owner chooses what leaves the company on paper, so that choice is
recorded like the other disclosure choices (the data export, the briefing's recipients). The wording is "hazırlandı":
nothing here says the sheet was sent or shared, because nothing knows where the paper goes.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today
from app.models.decision import Decision, DecisionKind
from app.models.user import User
from app.services.decisions import DecidedVia, record_decision

# The sections of the sheet, as the screen offers them. The two always-printed blocks (what is not in the
# summary, and the hidden-sections notice) are not here: they cannot be left out.
SECTION_IDS: tuple[str, ...] = (
    "cash", "payables", "receivables", "overdue", "promises", "obligations", "change", "waiting",
)
TARGET_TYPE = "weekly_summary"


class SummaryRefused(ValueError):
    """The request names a section the sheet does not have, or the same one twice."""


def clean_sections(included: list[str], hidden: list[str]) -> tuple[list[str], list[str]]:
    """Both lists in the sheet's own order; every section is in exactly one of them."""
    known = set(SECTION_IDS)
    both = [*included, *hidden]
    if len(set(both)) != len(both) or not set(both) <= known:
        raise SummaryRefused("Bilinmeyen ya da yinelenen bölüm adı.")
    if set(both) != known:
        raise SummaryRefused("Her bölüm ya dahil ya gizli olarak bildirilmeli.")
    return [s for s in SECTION_IDS if s in included], [s for s in SECTION_IDS if s in hidden]


async def prepare(
    db: AsyncSession, *, user: User, org_id: str, role: str, included: list[str], hidden: list[str],
    names_hidden: bool = False,
) -> dict[str, Any]:
    """Record one preparation and return what the sheet prints: the moment (UTC instant) and the day it was made.

    `names_hidden`: the sheet was printed with customer and supplier names replaced by placeholders."""
    shown, left_out = clean_sections(included, hidden)
    today = business_today()
    row = await record_decision(
        db, org_id=org_id, kind=DecisionKind.SUMMARY_PREPARED, target_type=TARGET_TYPE, target_id=today.isoformat(),
        outcome="prepared", decided_via=DecidedVia.HUMAN, decided_by=str(user.id),
        after={"included": shown, "hidden": left_out, "names_hidden": names_hidden, "acting_role": role},
    )
    await db.commit()
    return {
        "id": row.id, "prepared_at": row.decided_at.isoformat(), "included": shown, "hidden": left_out,
        "names_hidden": names_hidden,
    }


async def list_prepared(db: AsyncSession, org_id: str, *, limit: int = 10) -> list[dict[str, Any]]:
    """The newest preparations of the company, with the preparer's name as the account holds it now."""
    rows = (await db.execute(
        select(Decision).where(Decision.org_id == org_id, Decision.kind == DecisionKind.SUMMARY_PREPARED.value)
        .order_by(Decision.decided_at.desc()).limit(limit)
    )).scalars().all()
    ids = sorted({r.decided_by for r in rows if r.decided_by})
    names: dict[str, str] = {}
    if ids:
        found = (await db.execute(select(User.id, User.full_name, User.email).where(User.id.in_(ids)))).all()
        names = {str(i): (n or e) for i, n, e in found}
    return [
        {
            "id": r.id, "prepared_at": r.decided_at.isoformat(),
            "prepared_by": names.get(str(r.decided_by)) if r.decided_by else None,
            "included": list((r.after or {}).get("included", [])), "hidden": list((r.after or {}).get("hidden", [])),
            "names_hidden": (r.after or {}).get("names_hidden") is True,
        }
        for r in rows
    ]
