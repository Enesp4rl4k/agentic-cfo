"""The short Monday e-mail: what it may say, that nothing is queued while it is off, once per company and week.

No network: the outbox rows are read, never delivered. The clock is pinned where the day matters.
"""
from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.core import clock, degraded
from app.models.held_transaction import HeldTransaction
from app.models.open_item import OpenItem
from app.models.organization import OrgMembership
from app.models.outbox_message import OutboxMessage
from app.services import monday_email_queue as queue
from app.services.briefing_delivery import enqueue_briefing_emails
from app.services.monday_briefing import assemble_monday_briefing
from app.services.monday_email import Balance, EmailData, Payment, build, render_html, render_text
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement, upload

MONDAY = date(2026, 11, 30)  # ISO week 2026-W49
URL = "/api/v1/briefing/monday/email-preview"
NAMES = ("Uydurma Tedarik A.Ş.", "Hayali Müşteri Ltd.", "TR00 0000 0000 0000 0000 0000 00", "Kira - Deneme Emlak")


def _data(**over) -> EmailData:
    base = {"week_start": "2026-11-30", "week_end": "2026-12-06", "has_data": True,
            "balances": (Balance("TRY", 1_250_000_00, "2026-11-27"),)}
    return EmailData(**{**base, **over})


def _text(data: EmailData) -> str:
    mail = build(data, app_url="https://app.example.test/", brand="Tiphys")
    assert mail is not None
    return render_text(mail)


def test_each_currency_on_its_own_line_and_never_added() -> None:
    text = _text(_data(
        balances=(Balance("TRY", 1_000_00, "2026-11-27"), Balance("USD", 2_000_00, "2026-11-27")),
        payments=(Payment("TRY", 300_00, "2026-12-01", "Fatura ödemesi"), Payment("TRY", 100_00, "2026-12-02", "Çek"),
                  Payment("USD", 50_00, "2026-12-03", "Fatura ödemesi")),
    ))
    assert "TRY: ₺1.000,00 (27 Kasım 2026 ekstresi)" in text
    assert "USD: 2.000,00 USD (27 Kasım 2026 ekstresi)" in text
    assert "TRY toplamı: ₺400,00" in text
    assert "3.000,00" not in text and "450,00" not in text


def test_payments_without_a_known_currency_are_listed_and_never_added() -> None:
    text = _text(_data(
        balances=(Balance("TRY", 1_000_00, "2026-11-27"), Balance("", None)),
        payments=tuple(Payment("", (i + 1) * 10_00, "2026-12-01", "Fatura ödemesi") for i in range(7)),
    ))
    assert "Para birimi bilinmiyor: bilinmiyor" in text
    assert "Fatura ödemesi, 70,00 (para birimi bilinmiyor)" in text
    assert "Diğer 2 ödeme (para birimi bilinmiyor, toplanmadı)" in text
    assert "toplamı" not in text and "280,00" not in text and "30,00\n" not in text  # 280 = all seven, 30 = the two left out


def test_a_held_row_whose_currency_is_not_a_code_does_not_print_it() -> None:
    sentence = queue.held_sentence({
        "amount_cents": 1_00, "currency": "EURO!", "transaction_date": "2026-11-20", "hold_reasons": ["direction_unknown"],
    })
    assert "1,00 (para birimi bilinmiyor) tutarındaki" in sentence
    assert "EURO" not in sentence


def test_the_week_starts_on_its_monday() -> None:
    assert queue.week_start(date(2026, 11, 30)) == MONDAY
    assert queue.week_start(date(2026, 12, 2)) == MONDAY
    assert queue.week_start(date(2026, 12, 6)) == MONDAY
    assert queue.week_start(date(2026, 12, 7)) == date(2026, 12, 7)


def test_an_unknown_balance_says_so_and_is_not_zero() -> None:
    text = _text(_data(balances=(Balance("TRY", None),)))
    assert "TRY: bilinmiyor" in text
    assert "₺0" not in text


def test_an_estimated_payment_says_what_it_rests_on() -> None:
    text = _text(_data(payments=(
        Payment("TRY", 90_00, "2026-12-01", "Düzenli ödeme", estimated=True),
        Payment("TRY", 10_00, "2026-12-02", "Fatura ödemesi"),
    )))
    assert "Düzenli ödeme, ₺90,00 (tahmini, geçmiş ödemelerinizden)" in text
    assert "Fatura ödemesi, ₺10,00\n" in text
    assert "(bunun ₺90,00 kadarı tahmini)" in text


def test_a_stale_statement_is_said_first() -> None:
    mail = build(_data(balances=(Balance("TRY", 5_00, "2026-11-02", stale=True),)), app_url="http://x", brand="Tiphys")
    assert mail is not None
    assert mail.blocks[0].title == "Dikkat: son ekstre 2 Kasım 2026"
    assert mail.blocks[0].warning
    fresh = build(_data(), app_url="http://x", brand="Tiphys")
    assert fresh is not None and not any(b.warning for b in fresh.blocks)


def test_many_payments_and_questions_stay_short() -> None:
    payments = tuple(Payment("TRY", (i + 1) * 100, "2026-12-01", "Fatura ödemesi") for i in range(9))
    mail = build(_data(payments=payments, question_count=7, questions=tuple(f"Soru {i}." for i in range(7))),
                 app_url="http://x", brand="Tiphys")
    assert mail is not None
    assert 3 <= len(mail.blocks) <= 5
    text = render_text(mail)
    assert "Diğer 4 ödeme: ₺10,00" in text
    assert "7 soru yanıtınızı bekliyor." in text and "Soru 2." in text and "Soru 3." not in text


def test_no_data_means_no_e_mail() -> None:
    assert build(_data(has_data=False), app_url="http://x", brand="Tiphys") is None


def test_html_has_no_remote_resource_and_two_app_links() -> None:
    mail = build(_data(questions=("<script>",), question_count=1), app_url="https://app.example.test", brand="Tiphys")
    assert mail is not None
    html = render_html(mail)
    assert "<img" not in html and "url(" not in html and "<link" not in html and "<script" not in html
    assert html.count("href=") == 2
    assert 'href="https://app.example.test/bu-hafta"' in html
    assert 'href="https://app.example.test/settings/workspace"' in html


# ── with a database ──────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


@pytest.fixture(autouse=True)
def monday_morning():
    with clock.pinned(datetime(2026, 11, 30, 5, 0, tzinfo=UTC), tick=False):  # 08:00 in Istanbul
        yield


@pytest.fixture
def switched_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "monday_email_enabled", True)

    async def everyone(db, org_id, addresses):
        return addresses

    monkeypatch.setattr(queue, "opted_in", everyone)


async def _company(client, email: str, *, data: bool = True, role: str = "owner"):
    headers, org_id, user_id = await kullanici(client, email, role=role)
    if data:
        await upload(
            client, org_id, {"amount_cents": 50_000_00, "transaction_date": "2026-11-27", "type": "income"},
            meta=statement("2026-11-27", 50_000_00),
        )
    return headers, org_id, user_id


async def _payable(client, org_id: str, name: str, cents: int, currency: str = "TRY") -> None:
    async with client._maker() as db:
        db.add(OpenItem(
            org_id=org_id, direction="payable", document_id=f"INV-{cents}", counterparty=name,
            amount_cents=cents, currency=currency, issue_date=date(2026, 11, 1), due_date=date(2026, 12, 2),
            description=NAMES[3],
        ))
        await db.commit()


async def _rows(client, source: str | None = queue.SOURCE) -> list[OutboxMessage]:
    async with client._maker() as db:
        stmt = select(OutboxMessage)
        if source:
            stmt = stmt.where(OutboxMessage.source == source)
        return list((await db.execute(stmt)).scalars().all())


async def _enqueue(client, org_id: str, day: date = MONDAY) -> int:
    async with client._maker() as db:
        rows = await queue.enqueue_monday_email(db, org_id, anchor=day)
        await db.commit()
        return len(rows)


async def test_names_and_iban_never_reach_the_message_but_amounts_do(client) -> None:
    headers, org_id, _ = await _company(client, "gizli@eposta-test.com")
    await _payable(client, org_id, NAMES[0], 12_345_00)
    await _payable(client, org_id, NAMES[1], 777_00, currency="USD")
    async with client._maker() as db:
        job_id = await upload(client, org_id, filename="Hayali Müşteri Ltd.csv")
        db.add(HeldTransaction(job_id=job_id, org_id=org_id, row_key="k1", payload={
            "amount_cents": 4_200_00, "currency": "TRY", "transaction_date": "2026-11-20",
            "hold_reasons": ["direction_unknown"], "description": f"{NAMES[1]} {NAMES[2]}", "vendor": NAMES[1],
        }))
        await db.commit()

    response = await client.get(URL, headers=headers)
    assert response.status_code == 200
    email = response.json()["data"]["email"]
    everything = email["subject"] + email["text"] + email["html"]
    for secret in (*NAMES, "Hayali", "Uydurma", "TR00"):
        assert secret not in everything
    assert "Fatura ödemesi, ₺12.345,00" in email["text"]
    assert "777,00 USD" in email["text"]
    assert "USD: bilinmiyor" in email["text"]
    assert "20 Kasım 2026 tarihli ₺4.200,00 tutarındaki hareket: yön belirsiz." in email["text"]
    assert response.json()["data"]["enabled"] is False
    assert await _rows(client, None) == []  # a preview queues nothing


async def test_payments_in_two_other_currencies_are_never_added(client) -> None:
    _, org_id, _ = await _company(client, "doviz@eposta-test.com")
    await _payable(client, org_id, NAMES[0], 100_00, currency="USD")
    await _payable(client, org_id, NAMES[0], 40_00, currency="USD")
    await _payable(client, org_id, NAMES[1], 70_00, currency="EUR")
    async with client._maker() as db:
        data = await queue.gather(db, org_id, anchor=MONDAY)
        mail = await queue.compose(db, org_id, anchor=MONDAY)
    assert sorted((p.currency, p.cents) for p in data.payments) == [("EUR", 70_00), ("USD", 40_00), ("USD", 100_00)]
    assert mail is not None
    text = render_text(mail)
    assert "Fatura ödemesi, 100,00 USD" in text and "Fatura ödemesi, 40,00 USD" in text
    assert "Fatura ödemesi, 70,00 EUR" in text
    assert "USD toplamı: 140,00 USD" in text
    assert "EUR toplamı" not in text  # one payment: nothing to total
    for crossed in ("210,00", "170,00", "110,00"):  # all three, USD 100 + EUR 70, USD 40 + EUR 70
        assert crossed not in text


async def test_a_stored_currency_that_is_not_a_code_never_reaches_the_message(client) -> None:
    headers, org_id, _ = await _company(client, "kod@eposta-test.com")
    await _payable(client, org_id, NAMES[0], 30_00, currency="US$")
    await _payable(client, org_id, NAMES[1], 20_00, currency="<EU>")
    await _payable(client, org_id, NAMES[1], 60_00, currency="ABC")  # three capitals, but no such currency
    email = (await client.get(URL, headers=headers)).json()["data"]["email"]
    everything = email["subject"] + email["text"] + email["html"]
    for stored in ("US$", "<EU>", "&lt;EU", "ABC"):
        assert stored not in everything
    assert "Fatura ödemesi, 30,00 (para birimi bilinmiyor)" in email["text"]
    assert "Fatura ödemesi, 20,00 (para birimi bilinmiyor)" in email["text"]
    assert "Fatura ödemesi, 60,00 (para birimi bilinmiyor)" in email["text"]
    assert email["text"].count("Para birimi bilinmiyor: bilinmiyor") <= 1
    for added in ("50,00", "80,00", "90,00", "110,00"):  # no two of them, nor all three, are added up
        assert added not in email["text"].replace("₺50.000,00", "")


async def test_preview_midweek_is_the_week_the_monday_e_mail_is_about(client) -> None:
    with clock.pinned(datetime(2026, 12, 2, 9, 0, tzinfo=UTC), tick=False):  # Wednesday
        headers, org_id, _ = await _company(client, "carsamba@eposta-test.com")
        response = await client.get(URL, headers=headers)
        async with client._maker() as db:
            queued = await queue.compose(db, org_id, anchor=MONDAY)
    email = response.json()["data"]["email"]
    assert email["text"].startswith("30 Kasım 2026 – 6 Aralık 2026 haftası")
    assert queued is not None and email["subject"] == queued.subject and email["text"] == render_text(queued)


async def _dispatch_with(client, monkeypatch, error: Exception) -> int:
    import app.database as database

    async def fails(db, org_id, day):
        raise error

    monkeypatch.setattr(get_settings(), "monday_email_enabled", True)
    monkeypatch.setattr(database, "engine", lambda: None)
    monkeypatch.setattr(database, "get_session_factory", lambda eng=None: client._maker)
    monkeypatch.setattr(queue, "_due_recipients", fails)
    await _company(client, "pas@eposta-test.com")
    return await queue.dispatch()


async def test_an_outage_while_reading_recipients_is_counted_and_skips_the_company(client, monkeypatch) -> None:
    degraded.reset()
    assert await _dispatch_with(client, monkeypatch, OperationalError("select", {}, Exception("down"))) == 0
    assert degraded.counts().get("monday_email.recipients") == 1
    assert await _rows(client, None) == []
    degraded.reset()


async def test_a_programming_error_while_reading_recipients_is_not_swallowed(client, monkeypatch) -> None:
    degraded.reset()
    with pytest.raises(TypeError):
        await _dispatch_with(client, monkeypatch, TypeError("wrong argument"))
    degraded.reset()


async def test_preview_of_a_company_without_data_is_empty(client) -> None:
    headers, _, _ = await _company(client, "bos@eposta-test.com", data=False)
    response = await client.get(URL, headers=headers)
    assert response.json()["data"]["email"] is None


@pytest.mark.parametrize("role", ["viewer", "analyst"])
async def test_preview_refuses_a_read_only_member(client, role: str) -> None:
    headers, _, _ = await _company(client, f"{role}@eposta-test.com", role=role)
    assert (await client.get(URL, headers=headers)).status_code == 403


async def test_preview_refuses_an_anonymous_caller(client) -> None:
    assert (await client.get(URL)).status_code == 401


async def test_flag_off_queues_nothing_even_for_someone_opted_in(client, monkeypatch) -> None:
    async def everyone(db, org_id, addresses):
        return addresses

    monkeypatch.setattr(queue, "opted_in", everyone)
    _, org_id, _ = await _company(client, "kapali@eposta-test.com")
    assert await _enqueue(client, org_id) == 0
    assert await queue.dispatch() == 0
    assert queue.register("api") is False
    assert await _rows(client, None) == []


async def test_flag_on_without_a_personal_choice_queues_nothing(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "monday_email_enabled", True)
    _, org_id, _ = await _company(client, "secmedi@eposta-test.com")
    assert await _enqueue(client, org_id) == 0
    assert await _rows(client, None) == []


async def test_once_per_company_and_week(client, switched_on) -> None:
    _, org_id, _ = await _company(client, "bir@eposta-test.com")
    assert await _enqueue(client, org_id) == 1
    assert await _enqueue(client, org_id) == 0
    assert await _enqueue(client, org_id, date(2026, 12, 2)) == 0  # same ISO week, another day
    (row,) = await _rows(client)
    assert row.key == f"monday_email:{org_id}:2026-W49:bir@eposta-test.com"
    assert (row.status, row.channel) == ("pending", "email")
    assert await _enqueue(client, org_id, date(2026, 12, 7)) == 1


async def test_no_data_queues_nothing(client, switched_on) -> None:
    _, org_id, _ = await _company(client, "verisiz@eposta-test.com", data=False)
    assert await _enqueue(client, org_id) == 0


async def test_the_long_briefing_is_not_sent_on_top(client, switched_on) -> None:
    _, org_id, _ = await _company(client, "tek@eposta-test.com")
    await _enqueue(client, org_id)
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=MONDAY)
        assert await enqueue_briefing_emails(db, org_id, briefing, anchor_date=MONDAY) == []
        await db.commit()
    assert len(await _rows(client, None)) == 1


async def test_a_briefing_already_queued_is_not_followed_by_the_short_one(client, switched_on) -> None:
    _, org_id, _ = await _company(client, "once@eposta-test.com")
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=MONDAY)
        await enqueue_briefing_emails(db, org_id, briefing, anchor_date=MONDAY)
        await db.commit()
    assert await _enqueue(client, org_id) == 0


async def test_a_company_with_an_accountant_is_left_to_the_release_flow(client, switched_on) -> None:
    _, org_id, _ = await _company(client, "patron@eposta-test.com")
    _, _, smmm_id = await kullanici(client, "smmm@eposta-test.com", attach_org=False, role="smmm")
    async with client._maker() as db:
        db.add(OrgMembership(user_id=smmm_id, org_id=org_id, role="smmm"))
        await db.commit()
    assert await _enqueue(client, org_id) == 0


def test_the_job_runs_monday_from_eight_istanbul() -> None:
    from apscheduler.triggers.cron import CronTrigger

    trigger = CronTrigger(**queue.cron_fields())
    first = trigger.get_next_fire_time(None, datetime(2026, 11, 29, 12, 0, tzinfo=UTC))
    assert first.astimezone(UTC) == datetime(2026, 11, 30, 5, 0, tzinfo=UTC)
