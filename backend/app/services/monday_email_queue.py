"""The Monday e-mail's facts, its preview, and its way into the outbox (`services/monday_email` is the content).

Off by default, twice: `MONDAY_EMAIL_ENABLED` (the deployment) and each person's own choice (`opted_in`). There is
no place to store that choice yet, so `opted_in` answers nobody: nothing is queued until the column exists.

When both are on, the job writes one outbox row per person for (company, ISO week), from Monday 08:00 in the
business zone. It replaces the longer briefing e-mail (`services/briefing_delivery`) for that person and week, so
there is one e-mail. A company with an accountant is left to the briefing flow: its e-mail waits for the
accountant's release (owner decision K10), which this one does not have.

The outbox sends plain text only, so the queued body is the text version; the HTML is shown in the preview.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import degraded
from app.core.clock import business_today, business_tz
from app.core.currency_totals import fmt_money, normalise, split_by_currency
from app.core.turkish import long_date
from app.models.open_item import OpenItem
from app.models.outbox_message import OutboxMessage
from app.services import mail_text, outbox
from app.services.essential_obligations import missing_essentials, missing_phrase_tr
from app.services.held_rows import REASON_TEXT, pending_rows
from app.services.ingest.currencies import is_currency_code
from app.services.monday_email import (
    QUESTIONS_SHOWN,
    Balance,
    EmailData,
    MondayEmail,
    Payment,
    build,
    render_text,
)

logger = logging.getLogger(__name__)

SOURCE = "monday_email"
JOB = "monday_email"
_INSTRUMENT_LABELS = {"cheque": "Çek", "promissory_note": "Senet", "recurring": "Düzenli ödeme"}


def week_key(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def week_start(day: date) -> date:
    """The Monday of `day`'s week: the day the e-mail is written for."""
    return day - timedelta(days=day.weekday())


async def opted_in(db: AsyncSession, org_id: str, addresses: list[str]) -> list[str]:
    """Of these recipients, those who turned the e-mail on. Nobody can yet: the choice has no column."""
    return []


# ── facts ────────────────────────────────────────────────────────────────────


def _code(value: Any) -> str:
    """A currency as the e-mail may print it: a known ISO 4217 code, else "" (written "para birimi bilinmiyor").

    The stored value is whatever a file or a person gave; only a code from the fixed list reaches the text."""
    code = normalise(value) if isinstance(value, str) else ""
    return code if is_currency_code(code) else ""


def _payment(row: dict[str, Any], currency: str) -> Payment:
    instrument = row.get("instrument")
    # A statutory title comes from the tax rules; every other description can name someone.
    label = str(row.get("description")) if instrument == "tax" else _INSTRUMENT_LABELS.get(str(instrument), "Fatura ödemesi")
    note = ""
    if row.get("basis_reason") == "overdue_payable_placed_in_week_1":
        note = "vadesi geçmiş"
    elif row.get("rescheduled"):
        note = "onaylanan ödeme planındaki tarih"
    return Payment(
        currency, int(row["amount_cents"]), str(row.get("expected_date") or row.get("due_date")), label,
        estimated=row.get("basis") == "estimated", note=note,
    )


async def _other_currency_payments(db: AsyncSession, org_id: str, cur: str, anchor: date) -> list[Payment]:
    """This week's payments in every other currency (the radar's weeks hold one currency only)."""
    from app.services.payment_plan import effective_dates
    from app.services.radar_currency import other_currency_projections
    from app.services.recurring_obligations import (
        detect_recurring_obligations,
        project_recurring_obligations,
    )
    from app.services.tax_calendar import project_tax_obligations

    week_end = anchor + timedelta(days=6)
    out: list[Payment] = []
    moved = await effective_dates(db, org_id)
    items = (await db.execute(
        select(OpenItem).where(OpenItem.org_id == org_id, OpenItem.status == "open", OpenItem.direction == "payable")
    )).scalars().all()
    # Each payment stays one line under its own currency: nothing here is added, within a currency or across.
    _, others = split_by_currency(items, cur)
    for stored, group in others.items():
        if not stored:
            continue  # an item that names no currency
        for item in group:
            remaining = item.amount_cents - item.paid_cents
            on = moved.get(item.id) or item.due_date
            if remaining <= 0 or on is None or on > week_end:
                continue
            out.append(Payment(
                _code(stored), remaining, on.isoformat(), _INSTRUMENT_LABELS.get(str(item.instrument), "Fatura ödemesi"),
                note="vadesi geçmiş" if on < anchor else "",
            ))
    for stored in await other_currency_projections(db, org_id, cur, anchor, 1):
        code = _code(stored)
        recurring = project_recurring_obligations(await detect_recurring_obligations(db, org_id, stored), anchor, 1)
        out.extend(Payment(code, r.amount_cents, r.expected_date.isoformat(), "Düzenli ödeme", estimated=True)
                   for r in recurring if r.expected_date <= week_end)
        out.extend(Payment(code, t.amount_cents, t.expected_date.isoformat(), t.title, estimated=True)
                   for t in await project_tax_obligations(db, org_id, anchor, 1, stored) if t.expected_date <= week_end)
    return out


def held_sentence(payload: dict[str, Any]) -> str:
    """One waiting row as one sentence: its date, its amount and the fixed reason. Never its text."""
    reasons = list(payload.get("hold_reasons") or [])
    reason = reasons[0] if reasons else ""
    words = "giriş mi çıkış mı olduğu doğrulanamadı" if reason == "balance_chain_start" else REASON_TEXT.get(reason, "onayınızı bekliyor")
    try:
        when = f"{long_date(str(payload.get('transaction_date')))} tarihli "
    except ValueError:
        when = "tarihi bilinmeyen "
    cents = payload.get("amount_cents")
    if isinstance(cents, int) and cents:
        code = "" if payload.get("currency_assumed") else _code(payload.get("currency"))
        amount = f"{fmt_money(abs(cents), code)}{'' if code else ' (para birimi bilinmiyor)'} tutarındaki"
    else:
        amount = "tutarı bilinmeyen"
    return f"{when}{amount} hareket: {words.rstrip('.')}{'' if words.endswith('?') else '.'}"


async def gather(db: AsyncSession, org_id: str, *, anchor: date) -> EmailData:
    """Read what the e-mail may say for the week starting at `anchor`."""
    from app.services.cash_radar import compute_cash_radar
    from app.services.monday_briefing import assemble_monday_briefing

    briefing = await assemble_monday_briefing(db, org_id, anchor_date=anchor)
    end = (anchor + timedelta(days=6)).isoformat()
    if not briefing.has_data:
        return EmailData(week_start=anchor.isoformat(), week_end=end, has_data=False)
    radar = await compute_cash_radar(db, org_id, anchor_date=anchor)
    limit = get_settings().radar_balance_stale_after_days
    opening, cur = radar.opening_cash, radar.currency
    shown = _code(cur)

    balances = [
        Balance(shown, opening.balance_cents, opening.as_of, opening.stale, opening.basis == "assumed")
        if opening else Balance(shown, None)
    ]
    held_currencies = {cur}
    for o in radar.other_currency_balances:
        as_of = str(o["as_of"])[:10]
        age = (anchor - date.fromisoformat(as_of)).days
        balances.append(Balance(_code(o["currency"]), int(o["balance_cents"]), as_of, age > limit))
        held_currencies.add(str(o["currency"]))
    # No balance is known for these: one line per code, and one for every stored value that is not a code.
    unheld = dict.fromkeys(_code(t["currency"]) for t in radar.other_currency_totals
                           if t["currency"] not in held_currencies)
    balances.extend(Balance(code, None) for code in unheld)
    notes = []
    if radar.base_state == "ambiguous":
        notes.append("Şirketin para birimi henüz seçilmedi.")
    if opening and opening.left_out:
        notes.append(f"{len(opening.left_out)} hesap güncel olmadığı için bu rakama eklenmedi.")
    if radar.unproven_statements:
        notes.append(f"{len(radar.unproven_statements)} ekstrenin bakiyesi hesaba katılmadı.")

    week = radar.weeks[0] if radar.weeks else None
    payments = [_payment(p, shown) for p in (week.payables if week else [])]
    payments += await _other_currency_payments(db, org_id, cur, anchor)

    rows = await pending_rows(db, org_id)
    documents = radar.held_documents.count if radar.held_documents else 0
    questions: list[str] = []
    if documents:
        questions.append(f"{documents} belge, kayıtlı bir tutarı ikinci kez sayıyor olabilir; kararınız bekleniyor.")
    if radar.account_questions:
        questions.append("Bazı ekstrelerin aynı banka hesabına ait olup olmadığını onaylamanız gerekiyor.")
    questions += [held_sentence(r.payload) for r in rows[:QUESTIONS_SHOWN]]

    # Entered AND history-derived payments: an essential the list above can already hold is not called missing.
    missing = missing_essentials(SimpleNamespace(**p) for w in radar.weeks for p in w.payables)

    return EmailData(
        week_start=anchor.isoformat(),
        week_end=end,
        has_data=True,
        balances=tuple(balances),
        balance_notes=tuple(notes),
        payments=tuple(payments),
        missing_essentials=missing_phrase_tr(missing),
        question_count=len(rows) + documents + len(radar.account_questions),
        questions=tuple(questions[:QUESTIONS_SHOWN]),
        excluded_from_figures=bool(rows or documents),
    )


async def compose(db: AsyncSession, org_id: str, *, anchor: date) -> MondayEmail | None:
    data = await gather(db, org_id, anchor=anchor)
    return build(data, app_url=get_settings().frontend_url, brand=mail_text.brand_name())


# ── queue ────────────────────────────────────────────────────────────────────


def _key(org_id: str, day: date, address: str) -> str:
    return f"{SOURCE}:{org_id}:{week_key(day)}:{address}"


async def addressed_this_week(db: AsyncSession, org_id: str, day: date) -> set[str]:
    """Who already has this week's e-mail row: the briefing e-mail leaves them out."""
    prefix = f"{SOURCE}:{org_id}:{week_key(day)}:"
    rows = await db.execute(
        select(OutboxMessage.recipient).where(OutboxMessage.org_id == org_id, OutboxMessage.key.startswith(prefix, autoescape=True))
    )
    return set(rows.scalars().all())


async def _due_recipients(db: AsyncSession, org_id: str, day: date) -> list[str]:
    """Opted-in recipients still to be written to this week; empty while the flag is off."""
    from app.services import briefing_delivery

    if not get_settings().monday_email_enabled or await briefing_delivery.has_accountant(db, org_id):
        return []
    wanted = await opted_in(db, org_id, await briefing_delivery.recipients(db, org_id))
    if not wanted:
        return []
    briefed = set((await db.execute(
        select(OutboxMessage.recipient).where(
            OutboxMessage.org_id == org_id,
            OutboxMessage.source == briefing_delivery.SOURCE,
            OutboxMessage.source_ref == f"brief_{org_id}_{day.strftime('%Y%W')}",
        )
    )).scalars().all())
    done = briefed | await addressed_this_week(db, org_id, day)
    return [a for a in wanted if a not in done]


async def enqueue_monday_email(db: AsyncSession, org_id: str, *, anchor: date) -> list[OutboxMessage]:
    """Write this week's rows (the caller commits). Nothing when off, already written, or without data."""
    addresses = await _due_recipients(db, org_id, anchor)
    if not addresses:
        return []
    mail = await compose(db, org_id, anchor=anchor)
    if mail is None:
        return []
    body = render_text(mail)
    return [
        await outbox.enqueue(
            db, key=_key(org_id, anchor, address), org_id=org_id, channel="email", recipient=address,
            subject=mail.subject, body=body, source=SOURCE, source_ref=week_key(anchor),
        )
        for address in addresses
    ]


# ── schedule ─────────────────────────────────────────────────────────────────


async def dispatch() -> int:
    """One pass over the companies; each (company, week) is claimed in the run ledger. Returns rows written."""
    from app.database import engine, get_session_factory
    from app.models.organization import Organization
    from app.services.schedule_runner import run_guarded

    if not get_settings().monday_email_enabled:
        return 0
    today = business_today()
    if today.weekday() != 0:
        return 0
    factory = get_session_factory(engine())
    async with factory() as db:
        org_ids = [str(o) for o in (await db.execute(select(Organization.id))).scalars().all()]
    written = 0
    for org_id in org_ids:
        # Only a company with someone to write to takes a ledger row: opting in later that Monday still counts.
        try:
            async with factory() as db:
                if not await _due_recipients(db, org_id, today):
                    continue
        except Exception as exc:
            # An outage skips this company for this pass (the next is ten minutes away); a programming error is
            # re-raised to the scheduler, which logs the failed run.
            degraded.soft_fail("monday_email.recipients", exc)
            logger.warning("monday e-mail: recipients could not be read (org=%s)", org_id)
            continue
        count: list[int] = []

        async def work(db: AsyncSession, org: str = org_id, count: list[int] = count) -> None:
            count.append(len(await enqueue_monday_email(db, org, anchor=today)))

        if await run_guarded(JOB, org_id, week_key(today), work) == "done":
            written += sum(count)
    return written


def cron_fields() -> dict[str, Any]:
    """Monday from 08:00 in the business zone, again every ten minutes until 17:50: a restart at 08:00 loses nothing."""
    return {"day_of_week": "mon", "hour": "8-17", "minute": "*/10", "timezone": business_tz()}


def register(process: str) -> bool:
    """Add the job to the scheduler of the process that owns the crons. Not added at all while the flag is off."""
    from apscheduler.triggers.cron import CronTrigger

    from app import scheduler

    settings = get_settings()
    if not (settings.monday_email_enabled and settings.scheduler_enabled and settings.scheduler_process == process):
        return False
    scheduler._add(
        scheduler.get_scheduler(), dispatch, JOB, CronTrigger(**cron_fields()), grace=scheduler.GRACE_HOURLY, ttl=540
    )
    return True
