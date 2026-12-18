"""Local pilot mode (core/local_pilot.py): open sign-up, no verification e-mail, the pilot plan, ONLY on one laptop.

The other half of the contract: it must be impossible to have it on in production. Every way it could be on where it must
not be is a fatal preflight finding that stops the process, in every environment, and the runtime fails closed.
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.config import Settings, get_settings
from app.core import local_pilot
from app.core.preflight import PreflightError, check_settings, enforce
from app.models.usage_event import BillingSubscription
from app.services import email_verification, registration
from app.services.usage_meter import PLAN_LIMITS, get_org_plan, plan_limits
from tests.api_helpers import PAROLA, bellek_istemcisi

P = "/api/v1"
SAFE_ENV = {"APP_ENV": "development"}


def settings(**over) -> Settings:
    base = {"use_sqlite": True, "local_pilot_mode": True, "local_pilot_bind": "127.0.0.1",
            "backend_secret_key": "k" * 40, "registration_mode": "invite_only", "email_verification_required": True}
    base.update(over)
    return Settings(_env_file=None, **base)


def fatal_codes(s: Settings, env: dict[str, str]) -> set[str]:
    return {f.code for f in check_settings(s, env) if f.severity == "fatal"}


# ── the production safeguard ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("env", ["production", "prod", "staging", "PRODUCTION"])
def test_the_mode_is_fatal_when_app_env_says_production(env):
    assert "local_pilot_unsafe" in fatal_codes(settings(), {"APP_ENV": env})
    with pytest.raises(PreflightError, match="local_pilot_unsafe"):
        enforce(settings(), {"APP_ENV": env})


def test_the_mode_is_fatal_on_postgres_and_enforce_raises():
    s = settings(use_sqlite=False)
    assert "local_pilot_unsafe" in fatal_codes(s, SAFE_ENV)
    with pytest.raises(PreflightError, match="local_pilot_unsafe"):
        enforce(s, SAFE_ENV)


@pytest.mark.parametrize("bind", ["", "0.0.0.0", "192.168.1.20", "localhost", "::", "10.0.0.5"])
def test_the_mode_is_fatal_unless_bound_to_loopback_even_outside_production(bind):
    """A laptop that is "not production" is exactly where the mode could be left on by mistake: this stops the process
    in development too (every other fatal finding is only a warning there)."""
    s = settings(local_pilot_bind=bind)
    assert "local_pilot_unsafe" in fatal_codes(s, SAFE_ENV)
    with pytest.raises(PreflightError, match="not a loopback address"):
        enforce(s, SAFE_ENV)


@pytest.mark.parametrize("bind", ["127.0.0.1", "127.0.0.2", "::1", "[::1]"])
def test_a_safe_laptop_start_passes_and_says_the_mode_is_on(bind):
    s = settings(local_pilot_bind=bind)
    assert local_pilot.active(s, SAFE_ENV)
    findings = enforce(s, SAFE_ENV)
    assert not [f for f in findings if f.code == "local_pilot_unsafe"]
    assert "local_pilot_active" in {f.code for f in findings}


def test_the_mode_off_is_silent():
    s = settings(local_pilot_mode=False, local_pilot_bind="0.0.0.0")
    assert not local_pilot.active(s, SAFE_ENV)
    assert not {f.code for f in check_settings(s, SAFE_ENV) if f.code.startswith("local_pilot")}


def test_the_runtime_fails_closed_when_unsafe():
    """Even if a start were forced past preflight, `active()` is False: the doors stay shut."""
    for s, env in ((settings(), {"APP_ENV": "production"}), (settings(use_sqlite=False), SAFE_ENV), (settings(local_pilot_bind="0.0.0.0"), SAFE_ENV)):
        assert not local_pilot.active(s, env)


def test_no_mail_sender_is_not_a_finding_in_the_mode_but_still_is_when_unsafe():
    safe = {f.code for f in check_settings(settings(outbox_transport="noop"), SAFE_ENV)}
    assert "mail_required_no_sender" not in safe
    unsafe = {f.code for f in check_settings(settings(outbox_transport="noop", local_pilot_bind="0.0.0.0"), {"APP_ENV": "production"})}
    assert "mail_required_no_sender" in unsafe and "local_pilot_unsafe" in unsafe


def test_the_default_is_off():
    assert Settings.model_fields["local_pilot_mode"].default is False


# ── what it does, through the real routes ───────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "password_reset_response_floor_seconds", 0.0)
    monkeypatch.setattr(s, "registration_mode", "invite_only")
    monkeypatch.setattr(s, "email_verification_required", True)
    async with bellek_istemcisi() as c:
        yield c


def turn_on(monkeypatch, **over) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "local_pilot_mode", True)
    monkeypatch.setattr(s, "local_pilot_bind", over.get("bind", "127.0.0.1"))
    monkeypatch.setenv("APP_ENV", over.get("app_env", "development"))


async def sign_up_and_create_company(client, email="sahip@example.com"):
    r = await client.post(f"{P}/auth/register", json={"email": email, "password": PAROLA, "full_name": "Sahip"})
    assert r.status_code == 201, r.text
    token = (await client.post(f"{P}/auth/login", json={"email": email, "password": PAROLA})).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    made = await client.post(f"{P}/org/create", headers=headers, json={"name": "Örnek Pilot Gıda Ltd.", "country_code": "TR"})
    return made, headers


async def test_without_the_mode_a_stranger_cannot_open_an_account(client):
    r = await client.post(f"{P}/auth/register", json={"email": "yabanci@example.com", "password": PAROLA})
    assert r.status_code == 403


async def test_in_the_mode_the_owner_signs_up_without_invite_or_mail_and_the_company_is_on_the_pilot_plan(client, monkeypatch):
    turn_on(monkeypatch)
    assert registration.is_open() and email_verification.required() is False
    made, headers = await sign_up_and_create_company(client)
    assert made.status_code == 201, made.text
    org_id = made.json()["data"]["org_id"]
    async with client._maker() as db:
        rows = (await db.execute(select(BillingSubscription).where(BillingSubscription.org_id == org_id))).scalars().all()
        assert [(r.plan, r.status, r.stripe_subscription_id) for r in rows] == [("pilot", "active", None)]
        assert await get_org_plan(org_id, db) == "pilot"
    assert (await client.get(f"{P}/org/me", headers=headers)).status_code == 200


async def test_the_same_signup_in_production_is_refused_even_with_the_setting_on(client, monkeypatch):
    turn_on(monkeypatch, app_env="production")
    assert not registration.is_open() and email_verification.required() is True
    r = await client.post(f"{P}/auth/register", json={"email": "x@example.com", "password": PAROLA})
    assert r.status_code == 403


async def test_no_plan_limit_default_or_price_changed():
    """The mode adds a way to the EXISTING pilot plan; it edits no plan."""
    assert PLAN_LIMITS["free"]["uploads_per_month"] == 3
    assert PLAN_LIMITS["pilot"]["uploads_per_month"] == 100 == plan_limits("pilot")["uploads_per_month"]
    assert Settings.model_fields["pilot_uploads_per_month"].default == 100
    assert Settings.model_fields["registration_mode"].default == "invite_only"
    assert Settings.model_fields["email_verification_required"].default is True


# ── only this computer may talk to it ───────────────────────────────────────────────────

async def _call(client_host: str | None) -> list[dict]:
    from app.middleware.local_pilot_guard import LocalPilotGuardMiddleware

    sent: list[dict] = []
    reached: list[bool] = []

    async def inner(scope, receive, send):
        reached.append(True)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "client": (client_host, 1234) if client_host else None, "headers": [], "path": "/", "method": "GET"}
    await LocalPilotGuardMiddleware(inner)(scope, receive, send)
    sent.append({"reached": bool(reached)})
    return sent


@pytest.mark.parametrize("host", ["192.168.1.7", "10.0.0.2", "testclient", None])
async def test_a_peer_that_is_not_this_computer_is_refused_while_the_mode_is_on(monkeypatch, host):
    turn_on(monkeypatch)
    sent = await _call(host)
    assert sent[0]["status"] == 403 and sent[-1] == {"reached": False}


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
async def test_this_computer_is_let_through(monkeypatch, host):
    turn_on(monkeypatch)
    sent = await _call(host)
    assert sent[0]["status"] == 200 and sent[-1] == {"reached": True}


async def test_the_guard_does_nothing_when_the_mode_is_off(monkeypatch):
    monkeypatch.setattr(get_settings(), "local_pilot_mode", False)
    sent = await _call("203.0.113.9")
    assert sent[0]["status"] == 200


# ── the menu: a pilot company starts in focus mode ──────────────────────────────────────

async def test_a_local_pilot_company_starts_in_focus_mode_as_a_default_not_a_choice(client, monkeypatch):
    turn_on(monkeypatch)
    made, headers = await sign_up_and_create_company(client)
    assert made.status_code == 201, made.text
    org_id = made.json()["data"]["org_id"]
    me = (await client.get(f"{P}/org/me", headers=headers)).json()["data"]
    assert me["focus_mode"] is True
    from app.models.organization import Organization

    async with client._maker() as db:
        assert (await db.get(Organization, org_id)).focus_mode_explicit is False
    # a person's own choice still wins
    off = await client.patch(f"{P}/org/me", headers=headers, json={"focus_mode": False})
    assert off.json()["data"]["focus_mode"] is False


async def test_confirming_a_large_size_does_not_take_focus_mode_from_a_local_pilot_company(client, monkeypatch):
    turn_on(monkeypatch)
    _, headers = await sign_up_and_create_company(client)
    r = await client.post(f"{P}/org/me/size-profile/confirm", headers=headers, json={"profile": "medium"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["focus_mode"] is True


async def test_a_company_outside_the_local_pilot_does_not_start_in_focus_mode(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "local_pilot_mode", False)
    monkeypatch.setattr(get_settings(), "registration_mode", "open")
    monkeypatch.setattr(get_settings(), "email_verification_required", False)
    made, headers = await sign_up_and_create_company(client, email="disari@example.com")
    assert made.status_code == 201, made.text
    assert (await client.get(f"{P}/org/me", headers=headers)).json()["data"]["focus_mode"] is False
