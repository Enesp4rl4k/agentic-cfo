"""The immediate class: outbox messages that need no human release.

A business message (a briefing, an alert) leaves only under a standing preference or after a
person's release. A few messages are different: the person asked for them a moment ago and
they hold no business data — an invitation, a password-reset link, a test of a connection the
person just configured, a reply to a signed inbound chat message. Those go out at once, but
only through this module, so the class cannot become a way to send business data unreleased:

- the allowlist `IMMEDIATE_KINDS` names every template kind; a kind not in it cannot be
  written (`ImmediateKindRefused`), and the sender re-checks it on every delivery;
- a caller never supplies text. Each `enqueue_*` below takes the few facts its template
  needs (a link, an organisation name, a role) and renders the subject and body itself, on
  one line where a header is concerned;
- the recipient rule is per kind: the invitee or the account holder; an address or destination
  the organisation already has (connection test); the person who wrote to the bot (reply).

A reply that would carry company figures is not a `bot_reply`: it must be a released message.

Kinds that carry a one-time link are scrubbed from the row once delivered (`scrub`).
E-mail verification (`email_verification`) is one of them: the address is the recipient.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import outbound
from app.core.email_address import normalize_email
from app.models.outbox_message import IMMEDIATE, OutboxMessage
from app.services import mail_text, outbox

# Organisation id of a message that belongs to no organisation (a password reset for a person
# without one; a bot reply). No organisation's delivery list shows it.
SYSTEM_ORG = "system"


class ImmediateKindRefused(ValueError):
    """The kind, channel or recipient is not one the immediate class allows."""


@dataclass(frozen=True)
class Kind:
    channels: frozenset[str]
    scrub: bool


IMMEDIATE_KINDS: dict[str, Kind] = {
    "org_invite": Kind(frozenset({"email"}), scrub=True),
    "password_reset": Kind(frozenset({"email"}), scrub=True),
    "email_verification": Kind(frozenset({"email"}), scrub=True),
    # Sent to an address that tried to register while it already has an account: no token, only the
    # sign-in and reset pages, so there is nothing to scrub.
    "account_exists": Kind(frozenset({"email"}), scrub=False),
    "connection_test": Kind(frozenset({"email", "slack", "webhook"}), scrub=False),
    "bot_reply": Kind(frozenset({"whatsapp", "slack_bot"}), scrub=False),
    # A platform operator's invitation to register a new company (carries the one-time token).
    "pilot_invite": Kind(frozenset({"email"}), scrub=True),
    # Fixed text to the platform operators (services/operator_alerts.py): identifiers only, no business data.
    "operator_alert": Kind(frozenset({"email"}), scrub=False),
    # To the account holder when repeated failed sign-ins locked the account (services/login_guard.py): no link, no token.
    "login_locked": Kind(frozenset({"email"}), scrub=False),
}


def kind_allows(kind: str | None, channel: str) -> bool:
    spec = IMMEDIATE_KINDS.get(kind or "")
    return spec is not None and channel in spec.channels


def kind_scrubs(kind: str | None) -> bool:
    spec = IMMEDIATE_KINDS.get(kind or "")
    return spec is not None and spec.scrub


def _line(value: str, limit: int = 120) -> str:
    """One line of text: a name that reaches a subject or a sentence cannot carry a newline."""
    return mail_text.one_line(value, limit)


async def _write(
    db: AsyncSession, *, kind: str, key: str, org_id: str, channel: str, recipient: str,
    subject: str, body: str, source_ref: str,
) -> OutboxMessage:
    if not kind_allows(kind, channel):
        raise ImmediateKindRefused(f"{kind!r} may not be sent by {channel!r}")
    return await outbox.enqueue(
        db, key=key, org_id=org_id, channel=channel, recipient=recipient, subject=subject,
        body=body, source=kind, source_ref=source_ref, delivery_class=IMMEDIATE, kind=kind,
    )


async def enqueue_org_invite(
    db: AsyncSession, *, invite_id: str, org_id: str, email: str, org_name: str, role: str,
    accept_url: str, expires_at: datetime, inviter_name: str = "",
) -> OutboxMessage:
    """The invitation e-mail, to the address invited.

    A `viewer` invitation is the read-only one (an accountant looking at the weekly picture): it says who
    invited, for which company, that nothing can be changed or approved, and that access can be withdrawn."""
    loc = await mail_text.mail_locale(db, org_id)
    name, brand = _line(org_name), mail_text.brand_name()
    label = mail_text.role_label(role, loc)  # an unknown role is left out, never shown as a code
    until = mail_text.date_text(expires_at.date(), loc)
    by = _line(inviter_name, 80)
    read_only = str(role).strip().lower() == "viewer"
    if loc == mail_text.EN:
        subject = f"{brand}: you have been invited to {name}"
        paragraphs = [
            (f"{by} has invited you" if by else "You have been invited")
            + f" to join {name} on {brand}." + (f" Your role: {label}." if label else ""),
            f"Accept the invitation: {accept_url}",
            f"The link is valid until {until}.",
        ]
        if read_only:
            paragraphs.insert(1, "This is read-only access to the company's weekly picture: cash position, "
                              "this week's work, payables and receivables, and the weekly briefing. You cannot change "
                              "or approve anything or upload files, and the company can remove your access at any time.")
        why = f"You are receiving this because someone invited this address to {name} on {brand}."
    else:
        subject = f"{brand}: {name} şirketine davet edildiniz"
        paragraphs = [
            (f"{by} sizi {name} şirketine {brand} üzerinde katılmanız için davet etti." if by
             else f"{name} şirketine {brand} üzerinde katılmanız için davet edildiniz.")
            + (f" Rolünüz: {label}." if label else ""),
            f"Daveti kabul etmek için: {accept_url}",
            f"Bağlantı {until} tarihine kadar geçerlidir.",
        ]
        if read_only:
            paragraphs.insert(1, "Bu, şirketin haftalık tablosuna salt okunur erişimdir: nakit durumu, bu haftanın işi, "
                              "ödenecekler ve tahsil edilecekler ile haftalık bülten. Hiçbir şeyi değiştiremezsiniz, onay "
                              "veremezsiniz, dosya yükleyemezsiniz ve ay sonu paketini kullanamazsınız; şirket erişiminizi istediği zaman kaldırabilir.")
        why = f"Bu e-postayı, biri bu adresi {brand} üzerinde {name} şirketine davet ettiği için aldınız."
    return await _write(
        db, kind="org_invite", key=f"org_invite:{invite_id}", org_id=org_id, channel="email",
        recipient=normalize_email(email), subject=subject, body=mail_text.finish(loc, paragraphs, why),
        source_ref=invite_id,
    )


async def enqueue_pilot_invite(
    db: AsyncSession, *, invite_id: str, email: str, company_name: str, register_url: str,
    expires_at: datetime,
) -> OutboxMessage:
    """The pilot invitation, to the address invited: whoever follows the link becomes the owner of a new company.

    It belongs to no organisation yet, so there is no stored locale: Turkish."""
    loc = await mail_text.mail_locale(db, None)
    name, brand = _line(company_name), mail_text.brand_name()
    until = mail_text.date_text(expires_at.date(), loc)
    if loc == mail_text.EN:
        subject = f"You have been invited to {brand}: {name}"
        paragraphs = [
            f"You have been invited to {brand} for {name}. Create your account from the link: you become "
            "the owner of the company and can invite your team afterwards.",
            f"Create your account: {register_url}",
            f"The link is valid until {until} and works once.",
        ]
        why = f"You are receiving this because {brand} invited this address to set up {name}."
    else:
        subject = f"{brand}'e davet edildiniz: {name}"
        paragraphs = [
            f"{name} şirketi için {brand}'e davet edildiniz. Bağlantıdan hesabınızı oluşturun; şirketin "
            "sahibi siz olacaksınız ve ekibinizi sonra davet edebilirsiniz.",
            f"Hesabınızı oluşturmak için: {register_url}",
            f"Bağlantı {until} tarihine kadar geçerlidir ve yalnızca bir kez kullanılabilir.",
        ]
        why = f"Bu e-postayı, {brand} bu adresi {name} için davet ettiği için aldınız."
    return await _write(
        db, kind="pilot_invite", key=f"pilot_invite:{invite_id}", org_id=SYSTEM_ORG, channel="email",
        recipient=normalize_email(email), subject=subject, body=mail_text.finish(loc, paragraphs, why),
        source_ref=invite_id,
    )


async def enqueue_operator_alert(
    db: AsyncSession, *, key: str, email: str, subject: str, body: str,
) -> OutboxMessage:
    """A fixed-text alert to one platform operator address (and only to one: see `operator_alerts.operators`)."""
    from app.services.operator_alerts import operators

    address = normalize_email(email)
    if address not in operators():
        raise ImmediateKindRefused("recipient_not_an_operator")
    return await _write(
        db, kind="operator_alert", key=key, org_id=SYSTEM_ORG, channel="email", recipient=address,
        subject=f"[{mail_text.brand_name()}] {_line(subject, 100)}", body=body, source_ref=key[:100],
    )


async def enqueue_login_locked(
    db: AsyncSession, *, key_ref: str, org_id: str | None, email: str, lock_minutes: int,
) -> OutboxMessage:
    """"Your account had repeated failed sign-ins and is locked for a while", to the address of the account.

    Fixed text with no link: a mail about a sign-in attack must not itself be a way in (or a phishing template)."""
    loc = await mail_text.mail_locale(db, org_id)
    brand = mail_text.brand_name()
    if loc == mail_text.EN:
        subject = f"{brand}: failed sign-in attempts on your account"
        paragraphs = [
            "There were repeated failed sign-in attempts on your account. For your safety, sign-ins are "
            f"paused for about {lock_minutes} minutes and resume on their own.",
            "If this was you, wait and try again. If not, we recommend changing your password (use "
            "\"Forgot password\" on the sign-in page).",
            "Nothing in this e-mail needs a click.",
        ]
        why = "You are receiving this because of failed sign-in attempts on your account."
    else:
        subject = f"{brand}: hesabınıza başarısız giriş denemeleri yapıldı"
        paragraphs = [
            "Hesabınıza art arda başarısız giriş denemesi yapıldı. Güvenliğiniz için hesabınıza girişler "
            f"yaklaşık {lock_minutes} dakika süreyle durduruldu; süre dolunca kendiliğinden açılır.",
            "Bu denemeleri siz yaptıysanız bekleyip tekrar deneyin. Yapmadıysanız şifrenizi değiştirmenizi "
            "öneririz (giriş sayfasındaki \"Şifremi unuttum\" seçeneği).",
            "Bu e-postadaki hiçbir bağlantıya tıklamanız gerekmez.",
        ]
        why = "Bu e-postayı, hesabınıza yapılan başarısız giriş denemeleri nedeniyle aldınız."
    return await _write(
        db, kind="login_locked", key=f"login_locked:{key_ref}", org_id=org_id or SYSTEM_ORG, channel="email",
        recipient=normalize_email(email), subject=subject, body=mail_text.finish(loc, paragraphs, why),
        source_ref=key_ref[:100],
    )


async def enqueue_password_reset(
    db: AsyncSession, *, token_id: str, org_id: str | None, email: str, reset_url: str,
    expires_minutes: int,
) -> OutboxMessage:
    """The reset link, to the address of the account."""
    loc = await mail_text.mail_locale(db, org_id)
    brand = mail_text.brand_name()
    if loc == mail_text.EN:
        subject = f"{brand}: reset your password"
        paragraphs = [
            f"We received a request to reset your {brand} password. The link is valid for "
            f"{expires_minutes} minutes and works once.",
            f"Reset your password: {reset_url}",
            "If you did not ask for this, ignore this e-mail: your password stays as it is.",
        ]
        why = "You are receiving this because a password reset was requested for this address."
    else:
        subject = f"{brand}: şifrenizi sıfırlayın"
        paragraphs = [
            f"{brand} şifrenizi sıfırlamak için bir istek aldık. Bağlantı {expires_minutes} dakika "
            "geçerlidir ve yalnızca bir kez kullanılabilir.",
            f"Şifrenizi sıfırlamak için: {reset_url}",
            "Bu isteği siz yapmadıysanız bu e-postayı yok sayın; şifreniz değişmez.",
        ]
        why = "Bu e-postayı, bu adres için şifre sıfırlama istendiği için aldınız."
    return await _write(
        db, kind="password_reset", key=f"password_reset:{token_id}", org_id=org_id or SYSTEM_ORG,
        channel="email", recipient=normalize_email(email), subject=subject,
        body=mail_text.finish(loc, paragraphs, why), source_ref=token_id,
    )


async def enqueue_email_verification(
    db: AsyncSession, *, token_id: str, org_id: str | None, email: str, verify_url: str,
    expires_hours: int,
) -> OutboxMessage:
    """The verification link, to the address being verified."""
    loc = await mail_text.mail_locale(db, org_id)
    brand = mail_text.brand_name()
    if loc == mail_text.EN:
        subject = f"{brand}: verify your e-mail address"
        paragraphs = [
            f"Verify your e-mail address to activate your {brand} account. The link is valid for "
            f"{expires_hours} hours and works once.",
            f"Verify your address: {verify_url}",
            "If you did not create this account, ignore this e-mail.",
        ]
        why = f"You are receiving this because this address was used to create a {brand} account."
    else:
        subject = f"{brand}: e-posta adresinizi doğrulayın"
        paragraphs = [
            f"{brand} hesabınızı etkinleştirmek için e-posta adresinizi doğrulayın. Bağlantı "
            f"{expires_hours} saat geçerlidir ve yalnızca bir kez kullanılabilir.",
            f"Adresinizi doğrulamak için: {verify_url}",
            "Bu hesabı siz açmadıysanız bu e-postayı yok sayın.",
        ]
        why = f"Bu e-postayı, bu adresle bir {brand} hesabı açıldığı için aldınız."
    return await _write(
        db, kind="email_verification", key=f"email_verification:{token_id}",
        org_id=org_id or SYSTEM_ORG, channel="email", recipient=normalize_email(email),
        subject=subject, body=mail_text.finish(loc, paragraphs, why), source_ref=token_id,
    )


async def enqueue_account_exists(
    db: AsyncSession, *, user_id: str, org_id: str | None, email: str, login_url: str, reset_url: str,
) -> OutboxMessage:
    """The "you already have an account" mail, to the address that someone tried to register again.

    Replaces the "already registered" error of /auth/register, so the page itself cannot tell a
    stranger which addresses exist. Contains no token: the reset page proves the mailbox itself."""
    loc = await mail_text.mail_locale(db, org_id)
    brand = mail_text.brand_name()
    if loc == mail_text.EN:
        subject = f"{brand}: you already have an account"
        paragraphs = [
            "An account already exists for this e-mail address, so a new one was not created.",
            f"Sign in: {login_url}\nForgot your password? {reset_url}",
            "If this was not you, ignore this e-mail: nothing changed on your account.",
        ]
        why = f"You are receiving this because someone tried to register this address on {brand}."
    else:
        subject = f"{brand}: bu adresle zaten bir hesabınız var"
        paragraphs = [
            "Bu e-posta adresiyle zaten bir hesabınız var, bu yüzden yeni bir hesap açılmadı.",
            f"Giriş yapmak için: {login_url}\nŞifrenizi mi unuttunuz? {reset_url}",
            "Bu isteği siz yapmadıysanız bu e-postayı yok sayın; hesabınızda hiçbir şey değişmedi.",
        ]
        why = f"Bu e-postayı, biri bu adresle {brand}'e kayıt olmayı denediği için aldınız."
    return await _write(
        db, kind="account_exists", key=f"account_exists:{user_id}:{uuid.uuid4().hex}",
        org_id=org_id or SYSTEM_ORG, channel="email", recipient=normalize_email(email),
        subject=subject, body=mail_text.finish(loc, paragraphs, why), source_ref=user_id,
    )


async def mailed_recently(db: AsyncSession, *, kind: str, email: str, minutes: int) -> bool:
    """Whether this kind of mail went (or is queued) to this address inside the cool-down."""
    since = datetime.now(UTC) - timedelta(minutes=minutes)
    found = (
        await db.execute(
            select(OutboxMessage.id)
            .where(
                OutboxMessage.kind == kind,
                OutboxMessage.recipient == normalize_email(email),
                OutboxMessage.created_at > since,
            )
            .limit(1)
        )
    ).first()
    return found is not None


_TEST_TEXT = {
    "tr": "Bağlantı testi: bu mesajı görüyorsanız bağlantınız çalışıyor.",
    "en": "Connection test: if you can read this message, your connection works.",
}


PUBLIC_REFUSAL = "Hedefe ulaşılamadı veya izin verilmiyor. / The destination could not be reached or is not allowed."


async def record_test_refusal(
    db: AsyncSession, *, org_id: str, user_id: str | None, channel: str, reason: str, ip: str | None = None,
) -> str:
    """Keep the precise reason of a refused connection test in the audit log; return the one sentence
    the person sees (internal address, unresolvable name, port, not a member: all alike)."""
    from app.models.audit_log import AuditLog

    db.add(AuditLog(
        user_id=user_id, action="integrations.connection_test_refused", resource="/api/v1/integrations/test",
        request_body={"org_id": org_id, "channel": channel, "reason": reason[:80]}, ip_address=ip,
    ))
    await db.commit()
    return PUBLIC_REFUSAL


async def enqueue_connection_test(
    db: AsyncSession, *, test_id: str, org_id: str, channel: str, destination: str,
) -> OutboxMessage:
    """A fixed test message to a destination the person just configured.

    An e-mail goes only to someone the organisation may be mailed (a member or a listed
    recipient); a Slack or webhook URL must pass the same check the sender applies."""
    loc = await mail_text.mail_locale(db, org_id)
    brand = mail_text.brand_name()
    text = _TEST_TEXT[loc]
    title = "Connection test" if loc == mail_text.EN else "Bağlantı testi"
    if channel == "email":
        if normalize_email(destination) not in await outbox.allowed_email_recipients(db, org_id):
            raise ImmediateKindRefused("recipient_not_allowed")
        why = (
            f"You are receiving this because a connection test was started in {brand}."
            if loc == mail_text.EN else
            f"Bu e-postayı, {brand} içinde bir bağlantı testi başlatıldığı için aldınız."
        )
        recipient, body = normalize_email(destination), mail_text.finish(loc, [text], why)
    else:
        problem = await outbound.destination_problem(destination)
        if problem:
            raise ImmediateKindRefused(problem)
        recipient = outbox.destination_host(destination)
        if channel == "slack":
            body = json.dumps({"url": destination, "title": title, "message": text,
                               "severity": "info"})
        else:
            body = json.dumps({"url": destination, "event_type": "connection_test", "data": {"text": text}})
    return await _write(
        db, kind="connection_test", key=f"connection_test:{test_id}", org_id=org_id, channel=channel,
        recipient=recipient, subject=f"{brand}: {title}", body=body, source_ref=test_id,
    )


async def enqueue_bot_reply(
    db: AsyncSession, *, reply_id: str, channel: str, recipient: str, text: str,
    blocks: list[dict[str, object]] | None = None,
) -> OutboxMessage:
    """The bot's reply to the person who wrote to it (their number, or their Slack channel).

    The text is the gateway's answer to a message with no company context; an answer that
    carries company figures must be a released message instead."""
    if channel == "slack_bot":
        body = json.dumps({"channel": recipient, "text": text[:3000], "blocks": blocks or []})
    else:
        body = text[:3000]
    return await _write(
        db, kind="bot_reply", key=f"bot_reply:{reply_id}", org_id=SYSTEM_ORG, channel=channel,
        recipient=recipient[:255], subject="Bot reply", body=body, source_ref=reply_id,
    )
