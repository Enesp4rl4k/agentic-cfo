"""Which bank account a statement row belongs to, for the one question "is this row already in the ledger?".

A row's identity in the ledger is its date, amount, side and description (`ledger._fingerprint`). Two different bank
accounts of one company can show the same row: the same day, the same description, the same amount (a transfer between
the company's own accounts, a monthly instalment paid from either). Judged without the account, the second account's
rows were taken for "daha önce yüklenmiş" and never added (pilot rehearsal 6, finding 6). So the fingerprint carries the
account when the statement states it (an IBAN or account number): the same rows of the SAME account stay one row, the same
rows of another account are different rows.

When the statement states no account, the fingerprint stays what it always was (no account in it), and the upload
preview says so. A row of a statement with a stated account never matches the row of one without: they are not known to
be the same account, and the possible-duplicate check (same day and amount in another upload) still holds such a pair
for a person instead of counting it twice.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob


def scope_of_result(result: dict[str, Any]) -> str | None:
    """The account a run's statement states: the identity its balance proof carries, else the one its text states.
    The worker writes the same identity on the job (`result_metadata["balance_proof"]`), so a run and its job agree."""
    from app.services.statement_account import account_identity

    proof = result.get("balance_proof")
    if isinstance(proof, dict):
        return str(proof["identity"]) if proof.get("identity") else None
    return account_identity(str(result.get("raw_text") or "")) or None


def scope_of_meta(meta: dict[str, Any] | None) -> str | None:
    proof = (meta or {}).get("balance_proof")
    return str(proof["identity"]) if isinstance(proof, dict) and proof.get("identity") else None


async def scope_of_job(db: AsyncSession, job_id: str) -> str | None:
    job = await db.get(AnalysisJob, job_id)
    return scope_of_meta(job.result_metadata) if job is not None else None


def stamp(txs: list[Any], scope: str | None) -> list[Any]:
    """Each transaction marked with its account (in memory only: it is not a column) so `record_ids` can read it."""
    for tx in txs:
        tx.account_scope = scope or ""
    return txs
