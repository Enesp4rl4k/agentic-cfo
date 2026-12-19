"""Karar geçmişi: every decision the company took through Tiphys, what it was about, and what the records show since.

An EXTENSION of the decision record (`services/decisions`, table `decisions`), not a second log: the rows are the
same, read newest first, each joined with the facts that already live in other tables. Nothing is written here.

For one decision the history adds
  subject      who it was about and how much, in the amount's own currency. Taken from the snapshot the decision
               froze (`before` / `after`) first, from the open item it points to second; absent when neither says.
  shown        "o an gösterilen": the sentence the weekly briefing froze when the owner answered. No other decision
               kind froze one, so it is absent (never rebuilt from today's data).
  later facts  what the records show on the same subject on or after the decision's day: a confirmed bank match, a
               payment-plan change asked / approved / rejected, a chase mark, a cancelled çek/senet entry. Dated,
               side by side, with no judgement and no cause: "karar: tarih; sonra olan: tarih / değer".
  state        known (at least one later fact), undetermined (the kind is followed, nothing recorded yet) or
               not_tracked (nothing is followed for this kind). It is NOT a success flag.

Cost: when no filter needs the subject (search, currency, state) one query counts and pages the decisions and a fixed
number of lookups serve the page; otherwise the newest `SCAN_LIMIT` decisions of the period are read, enriched by the
same fixed number of lookups and filtered here (`truncated` says when there were more). No lookup is made per row.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz
from app.models.decision import Decision, DecisionKind
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.payment_plan_change import PaymentPlanChange
from app.services import decisions as svc
from app.services.decision_history_question import outcome_text, question_answer
from app.services.decision_outcome import briefing_outcomes
from app.services.decision_snapshot_labels import snapshot_lines

SCAN_LIMIT = 1000
MAX_QUERY_CHARS = 80
KNOWN, UNDETERMINED, NOT_TRACKED = "known", "undetermined", "not_tracked"
STATES = (KNOWN, UNDETERMINED)
# The kinds whose later facts are followed: a payment-plan change, a bank match, the owner's own statements about an
# open item, a çek/senet or a weekly briefing.
TRACKED_KINDS = frozenset({
    DecisionKind.PLAN_CHANGE.value, DecisionKind.SETTLEMENT_MATCH.value, DecisionKind.OWNER_STATEMENT.value,
})
_ITEM_TARGETS = ("open_item", "cek_senet")
# Keys of a frozen snapshot that may carry a person's contact details or a free-text note: left out of every payload.
_PERSONAL_KEY_PARTS = ("mail", "phone", "telefon", "gsm", "iban", "address", "adres", "note", "not_", "reason", "gerekce")


@dataclass(frozen=True)
class Filters:
    """What the caller asked for. `kinds` is the set of kinds their role may read (None: every kind)."""

    kinds: Collection[str] | None = None
    kind: str | None = None
    decided_by: str | None = None
    since: datetime | None = None
    until: datetime | None = None
    q: str | None = None
    currency: str | None = None
    state: str | None = None

    @property
    def needs_subject(self) -> bool:
        return bool(self.q or self.currency or self.state)


@dataclass
class Lookups:
    """Everything the enrichment of a set of decisions reads, fetched once for the whole set."""

    items: dict[str, OpenItem]
    matches: dict[str, list[OpenItemMatch]]
    plans: dict[str, list[PaymentPlanChange]]
    related: dict[str, list[Decision]]
    briefings: dict[str, dict[str, Any]]
    superseded: dict[str, str]


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def business_day(value: datetime) -> str:
    return _aware(value).astimezone(business_tz()).date().isoformat()


def fold(text: str) -> str:
    """Case-insensitive, Turkish-aware: `İSTANBUL` and `istanbul` meet. Plain substring work, no pattern."""
    return text.replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")


def clean_snapshot(snapshot: dict[str, Any] | None) -> dict[str, Any] | None:
    """The frozen before / after without keys that could hold contact details or a free-text note."""
    if snapshot is None:
        return None
    return {k: v for k, v in snapshot.items() if not any(p in str(k).lower() for p in _PERSONAL_KEY_PARTS)}


def item_ids_of(decision: Decision) -> list[str]:
    """The open items a decision names: its evidence, plus its own target when that is an owner-entered item."""
    ids = [r["id"] for r in decision.evidence_refs or [] if r.get("type") == "open_item"]
    if decision.target_type in _ITEM_TARGETS and decision.target_id not in ids:
        ids.append(decision.target_id)
    return ids


async def _fetch_lookups(db: AsyncSession, org_id: str, rows: list[Decision]) -> Lookups:
    ids = sorted({i for d in rows for i in item_ids_of(d)})
    items: dict[str, OpenItem] = {}
    matches: dict[str, list[OpenItemMatch]] = defaultdict(list)
    plans: dict[str, list[PaymentPlanChange]] = defaultdict(list)
    related: dict[str, list[Decision]] = defaultdict(list)
    if ids:
        for item in (await db.execute(select(OpenItem).where(OpenItem.org_id == org_id, OpenItem.id.in_(ids)))).scalars():
            items[item.id] = item
        for m in (await db.execute(select(OpenItemMatch).where(
                OpenItemMatch.org_id == org_id, OpenItemMatch.status == "confirmed", OpenItemMatch.open_item_id.in_(ids),
        ))).scalars():
            matches[m.open_item_id].append(m)
        for p in (await db.execute(select(PaymentPlanChange).where(
                PaymentPlanChange.org_id == org_id, PaymentPlanChange.open_item_id.in_(ids),
        ))).scalars():
            plans[p.open_item_id].append(p)
        for r in (await db.execute(select(Decision).where(
                Decision.org_id == org_id, Decision.target_type.in_(_ITEM_TARGETS), Decision.target_id.in_(ids),
        ))).scalars():
            related[r.target_id].append(r)
    briefing_ids = {d.target_id for d in rows if d.target_type == "briefing"}
    briefings: dict[str, dict[str, Any]] = {}
    if briefing_ids:
        found, _ = await briefing_outcomes(db, org_id, limit=SCAN_LIMIT)
        briefings = {str(b["statement_target"]): b for b in found if b.get("statement_target") in briefing_ids}
    return Lookups(items, matches, plans, related, briefings, await svc.superseded_ids(db, org_id, [d.id for d in rows]))


def _money(decision: Decision, item: OpenItem | None) -> tuple[int | None, str | None, str | None]:
    """(amount in cents, its currency, what it is the amount of): never an amount without its currency."""
    after, before = decision.after or {}, decision.before or {}
    if decision.kind == DecisionKind.SETTLEMENT_MATCH.value:
        cents = before.get("amount_cents")
        return (cents, item.currency, "match") if isinstance(cents, int) and item else (None, None, None)
    for snap in (after, before):
        if isinstance(snap.get("amount_cents"), int) and isinstance(snap.get("currency"), str) and snap["currency"]:
            return snap["amount_cents"], snap["currency"], "item"
    if item is not None:
        return item.amount_cents, item.currency, "item"
    return None, None, None


def _briefing_subject(decision: Decision, found: dict[str, Any] | None) -> dict[str, Any]:
    title = (decision.after or {}).get("action_title")
    lines = (found or {}).get("outcome", {}).get("currencies") or []
    one = lines[0] if len(lines) == 1 else None  # several currencies: no single amount is honest
    return {
        "item_id": None, "counterparty": None, "title": title if isinstance(title, str) else None,
        "direction": None, "amount_cents": one["expected_cents"] if one else None,
        "currency": one["currency"] if one else None, "amount_kind": "briefing" if one else None,
    }


def subject_of(decision: Decision, lk: Lookups) -> dict[str, Any]:
    """Who the decision was about and the amount, from what it froze, else from the open item it points to."""
    if decision.target_type == "briefing":
        return _briefing_subject(decision, lk.briefings.get(decision.target_id))
    ids = item_ids_of(decision)
    item = lk.items.get(ids[0]) if ids else None
    snap = {**(decision.before or {}), **(decision.after or {})}
    name = snap.get("counterparty") if isinstance(snap.get("counterparty"), str) else (item.counterparty if item else None)
    cents, currency, amount_kind = _money(decision, item)
    direction = snap.get("direction") if isinstance(snap.get("direction"), str) else (item.direction if item else None)
    return {
        "item_id": ids[0] if ids else None, "counterparty": name, "title": None, "direction": direction,
        "amount_cents": cents, "currency": currency, "amount_kind": amount_kind,
    }


def _fact(kind: str, at: datetime, **more: Any) -> dict[str, Any]:
    return {"type": kind, "at": _aware(at).astimezone(UTC).isoformat(), "on": business_day(at), "amount_cents": None, "currency": None,
            "to_date": None, "by": None, **more}


def _match_facts(d: Decision, item_id: str, lk: Lookups, day: str) -> list[dict[str, Any]]:
    item = lk.items.get(item_id)
    out = []
    for m in lk.matches.get(item_id, []):
        if m.id == d.target_id or m.matched_on.isoformat() < day:
            continue
        stamp = datetime(m.matched_on.year, m.matched_on.month, m.matched_on.day, tzinfo=business_tz())
        out.append(_fact("payment_matched", stamp, amount_cents=int(m.amount_cents),
                         currency=item.currency if item else None, by=m.decided_by))
    return out


def _plan_facts(d: Decision, item_id: str, lk: Lookups) -> list[dict[str, Any]]:
    out = []
    when = _aware(d.decided_at)
    for p in lk.plans.get(item_id, []):
        if _aware(p.requested_at) > when:
            out.append(_fact("plan_change_requested", p.requested_at, to_date=p.to_date.isoformat(), by=p.requested_by))
        if p.decided_at is not None and p.status != "pending" and _aware(p.decided_at) > when:
            out.append(_fact(f"plan_change_{p.status}", p.decided_at, to_date=p.to_date.isoformat(), by=p.decided_by))
    return out


_RELATED_FACT = {"chased": "chase_marked", "chase_withdrawn": "chase_withdrawn", "cancelled": "entry_cancelled"}


def _related_facts(d: Decision, item_id: str, lk: Lookups) -> list[dict[str, Any]]:
    """Later statements of the owner about the same item: a chase mark (and the day a customer promised), a cancellation."""
    out = []
    for r in lk.related.get(item_id, []):
        kind = _RELATED_FACT.get(r.outcome)
        if r.id == d.id or kind is None or _aware(r.decided_at) <= _aware(d.decided_at):
            continue
        promised = (r.after or {}).get("promised_on")
        out.append(_fact(kind, r.decided_at, by=r.decided_by, to_date=promised if isinstance(promised, str) else None))
    return out


def _briefing_facts(found: dict[str, Any] | None) -> list[dict[str, Any]]:
    out = []
    for line in ((found or {}).get("outcome") or {}).get("currencies") or []:
        if line.get("matched_cents") and line.get("matched_on"):
            stamp = datetime.fromisoformat(line["matched_on"]).replace(tzinfo=business_tz())
            out.append(_fact("payment_matched", stamp, amount_cents=int(line["matched_cents"]), currency=line["currency"]))
    return out


def facts_of(decision: Decision, lk: Lookups) -> list[dict[str, Any]]:
    """What the records show after the decision, oldest first. Empty means nothing recorded yet, not 'it failed'."""
    if decision.kind not in TRACKED_KINDS:
        return []
    if decision.target_type == "briefing":
        return _briefing_facts(lk.briefings.get(decision.target_id))
    day = business_day(decision.decided_at)
    out: list[dict[str, Any]] = []
    for item_id in item_ids_of(decision)[:1]:
        out += _match_facts(decision, item_id, lk, day) + _plan_facts(decision, item_id, lk) + _related_facts(decision, item_id, lk)
    return sorted(out, key=lambda f: f["at"])


def shown_of(decision: Decision, lk: Lookups) -> tuple[str | None, str | None]:
    """(the sentence the owner was shown, the week it covered), frozen by the briefing; (None, None) when not kept."""
    found = lk.briefings.get(decision.target_id) if decision.target_type == "briefing" else None
    return ((found or {}).get("shown_text"), (found or {}).get("week_start"))


def state_of(decision: Decision, facts: list[dict[str, Any]]) -> str:
    if decision.kind not in TRACKED_KINDS:
        return NOT_TRACKED
    return KNOWN if facts else UNDETERMINED


def row_of(decision: Decision, lk: Lookups) -> dict[str, Any]:
    facts = facts_of(decision, lk)
    shown, week = shown_of(decision, lk)
    question, answer = question_answer(decision.kind, decision.outcome, decision.after, decision.before)
    return {
        "id": decision.id, "decided_at": _aware(decision.decided_at), "decided_by": decision.decided_by,
        "decided_via": decision.decided_via, "rule_id": decision.rule_id, "kind": decision.kind,
        "outcome": decision.outcome, "outcome_text": outcome_text(decision.kind, decision.outcome, decision.before), "target_type": decision.target_type, "target_id": decision.target_id,
        "subject": subject_of(decision, lk), "before": clean_snapshot(decision.before), "after": clean_snapshot(decision.after),
        "before_lines": snapshot_lines(clean_snapshot(decision.before)), "after_lines": snapshot_lines(clean_snapshot(decision.after)),
        "shown_text": shown, "shown_week_start": week, "state": state_of(decision, facts), "facts": facts,
        "supersedes_id": decision.supersedes_id, "superseded_by_id": lk.superseded.get(decision.id),
        "question": question, "answer": answer,
    }


async def enrich(db: AsyncSession, org_id: str, decisions: list[Decision]) -> list[dict[str, Any]]:
    if not decisions:
        return []
    lk = await _fetch_lookups(db, org_id, decisions)
    return [row_of(d, lk) for d in decisions]


def matches_filters(row: dict[str, Any], f: Filters) -> bool:
    subject = row["subject"]
    if f.currency and (subject["currency"] or "").upper() != f.currency.upper():
        return False
    if f.state and row["state"] != f.state:
        return False
    if f.q:
        hay = fold(" ".join(str(subject[k]) for k in ("counterparty", "title") if subject[k]))
        return fold(f.q) in hay
    return True


async def _decisions(db: AsyncSession, org_id: str, f: Filters, *, limit: int, offset: int) -> tuple[list[Decision], int]:
    return await svc.list_decisions(
        db, org_id, kind=f.kind, kinds=f.kinds, decided_by=f.decided_by, since=f.since, until=f.until,
        limit=limit, offset=offset,
    )


async def history_page(
    db: AsyncSession, org_id: str, f: Filters, *, limit: int, offset: int,
) -> tuple[list[dict[str, Any]], int, bool]:
    """(rows of the page, how many match, whether the search was cut at SCAN_LIMIT decisions)."""
    if not f.needs_subject:
        found, total = await _decisions(db, org_id, f, limit=limit, offset=offset)
        return await enrich(db, org_id, found), total, False
    scanned, total = await _decisions(db, org_id, f, limit=SCAN_LIMIT, offset=0)
    kept = [r for r in await enrich(db, org_id, scanned) if matches_filters(r, f)]
    return kept[offset: offset + limit], len(kept), total > SCAN_LIMIT


async def history_all(db: AsyncSession, org_id: str, f: Filters) -> tuple[list[dict[str, Any]], bool]:
    """Every matching row up to SCAN_LIMIT (export, digest) and whether there were more."""
    scanned, total = await _decisions(db, org_id, f, limit=SCAN_LIMIT, offset=0)
    return [r for r in await enrich(db, org_id, scanned) if matches_filters(r, f)], total > SCAN_LIMIT


async def history_detail(db: AsyncSession, org_id: str, decision_id: str, kinds: Collection[str] | None) -> dict[str, Any] | None:
    """The decision with its supersede chain (oldest first) and its later facts; None when absent or not readable."""
    found = await db.get(Decision, decision_id)
    if found is None or found.org_id != org_id or (kinds is not None and found.kind not in kinds):
        return None
    chain = [c for c in reversed(await svc.decision_chain(db, org_id, decision_id)) if kinds is None or c.kind in kinds]
    rows = {r["id"]: r for r in await enrich(db, org_id, chain)}
    row = rows[decision_id]
    row["reason"] = found.reason
    row["chain"] = [{"id": c.id, "decided_at": _aware(c.decided_at), "decided_by": c.decided_by, "decided_via": c.decided_via,
                     "outcome": c.outcome, "reason": c.reason, "before": rows[c.id]["before"], "after": rows[c.id]["after"],
                     "before_lines": rows[c.id]["before_lines"], "after_lines": rows[c.id]["after_lines"],
                     "current": c.id == decision_id} for c in chain]
    return row


def digest_of(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Counts by kind, how many have a later fact, and amounts per currency and direction.

    Amounts: each open item once (a decision chain or a proposal and its approval name the same item), only for
    decisions that name an item and its amount; never added across currencies or across receivable and payable."""
    by_kind: dict[str, dict[str, int]] = {}
    seen: dict[str, tuple[str, str, int]] = {}
    total = known = 0
    for r in rows:
        total += 1
        slot = by_kind.setdefault(r["kind"], {"count": 0, "known": 0})
        slot["count"] += 1
        if r["state"] == KNOWN:
            slot["known"] += 1
            known += 1
        s = r["subject"]
        if s["item_id"] and s["amount_kind"] == "item" and s["currency"] and s["direction"]:
            seen.setdefault(s["item_id"], (s["currency"], s["direction"], int(s["amount_cents"])))
    sums: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for currency, direction, cents in seen.values():
        sums[(currency, direction)][0] += cents
        sums[(currency, direction)][1] += 1
    return {
        "total": total, "known": known,
        "by_kind": [{"kind": k, "count": v["count"], "known": v["known"]} for k, v in sorted(by_kind.items(), key=lambda kv: -kv[1]["count"])],
        "amounts": [{"currency": c, "direction": d, "amount_cents": v[0], "item_count": v[1]} for (c, d), v in sorted(sums.items())],
    }


def month_bounds(month: str) -> tuple[datetime, datetime]:
    """[start, end) of a business month `YYYY-MM`, in UTC. Raises ValueError on anything else."""
    year, mon = (int(x) for x in month.split("-"))
    first = date(year, mon, 1)
    nxt = date(year + (mon == 12), mon % 12 + 1, 1)
    start, end = (datetime(d.year, d.month, d.day, tzinfo=business_tz()).astimezone(UTC) for d in (first, nxt))
    return start, end
