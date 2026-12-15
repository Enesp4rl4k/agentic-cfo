"""Who a receivable's customer is, and which customers the owner said are one (Müşteri kartı).

The customer is the key the product already groups receivables by: `invoice_identity.party_token`, a hash of the tax
number written in the counterparty field, else of the NORMALISED name (case, Turkish İ/I, punctuation and the legal
form A.Ş. / Ltd. Şti. removed; words are never dropped). Two spellings that normalise alike are therefore one
customer, as they already are in the payment-reminder section; a record with no name has no customer.

Beyond that nothing is merged by the system. Spellings that only RESEMBLE each other ("Mavi" / "Mavi Tekstil San. ve
Tic.") are offered as `similar`, and the owner may declare two customers one (`CustomerLink`, a view rule): the card
and the list then combine them and every row still carries the name it was written under. A link is a pair; a
customer's group is everything connected to it by active pairs, and taking a link back splits them again.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.invoice_identity import legal_form, names_agree, normalise_party, party_token
from app.models.customer_link import CustomerLink
from app.models.decision import DecidedVia, DecisionKind
from app.models.open_item import OpenItem
from app.services import decisions

TARGET_TYPE = "customer_link"
LINKED, UNLINKED = "linked", "unlinked"
LOAD_LIMIT = 20_000
SIMILAR_LIMIT = 10
_TOKEN = re.compile(r"^[nt][0-9a-f]{12}$")


def is_token(text: str) -> bool:
    return bool(_TOKEN.match(text))


@dataclass
class Customer:
    """One customer: every spelling and receivable that belongs to it (its own tokens and the ones linked to it)."""

    key: str                                  # the smallest token of the group: stable while the group is
    tokens: set[str] = field(default_factory=set)
    items: list[OpenItem] = field(default_factory=list)
    spellings: Counter[str] = field(default_factory=Counter)
    name_of_token: dict[str, str] = field(default_factory=dict)

    @property
    def name(self) -> str:
        """The spelling the records use most (the first one met on a tie)."""
        return max(self.spellings, key=lambda n: (self.spellings[n], -list(self.spellings).index(n)))


async def load_receivables(db: AsyncSession, org_id: str) -> tuple[list[OpenItem], bool]:
    """Every receivable of the organisation that names a customer, open or closed, and whether more were left out."""
    rows = (await db.execute(
        select(OpenItem).where(
            OpenItem.org_id == org_id, OpenItem.direction == "receivable", OpenItem.counterparty.is_not(None),
        ).order_by(OpenItem.issue_date.desc(), OpenItem.id).limit(LOAD_LIMIT + 1)
    )).scalars().all()
    return list(rows[:LOAD_LIMIT]), len(rows) > LOAD_LIMIT


async def active_links(db: AsyncSession, org_id: str) -> list[CustomerLink]:
    rows = await db.execute(
        select(CustomerLink).where(CustomerLink.org_id == org_id, CustomerLink.revoked_at.is_(None))
        .order_by(CustomerLink.created_at, CustomerLink.id)
    )
    return list(rows.scalars())


def _components(tokens: Iterable[str], links: Iterable[CustomerLink]) -> dict[str, str]:
    """token -> the smallest token of its group (union-find over the active pairs)."""
    parent = {t: t for t in tokens}

    def find(t: str) -> str:
        while parent[t] != t:
            parent[t] = parent[parent[t]]
            t = parent[t]
        return t

    for link in links:
        if link.token_a in parent and link.token_b in parent:
            a, b = find(link.token_a), find(link.token_b)
            if a != b:
                parent[max(a, b)] = min(a, b)
    return {t: find(t) for t in parent}


def build_customers(org_id: str, items: Iterable[OpenItem], links: Iterable[CustomerLink]) -> dict[str, Customer]:
    """The customers of the organisation by key. Items whose counterparty reduces to nothing are not here."""
    tokened = [(i, party_token(org_id, i.counterparty)) for i in items]
    root = _components({t for _, t in tokened if t}, links)
    out: dict[str, Customer] = {}
    for item, token in tokened:
        if token is None:
            continue
        customer = out.setdefault(root[token], Customer(key=root[token]))
        name = (item.counterparty or "").strip()
        customer.tokens.add(token)
        customer.items.append(item)
        customer.spellings[name] += 1
        customer.name_of_token.setdefault(token, name)
    return out


def customer_of_token(customers: dict[str, Customer], token: str) -> Customer | None:
    return next((c for c in customers.values() if token in c.tokens), None)


def linked_tokens(token: str, links: Iterable[CustomerLink]) -> set[str]:
    """`token` and every token connected to it by active pairs (no receivables needed)."""
    pairs = [(lk.token_a, lk.token_b) for lk in links]
    seen = {token}
    grew = True
    while grew:
        grew = False
        for a, b in pairs:
            if (a in seen) != (b in seen):
                seen.update((a, b))
                grew = True
    return seen


def _compatible(a: str, b: str) -> bool:
    """Could these two written names be one company? Their words nest, no tax number differs and their legal forms
    (A.Ş. / Ltd.) do not name two different kinds of company."""
    if not normalise_party(a) or not normalise_party(b) or not names_agree(a, b):
        return False
    forms = {legal_form(a), legal_form(b)} - {None}
    return len(forms) <= 1


def similar(customer: Customer, others: Iterable[Customer]) -> list[Customer]:
    """Other customers whose name resembles this one's, nearest-looking first by key order; at most `SIMILAR_LIMIT`.
    The system proposes; it never joins them."""
    found = [
        o for o in others
        if o.key != customer.key and any(_compatible(a, b) for a in customer.spellings for b in o.spellings)
    ]
    return sorted(found, key=lambda o: (o.name.casefold(), o.key))[:SIMILAR_LIMIT]


class LinkRefused(Exception):
    """The link cannot be made or taken back; `detail` is the sentence for the owner."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


async def link_customers(db: AsyncSession, *, user_id: str, org_id: str, one: Customer, other: Customer) -> CustomerLink:
    """The owner says these two customers are one. Refused when they already are, or when a name is missing."""
    if one.key == other.key:
        raise LinkRefused("Bu iki kayıt zaten aynı müşteri olarak birleştirilmiş.")
    a, b = sorted((one, other), key=lambda c: c.key)
    link = CustomerLink(
        org_id=org_id, token_a=a.key, token_b=b.key, name_a=a.name[:300], name_b=b.name[:300],
        created_by=user_id, created_at=datetime.now(UTC),
    )
    db.add(link)
    await db.flush()
    refs = [{"type": "open_item", "id": i.id} for i in (a.items[:25] + b.items[:25])]
    decision = await decisions.record_decision(
        db, org_id=org_id, kind=DecisionKind.CUSTOMER_LINK, target_type=TARGET_TYPE, target_id=link.id,
        outcome=LINKED, decided_via=DecidedVia.HUMAN, decided_by=user_id, evidence_refs=refs,
        after={"customer_a": a.name, "customer_b": b.name, "view_rule_only": True},
    )
    link.decision_id = decision.id
    return link


async def unlink_customers(db: AsyncSession, *, user_id: str, link: CustomerLink) -> CustomerLink:
    """Take a link back: the two customers are separate again. The row stays, revoked."""
    if link.revoked_at is not None:
        raise LinkRefused("Bu birleştirme zaten geri alınmış.")
    decision = await decisions.record_decision(
        db, org_id=str(link.org_id), kind=DecisionKind.CUSTOMER_LINK, target_type=TARGET_TYPE, target_id=link.id,
        outcome=UNLINKED, decided_via=DecidedVia.HUMAN, decided_by=user_id,
        after={"customer_a": link.name_a, "customer_b": link.name_b, "view_rule_only": True},
        supersedes_id=link.decision_id,
    )
    link.revoked_at, link.revoked_by, link.revoke_decision_id = datetime.now(UTC), user_id, decision.id
    return link
