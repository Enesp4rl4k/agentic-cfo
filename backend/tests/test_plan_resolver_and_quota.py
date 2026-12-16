"""Which plan a company is on, said the same everywhere, and what an upload costs.

The audit of 2026-12-12 (finding 8) saw a pilot company read "free" on three screens (`/org/me`,
`GET /billing/subscription`, the workspace page) while the upload gate let it upload 100 files: two columns on
`organizations` that nothing wrote for a pilot invite, against the subscription row the meter read. Now one resolver
(`usage_meter.get_org_subscription`) answers for every reader; the stale columns are not trusted.

Also pinned: a duplicate upload that adds no ledger rows is given back; the refusal names the limit and the reset day
and never points to a checkout; with no payment provider the billing API says so and refuses checkout cleanly.
"""
from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import text

from app.config import get_settings
from app.core import clock
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.organization import Organization
from app.models.transaction import Transaction
from app.services.ledger import append_job
from app.services.usage_meter import (
    MeteringUnavailable,
    UsageLimitExceeded,
    check_upload_limit,
    get_monthly_usage,
    get_org_plan,
    get_org_subscription,
    meter_upload,
    next_reset_label,
    return_upload,
)
from tests.api_helpers import bellek_istemcisi, kullanici

P = "/api/v1"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def set_row(client, org: str, plan: str, status: str = "active") -> None:
    async with client._maker() as s:
        await s.execute(
            text("INSERT INTO billing_subscriptions (id, org_id, plan, status) VALUES (:i, :o, :p, :s)"),
            {"i": uuid.uuid4().hex, "o": org, "p": plan, "s": status},
        )
        await s.commit()


async def stale_columns(client, org: str, plan: str) -> None:
    """What the audit found: the two legacy columns saying something else than the subscription row."""
    async with client._maker() as s:
        o = await s.get(Organization, org)
        o.plan, o.subscription_plan = plan, plan
        await s.commit()


async def what_each_reader_says(client, headers) -> dict[str, str]:
    sub = (await client.get(f"{P}/billing/subscription", headers=headers)).json()["data"]
    usage = (await client.get(f"{P}/billing/usage", headers=headers)).json()["data"]
    me = (await client.get(f"{P}/org/me", headers=headers)).json()["data"]
    gate = (await client.get(f"{P}/billing/check-limit/upload", headers=headers)).json()["data"]
    return {"subscription": sub["plan"], "name": sub["plan_name"], "usage": usage["plan"], "org_me": me["plan"], "gate": gate["plan"]}


# ── one answer ─────────────────────────────────────────────────────────────────

async def test_a_pilot_row_reads_pilot_on_every_reader_whatever_the_stale_columns_say(client):
    headers, org, _ = await kullanici(client, "pilot@example.com")
    await set_row(client, org, "pilot")
    await stale_columns(client, org, "free")  # as a pilot invite leaves them
    said = await what_each_reader_says(client, headers)
    assert said == {"subscription": "pilot", "name": "Pilot", "usage": "pilot", "org_me": "pilot", "gate": "pilot"}
    sub = (await client.get(f"{P}/billing/subscription", headers=headers)).json()["data"]
    assert sub["limits"]["max_uploads_per_month"] == get_settings().pilot_uploads_per_month


async def test_no_row_is_free_everywhere_even_if_a_stale_column_says_pro(client):
    headers, org, _ = await kullanici(client, "serbest@example.com")
    await stale_columns(client, org, "pro")  # a column nobody pays for must not unlock anything
    said = await what_each_reader_says(client, headers)
    assert set(said.values()) == {"free", "Ücretsiz"}
    async with client._maker() as s:
        assert await get_org_subscription(org, s) == {"plan": "free", "status": "inactive"}


async def test_an_ended_pilot_grant_reads_free_and_a_past_due_plan_keeps_its_plan(client):
    _, ended, _ = await kullanici(client, "bitti@example.com")
    _, late, _ = await kullanici(client, "gecikmis@example.com")
    await set_row(client, ended, "pilot", status="cancelled")  # an operator ended the grant
    await set_row(client, late, "pro", status="past_due")      # the provider's grace period
    async with client._maker() as s:
        assert await get_org_plan(ended, s) == "free"
        assert await get_org_plan(late, s) == "pro"


async def test_the_payment_webhook_writes_the_row_the_resolver_reads(client):
    from app.services.stripe_billing import _update_org_subscription

    _, org, _ = await kullanici(client, "oder@example.com")
    async with client._maker() as s:
        await _update_org_subscription(s, org, "pro", "active", "sub_1", "cus_1")
    async with client._maker() as s:
        assert await get_org_plan(org, s) == "pro"
        await _update_org_subscription(s, org, "starter", "cancelled", None, None)
    async with client._maker() as s:
        assert await get_org_plan(org, s) == "free"


async def test_an_unreadable_plan_is_not_read_as_free(client, monkeypatch):
    headers, _, _ = await kullanici(client, "okunmaz@example.com")

    async def broken(*_a, **_k):
        raise MeteringUnavailable()

    monkeypatch.setattr("app.services.usage_meter.get_org_subscription", broken)
    assert (await client.get(f"{P}/billing/subscription", headers=headers)).status_code == 503
    assert (await client.get(f"{P}/org/me", headers=headers)).json()["data"]["plan"] == "unknown"


# ── the refusal ─────────────────────────────────────────────────────────────────

async def test_the_refusal_names_the_limit_and_the_reset_day_and_never_a_checkout(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "support_contact", "destek@tiphys.example")
    _, org, _ = await kullanici(client, "dolu@example.com")
    async with client._maker() as s:
        for _ in range(3):
            await meter_upload(s, org, uuid.uuid4().hex)
        with pytest.raises(UsageLimitExceeded) as hit:
            await check_upload_limit(org, s)
    msg = str(hit.value)
    assert "3/3" in msg and "Ücretsiz" in msg
    assert f"{next_reset_label()} tarihinde yenilenir" in msg and next_reset_label() == "1 Aralık 2026"
    assert "destek@tiphys.example" in msg
    assert "/billing" not in msg and "yükselt" not in msg.lower()


async def test_the_reset_day_is_the_first_of_the_next_istanbul_month_across_the_year_end():
    with clock.pinned(clock.parse_instant("2026-12-31T21:30:00Z")):  # already 1 January in Istanbul
        assert next_reset_label() == "1 Şubat 2027"
    with clock.pinned(clock.parse_instant("2026-12-15T10:00:00Z")):
        assert next_reset_label() == "1 Ocak 2027"


async def test_with_no_support_contact_no_address_is_invented_and_the_inviter_is_the_way_forward(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "support_contact", "")
    _, org, _ = await kullanici(client, "yonetici@example.com")
    async with client._maker() as s:
        for _ in range(3):
            await meter_upload(s, org, uuid.uuid4().hex)
        with pytest.raises(UsageLimitExceeded, match="sizi davet eden kişiyle iletişime geçin") as hit:
            await check_upload_limit(org, s)
    assert "platform yöneticinizle" not in str(hit.value)


async def test_the_upload_refusal_over_http_is_the_same_sentence_without_an_upgrade_link(client):
    headers, org, _ = await kullanici(client, "http@example.com")
    async with client._maker() as s:
        for _ in range(3):
            await meter_upload(s, org, uuid.uuid4().hex)
    r = await client.post(f"{P}/upload", headers=headers, files={"file": ("a.csv", b"Tarih,Tutar\n2026-11-01,5\n", "text/csv")})
    assert r.status_code == 402
    detail = r.json().get("detail") or r.json()
    assert "upgrade_url" not in str(detail) and "/billing" not in str(detail)


# ── a duplicate upload costs nothing ────────────────────────────────────────────

async def completed_job(client, org: str, *amounts: int, metered: bool = True) -> str:
    async with client._maker() as db:
        job = AnalysisJob(filename="ekstre.csv", file_path="/e.csv", file_type="csv", org_id=org, status=JobStatus.COMPLETED)
        db.add(job)
        await db.flush()
        for i, cents in enumerate(amounts):
            db.add(Transaction(job_id=job.id, amount_kurus=cents, currency="TRY", type="income", category="sales",
                               vendor="Müşteri A", description=f"Satış {i}",
                               transaction_date=clock.parse_instant(f"2026-11-{i + 1:02d}T09:00:00Z")))
        await db.commit()
        if metered:
            await meter_upload(db, org, job.id)
        return str(job.id)


async def used(client, org: str) -> int:
    async with client._maker() as s:
        return await get_monthly_usage(org, "upload", s)


async def test_the_same_file_again_adds_no_rows_and_gives_its_quota_back(client):
    _, org, _ = await kullanici(client, "tekrar@example.com")
    first = await completed_job(client, org, 100_00, 250_00)
    async with client._maker() as s:
        assert (await append_job(s, first))["new"] == 2
    assert await used(client, org) == 1                       # new rows: it stays counted

    again = await completed_job(client, org, 100_00, 250_00)   # the same statement, uploaded again
    assert await used(client, org) == 2                       # counted when it arrives (the gate does not wait)
    async with client._maker() as s:
        counts = await append_job(s, again)
    assert (counts["new"], counts["already"]) == (0, 2)
    assert await used(client, org) == 1                       # given back once the outcome is known

    async with client._maker() as s:
        await append_job(s, again)                             # run again (backfill, retry): nothing more is returned
        assert await return_upload(s, org, again, None) is False
    assert await used(client, org) == 1


async def test_a_file_with_one_new_row_stays_counted(client):
    _, org, _ = await kullanici(client, "kismen@example.com")
    first = await completed_job(client, org, 100_00)
    second = await completed_job(client, org, 100_00, 999_00)
    async with client._maker() as s:
        await append_job(s, first)
        assert (await append_job(s, second))["new"] == 1
    assert await used(client, org) == 2


async def test_a_job_that_was_never_metered_is_never_refunded(client):
    _, org, _ = await kullanici(client, "olculmemis@example.com")
    first = await completed_job(client, org, 100_00, metered=False)
    again = await completed_job(client, org, 100_00, metered=False)
    async with client._maker() as s:
        await append_job(s, first)
        await append_job(s, again)
    assert await used(client, org) == 0


async def test_the_refund_nets_in_the_month_the_upload_was_counted_in(client):
    _, org, _ = await kullanici(client, "ay@example.com")
    with clock.pinned(clock.parse_instant("2026-10-31T10:00:00Z")):
        old = await completed_job(client, org, 100_00)
        uploaded_at = clock.now()
    async with client._maker() as s:
        await append_job(s, old)
    again = await completed_job(client, org, 100_00)           # November: counted in November
    async with client._maker() as s:
        assert await return_upload(s, org, again, uploaded_at) is True  # given back into October's books
    assert await used(client, org) == 1                         # November still holds this month's one upload
    async with client._maker() as s:  # and the sum never reads below zero
        await s.execute(text("DELETE FROM usage_events WHERE resource = 'upload' AND quantity = 1"))
        await s.commit()
    assert await used(client, org) == 0


async def test_a_pilot_company_keeps_the_pilot_allowance_not_the_free_three(client, monkeypatch):
    _, org, _ = await kullanici(client, "pilot2@example.com")
    await set_row(client, org, "pilot")
    monkeypatch.setattr(get_settings(), "pilot_uploads_per_month", 5)
    async with client._maker() as s:
        for _ in range(4):
            await meter_upload(s, org, uuid.uuid4().hex)
        await check_upload_limit(org, s)  # 4 of 5: allowed, which the free plan would have refused
        await meter_upload(s, org, uuid.uuid4().hex)
        with pytest.raises(UsageLimitExceeded, match=r"5/5.*Pilot"):
            await check_upload_limit(org, s)


# ── the billing page's facts ────────────────────────────────────────────────────

async def test_with_no_payment_provider_the_api_says_so_and_checkout_refuses_cleanly(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "support_contact", "destek@tiphys.example")
    headers, org, _ = await kullanici(client, "odemesiz@example.com")
    await set_row(client, org, "pilot")
    sub = (await client.get(f"{P}/billing/subscription", headers=headers)).json()["data"]
    assert sub["checkout_available"] is False and sub["support_contact"] == "destek@tiphys.example"
    assert (await client.get(f"{P}/billing/plans")).json()["data"]["checkout_available"] is False

    r = await client.post(f"{P}/billing/checkout", headers=headers,
                          json={"plan": "pro", "success_url": "http://t/s", "cancel_url": "http://t/c"})
    assert r.status_code == 503
    text_ = str(r.json())
    assert "Ödeme şu an açık değil" in text_ and "destek@tiphys.example" in text_ and "Stripe" not in text_


async def test_with_a_provider_configured_the_api_offers_checkout(client, monkeypatch):
    from app.services import stripe_billing

    monkeypatch.setattr(stripe_billing.get_stripe_service(), "_enabled", True)
    headers, _, _ = await kullanici(client, "odeyen@example.com")
    sub = (await client.get(f"{P}/billing/subscription", headers=headers)).json()["data"]
    assert sub["checkout_available"] is True


# ── the browser's upload path is metered like POST /upload ──────────────────────

CSV = b"Tarih;Aciklama;Tutar;Bakiye;Para Birimi\n01.11.2026;Satis;100,00;100,00;TRY\n"


async def test_the_browsers_upload_route_is_gated_and_metered_like_the_api_route(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auto_enqueue_analysis_on_upload", False)
    headers, org, _ = await kullanici(client, "tarayici@example.com")
    for k in range(3):
        r = await client.post(f"{P}/data-quality/validate-and-upload", headers=headers,
                              files={"file": (f"e{k}.csv", CSV + bytes(k), "text/csv")})
        assert r.status_code == 200 and r.json()["data"]["job_id"], r.text
    assert await used(client, org) == 3                      # each accepted file counted once
    r = await client.post(f"{P}/data-quality/validate-and-upload", headers=headers,
                          files={"file": ("e9.csv", CSV, "text/csv")})
    assert r.status_code == 402 and "3/3" in str(r.json()) and "/billing" not in str(r.json())
    assert await used(client, org) == 3                      # the refused file added nothing


async def test_a_file_whose_analysis_failed_gives_its_quota_back_once(client):
    _, org, _ = await kullanici(client, "bozuk@example.com")
    job = await completed_job(client, org, 100_00)           # metered; stands for a job that then ended failed
    assert await used(client, org) == 1
    async with client._maker() as s:
        assert await return_upload(s, org, job, None) is True
        assert await return_upload(s, org, job, None) is False
    assert await used(client, org) == 0


async def test_an_erased_company_is_not_written_to_by_a_refund_and_nothing_breaks(client, monkeypatch):
    from app.services.privacy import tombstone

    _, org, _ = await kullanici(client, "silinmis@example.com")
    job = await completed_job(client, org, 100_00)
    seen: list[str] = []

    async def erased(_db, org_id):
        seen.append(org_id)
        raise tombstone.OrgErasedError("erased")

    monkeypatch.setattr(tombstone, "refuse_if_erased", erased)

    # The erasure check runs on PostgreSQL only: make this session's dialect say so for the gate.
    async with client._maker() as s:
        monkeypatch.setattr(type(s.get_bind().dialect), "name", "postgresql", raising=False)
        assert await return_upload(s, org, job, None) is False   # skipped silently, no exception
    assert seen == [org]
    monkeypatch.undo()
    assert await used(client, org) == 1                           # the refund row was never written


# ── the allowance is said before a file is read ─────────────────────────────────

async def _used_up(client, email: str):
    headers, org, _ = await kullanici(client, email, role="owner")
    async with client._maker() as s:
        for _ in range(3):
            await meter_upload(s, org, uuid.uuid4().hex)
    return headers


async def test_the_preview_is_refused_at_once_when_the_months_files_are_used_up(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "support_contact", "")
    headers = await _used_up(client, "onizleme-dolu@example.com")
    files = {"files": ("ekstre.csv", b"Tarih;Aciklama;Tutar\n01.12.2026;Kira;-100,00\n", "text/csv")}
    resp = await client.post(f"{P}/veri/onizle", files=files, headers=headers)
    assert resp.status_code == 402
    detail = resp.json()["details"]
    assert detail["error"] == "plan_limit_exceeded"
    assert detail["used"] == 3 and detail["limit"] == 3
    assert "platform yöneticinizle" not in detail["message"]
    assert "sizi davet eden kişiyle iletişime geçin" in detail["message"]


async def test_the_preview_is_not_refused_while_files_remain(client):
    headers, _, _ = await kullanici(client, "onizleme-acik@example.com", role="owner")
    files = {"files": ("ekstre.csv", b"Tarih;Aciklama;Tutar\n01.12.2026;Kira;-100,00\n", "text/csv")}
    resp = await client.post(f"{P}/veri/onizle", files=files, headers=headers)
    assert resp.status_code != 402, resp.text  # the limit does not stop it (what the preview itself says is another test's)


async def test_the_usage_summary_says_when_the_allowance_comes_back(client):
    headers = await _used_up(client, "kullanim-ozeti@example.com")
    resp = await client.get(f"{P}/billing/usage", headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["resets_on"] == next_reset_label()
    assert data["resources"]["upload"]["used"] == 3
    assert data["resources"]["upload"]["limit"] == 3
