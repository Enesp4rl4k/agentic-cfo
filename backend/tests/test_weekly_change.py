"""Geçen haftadan bu yana ne değişti: every row, the new-data / world split, the missing picture, currencies, a stale
statement, the week boundaries and who may read what."""
from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import pytest_asyncio

from app.core.clock import business_today, pinned
from app.models.cash_radar_snapshot import CashRadarSnapshot
from app.services.weekly_change import (
    NO_PREVIOUS,
    baseline_snapshot,
    week_monday,
)
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_receivable_chase import _member
from tests.weekly_change_helpers import (
    IST,
    URL,
    WEEK_A,
    WEEK_B,
    add_item,
    last_week,
    this_week,
    write_picture,
)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _two_weeks(client, email: str, also_promised: str | None = None):
    owner, org_id, user_id = await kullanici(client, email)
    ids = await last_week(client, org_id)
    with pinned(WEEK_A, tick=False):  # the owner called a customer and was told 12 December
        for key, day in (("promised", "2026-12-12"), *([(also_promised, "2026-12-11")] if also_promised else [])):
            put = await client.put(f"/api/v1/ledger/open-items/{ids[key]}/chase", headers=owner, json={"promised_on": day})
            assert put.status_code == 200
    await this_week(client, org_id, ids, user_id)
    return owner, org_id, user_id, ids


async def _get(client, headers) -> dict:
    with pinned(WEEK_B, tick=False):
        response = await client.get(URL, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _ids(block: dict) -> list[str]:
    return [r["id"] for r in block["records"]]


async def test_no_picture_of_last_week_says_so_and_shows_nothing(client):
    owner, _, _ = await kullanici(client, "degisim-yok@example.com")
    data = await _get(client, owner)
    assert data["rows"] is None
    assert data["previous"] == {"available": False, "sentence": NO_PREVIOUS}
    assert data["week_start"] == "2026-12-14"


async def test_the_baseline_and_the_dates_it_stands_on(client):
    owner, _, _, _ = await _two_weeks(client, "degisim-taban@example.com")
    data = await _get(client, owner)
    previous = data["previous"]
    assert previous["available"] and previous["anchor_date"] == "2026-12-07" and previous["days_apart"] == 7
    assert previous["recorded_at"] == WEEK_A.isoformat()


async def test_bank_balance_per_currency_with_both_dates_and_its_origin(client):
    owner, _, _, ids = await _two_weeks(client, "degisim-bakiye@example.com")
    rows = {r["currency"]: r for r in (await _get(client, owner))["rows"]["balances"]["rows"]}
    try_row = rows["TRY"]
    assert try_row["then"] == {"balance_cents": 100_000_00, "as_of": "2026-12-06"}
    assert try_row["now"] == {"balance_cents": 120_000_00, "as_of": "2026-12-13"}
    assert try_row["diff_cents"] == 20_000_00
    assert try_row["origin"] == "new_data" and try_row["stale"] is False  # the difference is the new statement
    assert ids["new_job"] in [s["id"] for s in try_row["statements"]]
    usd = rows["USD"]  # a currency only one side knows is shown as missing on the other, never compared
    assert usd["then"] is None and usd["now"]["balance_cents"] == 5_000_00 and usd["diff_cents"] is None and usd["origin"] is None


async def test_a_statement_older_than_seven_days_is_said_to_be_stale(client):
    owner, org_id, _ = await kullanici(client, "degisim-eski@example.com")
    await last_week(client, org_id)  # no new statement: the balance still stands on 6 December
    data = await _get(client, owner)
    (row,) = data["rows"]["balances"]["rows"]
    assert row["then"] == row["now"] and row["diff_cents"] == 0 and row["origin"] is None
    assert row["age_days"] == 8 and row["stale"] is True


async def test_collected_and_paid_say_which_news_is_the_worlds(client):
    owner, _, _, ids = await _two_weeks(client, "degisim-tahsil@example.com")
    rows = (await _get(client, owner))["rows"]
    collected = rows["collected"]
    assert _ids(collected) == [ids["paid"]] and collected["records"][0]["origin"] == "world"
    assert collected["totals"] == [{"currency": "TRY", "count": 1, "amount_cents": 10_000_00}]
    assert collected["with_promise"] == 0 and collected["records"][0]["paid_on"] == "2026-12-10"
    paid = rows["payables_paid"]  # dated 5 December, before the picture's day: money that had already moved
    assert _ids(paid) == [ids["payable_paid_early"]] and paid["records"][0]["origin"] == "new_data"
    assert paid["origins"] == {"world": 0, "new_data": 1, "undetermined": 0}


async def test_newly_overdue_separates_a_date_that_passed_from_an_item_we_learned_late(client):
    owner, _, _, ids = await _two_weeks(client, "degisim-vade@example.com")
    rows = (await _get(client, owner))["rows"]
    overdue = {r["id"]: r for r in rows["overdue_receivables"]["records"]}
    assert overdue[ids["falls_due"]]["origin"] == "world" and overdue[ids["falls_due"]]["days_overdue"] == 5
    assert overdue[ids["promised"]]["origin"] == "world"
    assert overdue[ids["late_invoice"]]["origin"] == "new_data"  # not in the picture at all
    assert ids["paid"] not in overdue  # paid, not overdue
    assert rows["overdue_payables"]["is_empty"] is True


async def test_promises_kept_passed_and_new(client):
    owner, org_id, _, ids = await _two_weeks(client, "degisim-soz@example.com")
    with pinned(WEEK_B, tick=False):
        kept = await add_item(client, org_id, 7, due_date=date(2026, 12, 20))
        assert (await client.put(f"/api/v1/ledger/open-items/{kept}/chase", headers=owner,
                                 json={"promised_on": "2026-12-20"})).status_code == 200
    promises = (await _get(client, owner))["rows"]["promises"]
    assert promises["restricted"] is False
    assert _ids(promises["passed"]) == [ids["promised"]] and promises["passed"]["records"][0]["still_open"] is True
    assert promises["passed"]["records"][0]["promised_on"] == "2026-12-12"
    assert promises["kept"]["is_empty"] is True  # nothing was paid on or before a promised day
    assert _ids(promises["new"]) == [kept]  # first written down this week; the 12 December one is older


async def test_a_promise_kept_is_a_payment_on_or_before_the_promised_day(client):
    owner, _, _, ids = await _two_weeks(client, "degisim-sozde@example.com", also_promised="paid")
    data = (await _get(client, owner))["rows"]
    assert _ids(data["promises"]["kept"]) == [ids["paid"]]  # paid on the 10th, promised the 11th
    assert data["collected"]["with_promise"] == 1 and data["collected"]["records"][0]["promised_on"] == "2026-12-11"


async def test_obligations_entering_the_next_14_days(client):
    owner, org_id, _, ids = await _two_weeks(client, "degisim-pencere@example.com")
    with pinned(WEEK_B, tick=False):
        near = await add_item(client, org_id, 8, direction="payable", due_date=date(2026, 12, 22), instrument="cheque")
    entered = (await _get(client, owner))["rows"]["entered_window"]
    by_id = {r["id"]: r for r in entered["records"]}
    assert by_id[near]["origin"] == "new_data" and by_id[near]["instrument"] == "cheque"
    assert ids["payable_far"] not in by_id  # due 25 December: still outside 14 days from the 14th
    assert entered["totals"] == [{"currency": "TRY", "count": 1, "amount_cents": 10_000_00}]


async def test_a_payable_that_was_already_known_further_out_enters_by_the_calendar(client):
    owner, org_id, _ = await kullanici(client, "degisim-takvim@example.com")
    with pinned(WEEK_A, tick=False):
        await add_item(client, org_id, 1, direction="payable", due_date=date(2026, 12, 25))
        await write_picture(client, org_id, date(2026, 12, 7))
    with pinned(WEEK_B, tick=False):
        data = await _get(client, owner)
    (record,) = data["rows"]["entered_window"]["records"]
    assert record["due_date"] == "2026-12-25" and record["origin"] == "world"


async def test_new_data_counts_files_rows_and_what_waits(client):
    owner, _, _, _ = await _two_weeks(client, "degisim-yeniveri@example.com")
    data = (await _get(client, owner))["rows"]["new_data"]
    assert data["files"]["count"] == 2 and {r["label"] for r in data["files"]["records"]} == {"yeni-ekstre.csv", "dolar.csv"}
    assert data["rows_added"] >= 1 and data["waiting"]["now"] == 1 and data["waiting"]["new_since"] == 1
    assert data["is_empty"] is False


async def test_decisions_taken_during_the_week_by_people(client):
    owner, _, _, ids = await _two_weeks(client, "degisim-karar@example.com")
    decided = (await _get(client, owner))["rows"]["decisions"]
    assert decided["restricted"] is False and decided["count"] >= 1
    assert ids["decision"] in _ids(decided) and decided["path"] == "/kararlar"
    assert all(r["label"] for r in decided["records"])


async def test_an_empty_row_says_it_is_empty_and_zeros_are_not_hidden(client):
    owner, org_id, _ = await kullanici(client, "degisim-bos@example.com")
    with pinned(WEEK_A, tick=False):
        await add_item(client, org_id, 1)
        await write_picture(client, org_id, date(2026, 12, 7))
    rows = (await _get(client, owner))["rows"]
    for key in ("collected", "payables_paid", "overdue_receivables", "entered_window"):
        assert rows[key]["is_empty"] is True and rows[key]["count"] == 0 and rows[key]["totals"] == []
    assert rows["new_data"]["is_empty"] is True and rows["balances"]["rows"] == []


async def test_two_currencies_are_never_added_together(client):
    owner, org_id, _ = await kullanici(client, "degisim-doviz@example.com")
    with pinned(WEEK_A, tick=False):
        usd = await add_item(client, org_id, 1, currency="USD", amount_cents=300_00, due_date=date(2026, 12, 10))
        lira = await add_item(client, org_id, 2, amount_cents=700_00, due_date=date(2026, 12, 10))
        await write_picture(client, org_id, date(2026, 12, 7))
    with pinned(WEEK_B, tick=False):
        from tests.weekly_change_helpers import settle

        await settle(client, org_id, usd, date(2026, 12, 11))
        await settle(client, org_id, lira, date(2026, 12, 11))
    collected = (await _get(client, owner))["rows"]["collected"]
    assert collected["totals"] == [{"currency": "TRY", "count": 1, "amount_cents": 700_00},
                                   {"currency": "USD", "count": 1, "amount_cents": 300_00}]


async def test_the_same_week_is_the_same_answer(client):
    owner, _, _, _ = await _two_weeks(client, "degisim-ayni@example.com")
    first = await _get(client, owner)
    assert await _get(client, owner) == first


# -- week boundaries (Europe/Istanbul): the baseline is the previous Monday..Sunday ------------------------------

@pytest.mark.parametrize(("today", "monday"), [
    (date(2026, 12, 14), date(2026, 12, 14)),  # a Monday is its own week's Monday
    (date(2026, 12, 13), date(2026, 12, 7)),   # Sunday belongs to the week that began on the 7th
    (date(2027, 1, 1), date(2026, 12, 28)),    # year change: Friday 1 January, week of 28 December
    (date(2028, 2, 29), date(2028, 2, 28)),    # 29 February
    (date(2028, 3, 1), date(2028, 2, 28)),
])
def test_week_monday(today, monday):
    assert week_monday(today) == monday


async def _snapshot(client, org_id: str, anchor: date, at: datetime) -> str:
    async with client._maker() as db:
        row = CashRadarSnapshot(org_id=org_id, anchor_date=anchor, snapshot_hash=f"h-{anchor}-{at.hour}",
                                snapshot_json={}, created_at=at)
        db.add(row)
        await db.commit()
        return row.id


@pytest.mark.parametrize(("instant", "expected_anchor"), [
    # Monday 00:00 Istanbul is Sunday 21:00 UTC: the week has already turned, so Sunday's picture is last week's.
    (datetime(2026, 12, 14, 0, 0, tzinfo=IST), date(2026, 12, 7)),
    # One minute earlier it is still Sunday: this week is the one that began on the 7th, last week's picture is 30 Nov.
    (datetime(2026, 12, 13, 23, 59, tzinfo=IST), date(2026, 11, 30)),
    (datetime(2027, 1, 4, 0, 0, tzinfo=IST), date(2026, 12, 28)),   # year change
    (datetime(2028, 2, 29, 12, 0, tzinfo=IST), date(2028, 2, 21)),  # 29 February
])
async def test_the_baseline_follows_the_business_week(client, instant, expected_anchor):
    _, org_id, _ = await kullanici(client, f"degisim-sinir-{instant:%Y%m%d%H%M}@example.com")
    for anchor in (date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 28), date(2028, 2, 21), date(2028, 2, 22)):
        await _snapshot(client, org_id, anchor, datetime(anchor.year, anchor.month, anchor.day, 5, tzinfo=UTC))
    with pinned(instant.astimezone(UTC), tick=False):
        async with client._maker() as db:
            snap = await baseline_snapshot(db, org_id, week_monday(business_today()))
    assert snap is not None and snap.anchor_date == expected_anchor  # the earliest day of the previous week


async def test_the_latest_write_of_that_day_is_what_the_owner_saw(client):
    _, org_id, _ = await kullanici(client, "degisim-son@example.com")
    first = datetime(2026, 12, 7, 5, tzinfo=UTC)
    await _snapshot(client, org_id, date(2026, 12, 7), first)
    later = await _snapshot(client, org_id, date(2026, 12, 7), datetime(2026, 12, 7, 15, tzinfo=UTC))
    async with client._maker() as db:
        assert (await baseline_snapshot(db, org_id, date(2026, 12, 14))).id == later


# -- who may read ----------------------------------------------------------------------------------------------

async def test_a_read_only_member_is_refused_it_is_not_on_the_viewer_allowlist(client):
    _, org_id, _, _ = await _two_weeks(client, "degisim-izleyici@example.com")
    viewer = await _member(client, "degisim-izleyici-uye@example.com", org_id, "viewer")
    with pinned(WEEK_B, tick=False):
        response = await client.get(URL, headers=viewer)
    assert response.status_code == 403  # the file names, the decision record and the owner's statements are not a viewer's to read


async def test_a_role_that_may_not_read_statements_gets_the_figures_without_them(client):
    owner, org_id, _, _ = await _two_weeks(client, "degisim-analist@example.com")
    analyst = await _member(client, "degisim-analist-uye@example.com", org_id, "analyst")
    rows = (await _get(client, analyst))["rows"]
    assert rows["promises"] == {"restricted": True}
    assert rows["collected"]["with_promise"] is None and "promised_on" not in rows["collected"]["records"][0]


async def test_another_organisation_sees_none_of_it(client):
    _, org_id, _, _ = await _two_weeks(client, "degisim-a@example.com")
    other, other_org, _ = await kullanici(client, "degisim-b@example.com")
    data = await _get(client, other)
    assert data["rows"] is None and org_id != other_org
    async with client._maker() as db:
        assert (await baseline_snapshot(db, other_org, date(2026, 12, 14))) is None


async def test_a_member_without_an_organisation_is_refused(client):
    headers, _, _ = await kullanici(client, "degisim-orgsuz@example.com", attach_org=False)
    assert (await client.get(URL, headers=headers)).status_code == 400
    assert (await client.get(URL)).status_code in (401, 403)


async def test_roles_that_open_bu_hafta_open_this(client):
    _, org_id, _, _ = await _two_weeks(client, "degisim-roller@example.com")
    for role in ("owner", "admin", "cfo", "smmm", "analyst"):
        member = await _member(client, f"degisim-{role}@example.com", org_id, role)
        data = await _get(client, member)
        assert data["rows"] is not None, role
