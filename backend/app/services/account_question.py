"""The one question about a statement whose account is not known: "the same account's statement, or another account?".

Two uploads can hold the same bank lines (same day, amount, side and description) while only one of them states its account
(an IBAN or account number). Nothing tells whether they are one account uploaded twice or two accounts with equal lines,
so `ledger_documents.repeats` holds the rows of the later file out of every total (`possible_duplicate`) and the person
answers once for the whole file:

- the same account's statement: the held rows are excluded (nothing is counted twice);
- another account: the held rows are kept (both accounts' lines count).

Two files that both state an account never wait here: the same account is one row (`ledger._fingerprint`), another account
is another row (`account_scope`).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob
from app.models.canonical_transaction import CanonicalTransaction
from app.services.account_scope import scope_of_job

REASON = "account_not_stated"


async def states_account_differently(db: AsyncSession, row: CanonicalTransaction, match: CanonicalTransaction) -> bool:
    """True when exactly one of the two bank lines comes from a statement that states its account."""
    if not row.source_job_id or not match.source_job_id or row.source_job_id == match.source_job_id:
        return False
    if row.source_record_id.startswith(("doc:", "inv:")) or match.source_record_id.startswith(("doc:", "inv:")):
        return False
    mine, theirs = await scope_of_job(db, row.source_job_id), await scope_of_job(db, match.source_job_id)
    return bool(mine) != bool(theirs)


async def question_of(db: AsyncSession, row: CanonicalTransaction, match: CanonicalTransaction) -> dict[str, Any]:
    """What the screen needs to ask it in words: the two files and which of them states no account."""
    this_job, other_job = await db.get(AnalysisJob, row.source_job_id), await db.get(AnalysisJob, match.source_job_id)
    return {
        "job_id": row.source_job_id,
        "this_file": this_job.filename if this_job else None,
        "other_file": other_job.filename if other_job else None,
        "this_states_account": bool(await scope_of_job(db, row.source_job_id)),
    }


async def rows_to_wait(db: AsyncSession | None, org_id: str | None, rows: list[dict[str, Any]], account: str | None) -> int:
    """How many of a statement's accepted rows the ledger will hold for this question when the file is added."""
    return len(await waiting_rows(db, org_id, rows, account))


async def waiting_rows(db: AsyncSession | None, org_id: str | None, rows: list[dict[str, Any]], account: str | None) -> set[int]:
    """The indexes (into `rows`) of the accepted rows the ledger will hold for this question when the file is added (the
    preview's figures, judged by the same `repeats` rule the ledger uses): rows not already in the ledger that match a row
    of another upload which states an account when this one does not, or the other way round."""
    if db is None or not org_id or not rows:
        return set()
    from app.services.account_scope import stamp
    from app.services.ingest.persist import build_transaction
    from app.services.ledger import record_ids
    from app.services.ledger_documents import (
        day_of,
        existing_rows,
        load_aliases,
        others_by_money,
        repeats,
    )

    txs = stamp([build_transaction("onizleme", r) for r in rows], account)
    sira = {id(tx): i for i, tx in enumerate(txs)}
    ids, _ = record_ids(org_id, txs, await load_aliases(db, org_id))
    known = await existing_rows(db, org_id, [i for i, _ in ids])
    fresh = [(rid, tx) for rid, tx in ids if rid not in known]
    if not fresh:
        return set()
    others = await others_by_money(db, org_id, "onizleme", [day_of(tx.transaction_date) for _, tx in fresh])
    waiting: set[int] = set()
    for rid, tx in fresh:
        near = repeats(others, tx, rid)
        if near is None:
            continue
        # `repeats` names the nearest row only; whether its upload states an account is read from the same index.
        if any(bool(other[4]) != bool(account) for rows_ in others.values() for other in rows_ if other[1] == near):
            waiting.add(sira[id(tx)])
    return waiting


def new_rows(accepted: int, already: int | None, waiting: int) -> int | None:
    """What the preview calls "new": accepted rows that are neither already there nor waiting for the account question."""
    return None if already is None else max(accepted - already - waiting, 0)
