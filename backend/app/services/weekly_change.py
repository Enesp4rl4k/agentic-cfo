"""Geçen haftadan bu yana ne değişti: this week's picture set beside the one the owner was last shown.

Where last week's picture comes from. The radar is written down every day (`radar_forecast_log`, immutable rows in
`cash_radar_snapshots`); the Monday briefing's figures are computed from that radar, so the snapshot is what the owner
was shown. The baseline is the earliest day's snapshot of the previous calendar week (Monday to Sunday, the
business calendar), its last version that day. When there is none, the answer says so and carries no rows: nothing
is rebuilt from today's data and passed off as last week's.

Why each row has an `origin`. The baseline instant (`cutoff`, when the snapshot was written) splits what we knew
from what we learned since. A record created after it, or a payment dated before the day of the picture but
matched after it, is "new_data" (we learned more); a movement dated after that day is "world" (something happened);
what the records cannot separate is "undetermined" and is shown as such. There is no verdict and no good or bad.

Deterministic for (organisation, today): every query is bounded by `cutoff` and `today`, nothing reads the wall clock.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.clock import business_today, business_tz
from app.models.cash_radar_snapshot import CashRadarSnapshot
from app.services.bank_accounts import proven_balances
from app.services.cash_radar import compute_cash_radar
from app.services.receivable_chase import standing_chases
from app.services.weekly_change_data import decisions_since, new_data, uploads_since
from app.services.weekly_change_items import (
    NEW_DATA,
    UNDETERMINED,
    WORLD,
    aware,
    block,
    created_since,
    newly_overdue,
    settled_since,
)
from app.services.weekly_change_promises import annotate_promised, promise_changes

NO_PREVIOUS = "Geçen hafta için kayıtlı bir özet yok"
WINDOW_WEEKS = 2  # "the next 14 days" is the radar's first two weeks
PROJECTED = ("tax", "recurring")  # estimates the radar makes from past payments, not documents


def week_monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def baseline_snapshot(db: AsyncSession, org_id: str, this_monday: date) -> CashRadarSnapshot | None:
    """The previous week's picture: the earliest day's snapshot in Monday..Sunday before `this_monday`, its latest write."""
    first = (await db.execute(
        select(func.min(CashRadarSnapshot.anchor_date)).where(
            CashRadarSnapshot.org_id == org_id,
            CashRadarSnapshot.anchor_date >= this_monday - timedelta(days=7),
            CashRadarSnapshot.anchor_date < this_monday,
        )
    )).scalar()
    if first is None:
        return None
    return (await db.execute(
        select(CashRadarSnapshot).where(CashRadarSnapshot.org_id == org_id, CashRadarSnapshot.anchor_date == first)
        .order_by(CashRadarSnapshot.created_at.desc(), CashRadarSnapshot.id.desc()).limit(1)
    )).scalar_one_or_none()


def _balance_map(radar: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Currency -> {balance_cents, as_of} of the proven bank balances a radar carries (the base one and the others)."""
    found: dict[str, dict[str, Any]] = {}
    opening = radar.get("opening_cash")
    if opening and radar.get("currency"):
        found[radar["currency"]] = {"balance_cents": opening["balance_cents"], "as_of": opening["as_of"]}
    for other in radar.get("other_currency_balances") or []:
        found[other["currency"]] = {"balance_cents": other["balance_cents"], "as_of": other["as_of"]}
    return found


def _balance_origin(then: dict[str, Any] | None, now: dict[str, Any] | None, statement_new: bool) -> str | None:
    """Where a balance difference comes from. None: nothing differs (or a side is missing, so nothing is compared)."""
    if then is None or now is None or then == now:
        return None
    return NEW_DATA if statement_new else UNDETERMINED


def _balance_row(
    currency: str, then: dict[str, Any] | None, now: dict[str, Any] | None, statements: list[dict[str, Any]],
    new_ids: set[str], today: date,
) -> dict[str, Any]:
    age = (today - date.fromisoformat(now["as_of"])).days if now else None
    return {
        "currency": currency, "then": then, "now": now,
        "diff_cents": now["balance_cents"] - then["balance_cents"] if then and now else None,
        "origin": _balance_origin(then, now, any(s["id"] in new_ids for s in statements)),
        "age_days": age, "stale": age is not None and age > get_settings().radar_balance_stale_after_days,
        "statements": statements, "path": "/baglan",
    }


async def _balances(
    db: AsyncSession, org_id: str, prev: dict[str, Any], now: dict[str, Any], new_ids: set[str], today: date
) -> dict[str, Any]:
    then_map, now_map = _balance_map(prev), _balance_map(now)
    proven = await proven_balances(db, org_id, now.get("currency"))
    by_cur: dict[str, list[dict[str, Any]]] = {}
    for a in proven["accounts"]:
        by_cur.setdefault(a["currency"], []).append(
            {"id": a["job_id"], "label": a.get("name"), "as_of": a["as_of"], "balance_cents": a["balance_cents"]}
        )
    rows = [
        _balance_row(c, then_map.get(c), now_map.get(c), by_cur.get(c, []), new_ids, today)
        for c in sorted(set(then_map) | set(now_map))
    ]
    return {"rows": rows}


def _window(radar: dict[str, Any]) -> list[dict[str, Any]]:
    return [p for w in (radar.get("weeks") or [])[:WINDOW_WEEKS] for p in w.get("payables") or []]


def _known_ids(radar: dict[str, Any]) -> set[str]:
    weeks = radar.get("weeks") or []
    return {str(x["id"]) for w in weeks for x in [*(w.get("payables") or []), *(w.get("receivables") or [])]}


def _entry(p: dict[str, Any], currency: str, origin: str) -> dict[str, Any]:
    return {
        "id": str(p["id"]), "label": p.get("counterparty") or p.get("description"), "description": p.get("description"),
        "amount_cents": p["amount_cents"], "currency": currency, "due_date": p.get("expected_date") or p.get("due_date"),
        "instrument": p.get("instrument"), "origin": origin, "path": "/nakit-radari",
    }


async def _entered_window(
    db: AsyncSession, org_id: str, prev: dict[str, Any], now: dict[str, Any], cutoff: datetime
) -> dict[str, Any]:
    """Payables in the next 14 days now that were not in last picture's 14 days: tax calendar and çek/senet included."""
    before = {str(p["id"]) for p in _window(prev)}
    seen = _known_ids(prev)
    fresh = [p for p in _window(now) if str(p["id"]) not in before]
    unseen = [str(p["id"]) for p in fresh if str(p["id"]) not in seen and p.get("instrument") not in PROJECTED]
    learned = await created_since(db, org_id, unseen, cutoff)
    currency = now.get("currency") or ""
    records = []
    for p in fresh:
        pid = str(p["id"])
        if pid in seen:
            origin = WORLD  # already in last picture, further out: the date came closer
        elif pid in learned:
            origin = NEW_DATA
        else:
            origin = UNDETERMINED
        records.append(_entry(p, currency, origin))
    records.sort(key=lambda r: (r["due_date"] or "", r["id"]))
    return block(records)


async def _item_rows(
    db: AsyncSession, org_id: str, cutoff: datetime, baseline_day: date, cutoff_day: date, today: date
) -> dict[str, Any]:
    return {
        "collected": block(await settled_since(db, org_id, "receivable", cutoff, cutoff_day)),
        "payables_paid": block(await settled_since(db, org_id, "payable", cutoff, cutoff_day)),
        "overdue_receivables": block(await newly_overdue(db, org_id, "receivable", cutoff, baseline_day, today)),
        "overdue_payables": block(await newly_overdue(db, org_id, "payable", cutoff, baseline_day, today)),
    }


async def compute_weekly_change(
    db: AsyncSession, org_id: str, *, today: date | None = None, show_promises: bool = True,
    show_decisions: bool = True, decision_kinds: frozenset[str] | None = None,
) -> dict[str, Any]:
    """The comparison for the week `today` falls in. `rows` is None when there is no picture of last week."""
    today = today or business_today()
    this_monday = week_monday(today)
    out: dict[str, Any] = {"week_start": this_monday.isoformat(), "as_of": today.isoformat(), "previous": None, "rows": None}
    snap = await baseline_snapshot(db, org_id, this_monday)
    if snap is None:
        out["previous"] = {"available": False, "sentence": NO_PREVIOUS}
        return out
    cutoff = aware(snap.created_at)
    cutoff_day = cutoff.astimezone(business_tz()).date()
    prev = snap.snapshot_json or {}
    now = (await compute_cash_radar(db, org_id, anchor_date=today)).to_dict()
    jobs = await uploads_since(db, org_id, cutoff)
    out["previous"] = {
        "available": True, "anchor_date": snap.anchor_date.isoformat(), "recorded_at": cutoff.isoformat(),
        "days_apart": (today - snap.anchor_date).days, "snapshot_id": snap.id,
    }
    rows = await _item_rows(db, org_id, cutoff, snap.anchor_date, cutoff_day, today)
    rows["balances"] = await _balances(db, org_id, prev, now, {j.id for j in jobs}, today)
    rows["entered_window"] = await _entered_window(db, org_id, prev, now, cutoff)
    rows["new_data"] = await new_data(db, org_id, cutoff, jobs)
    marks = await standing_chases(db, org_id) if show_promises else None
    rows["collected"]["with_promise"] = annotate_promised(rows["collected"]["records"], marks)
    rows["promises"] = (
        await promise_changes(db, org_id, marks, baseline_day=snap.anchor_date, cutoff_day=cutoff_day, today=today)
        if marks is not None else {"restricted": True}
    )
    rows["decisions"] = (
        await decisions_since(db, org_id, cutoff, decision_kinds) if show_decisions else {"restricted": True}
    )
    out["rows"] = rows
    return out
