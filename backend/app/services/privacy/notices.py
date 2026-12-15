"""Versioned acceptance of the privacy notice and the terms of use.

The text of both is the owner's documents (PR #68's drafts, once a lawyer has reviewed them), linked from
`PRIVACY_NOTICE_URL` / `TERMS_URL`; this product holds no legal text. What it holds is evidence: which version a person
accepted and when (`TermsAcceptance`). Changing `PRIVACY_NOTICE_VERSION` or `TERMS_VERSION` makes every person who accepted
an older one "must accept" again; the front end asks, and `accept` records the answer. A stale version is refused (409),
so a person cannot accept text they were not shown.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.privacy_records import TermsAcceptance

DOCUMENTS = ("privacy_notice", "terms")


class NoticeUnpublished(ValueError):
    """The text has no real link and this is a production host: a person must not be asked to accept it."""


def is_published(url: str) -> bool:
    """Whether a link to the text is configured that a person can open (absolute, a real host)."""
    from app.config import get_settings
    from app.core.preflight import _notice_url_problem, is_production

    return _notice_url_problem(url or "", https_only=is_production(get_settings())) is None


def acceptable(url: str) -> bool:
    """May this text be accepted here? Always where a real link exists; without one only outside production
    (a laptop, the test suite, the e2e journey), never on a production host: the acceptance record would be
    evidence of a text nobody could read."""
    from app.config import get_settings
    from app.core.preflight import is_production

    return is_published(url) or not is_production(get_settings())


def current() -> dict[str, dict[str, str]]:
    from app.config import get_settings

    s = get_settings()
    return {"privacy_notice": {"version": s.privacy_notice_version, "url": s.privacy_notice_url},
            "terms": {"version": s.terms_version, "url": s.terms_url}}


async def status(db: AsyncSession, user_id: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for doc, now in current().items():
        last = (await db.execute(
            select(TermsAcceptance).where(TermsAcceptance.user_id == user_id, TermsAcceptance.document == doc)
            .order_by(TermsAcceptance.accepted_at.desc()).limit(1)
        )).scalar_one_or_none()
        accepted = last is not None and last.version == now["version"]
        out[doc] = {"version": now["version"], "url": now["url"] or None,
                    "published": is_published(now["url"]), "acceptable": acceptable(now["url"]),
                    "accepted_version": last.version if last else None,
                    "accepted_at": (last.accepted_at if last.accepted_at.tzinfo else last.accepted_at.replace(tzinfo=UTC)).isoformat() if last else None,
                    "must_accept": not accepted}
    out["must_accept"] = any(out[d]["must_accept"] for d in DOCUMENTS)
    out["blocked"] = any(out[d]["must_accept"] and not out[d]["acceptable"] for d in DOCUMENTS)
    return out


async def accept(db: AsyncSession, user_id: str, versions: dict[str, str], source: str = "in_app") -> list[str]:
    """Record acceptance of the CURRENT versions named in `versions`. Raises ValueError when one is not current."""
    now = current()
    unknown = [d for d in versions if d not in now]
    if unknown:
        raise ValueError("Bilinmeyen belge.")
    stale = [d for d, v in versions.items() if v != now[d]["version"]]
    if stale:
        raise ValueError("Belgenin sürümü güncel değil; yeni sürümü görüp yeniden onaylayın.")
    if [d for d in versions if not acceptable(now[d]["url"])]:
        raise NoticeUnpublished("Aydınlatma metni ve koşullar henüz yayımlanmadı; okunamayan bir metin kabul edilemez.")
    recorded = []
    for doc, version in versions.items():
        have = (await db.execute(
            select(TermsAcceptance.id).where(TermsAcceptance.user_id == user_id, TermsAcceptance.document == doc,
                                             TermsAcceptance.version == version).limit(1)
        )).first()
        if have is None:
            db.add(TermsAcceptance(user_id=user_id, document=doc, version=version, source=source,
                                   accepted_at=datetime.now(UTC)))
            recorded.append(doc)
    await db.commit()
    return recorded


async def stage_at_signup(db: AsyncSession, user_id: str, versions: dict[str, str] | None, source: str) -> list[str]:
    """Add the acceptances a person sent with sign-up or invite-accept to the CALLER's transaction (no commit).

    Only a CURRENT version is recorded: evidence of acceptance is never written for text the person was not shown, and a
    stale or unknown entry is dropped rather than refusing the sign-up (the screen asks again after sign-in)."""
    now = current()
    recorded = []
    for doc, version in (versions or {}).items():
        if doc in now and version == now[doc]["version"] and acceptable(now[doc]["url"]):
            db.add(TermsAcceptance(user_id=user_id, document=doc, version=version, source=source, accepted_at=datetime.now(UTC)))
            recorded.append(doc)
    return recorded
