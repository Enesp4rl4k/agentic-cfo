"""Pilot defaults: nothing leaves for a language model unless an operator switched it on, an unpublished legal text
cannot be accepted on a production host, and the plan lists name only what code enforces or delivers."""
from __future__ import annotations

from sqlalchemy import func, select

from app.config import Settings, get_settings
from app.models.privacy_records import TermsAcceptance
from app.platform.llm_egress import policy
from app.services.privacy import notices
from app.services.stripe_billing import PLANS
from tests.api_helpers import kullanici

NOTICES = "/api/v1/privacy/notices"


def test_the_language_model_is_off_by_default() -> None:
    assert Settings.model_fields["llm_data_mode"].default == "off"
    assert policy.parse_mode("not-a-mode", policy.DataMode.OFF) == policy.DataMode.OFF


async def test_org_me_says_whether_a_model_runs_here(client, monkeypatch) -> None:
    hdr, _, _ = await kullanici(client, "ph-ai@example.com", role="owner")
    monkeypatch.setattr(get_settings(), "llm_data_mode", "off")
    assert (await client.get("/api/v1/org/me", headers=hdr)).json()["data"]["ai_enabled"] is False
    monkeypatch.setattr(get_settings(), "llm_data_mode", "masked")
    policy._CHOICES.clear()
    assert (await client.get("/api/v1/org/me", headers=hdr)).json()["data"]["ai_enabled"] is True


def test_a_text_without_a_link_is_acceptable_on_a_laptop_but_not_in_production(monkeypatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "use_sqlite", True)
    monkeypatch.delenv("APP_ENV", raising=False)
    assert notices.acceptable("") is True and notices.is_published("") is False
    monkeypatch.setattr(s, "use_sqlite", False)
    assert notices.acceptable("") is False
    assert notices.acceptable("http://example.test/metin") is False  # production wants https
    assert notices.acceptable("https://example.test/metin") is True


async def test_acceptance_of_an_unpublished_text_is_refused_in_production(client, monkeypatch) -> None:
    hdr, _, uid = await kullanici(client, "ph-notice@example.com", role="owner")
    s = get_settings()
    monkeypatch.setattr(s, "privacy_notice_url", "")
    monkeypatch.setattr(s, "terms_url", "")
    monkeypatch.setattr(s, "use_sqlite", False)
    st = (await client.get(NOTICES, headers=hdr)).json()["data"]
    assert st["blocked"] is True and st["privacy_notice"]["acceptable"] is False and st["privacy_notice"]["published"] is False
    res = await client.post(NOTICES + "/accept", json={"privacy_notice": s.privacy_notice_version}, headers=hdr)
    assert res.status_code == 422 and "yayımlanmadı" in res.text
    async with client._maker() as db:
        n = (await db.execute(select(func.count()).select_from(TermsAcceptance).where(TermsAcceptance.user_id == uid))).scalar_one()
    assert n == 0
    # Once the real link exists, the same request is accepted.
    monkeypatch.setattr(s, "privacy_notice_url", "https://example.test/aydinlatma")
    ok = await client.post(NOTICES + "/accept", json={"privacy_notice": s.privacy_notice_version}, headers=hdr)
    assert ok.status_code == 200


async def test_a_development_host_still_accepts_without_a_link(client, monkeypatch) -> None:
    hdr, _, _ = await kullanici(client, "ph-dev@example.com", role="owner")
    s = get_settings()
    monkeypatch.setattr(s, "privacy_notice_url", "")
    st = (await client.get(NOTICES, headers=hdr)).json()["data"]
    assert st["privacy_notice"]["acceptable"] is True and st["blocked"] is False
    ok = await client.post(NOTICES + "/accept", json={"privacy_notice": s.privacy_notice_version}, headers=hdr)
    assert ok.status_code == 200


def test_plan_lists_name_only_what_code_delivers() -> None:
    banned = ("open banking", "sla", "soc2", "kvkk", "gdpr", "sso", "board deck", "monte carlo", "destek", "ip whitelist", "özel entegrasyon", "tahmin")
    for plan in PLANS.values():
        text = " ".join(plan.features).lower()
        assert not any(word in text for word in banned), (plan.id, plan.features)
        assert plan.features and all("yükleme" in f for f in plan.features)
    assert PLANS["starter"].max_uploads_per_month == 5 and "5" in PLANS["starter"].features[0]
