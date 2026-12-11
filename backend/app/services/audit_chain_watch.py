"""Nightly check of the erasure proof chain (`org_erasure_records`): a broken link is an alert to the operators.

`verify_chain` existed but nothing called it, so a record edited or removed after the fact (the very thing the
hash chain is for) would never be noticed. The job runs under the run ledger (`schedule_runner.run_guarded`,
one row per day): a clean run is recorded `done`; a run that finds broken links alerts the operators (outbox,
key per day and operator, so a retry or a second process writes nothing twice) and is `done` as well, the alert
being its result. Alerts carry the count and the sequence numbers only: no company, no person.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

AUDIT_CHAIN_VERIFY = "audit_chain_verify"
BATCH = 1000          # records per read: the chain is walked in keyset pages, never loaded whole
SHOWN_IDS = 5         # how many broken sequence numbers the alert names


async def verify_chain_batched(db: AsyncSession, batch: int = BATCH) -> list[int]:
    """Sequence numbers of records that no longer match their hash (empty = intact), read `batch` rows at a time."""
    from app.models.erasure_record import OrgErasureRecord
    from app.services.org_erasure import GENESIS_HASH, _chain_hash, record_payload

    bad: list[int] = []
    prev, last = GENESIS_HASH, -1
    while True:
        rows = (await db.execute(
            select(OrgErasureRecord).where(OrgErasureRecord.seq > last).order_by(OrgErasureRecord.seq).limit(batch)
        )).scalars().all()
        if not rows:
            return bad
        for rec in rows:
            if rec.prev_hash != prev or rec.record_hash != _chain_hash(prev, record_payload(rec)):
                bad.append(rec.seq)
            prev = rec.record_hash
        last = rows[-1].seq


def alert_text(broken: list[int]) -> tuple[str, str]:
    first = ", ".join(str(n) for n in broken[:SHOWN_IDS])
    more = f" (ilk {SHOWN_IDS})" if len(broken) > SHOWN_IDS else ""
    subject = "Denetim kaydı zinciri bozuk"
    body = (
        f"Silme kanıtı zincirinde {len(broken)} bağlantı doğrulanamadı. Kayıt sıra numaraları{more}: {first}.\n"
        "Bir kayıt sonradan değiştirilmiş veya silinmiş olabilir; veritabanı erişim günlüklerini inceleyin.\n"
        f"{len(broken)} link(s) of the erasure proof chain failed verification (first ids: {first})."
    )
    return subject, body


async def _alert_operators(db: AsyncSession, broken: list[int], day: str) -> int:
    from app.services import mail_capability, outbox_immediate
    from app.services.operator_alerts import operators

    recipients = operators()
    if mail_capability.delivery() == "not_configured" or not recipients:
        logger.error("audit chain broken (%d link(s), first %s) but no operator can be mailed",
                     len(broken), broken[:SHOWN_IDS])
        return 0
    subject, body = alert_text(broken)
    for address in recipients:
        key = f"audit_chain_broken:{day}:{hashlib.sha256(address.encode()).hexdigest()[:12]}"
        await outbox_immediate.enqueue_operator_alert(db, key=key, email=address, subject=subject, body=body)
    return len(recipients)


async def run_audit_chain_check(now: datetime | None = None) -> str:
    """Nightly job body: verify, alert on broken links, record the run. Returns the ledger outcome.

    No blanket handler: `run_guarded` already records a failing `work` (ledger, retry, operator alert); anything
    else is a programming error and surfaces in the scheduler's log instead of being read as "nothing to do"."""
    from app.services import outbox
    from app.services.schedule_runner import GLOBAL, run_guarded

    day = (now or datetime.now(UTC)).strftime("%Y-%m-%d")
    found: list[int] = []

    async def work(db: Any) -> None:
        found.extend(await verify_chain_batched(db))
        if found:
            logger.error("audit chain: %d broken link(s), first %s", len(found), found[:SHOWN_IDS])
            await _alert_operators(db, found, day)

    outcome = await run_guarded(AUDIT_CHAIN_VERIFY, GLOBAL, day, work)
    if found and outcome == "done":
        outbox.kick()
    return outcome
