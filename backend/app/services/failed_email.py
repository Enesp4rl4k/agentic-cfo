"""The e-mails of a company that could not be delivered, and the retry of one (readiness 6.6).

Owner and admin see, from the outbox rows of their own organisation, every e-mail that is
`failed` (given up) or waiting for its next automatic attempt, with the reason in plain words.
No body, no raw error text (an SMTP exception string can carry host names or addresses).

Retry is a person's decision on one `failed` row: it becomes `pending` and due now, with the
attempt counter reset to 0. Reset, not continued: after five failures the counter already sits at
the limit, so "continued" would give exactly one more try with no backoff; the person who looked
at the reason and retried deserves the normal five tries. The change is one conditional UPDATE
(`WHERE status = 'failed'`), so a double click or two admins change the row once; a row that is
already pending is reported as such, a sent row is refused. The row is never sent here: the
delivery pass locks and sends it, so it cannot go out twice.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox_message import FAILED, PENDING, OutboxMessage
from app.services.delivery_status import describe

EMAIL = "email"
SCRUBBED = "[removed after delivery]"  # same marker as services.outbox.SCRUBBED

# reason code -> (tr, en); anything else is generic, never the raw exception text
_EMAIL_REASONS: dict[str, tuple[str, str]] = {
    "smtp_not_configured": ("e-posta sunucusu ayarlanmamış", "the e-mail server is not configured"),
    "recipient_not_allowed": (
        "alıcı, şirketin tanımlı alıcıları arasında değil", "the recipient is not one of the company's recipients"),
    "header_injection_refused": ("e-posta başlığı geçersiz", "the e-mail header was not valid"),
    "immediate_kind_not_allowed": ("bu e-posta türü gönderilemez", "this kind of e-mail may not be sent"),
    "unknown_delivery_class": ("bu e-posta türü gönderilemez", "this kind of e-mail may not be sent"),
}
_GENERIC = ("e-posta gönderilemedi", "the e-mail could not be sent")


def reason(last_error: str | None) -> dict[str, str]:
    """Specific words when the code is known (e-mail codes, then the shared `describe` table, then
    timeout / connection failures named by exception class or text); the generic sentence otherwise."""
    code = (last_error or "").split(":", 1)[0].strip()
    if code in _EMAIL_REASONS:
        tr, en = _EMAIL_REASONS[code]
        return {"code": code, "tr": tr, "en": en}
    low = (last_error or "").lower()
    if code.startswith("http_"):
        return describe(last_error)
    if "timeout" in low or "timed out" in low:
        return describe("timeout")
    if "connect" in low or "refused" in low or "unreachable" in low:
        return describe("connection_failed")
    known = describe(last_error)
    if known["code"] != "failed":
        return known
    return {"code": "failed", "tr": _GENERIC[0], "en": _GENERIC[1]}


def _item(row: OutboxMessage) -> dict[str, Any]:
    failed = row.status == FAILED
    return {
        "id": row.id,
        "recipient": row.recipient,
        "subject": row.subject,
        "kind": row.kind or row.source,
        "state": "failed" if failed else "retrying",
        "attempts": row.attempts,
        "last_failure": reason(row.last_error) if row.last_error else None,
        "next_attempt_at": row.next_attempt_at.isoformat() if row.next_attempt_at and not failed else None,
        "created_at": row.created_at.isoformat(),
        # A security mail's one-time link is removed once it fails for good: nothing left to resend.
        "can_retry": failed and row.body != SCRUBBED,
    }


async def list_failed(db: AsyncSession, org_id: str, limit: int = 100) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(OutboxMessage)
            .where(
                OutboxMessage.org_id == org_id,
                OutboxMessage.channel == EMAIL,
                or_(
                    OutboxMessage.status == FAILED,
                    (OutboxMessage.status == PENDING) & (OutboxMessage.attempts > 0),
                ),
            )
            .order_by(OutboxMessage.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [_item(r) for r in rows]


async def retry(db: AsyncSession, org_id: str, message_id: str) -> str:
    """"queued" | "already_pending" | "not_found" | "sent" | "gone" (the text was removed)."""
    row = (
        await db.execute(
            select(OutboxMessage).where(
                OutboxMessage.id == message_id, OutboxMessage.org_id == org_id, OutboxMessage.channel == EMAIL
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return "not_found"
    if row.status == FAILED and row.body == SCRUBBED:
        return "gone"
    changed = (
        await db.execute(
            update(OutboxMessage)
            .where(OutboxMessage.id == row.id, OutboxMessage.org_id == org_id, OutboxMessage.status == FAILED)
            .values(status=PENDING, attempts=0, next_attempt_at=None)
        )
    ).rowcount
    if changed:
        return "queued"
    await db.refresh(row)
    return "already_pending" if row.status == PENDING else "sent"
