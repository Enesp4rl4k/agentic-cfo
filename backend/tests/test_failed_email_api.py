"""Failed e-mails: owner/admin list, retry of one row, tenant isolation (readiness 6.6)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest_asyncio
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.outbox_message import OutboxMessage
from app.services import outbox
from tests.api_helpers import bellek_istemcisi, kullanici

API = "/api/v1/notifications/failed-emails"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _row(client, org_id: str, key: str, **values) -> str:
    async with client._maker() as db:
        row = await outbox.enqueue(
            db, key=key, org_id=org_id, channel="email", recipient="a@example.com",
            subject="Pazartesi bülteni", body="metin", source="t", source_ref=key,
        )
        for name, value in values.items():
            setattr(row, name, value)
        await db.commit()
        return row.id


async def _get(client, row_id: str) -> OutboxMessage:
    async with client._maker() as db:
        return (await db.execute(select(OutboxMessage).where(OutboxMessage.id == row_id))).scalar_one()


async def test_lists_failed_and_retrying_rows_in_words_for_owner_and_admin_only(client):
    owner, org_id, _ = await kullanici(client, "own@example.com")
    analyst, _, _ = await kullanici(client, "an@example.com", role="analyst")
    soon = datetime.now(UTC) + timedelta(minutes=5)
    await _row(client, org_id, "f", status="failed", attempts=5, last_error="ConnectError: smtp.secret.host refused")
    await _row(client, org_id, "r", status="pending", attempts=2, last_error="x", next_attempt_at=soon)
    await _row(client, org_id, "n", status="pending", attempts=0)  # fresh, not a problem
    await _row(client, org_id, "s", status="sent", attempts=1)
    assert (await client.get(API, headers=analyst)).status_code == 403
    emails = (await client.get(API, headers=owner)).json()["data"]["emails"]
    assert sorted(e["state"] for e in emails) == ["failed", "retrying"]
    failed = next(e for e in emails if e["state"] == "failed")
    assert failed["recipient"] == "a@example.com" and failed["attempts"] == 5 and failed["can_retry"] is True
    assert failed["last_failure"]["tr"] == "hedefe bağlanılamadı"
    assert "secret.host" not in str(emails) and "metin" not in str(emails)  # no raw error, no body
    retrying = next(e for e in emails if e["state"] == "retrying")
    assert retrying["next_attempt_at"] is not None and retrying["can_retry"] is False


async def test_retry_requeues_once_and_is_idempotent_and_audited(client):
    owner, org_id, _ = await kullanici(client, "own@example.com")
    rid = await _row(client, org_id, "f", status="failed", attempts=5, last_error="smtp_not_configured")
    first = await client.post(f"{API}/{rid}/retry", headers=owner)
    assert first.status_code == 200 and first.json()["data"]["status"] == "queued"
    row = await _get(client, rid)
    assert (row.status, row.attempts, row.next_attempt_at) == ("pending", 0, None)
    again = await client.post(f"{API}/{rid}/retry", headers=owner)
    assert again.status_code == 200 and again.json()["data"]["status"] == "already_pending"
    async with client._maker() as db:
        logs = (await db.execute(select(AuditLog).where(AuditLog.action == "outbox.email_retry"))).scalars().all()
    assert len(logs) == 1  # the second call changed nothing and wrote nothing


async def test_retry_refuses_a_sent_row_and_a_scrubbed_one(client):
    owner, org_id, _ = await kullanici(client, "own@example.com")
    sent = await _row(client, org_id, "s", status="sent", attempts=1)
    gone = await _row(client, org_id, "g", status="failed", attempts=5, body=outbox.SCRUBBED)
    assert (await client.post(f"{API}/{sent}/retry", headers=owner)).status_code == 409
    assert (await client.post(f"{API}/{gone}/retry", headers=owner)).status_code == 409
    assert (await _get(client, sent)).status == "sent" and (await _get(client, gone)).status == "failed"


async def test_retry_is_for_owner_and_admin_only(client):
    _owner, org_id, _ = await kullanici(client, "own@example.com")
    analyst, _, _ = await kullanici(client, "an@example.com", role="analyst")
    rid = await _row(client, org_id, "f", status="failed", attempts=5)
    assert (await client.post(f"{API}/{rid}/retry", headers=analyst)).status_code == 403
    assert (await _get(client, rid)).status == "failed"


async def test_another_company_cannot_see_or_retry_a_row(client):
    _a, org_a, _ = await kullanici(client, "a@example.com")
    other, _org_b, _ = await kullanici(client, "b@example.com")
    rid = await _row(client, org_a, "f", status="failed", attempts=5)
    assert (await client.get(API, headers=other)).json()["data"]["emails"] == []
    assert (await client.post(f"{API}/{rid}/retry", headers=other)).status_code == 404
    assert (await _get(client, rid)).status == "failed"


async def test_the_reason_is_specific_when_known_and_generic_only_as_fallback(client):
    owner, org_id, _ = await kullanici(client, "own@example.com")
    for key, err in (("a", "timeout"), ("b", "connection refused"), ("c", "TimeoutError: x"),
                     ("d", "ConnectionRefusedError: [Errno 111]"), ("e", "http_503"), ("f", "weird thing")):
        await _row(client, org_id, key, status="failed", attempts=5, last_error=err)
    emails = (await client.get(API, headers=owner)).json()["data"]["emails"]
    said = {e["last_failure"]["code"]: e["last_failure"]["tr"] for e in emails}
    assert said["timeout"] == "zaman aşımı" and said["connection_failed"] == "hedefe bağlanılamadı"
    assert said["http_503"] == "hedef 503 yanıtı verdi" and said["failed"] == "e-posta gönderilemedi"
    assert sum(e["last_failure"]["code"] == "timeout" for e in emails) == 2
