"""The customers' promised days in the Monday briefing, the e-mail, /bu-hafta and the frozen reference.

The briefing week is the radar's first week (anchor .. anchor+6). The anchor is set in the future so a promise can
be written through the API (a promise may not be more than 14 days in the past) and a bank match can still be dated
after the owner's call, as it is in real life.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest_asyncio
from sqlalchemy import select

from app.core.clock import business_today
from app.models.decision_log import DecisionLog
from app.models.open_item import OpenItem
from app.models.outbox_message import OutboxMessage
from app.services import briefing_promises
from app.services.briefing_delivery import enqueue_briefing_emails
from app.services.cash_radar import compute_cash_radar
from app.services.monday_briefing import (
    assemble_monday_briefing,
    briefing_fingerprint,
    record_briefing_response,
)
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement, upload
from tests.test_receivable_chase import _chase, _item, _member
from tests.test_receivable_promise import _match

TODAY = business_today()
ANCHOR = TODAY + timedelta(days=14)          # the briefing week: ANCHOR .. ANCHOR+6; the week before: ANCHOR-7 .. ANCHOR-1
BRIEFING = "/api/v1/briefing/monday"


def _day(offset: int):
    return ANCHOR + timedelta(days=offset)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _company(client, email: str):
    owner, org_id, user_id = await kullanici(client, email)
    await upload(client, org_id, {"amount_cents": 50_000_00, "transaction_date": "2025-01-31", "type": "income"},
                 meta=statement("2025-01-31", 50_000_00))
    return owner, org_id, user_id


async def _promise(client, owner, item: str, day, note: str | None = None) -> None:
    body = {"promised_on": day.isoformat(), **({"note": note} if note else {})}
    assert (await client.put(_chase(item), headers=owner, json=body)).status_code == 200


async def _settle(client, *items: str) -> None:
    """The item is paid after the promise was written: a promise can only be recorded on an open receivable."""
    async with client._maker() as db:
        for item in items:
            (await db.get(OpenItem, item)).status = "settled"
        await db.commit()


async def _section(client, org_id: str, anchor=ANCHOR) -> dict:
    async with client._maker() as db:
        return await briefing_promises.promise_section(db, org_id, anchor, anchor + timedelta(days=6))


async def test_the_three_groups_and_their_week_edges(client):
    owner, org_id, _ = await _company(client, "soz-gruplar@example.com")
    monday = await _item(client, org_id, n=1, counterparty="Pazartesi AS", amount_cents=100_00)
    sunday = await _item(client, org_id, n=2, counterparty="Pazar AS", amount_cents=200_00)
    next_monday = await _item(client, org_id, n=3, counterparty="Sonraki AS", amount_cents=300_00)
    late = await _item(client, org_id, n=4, counterparty="Gecikmis AS", amount_cents=400_00)
    on_time = await _item(client, org_id, n=5, counterparty="Sozunde AS", amount_cents=500_00)
    paid_late = await _item(client, org_id, n=6, counterparty="Gec Odeyen AS", amount_cents=600_00)
    for item, day in ((monday, _day(0)), (sunday, _day(6)), (next_monday, _day(7)), (late, _day(-3)),
                      (on_time, _day(-4)), (paid_late, _day(-4))):
        await _promise(client, owner, item, day)
    await _settle(client, on_time, paid_late)
    await _match(client, org_id, on_time, _day(-5))      # paid the day before the promised day
    await _match(client, org_id, paid_late, _day(-2))    # paid after it: stated nowhere, it is not "in its word"

    section = await _section(client, org_id)
    assert [r["counterparty"] for r in section["this_week"]["items"]] == ["Pazartesi AS", "Pazar AS"]  # Monday in, next Monday out
    assert [(r["counterparty"], r["days_since_promise"]) for r in section["broken"]["items"]] == [("Gecikmis AS", 3)]
    kept = section["kept"]["items"]
    assert [(r["counterparty"], r["promised_on"], r["matched_on"]) for r in kept] == [
        ("Sozunde AS", _day(-4).isoformat(), _day(-5).isoformat())]
    assert section["is_empty"] is False and section["previous_week_start"] == _day(-7).isoformat()
    # The promise changed no amount and no status.
    assert [r["amount_cents"] for r in section["this_week"]["items"]] == [100_00, 200_00]


async def test_a_moved_promise_counts_its_changes_and_uses_the_latest_day(client):
    owner, org_id, _ = await _company(client, "soz-ertelenen@example.com")
    item = await _item(client, org_id, counterparty="Ertelenen AS")
    await _promise(client, owner, item, _day(-6))
    await _promise(client, owner, item, _day(-5))
    await _promise(client, owner, item, _day(-5), note="aynı gün")   # same day again: not a move
    await _promise(client, owner, item, _day(2))
    section = await _section(client, org_id)
    assert section["broken"]["items"] == []
    (row,) = section["this_week"]["items"]
    assert (row["promised_on"], row["moved"], row["recorded_by"]) == (_day(2).isoformat(), 2, "T")
    assert briefing_promises.promise_moves([]) == 0
    assert briefing_promises.promise_moves([
        {"kind": "chased", "promised_on": "2026-01-01"}, {"kind": "chase_withdrawn", "promised_on": None},
        {"kind": "chased", "promised_on": "2026-01-05"}]) == 1


async def test_a_matched_item_leaves_the_open_groups_and_a_withdrawn_mark_is_not_a_promise(client):
    owner, org_id, _ = await _company(client, "soz-eslesen@example.com")
    paid = await _item(client, org_id, n=1, counterparty="Odedi AS")
    withdrawn = await _item(client, org_id, n=2, counterparty="Vazgecildi AS")
    bare = await _item(client, org_id, n=3, counterparty="Sozsuz AS")
    await _promise(client, owner, paid, _day(1))
    await _settle(client, paid)
    await _promise(client, owner, withdrawn, _day(2))
    assert (await client.delete(_chase(withdrawn), headers=owner)).status_code == 200
    assert (await client.put(_chase(bare), headers=owner, json={"note": "aradım"})).status_code == 200
    section = await _section(client, org_id)
    assert section["is_empty"] is True and briefing_promises.section_lines(section) == []


async def test_amounts_stay_in_their_own_currency_and_are_totalled_per_currency(client):
    owner, org_id, _ = await _company(client, "soz-para@example.com")
    for n, (cents, code) in enumerate(((100_00, "TRY"), (250_00, "TRY"), (70_00, "USD"), (30_00, "EUR")), start=1):
        item = await _item(client, org_id, n=n, amount_cents=cents, currency=code, counterparty=f"Cari {n}")
        await _promise(client, owner, item, _day(n))
    totals = (await _section(client, org_id))["this_week"]["totals"]
    assert totals == [{"currency": "EUR", "count": 1, "amount_cents": 30_00},
                      {"currency": "TRY", "count": 2, "amount_cents": 350_00},
                      {"currency": "USD", "count": 1, "amount_cents": 70_00}]
    text = "\n".join(briefing_promises.section_lines(await _section(client, org_id)))
    assert "Toplam: 30,00 EUR, ₺350,00, 70,00 USD" in text


async def test_the_briefing_carries_the_section_and_a_company_without_promises_has_an_empty_one(client):
    owner, org_id, _ = await _company(client, "soz-bulten@example.com")
    async with client._maker() as db:
        assert (await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)).promises["is_empty"] is True
    item = await _item(client, org_id, counterparty="Bulten AS", amount_cents=900_00)
    await _promise(client, owner, item, _day(1))
    data = (await client.get(BRIEFING, headers=owner, params={"anchor_date": ANCHOR.isoformat()})).json()["data"]
    assert [r["counterparty"] for r in data["promises"]["this_week"]["items"]] == ["Bulten AS"]
    assert data["promises"]["this_week"]["items"][0]["path"] == f"/bu-hafta#soz-{item}"


async def test_a_viewer_is_not_shown_the_promises_and_the_fingerprint_ignores_them(client):
    owner, org_id, _ = await _company(client, "soz-izleyici@example.com")
    item = await _item(client, org_id, counterparty="Gizli AS")
    viewer = await _member(client, "soz-izleyici-v@example.com", org_id, "viewer")
    params = {"anchor_date": ANCHOR.isoformat()}
    await _promise(client, owner, item, _day(1))
    seen = (await client.get(BRIEFING, headers=viewer, params=params)).json()
    assert seen["data"]["promises"] is None and "Gizli AS" not in str(seen["data"]["promises"])
    mine = (await client.get(BRIEFING, headers=owner, params=params)).json()["data"]
    assert mine["promises"]["is_empty"] is False
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    assert briefing_fingerprint(replace(briefing, promises=None)) == briefing.fingerprint  # the answer guard is the action, not the lines


async def test_the_email_names_the_groups_with_two_dates_and_no_cause(client):
    owner, org_id, _ = await _company(client, "soz-eposta@example.com")
    coming = await _item(client, org_id, n=1, counterparty="Gelecek AS", amount_cents=1_250_00, currency="USD")
    passed = await _item(client, org_id, n=2, counterparty="Gecen AS", amount_cents=400_00)
    kept = await _item(client, org_id, n=3, counterparty="Sozunde AS", amount_cents=800_00)
    await _promise(client, owner, coming, _day(1))
    await _promise(client, owner, passed, _day(-6))
    await _promise(client, owner, passed, _day(-2))
    await _promise(client, owner, kept, _day(-4))
    await _settle(client, kept)
    await _match(client, org_id, kept, _day(-5))
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
        await enqueue_briefing_emails(db, org_id, briefing, anchor_date=ANCHOR)
        await db.commit()
        body = (await db.execute(select(OutboxMessage).where(OutboxMessage.org_id == org_id))).scalar_one().body
    from app.config import get_settings
    link = get_settings().frontend_url.rstrip("/")
    block = body[body.index("Bu hafta söz verilen tahsilatlar"):body.index("Toplam: ₺800,00") + len("Toplam: ₺800,00")]
    day = lambda offset: briefing_promises.tr_date(_day(offset).isoformat())  # noqa: E731
    assert block == "\n\n".join([
        "Bu hafta söz verilen tahsilatlar\n"
        f"- Gelecek AS: 1.250,00 USD; söz verilen tarih: {day(1)}; kaydeden: T {link}/bu-hafta#soz-{coming}\n"
        "Toplam: 1.250,00 USD",
        "Sözü geçenler (söz verilen tarih geçti, alacak hâlâ açık)\n"
        f"- Gecen AS: ₺400,00; söz verilen tarih: {day(-2)}; üzerinden 2 gün geçti; söz tarihi 1 kez değişti; kaydeden: T {link}/bu-hafta#soz-{passed}\n"
        "Toplam: ₺400,00",
        "Sözünde ödeyenler, geçen hafta (söz verilen tarih ve bankada eşleşen ödeme tarihi)\n"
        f"- Sozunde AS: ₺800,00; söz verilen tarih: {day(-4)}; bankada eşleşen ödeme: {day(-5)} {link}/bu-hafta#soz-{kept}\n"
        "Toplam: ₺800,00",
    ])
    for word in ("bu yüzden", "sayesinde", "çünkü", "aradığınız için"):
        assert word not in body


async def test_with_nothing_to_say_the_email_has_no_promise_section(client):
    _, org_id, _ = await _company(client, "soz-bos-eposta@example.com")
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
        await enqueue_briefing_emails(db, org_id, briefing, anchor_date=ANCHOR)
        await db.commit()
        body = (await db.execute(select(OutboxMessage).where(OutboxMessage.org_id == org_id))).scalar_one().body
    assert "söz" not in body.lower().replace("sözcük", "")


async def test_the_answer_freezes_the_promise_lines_that_were_shown(client):
    owner, org_id, user_id = await _company(client, "soz-donmus@example.com")
    item = await _item(client, org_id, counterparty="Donmus AS", amount_cents=700_00)
    await _promise(client, owner, item, _day(2))
    from app.models.analysis_job import AnalysisJob, JobStatus
    async with client._maker() as db:
        db.add(AnalysisJob(filename="a.csv", file_path="/a.csv", file_type="csv", org_id=org_id, status=JobStatus.COMPLETED))
        await db.commit()
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
        if briefing.action_title:
            log = await record_briefing_response(db, org_id=org_id, user_id=user_id, briefing=briefing,
                                                 response="done", seen_fingerprint=briefing.fingerprint)
            await db.commit()
            row = (await db.execute(select(DecisionLog).where(DecisionLog.id == log.id))).scalar_one()
            assert row.expected["shown_text"].startswith(briefing.full_text)
            assert "Donmus AS: 700,00" in row.expected["shown_text"] or "₺700,00" in row.expected["shown_text"]
            assert row.expected["promises_shown"]["this_week"] == [
                {"open_item_id": item, "amount_cents": 700_00, "currency": "TRY",
                 "promised_on": _day(2).isoformat(), "matched_on": None}]
        else:   # no action to answer in this state: the text a person would be shown still carries the lines
            assert "Donmus AS" in briefing_promises.shown_text(briefing.full_text, briefing.promises)


async def test_the_radar_ignores_promises_and_says_so(client):
    owner, org_id, _ = await _company(client, "soz-radar-yok@example.com")
    item = await _item(client, org_id, counterparty="Radar AS", amount_cents=500_00)
    await _item(client, org_id, n=2, counterparty="Dolar AS", amount_cents=60_00, currency="USD")
    async with client._maker() as db:
        before = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
    assert not [x for x in before.not_included if "Söz verilen" in x]
    await _promise(client, owner, item, _day(1))
    async with client._maker() as db:
        after = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
    said = [x for x in after.not_included if x.startswith("Söz verilen tahsilat tarihleri nakit öngörüsüne katılmadı")]
    assert len(said) == 1 and "₺500,00" in said[0]
    # Only the line differs: no week, no balance, no item moved.
    a, b = before.to_dict(), after.to_dict()
    assert [x for x in b.pop("not_included") if x not in a["not_included"]] == said
    a.pop("not_included")
    assert a == b
