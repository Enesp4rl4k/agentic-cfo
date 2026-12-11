"""Failed sign-in record, temporary lockout and alerts (services/login_guard.py)."""
from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest_asyncio
from sqlalchemy import func, select

from app.config import get_settings
from app.core import clock
from app.models.login_attempt import LoginAttempt
from app.models.outbox_message import OutboxMessage
from tests.api_helpers import bellek_istemcisi

P = "/api/v1"
ADA = "ada@example.com"
PAROLA = "Aa1!" + uuid.uuid4().hex
WRONG = "Bb2!" + uuid.uuid4().hex


@pytest_asyncio.fixture
async def client(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "login_lock_threshold", 3)
    monkeypatch.setattr(s, "login_failure_alert_threshold", 5)
    monkeypatch.setattr(s, "platform_operator_emails", "ops@example.com")
    async with bellek_istemcisi() as c:
        await c.post(f"{P}/auth/register", json={"email": ADA, "password": PAROLA})
        yield c


async def login(client, email=ADA, password=WRONG):
    from app.middleware.rate_limit import _counters

    _counters.clear()  # the 5/min limiter has its own tests; here only the guard is under test
    return await client.post(f"{P}/auth/login", json={"email": email, "password": password})


async def attempts(client, **where) -> int:
    async with client._maker() as db:
        q = select(func.count()).select_from(LoginAttempt)
        for k, v in where.items():
            q = q.where(getattr(LoginAttempt, k) == v)
        return (await db.execute(q)).scalar_one()


async def mails(client, kind):
    async with client._maker() as db:
        return list((await db.execute(select(OutboxMessage).where(OutboxMessage.kind == kind))).scalars())


async def test_failures_are_counted_per_account_and_ip(client):
    for _ in range(2):
        assert (await login(client)).status_code == 401
    await login(client, "yok@example.com")
    assert await attempts(client) == 3
    from app.services.login_guard import email_hash

    assert await attempts(client, email_hash=email_hash(ADA)) == 2
    assert await attempts(client, email_hash=email_hash("YOK@example.com")) == 1
    async with client._maker() as db:
        ips = {r.ip_address for r in (await db.execute(select(LoginAttempt))).scalars()}
    assert len(ips) == 1 and None not in ips


async def test_unknown_address_and_wrong_password_answer_identically(client):
    a, b = await login(client), await login(client, "yok@example.com")
    assert (a.status_code, a.json(), a.headers.get("www-authenticate")) == (b.status_code, b.json(), b.headers.get("www-authenticate"))
    for _ in range(2):
        await login(client)
        await login(client, "yok@example.com")
    # both are now locked, and still answer alike (status, body, Retry-After present on both)
    a, b = await login(client), await login(client, "yok@example.com")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
    assert "retry-after" in a.headers and "retry-after" in b.headers


async def test_lock_after_n_refuses_even_the_right_password_and_does_not_count_refusals(client):
    for _ in range(3):
        await login(client)
    locked = await login(client, password=PAROLA)
    assert locked.status_code == 401 and locked.json()["error"] == "E-posta veya şifre hatalı."
    assert 1 <= int(locked.headers["retry-after"]) <= 15 * 60
    await login(client)
    assert await attempts(client) == 3  # refused attempts are not recorded: the lock never extends itself


async def test_lock_expires_on_its_own(client):
    for _ in range(3):
        await login(client)
    assert (await login(client, password=PAROLA)).status_code == 401
    with clock.pinned(clock.now() + timedelta(minutes=16)):
        assert (await login(client, password=PAROLA)).status_code == 200


async def test_success_resets_the_counter(client):
    for _ in range(2):
        await login(client)
    assert (await login(client, password=PAROLA)).status_code == 200
    for _ in range(2):
        await login(client)
    assert (await login(client, password=PAROLA)).status_code == 200  # 2 + 2 failures, but never 3 in a row
    assert not await mails(client, "login_locked")


async def test_one_owner_mail_per_lock_not_per_attempt(client):
    for _ in range(8):
        await login(client)
    sent = await mails(client, "login_locked")
    assert len(sent) == 1 and sent[0].recipient == ADA
    assert "http" not in sent[0].body and "Hesabınıza art arda başarısız giriş denemesi" in sent[0].body
    await login(client, "yok@example.com")
    await login(client, "yok@example.com")
    await login(client, "yok@example.com")
    assert len(await mails(client, "login_locked")) == 1  # an unknown address has no owner to tell


async def test_operator_alert_once_per_window(client):
    for _ in range(4):
        await login(client, "a@example.com")
    assert not await mails(client, "operator_alert")
    for _ in range(4):
        await login(client, "b@example.com")
        await login(client, "c@example.com")
    alerts = await mails(client, "operator_alert")
    assert len(alerts) == 1 and alerts[0].recipient == "ops@example.com"
    for _ in range(3):
        await login(client, "d@example.com")
    assert len(await mails(client, "operator_alert")) == 1
    with clock.pinned(clock.now() + timedelta(minutes=31)):
        for i in range(6):
            await login(client, f"e{i}@example.com")
    assert len(await mails(client, "operator_alert")) == 2


async def test_nothing_stores_the_password_or_the_typed_address(client):
    probe = "Cc3!" + uuid.uuid4().hex
    await login(client, "Yok@Example.com", probe)
    async with client._maker() as db:
        rows = list((await db.execute(select(LoginAttempt))).scalars())
        blob = json.dumps([[getattr(r, c.name) for c in LoginAttempt.__table__.columns] for r in rows], default=str)
        outbox = json.dumps([m.body + m.subject for m in (await db.execute(select(OutboxMessage))).scalars()])
    assert probe not in blob + outbox and "yok@example.com" not in blob.lower()


async def test_disabled_flag_records_nothing(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "login_guard_enabled", False)
    for _ in range(6):
        await login(client)
    assert await attempts(client) == 0
    assert (await login(client, password=PAROLA)).status_code == 200
