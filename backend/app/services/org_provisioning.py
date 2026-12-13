"""Create an organisation: the one place a company row comes from (workspace screen and pilot invite).

`POST /org/create` and the redemption of a pilot invite both make a company and its owner. The slug rules
(unique, never the reserved `demo-` prefix) and the regional defaults are the same for both.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization

# Turkish letters that have no clean Unicode decomposition (dotless i) or that must not lose their meaning
# when the accent is stripped; everything else (ş, ğ, ü, ö, ç, accents of other languages) folds by NFKD.
_TR_FOLD = str.maketrans({"ı": "i", "İ": "I", "ş": "s", "Ş": "S", "ğ": "g", "Ğ": "G",
                          "ü": "u", "Ü": "U", "ö": "o", "Ö": "O", "ç": "c", "Ç": "C"})


def ascii_fold(text: str) -> str:
    """`Kaya Mensucat AŞ` -> `Kaya Mensucat AS`: Turkish letters to their ASCII neighbours, other accents dropped."""
    folded = unicodedata.normalize("NFKD", text.translate(_TR_FOLD))
    return folded.encode("ascii", "ignore").decode("ascii")


def slugify(name: str) -> str:
    slug = ascii_fold(name).lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_-]+", "-", slug)
    slug = slug.strip("-")
    return slug[:80]


def regional_defaults(country_code: str) -> dict[str, Any]:
    cc = country_code.upper()
    if cc == "TR":
        return {"country_code": "TR", "base_currency": "TRY", "locale": "tr-TR", "regional_packs": ["tr"]}
    return {"country_code": cc, "base_currency": "USD", "locale": "en-US", "regional_packs": []}


async def unique_slug(db: AsyncSession, wanted: str) -> str:
    """`wanted` or `wanted-1`, `wanted-2`, ... whichever is free. The `demo-` prefix is reserved for guests."""
    base = slugify(wanted) or "sirket"  # a chosen slug is folded too: new addresses are ASCII
    if base.startswith("demo-"):
        base = f"org-{base}"
    slug, counter = base, 1
    while (await db.execute(select(Organization.id).where(Organization.slug == slug))).first() is not None:
        slug = f"{base}-{counter}"
        counter += 1
    return slug


class InvalidOrgName(ValueError):
    """The company name has nothing in it."""


def clean_org_name(value: str | None) -> str:
    """The name as it is stored: trimmed, and never blank (a name of only spaces says nothing)."""
    name = (value or "").strip()
    if not name:
        raise InvalidOrgName("Şirket adı boş bırakılamaz. Şirketinizin adını yazın.")
    return name


async def create_organisation(
    db: AsyncSession, *, name: str, slug: str | None = None, description: str | None = None,
    country_code: str = "TR",
) -> Organization:
    """Add the organisation to the caller's transaction and flush it (the caller commits)."""
    name = clean_org_name(name)
    org = Organization(
        name=name,
        slug=await unique_slug(db, slug or slugify(name)),
        description=description,
        **regional_defaults(country_code),
    )
    db.add(org)
    await db.flush()
    return org
