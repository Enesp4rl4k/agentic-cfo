"""Gönderen yokken ekran dürüst: "gönderdik" denmez, takılacak hesap açılmaz, davet bağlantısını yetkili kişi alır.

Bir e-posta gönderici (SMTP) yapılandırılmamışken: açık kayıt, doğrulama e-postası gidemeyeceği için kimseyi içeri
alamaz; bu yüzden hesap OLUŞTURULMADAN önce, her adres için aynı cümleyle reddedilir. Davet: davet eden yönetici
(kimliği doğrulanmış) bağlantıyı kendisi iletir; başka kimsenin cevabında bağlantı ya da belirteç hiç bulunmaz.
"""
from __future__ import annotations

import logging

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.config import get_settings
from app.models.organization import OrgInvite
from app.models.outbox_message import OutboxMessage
from app.models.user import User
from tests.api_helpers import PAROLA, bellek_istemcisi, emailed_token, kullanici

P = "/api/v1"
SENTENCE = "Şu anda yeni kayıt alınamıyor: doğrulama e-postası gönderilemiyor."


@pytest_asyncio.fixture
async def client(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "password_reset_response_floor_seconds", 0.0)
    monkeypatch.setattr(settings, "email_verification_required", True)
    monkeypatch.setattr(settings, "registration_mode", "open")
    async with bellek_istemcisi() as c:
        yield c


def sender(monkeypatch, state: str) -> None:
    monkeypatch.setattr("app.services.mail_capability.delivery", lambda: state)


async def owner_of(client, monkeypatch, email: str) -> dict[str, str]:
    """A signed-in owner (the fixture requires verification for the sign-up tests; the invite tests do not need it)."""
    monkeypatch.setattr(get_settings(), "email_verification_required", False)
    headers, _, _ = await kullanici(client, email, role="owner")
    return headers


async def user_count(client) -> int:
    async with client._maker() as db:
        return (await db.execute(select(func.count()).select_from(User))).scalar_one()


async def test_open_registration_with_no_sender_refuses_before_creating_anything(client, monkeypatch):
    sender(monkeypatch, "not_configured")
    before = await user_count(client)
    one = await client.post(f"{P}/auth/register", json={"email": "ali@example.com", "password": PAROLA})
    two = await client.post(f"{P}/auth/register", json={"email": "ali@example.com", "password": PAROLA})
    assert one.status_code == two.status_code == 503
    assert one.json()["error"] == SENTENCE and one.json() == two.json()
    assert await user_count(client) == before
    async with client._maker() as db:
        assert (await db.execute(select(func.count()).select_from(OutboxMessage))).scalar_one() == 0


async def test_the_sign_up_page_is_told_before_the_form(client, monkeypatch):
    sender(monkeypatch, "not_configured")
    view = (await client.get(f"{P}/auth/registration")).json()["data"]
    assert view["open"] is False and view["unavailable"] == SENTENCE
    sender(monkeypatch, "live")
    view = (await client.get(f"{P}/auth/registration")).json()["data"]
    assert view["open"] is True and "unavailable" not in view


async def test_a_live_sender_registers_as_before(client, monkeypatch):
    sender(monkeypatch, "live")
    r = await client.post(f"{P}/auth/register", json={"email": "bahar@example.com", "password": PAROLA})
    assert r.status_code == 201 and r.json()["data"]["mail_delivery"] == "live" and r.json()["data"]["mail_notice"] is None


async def test_the_dev_sender_says_it_recorded_and_does_not_name_settings(client, monkeypatch):
    r = await client.post(f"{P}/auth/register", json={"email": "cem@example.com", "password": PAROLA})
    data = r.json()["data"]
    assert data["mail_delivery"] == "dev_recorded"
    assert data["mail_notice"] == "Geliştirme modu: e-posta gönderilmedi, yalnızca kaydedildi."
    assert "OUTBOX_TRANSPORT" not in data["mail_notice"] and "SMTP" not in data["mail_notice"]


@pytest.mark.parametrize("state", ["live", "dev_recorded", "not_configured"])
async def test_resend_and_reset_answers_carry_the_senders_state(client, monkeypatch, state):
    sender(monkeypatch, state)
    resend = await client.post(f"{P}/auth/resend-verification", json={"email": "kimse@example.com"})
    forgot = await client.post(f"{P}/auth/forgot-password", json={"email": "kimse@example.com"})
    for answer in (resend, forgot):
        assert answer.status_code == 200 and answer.json()["data"]["mail_delivery"] == state


async def test_no_unauthenticated_answer_or_log_line_carries_a_token_or_a_link(client, monkeypatch, caplog):
    caplog.set_level(logging.INFO)  # the test database's own SQL echo (DEBUG) is not the application's log
    await client.post(f"{P}/auth/register", json={"email": "deniz@example.com", "password": PAROLA})
    token = await emailed_token(client, "email_verification", "deniz@example.com")
    answers = [
        await client.post(f"{P}/auth/register", json={"email": "deniz@example.com", "password": PAROLA}),
        await client.post(f"{P}/auth/register", json={"email": "yeni@example.com", "password": PAROLA}),
        await client.post(f"{P}/auth/resend-verification", json={"email": "deniz@example.com"}),
        await client.post(f"{P}/auth/forgot-password", json={"email": "deniz@example.com"}),
        await client.get(f"{P}/auth/registration"),
        await client.post(f"{P}/auth/login", json={"email": "deniz@example.com", "password": PAROLA}),
    ]
    sender(monkeypatch, "not_configured")
    answers.append(await client.post(f"{P}/auth/register", json={"email": "ece@example.com", "password": PAROLA}))
    for answer in answers:
        assert token not in answer.text
        assert not any(mark in answer.text for mark in ("token=", "accept-invite", "verify-email#", "reset-password#"))
    assert token not in caplog.text


async def test_with_no_sender_the_invite_is_created_and_only_the_inviter_gets_the_link(client, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    owner = await owner_of(client, monkeypatch, "sahip@example.com")
    sender(monkeypatch, "not_configured")
    r = await client.post(f"{P}/org/invite", headers=owner, json={"email": "yeni@example.com", "role": "viewer"})
    assert r.status_code == 201
    data = r.json()["data"]
    assert data["email_sent"] is False and data["mail_delivery"] == "not_configured"
    assert data["mail_notice"]  # said in the organisation's own language
    url = data["accept_url"]
    assert url and "/auth/accept-invite?token=" in url
    raw = url.split("token=")[1]
    async with client._maker() as db:
        invites = (await db.execute(select(OrgInvite))).scalars().all()
        queued = (await db.execute(select(func.count()).select_from(OutboxMessage).where(OutboxMessage.kind == "org_invite"))).scalar_one()
    assert len(invites) == 1 and invites[0].token_hash != raw
    assert queued == 0, "no mail row is written for a mail that cannot go out"
    assert raw not in caplog.text
    # the link works for the invitee, and the preview (open to anyone holding the token) never returns it
    preview = await client.post(f"{P}/org/invite/preview", json={"token": raw})
    assert preview.json()["data"]["state"] == "valid" and raw not in preview.text
    # a stranger without a session never gets it from the same route
    assert (await client.post(f"{P}/org/invite", json={"email": "x@example.com", "role": "viewer"})).status_code in (401, 403)


async def test_a_live_sender_gives_the_inviter_no_link_the_mail_carries_it(client, monkeypatch):
    owner = await owner_of(client, monkeypatch, "sahip2@example.com")
    sender(monkeypatch, "live")
    data = (await client.post(f"{P}/org/invite", headers=owner, json={"email": "yeni2@example.com", "role": "viewer"})).json()["data"]
    assert data["email_sent"] is True and data["accept_url"] is None


async def test_the_dev_recorder_says_so_and_hands_nobody_a_link(client, monkeypatch):
    owner = await owner_of(client, monkeypatch, "sahip3@example.com")
    data = (await client.post(f"{P}/org/invite", headers=owner, json={"email": "yeni3@example.com", "role": "viewer"})).json()["data"]
    assert data["mail_delivery"] == "dev_recorded" and data["accept_url"] is None
    assert data["mail_notice"]
