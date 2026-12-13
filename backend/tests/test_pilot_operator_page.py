"""The operator's pilot page: who may call its endpoints, what they answer, and the invite form's company name.

Every operator endpoint refuses a signed-in non-operator (403) and an anonymous caller (401); the totals the
operator reads never carry one company's own figures.
"""
from __future__ import annotations

import pytest
import pytest_asyncio

from app.config import get_settings
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.decision_log import DecisionLog
from app.models.pilot import PilotInvite
from tests.api_helpers import bellek_istemcisi, kullanici

P = "/api/v1"
OPERATOR = "ops@tiphys.io"

OPERATOR_ROUTES = [
    ("GET", "/pilot/status"),
    ("GET", "/pilot/decision-metrics"),
    ("GET", "/pilot/invites"),
    ("GET", "/pilot/feedback"),
    ("GET", "/pilot/feedback/summary"),
    ("POST", "/pilot/invite/generate"),
    ("DELETE", "/pilot/invite/does-not-exist"),
]


@pytest_asyncio.fixture
async def client(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "email_verification_required", False)
    monkeypatch.setattr(settings, "platform_operator_emails", OPERATOR)
    monkeypatch.setattr(settings, "registration_mode", "open")
    async with bellek_istemcisi() as c:
        yield c


async def _call(client, method, path, headers=None):
    body = {"email": "x@example.com", "company_name": "Deneme A.Ş."} if method == "POST" else None
    return await client.request(method, f"{P}{path}", headers=headers, json=body)


@pytest.mark.parametrize(("method", "path"), OPERATOR_ROUTES)
async def test_every_operator_endpoint_refuses_a_normal_user_and_an_anonymous_caller(client, method, path):
    owner, _, _ = await kullanici(client, "sahip@example.com", role="owner")
    assert (await _call(client, method, path, owner)).status_code == 403
    assert (await _call(client, method, path)).status_code == 401


async def test_an_operator_without_a_company_reaches_the_operator_data_and_is_told_so(client):
    ops, org_id, _ = await kullanici(client, OPERATOR, attach_org=False, role="analyst")
    assert org_id is None
    assert (await client.get(f"{P}/pilot/me", headers=ops)).json()["data"]["is_platform_operator"] is True
    for path in ("/pilot/status", "/pilot/decision-metrics", "/pilot/invites", "/pilot/feedback", "/pilot/feedback/summary"):
        assert (await client.get(f"{P}{path}", headers=ops)).status_code == 200, path
    normal, _, _ = await kullanici(client, "sahip@example.com", role="owner")
    assert (await client.get(f"{P}/pilot/me", headers=normal)).json()["data"]["is_platform_operator"] is False


async def _answer(client, org_id, user_id, option, amount=None, topic="Pazartesi Bülteni: Tahsilatı hızlandır"):
    async with client._maker() as db:
        job = AnalysisJob(status=JobStatus.COMPLETED, filename="e.csv", file_path="e.csv", file_type="csv", org_id=org_id,
                          user_id=user_id)
        db.add(job)
        await db.flush()
        db.add(DecisionLog(org_id=org_id, job_id=job.id, topic=topic, chosen_option_id=option, chosen_option_label=option,
                           expected={"source": "monday_briefing", "expected_amount_cents": amount}, status="closed"))
        await db.commit()


async def test_decision_metrics_are_totals_of_the_briefing_answers_and_name_no_company(client):
    ops, _, _ = await kullanici(client, OPERATOR, attach_org=False, role="analyst")
    empty = (await client.get(f"{P}/pilot/decision-metrics", headers=ops)).json()["data"]
    assert empty["answered_count"] == 0 and empty["adoption_rate_pct"] is None

    _, org_a, user_a = await kullanici(client, "a@example.com", role="owner")
    _, org_b, user_b = await kullanici(client, "b@example.com", role="owner")
    await _answer(client, org_a, user_a, "briefing_done", 150_000)
    await _answer(client, org_a, user_a, "briefing_done", 50_000)
    await _answer(client, org_b, user_b, "briefing_dismissed", 900_000)
    await _answer(client, org_b, user_b, "briefing_deferred", 10_000)
    await _answer(client, org_b, user_b, "briefing_done", 1, topic="Başka bir karar")  # not a briefing answer

    resp = await client.get(f"{P}/pilot/decision-metrics", headers=ops)
    data = resp.json()["data"]
    assert data == {
        "answered_count": 4, "organisations_answering": 2, "adopted_count": 2, "deferred_count": 1, "dismissed_count": 1,
        "adoption_rate_pct": 50.0, "dismissal_rate_pct": 25.0,
    }
    assert org_a not in resp.text and org_b not in resp.text and "a@example.com" not in resp.text


async def test_the_invite_takes_the_company_name_from_its_own_field_and_keeps_the_note_separate(client):
    ops, _, _ = await kullanici(client, OPERATOR, attach_org=False, role="analyst")
    made = await client.post(
        f"{P}/pilot/invite/generate", headers=ops,
        json={"email": "sahip@yeni.com", "company_name": "  Kaya Mensucat A.Ş.  ", "note": "  Ayşe Hanım tanıttı  "},
    )
    assert made.status_code == 201 and made.json()["data"]["company_name"] == "Kaya Mensucat A.Ş."
    row = (await client.get(f"{P}/pilot/invites", headers=ops)).json()["data"][0]
    assert row["company_name"] == "Kaya Mensucat A.Ş." and row["note"] == "Ayşe Hanım tanıttı"


@pytest.mark.parametrize("name", ["", " ", "   ", "A", " A "])
async def test_a_blank_company_name_is_refused_and_nothing_is_created(client, name):
    ops, _, _ = await kullanici(client, OPERATOR, attach_org=False, role="analyst")
    r = await client.post(f"{P}/pilot/invite/generate", headers=ops, json={"email": "sahip@yeni.com", "company_name": name})
    assert r.status_code == 422
    assert (await client.get(f"{P}/pilot/invites", headers=ops)).json()["data"] == []


async def test_a_blank_note_is_stored_as_no_note(client):
    ops, _, _ = await kullanici(client, OPERATOR, attach_org=False, role="analyst")
    await client.post(f"{P}/pilot/invite/generate", headers=ops,
                      json={"email": "sahip@yeni.com", "company_name": "Yeni A.Ş.", "note": "   "})
    assert (await client.get(f"{P}/pilot/invites", headers=ops)).json()["data"][0]["note"] is None


async def test_an_invite_from_before_the_company_field_is_still_listed(client):
    """Old rows have no company name: the list still shows them (redeeming falls back to the address)."""
    ops, _, _ = await kullanici(client, OPERATOR, attach_org=False, role="analyst")
    async with client._maker() as db:
        db.add(PilotInvite(code="pi-eski", email="eski@example.com", note="Eski Ltd. (şirket adı notta)", company_name=None))
        await db.commit()
    rows = (await client.get(f"{P}/pilot/invites", headers=ops)).json()["data"]
    assert rows[0]["code"] == "pi-eski" and rows[0]["company_name"] is None and rows[0]["note"].startswith("Eski")


@pytest.mark.parametrize(("org_locale", "expect", "other"), [
    ("tr-TR", "Geliştirme modu", "Development mode"),
    ("en-US", "Development mode", "Geliştirme modu"),
])
async def test_the_mail_notice_is_in_one_language_the_one_of_the_organisation(client, org_locale, expect, other):
    from app.models.organization import Organization

    ops, org_id, _ = await kullanici(client, OPERATOR, role="analyst")
    async with client._maker() as db:
        (await db.get(Organization, org_id)).locale = org_locale
        await db.commit()
    body = (await client.post(f"{P}/pilot/invite/generate", headers=ops,
                              json={"email": "sahip@yeni.com", "company_name": "Yeni A.Ş."})).json()["data"]
    assert expect in body["mail_notice"] and other not in body["mail_notice"]


async def test_an_operator_without_a_company_gets_the_turkish_notice(client):
    ops, _, _ = await kullanici(client, OPERATOR, attach_org=False, role="analyst")
    body = (await client.post(f"{P}/pilot/invite/generate", headers=ops,
                              json={"email": "sahip@yeni.com", "company_name": "Yeni A.Ş."})).json()["data"]
    assert "Geliştirme modu" in body["mail_notice"] and "Development mode" not in body["mail_notice"]


async def test_the_team_invite_notice_follows_the_organisation_language_too(client):
    from app.models.organization import Organization

    owner, org_id, _ = await kullanici(client, "sahip@example.com", role="owner")
    async with client._maker() as db:
        (await db.get(Organization, org_id)).locale = "en-US"
        await db.commit()
    body = (await client.post(f"{P}/org/invite", headers=owner, json={"email": "y@example.com", "role": "viewer"})).json()["data"]
    assert "Development mode" in body["mail_notice"] and "Geliştirme modu" not in body["mail_notice"]
