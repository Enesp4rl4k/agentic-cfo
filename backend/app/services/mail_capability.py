"""What the outbox can actually do with an e-mail right now, said plainly to the person who asked for one.

Every mail-dependent flow (verification, password reset, invitation) writes an outbox row and answers
"check your e-mail". That sentence is false when nothing can be sent. The state is a fact about the
deployment, not about the address, so it may be shown to anyone without telling them which accounts exist.

* `live`           a real SMTP sender is configured; the mail leaves the process.
* `dev_recorded`   development or tests: the sender is a recorded no-op, nothing leaves the process.
* `not_configured` production mode with no SMTP credentials: the mail would end as a failed outbox row.
                   Startup refuses this combination when a flow needs mail (core/preflight.py), so it is
                   only reachable by something unusual; the flows still refuse to pretend.
"""

from __future__ import annotations

from typing import Any, Literal

from app.config import get_settings

MailDelivery = Literal["live", "dev_recorded", "not_configured"]

# One language per notice, chosen the way the e-mails are (services/mail_text.py: the organisation's stored locale,
# Turkish when there is none). Never both in one string.
_NOTICES: dict[str, dict[str, str]] = {
    "dev_recorded": {
        "tr": "Geliştirme modu: e-posta gönderilmedi, yalnızca kaydedildi.",
        "en": "Development mode: the e-mail was recorded, not sent.",
    },
    "not_configured": {
        "tr": "E-posta gönderimi yapılandırılmamış; e-posta iletilemez.",
        "en": "Mail sending is not configured; no e-mail can be delivered.",
    },
}
INVITE_NOT_SENT = "E-posta gönderimi yapılandırılmamış; davet iletilemedi. Davet oluşturulmadı."
# Sign-up that needs a verification mail while nothing can be sent: refused before anything is created.
SIGNUP_UNAVAILABLE = "Şu anda yeni kayıt alınamıyor: doğrulama e-postası gönderilemiyor."


def signup_blocked(verification_required: bool) -> bool:
    """Open registration cannot work: the account would wait for a link that never arrives."""
    return verification_required and delivery() == "not_configured"


def delivery() -> MailDelivery:
    from app.services import outbox

    if not outbox.live():
        return "dev_recorded"
    settings = get_settings()
    return "live" if settings.smtp_user and settings.smtp_password else "not_configured"


def notice(state: MailDelivery | None = None, locale: str = "tr") -> str | None:
    """The sentence for `state` in one language (`locale` is "tr" or "en"; anything else is Turkish)."""
    state = state or delivery()
    by_language = _NOTICES.get(state)
    if by_language is None:  # "live": nothing to say
        return None
    return by_language.get(locale, by_language["tr"])


def fields(locale: str = "tr") -> dict[str, Any]:
    """The two keys every mail-dependent answer carries (the same for every caller of one language)."""
    state = delivery()
    return {"mail_delivery": state, "mail_notice": notice(state, locale)}
