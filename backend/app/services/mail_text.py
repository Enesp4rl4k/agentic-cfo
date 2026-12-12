"""The words every e-mail of the product shares: language, role names, signature, "why you got this".

One language per e-mail. The language is the organisation's stored locale (the same setting the
screens follow: `organizations.locale`, "tr-TR" for a Turkish company): a locale that starts with
"en" gives English, anything else, and every message that belongs to no organisation yet (a pilot
invitation, a reset for an account without one), gives Turkish. A message is never both.

The role names mirror `orgSwitcher.roles` of the Turkish messages (frontend/src/lib/i18n/messages/tr.ts),
the table the invitation page reads; `tests/test_mail_text.py` compares the two.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.branding import get_brand
from app.core.turkish import long_date
from app.models.organization import Organization

TR = "tr"
EN = "en"

ROLE_LABELS: dict[str, dict[str, str]] = {
    TR: {
        "owner": "Sahip", "admin": "Yönetici", "cfo": "CFO", "analyst": "Analist",
        "viewer": "İzleyici", "smmm": "Mali müşavir",
    },
    EN: {
        "owner": "Owner", "admin": "Administrator", "cfo": "CFO", "analyst": "Analyst",
        "viewer": "Viewer", "smmm": "Accountant",
    },
}


def brand_name() -> str:
    return " ".join((get_brand().name or "Tiphys").split())


def one_line(value: object, limit: int = 120) -> str:
    """A user-controlled value on one line: no CR/LF (so no header can be injected), no runs of blanks."""
    return " ".join(str(value or "").split())[:limit]


def role_label(role: str | None, locale: str = TR) -> str | None:
    """The role's name in the language of the mail, or None for a role we have no name for
    (the caller then uses neutral wording; a raw code is never shown)."""
    return ROLE_LABELS.get(locale, ROLE_LABELS[TR]).get(str(role or "").strip().lower())


def date_text(value: object, locale: str = TR) -> str:
    return long_date(value, locale)


def locale_of(raw: str | None) -> str:
    return EN if (raw or "").strip().lower().startswith("en") else TR


async def mail_locale(db: AsyncSession, org_id: str | None) -> str:
    """The language of a mail written for `org_id`: its stored locale, Turkish when there is none."""
    if not org_id or org_id == "system":
        return TR
    raw = (await db.execute(select(Organization.locale).where(Organization.id == org_id))).scalar_one_or_none()
    return locale_of(raw)


_REGARDS = {TR: "Saygılarımızla", EN: "Kind regards"}


def finish(locale: str, paragraphs: list[str], why: str) -> str:
    """Body = paragraphs, the signature, then one line saying why this e-mail was sent."""
    name = brand_name()
    return "\n\n".join([*paragraphs, f"{_REGARDS.get(locale, _REGARDS[TR])},\n{name}", f"--\n{why}"])


def alert_subject(title: str) -> str:
    """Subject of a proactive alert e-mail: the alert's own title under the product's name."""
    return f"{brand_name()}: {one_line(title, 150)}"


def alert_body(text: str) -> str:
    brand = brand_name()
    why = f"Bu e-postayı, şirketinizin {brand} uyarı bildirimlerinin alıcıları arasında olduğunuz için aldınız."
    return finish(TR, [text], why)
