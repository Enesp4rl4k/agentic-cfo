"""Bülten kararının sonradan banka kaydında görünen sonucu: ne saklandı, nasıl okunur, neyi asla söylemez."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

import pytest_asyncio

from app.models.decision_log import DecisionLog
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.payment_plan_change import PaymentPlanChange
from app.services.decision_outcome import (
    CONFIRMED,
    NOT_YET,
    PARTIAL,
    UNKNOWN,
    Payment,
    briefing_outcomes,
    compute_outcome,
)
from app.services.monday_briefing import assemble_monday_briefing, record_briefing_response
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement as _statement
from tests.radar_helpers import upload as _upload

ANCHOR = date(2025, 2, 1)
TODAY = date(2025, 2, 20)
RESPONDED = "2025-02-03T09:00:00+00:00"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _expected(items, action="collection_followup", **extra):
    return {"source": "monday_briefing", "action_type": action, "shown_on": ANCHOR.isoformat(),
            "open_item_ids": [i["id"] for i in items], "open_items": items, **extra}


def _item(id_="a", cents=60000_00, currency="TRY", expected_date="2025-02-05", direction="receivable"):
    return {"id": id_, "direction": direction, "due_date": expected_date, "expected_date": expected_date,
            "amount_cents": cents, "currency": currency}


def _pay(id_="a", cents=60000_00, on=date(2025, 2, 12)):
    return Payment(id_, cents, on)


def test_fully_collected() -> None:
    out = compute_outcome(_expected([_item()]), RESPONDED, {"a"}, [_pay()], {}, TODAY)
    line = out["currencies"][0]
    assert out["status"] == CONFIRMED and line["status"] == CONFIRMED
    assert (line["expected_cents"], line["matched_cents"], line["matched_on"]) == (60000_00, 60000_00, "2025-02-12")
    assert line["overdue_days"] == 0 and line["before_response"] is False
    assert not {"success", "caused_by", "because"} & (set(out) | set(line))  # no verdict, no cause


def test_partial_and_overdue_days_apart() -> None:
    out = compute_outcome(_expected([_item()]), RESPONDED, {"a"}, [_pay(cents=20000_00)], {}, TODAY)
    line = out["currencies"][0]
    assert out["status"] == PARTIAL and line["matched_cents"] == 20000_00
    assert line["due_on"] == "2025-02-05" and line["overdue_days"] == 15


def test_a_proposed_match_never_counts() -> None:
    # the loader hands over confirmed matches only; with none, it is "not yet", with the overdue days apart
    out = compute_outcome(_expected([_item()]), RESPONDED, {"a"}, [], {}, TODAY)
    assert out["status"] == NOT_YET and out["currencies"][0]["matched_cents"] == 0
    assert out["currencies"][0]["overdue_days"] == 15 and out["currencies"][0]["matched_on"] is None


def test_not_yet_before_the_date_is_not_overdue() -> None:
    out = compute_outcome(_expected([_item(expected_date="2025-03-01")]), RESPONDED, {"a"}, [], {}, TODAY)
    assert out["status"] == NOT_YET and out["currencies"][0]["overdue_days"] == 0


def test_currencies_are_kept_apart() -> None:
    items = [_item("a", 100_00, "TRY"), _item("b", 50_00, "USD")]
    out = compute_outcome(_expected(items), RESPONDED, {"a", "b"}, [_pay("a", 100_00), _pay("b", 10_00)], {}, TODAY)
    by = {line["currency"]: line for line in out["currencies"]}
    assert by["TRY"]["status"] == CONFIRMED and by["TRY"]["matched_cents"] == 100_00
    assert by["USD"]["status"] == PARTIAL and by["USD"]["expected_cents"] == 50_00
    assert len(out["currencies"]) == 2 and out["status"] == PARTIAL  # mixed, never a summed figure


def test_an_old_row_without_ids_is_unknown() -> None:
    old = {"source": "monday_briefing", "action_type": "early_collection", "expected_amount_cents": 60000_00}
    out = compute_outcome(old, RESPONDED, set(), [_pay()], {}, TODAY)
    assert out["status"] == UNKNOWN and out["unknown_reason"] == "no_item_ids" and out["currencies"] == []


def test_a_deleted_item_is_unknown() -> None:
    out = compute_outcome(_expected([_item()]), RESPONDED, set(), [_pay()], {}, TODAY)
    assert out["status"] == UNKNOWN and out["unknown_reason"] == "items_missing"


def test_one_missing_item_is_counted_not_hidden() -> None:
    out = compute_outcome(_expected([_item("a"), _item("b")]), RESPONDED, {"a"}, [_pay("a")], {}, TODAY)
    assert out["status"] == CONFIRMED and out["missing_item_count"] == 1


def test_money_before_the_answer_is_reported_and_flagged() -> None:
    out = compute_outcome(_expected([_item()]), RESPONDED, {"a"}, [_pay(on=date(2025, 2, 2))], {}, TODAY)
    line = out["currencies"][0]
    assert line["status"] == CONFIRMED and line["before_response"] is True


def test_money_before_the_briefing_was_shown_is_not_its_outcome() -> None:
    out = compute_outcome(_expected([_item()]), RESPONDED, {"a"}, [_pay(on=date(2025, 1, 20))], {}, TODAY)
    assert out["status"] == NOT_YET and out["currencies"][0]["matched_cents"] == 0


def test_overpayment_of_one_item_does_not_cover_another() -> None:
    items = [_item("a", 100_00), _item("b", 100_00)]
    out = compute_outcome(_expected(items), RESPONDED, {"a", "b"}, [_pay("a", 500_00)], {}, TODAY)
    assert out["currencies"][0]["matched_cents"] == 100_00 and out["status"] == PARTIAL


def test_financing_has_no_item_so_unknown() -> None:
    out = compute_outcome(_expected([], action="financing"), RESPONDED, set(), [], {}, TODAY)
    assert out["status"] == UNKNOWN and out["kind"] is None


def _defer(plan, payments):
    item = _item("p", 40000_00, expected_date="2025-02-10", direction="payable")
    ex = _expected([item], action="defer_payment", original_due_date="2025-02-10")
    return compute_outcome(ex, RESPONDED, {"p"}, payments, plan, TODAY)["deferral"]


def test_deferral_paid_on_or_after_the_new_date() -> None:
    d = _defer({"p": date(2025, 2, 17)}, [_pay("p", 40000_00, date(2025, 2, 17))])
    assert d["state"] == "paid_on_or_after_new_date" and d["original_due_date"] == "2025-02-10"
    assert d["new_date"] == "2025-02-17" and d["paid_on"] == "2025-02-17"


def test_deferral_paid_before_the_new_date_not_yet_and_unknown() -> None:
    assert _defer({"p": date(2025, 2, 17)}, [_pay("p", 40000_00, date(2025, 2, 11))])["state"] == "paid_before_new_date"
    assert _defer({"p": date(2025, 2, 17)}, [])["state"] == NOT_YET
    assert _defer({}, [_pay("p", 40000_00, date(2025, 2, 11))])["state"] == UNKNOWN  # no approved new date recorded


# --- stored references, through the real briefing -------------------------------------------------------------

async def _briefing_with_receivable(client, org_id):
    await _upload(client, org_id, {"amount_cents": 10000_00, "transaction_date": "2025-01-31", "type": "income",
                                   "description": "Bakiye"}, meta=_statement("2025-01-31", 10000_00))
    async with client._maker() as db:
        item = OpenItem(org_id=org_id, direction="receivable", document_id="INV-R-1", counterparty="Müşteri A",
                        amount_cents=60000_00, issue_date=date(2025, 1, 15), due_date=date(2025, 2, 5))
        db.add(item)
        await db.commit()
        return item.id


async def test_the_decision_stores_what_the_action_was_about_and_keeps_it(client) -> None:
    _, org_id, user_id = await kullanici(client, "o@refs.example.com")
    item_id = await _briefing_with_receivable(client, org_id)
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
        assert briefing.action_type == "collection_followup"
        first = await record_briefing_response(db, org_id=org_id, user_id=user_id, briefing=briefing, response="done",
                                               seen_fingerprint=briefing.fingerprint)
        frozen = dict(first.expected)
        again = await record_briefing_response(db, org_id=org_id, user_id=user_id, briefing=briefing,
                                               response="dismissed", seen_fingerprint=briefing.fingerprint)
        assert again.id == first.id and again.expected == frozen  # expected is never rewritten
    assert frozen["open_item_ids"] == [item_id] and frozen["shown_on"] == ANCHOR.isoformat()
    ref = frozen["open_items"][0]
    assert (ref["amount_cents"], ref["currency"], ref["due_date"], ref["direction"]) == (60000_00, "TRY", "2025-02-05", "receivable")


async def test_end_to_end_confirmed_and_proposed_matches(client) -> None:
    _, org_id, user_id = await kullanici(client, "o@e2e.example.com")
    item_id = await _briefing_with_receivable(client, org_id)
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
        await record_briefing_response(db, org_id=org_id, user_id=user_id, briefing=briefing, response="done",
                                       seen_fingerprint=briefing.fingerprint)
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item_id, ledger_row_id=str(uuid.uuid4()), amount_cents=60000_00,
                             method="x", status="proposed", matched_on=date(2025, 2, 12)))
        await db.commit()
        rows, total = await briefing_outcomes(db, org_id, today=TODAY)
        assert total == 1 and rows[0]["outcome"]["status"] == NOT_YET  # proposed is not counted
        assert rows[0]["owner_statement"]["label"] == "Sahibin beyanı" and rows[0]["owner_statement"]["verified"] is False
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item_id, ledger_row_id=str(uuid.uuid4()), amount_cents=60000_00,
                             method="x", status="confirmed", matched_on=date(2025, 2, 12)))
        await db.commit()
        rows, _ = await briefing_outcomes(db, org_id, today=TODAY)
        assert rows[0]["outcome"]["status"] == CONFIRMED
        assert rows[0]["outcome"]["currencies"][0]["matched_on"] == "2025-02-12"
        await db.delete(await db.get(OpenItem, item_id))
        await db.commit()
        rows, _ = await briefing_outcomes(db, org_id, today=TODAY)
        assert rows[0]["outcome"]["status"] == UNKNOWN


async def test_plan_change_reaches_the_deferral(client) -> None:
    _, org_id, _ = await kullanici(client, "o@plan.example.com")
    ex = _expected([_item("p", 40000_00, expected_date="2025-02-10", direction="payable")], action="defer_payment",
                   original_due_date="2025-02-10")
    async with client._maker() as db:
        db.add(OpenItem(id="p", org_id=org_id, direction="payable", document_id="INV-P-1", amount_cents=40000_00,
                        issue_date=date(2025, 1, 1), due_date=date(2025, 2, 10)))
        db.add(PaymentPlanChange(org_id=org_id, open_item_id="p", from_date=date(2025, 2, 10), to_date=date(2025, 2, 17),
                                 status="approved", requested_by="u", decided_at=datetime(2025, 2, 4, tzinfo=UTC)))
        db.add(DecisionLog(org_id=org_id, job_id="j", topic="t", chosen_option_id="briefing_done",
                           chosen_option_label="Yaptım", expected=ex, actual={"owner_response": "done", "responded_at": RESPONDED}))
        await db.flush()
        rows, _ = await briefing_outcomes(db, org_id, today=TODAY)
    assert rows[0]["outcome"]["deferral"]["new_date"] == "2025-02-17"


async def test_another_organisation_sees_nothing(client) -> None:
    a_headers, a_org, a_user = await kullanici(client, "a@tenant.example.com")
    b_headers, _, _ = await kullanici(client, "b@tenant.example.com")
    await _briefing_with_receivable(client, a_org)
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, a_org, anchor_date=ANCHOR)
        await record_briefing_response(db, org_id=a_org, user_id=a_user, briefing=briefing, response="done",
                                       seen_fingerprint=briefing.fingerprint)
        await db.commit()
    mine = (await client.get("/api/v1/decision-outcomes", headers=a_headers)).json()
    assert mine["meta"]["total"] == 1 and mine["data"][0]["outcome"]["currencies"][0]["expected_cents"] == 60000_00
    theirs = (await client.get("/api/v1/decision-outcomes", headers=b_headers)).json()
    assert theirs["data"] == [] and theirs["meta"]["total"] == 0
    assert (await client.get("/api/v1/decision-outcomes?limit=1000", headers=a_headers)).status_code == 422
    assert (await client.get("/api/v1/decision-outcomes")).status_code in (401, 403)


async def test_the_payload_carries_the_frozen_text_and_week_and_null_for_an_old_record(client) -> None:
    _, org_id, user_id = await kullanici(client, "o@shown.example.com")
    await _briefing_with_receivable(client, org_id)
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
        log = await record_briefing_response(db, org_id=org_id, user_id=user_id, briefing=briefing, response="done",
                                             seen_fingerprint=briefing.fingerprint)
        # A record written before the text and week were kept: only what it has, nothing rebuilt.
        db.add(DecisionLog(org_id=org_id, job_id=log.job_id, topic="eski", chosen_option_id="briefing_done",
                           chosen_option_label="Yaptım", expected={"source": "monday_briefing", "action_type": "collection_followup"},
                           actual={"owner_response": "done", "responded_at": RESPONDED}))
        await db.commit()
        rows, total = await briefing_outcomes(db, org_id, today=TODAY)
    assert total == 2
    new = next(r for r in rows if r["topic"] != "eski")
    old = next(r for r in rows if r["topic"] == "eski")
    assert new["shown_text"] == briefing.full_text == log.expected["shown_text"] and new["shown_text"]
    assert new["week_start"] == briefing.week_start == ANCHOR.isoformat()
    assert old["shown_text"] is None and old["week_start"] is None


async def test_the_route_returns_shown_text_and_week_start(client) -> None:
    headers, org_id, user_id = await kullanici(client, "o@route-shown.example.com")
    await _briefing_with_receivable(client, org_id)
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
        await record_briefing_response(db, org_id=org_id, user_id=user_id, briefing=briefing, response="done",
                                       seen_fingerprint=briefing.fingerprint)
        await db.commit()
    row = (await client.get("/api/v1/decision-outcomes", headers=headers)).json()["data"][0]
    assert row["shown_text"] == briefing.full_text and row["week_start"] == ANCHOR.isoformat()
