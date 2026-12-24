"""A statement's balance chain, read again after a person has answered what was held.

A statement held for a person (a direction nobody could place, rows that did not parse, a currency) is
proven or not at ingest, on rows that still had open questions. The person's answer changes the rows, so
what the statement proves must be read again from the rows as they now are: otherwise a statement the
owner has fully resolved never reaches the cash radar's opening balance or the runway.

At ingest a statement with held rows stores its chain (`snapshot_chain`: every row's place in the file,
its date, amount, direction and printed balance, and which rows were held). `reverify` rebuilds the
statement from that and the held rows' current state:

- a row a person released or corrected counts as they left it;
- a row still waiting counts only when it is complete; one that is not (no direction, no amount) leaves
  the statement unverified: "N satır bekliyor";
- a row a person rejected is out of the books and so out of the chain. If it carried a balance the chain
  usually does not close without it: the statement stays unverified, and says so.
- except a row that was asked "opening balance or a real movement?" and answered "opening balance": the person
  said it moved no money, not that its balance is wrong. It stays as a balance point of amount 0, so the row
  after it is still checked against it (and a balance that does not chain still fails the proof).

A direction read off the balance column is carried as such (`bank_balance.read_off_balance`): answering one row says
nothing about the others' directions, so it never lifts them to "known".

A question is asked once per company (`held_rows.register_held`): a second statement that repeats an answered (or still
waiting) row holds no row of its own for it. Its chain names the row that was asked (`answers`), and that row's state is
read here for both statements; an answer, or taking it back, reads every statement that names the row again.

It runs inside the decision's own transaction (`held_rows.resolve_uncommitted`), is a function of the
stored chain and the rows alone (running it twice changes nothing and writes nothing the second time),
and writes one decision record (`balance_reverification`) naming the answers that caused it.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Text, cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dates import parse_transaction_date
from app.models.analysis_job import AnalysisJob
from app.models.decision import DecidedVia, DecisionKind
from app.models.held_transaction import PENDING, REJECTED, HeldTransaction
from app.services.bank_balance import assess, closing_balance, read_off_balance, statement_extent
from app.services.decisions import record_decision
from app.services.ingest.hold import OPENING_QUESTION


def mark_positions(rows: list[dict[str, Any]]) -> None:
    """Number the rows of a file, in file order, in place (a row keeps its number when it is held)."""
    for i, row in enumerate(rows):
        row.setdefault("file_pos", i)


def snapshot_chain(rows: list[dict[str, Any]], held: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The file's rows as the chain sees them; None when no row carries a balance."""
    if not any(r.get("balance_cents") is not None for r in rows):
        return None
    waiting = {r.get("file_pos") for r in held}
    return {"rows": [
        {
            "pos": r["file_pos"], "date": str(r.get("transaction_date") or "")[:10] or None,
            "amount_cents": r.get("amount_cents"), "type": r.get("type"),
            "balance_cents": r.get("balance_cents"), "currency": r.get("currency"),
            "held": r["file_pos"] in waiting, **({"read_off_balance": True} if read_off_balance(r) else {}),
        }
        for r in rows
    ], "read_off_known": True}


def statement_whole(
    rows: list[dict[str, Any]], held: list[dict[str, Any]], counts: dict[str, Any] | None, raw_text: str,
) -> dict[str, Any]:
    """What a statement with held rows proves over ALL its rows as read, as pipeline state.

    The closing balance and extent, the proof (`bank_balance.assess`) and the chain a person's later
    answer is read from (`snapshot_chain`). Only what the rows prove is present.
    """
    from app.services.statement_account import account_identity

    closing = closing_balance(rows)
    out: dict[str, Any] = {"statement_closing_balance": closing} if closing is not None else {}
    if (extent := statement_extent(rows)) is not None:
        out["statement_extent"] = extent
    out["balance_proof"] = assess(rows, counts, identity=account_identity(raw_text) or None)
    if (chain := snapshot_chain(rows, held)) is not None:
        out["statement_chain"] = chain
    return out


def _row(source: dict[str, Any]) -> dict[str, Any]:
    return {
        "transaction_date": source.get("transaction_date") or source.get("date"),
        "amount_cents": source.get("amount_cents"), "type": source.get("type"),
        "balance_cents": source.get("balance_cents"), "currency": source.get("currency"),
        **({"direction_basis": "balance"} if source.get("read_off_balance") or read_off_balance(source) else {}),
    }


def _complete(row: dict[str, Any]) -> bool:
    amount = row["amount_cents"]
    if row["type"] not in ("income", "expense") or not isinstance(amount, int) or isinstance(amount, bool):
        return False
    # A balance is not required: a statement that prints its balance on some rows only has rows between them.
    if not row["transaction_date"]:
        return False
    return not parse_transaction_date(row["transaction_date"])[1]


def _asked_opening(payload: dict[str, Any]) -> bool:
    return not set(OPENING_QUESTION.values()).isdisjoint(payload.get("hold_reasons") or [])


def _participants(
    chain: dict[str, Any], held: dict[Any, HeldTransaction],
) -> tuple[list[dict[str, Any]], int, int, int, list[dict[str, Any]]]:
    """(rows in the chain, rows still waiting that block it, rejected rows, rejected rows with a balance, all rows
    in file order with the waiting ones as they are: the reading of a statement that prints a balance on some rows)."""
    rows: list[dict[str, Any]] = []
    whole: list[dict[str, Any]] = []
    blocking = rejected = with_figures = 0
    for entry in chain.get("rows") or []:
        if not entry.get("held"):
            rows.append(_row(entry))
            whole.append(rows[-1])
            continue
        h = held.get(entry["pos"])
        if h is None:
            blocking += 1
            whole.append(_row(entry))
        elif h.status == REJECTED:
            rejected += 1
            if h.payload.get("balance_cents") is None:
                continue
            row = _row(h.payload)
            # A chain stored before directions read off the balance were marked cannot say whether the point proves anything.
            if _asked_opening(h.payload) and row["transaction_date"] and chain.get("read_off_known"):
                # No money and no direction: nothing is guessed about a row that moved nothing.
                point = {**row, "amount_cents": 0, "type": None, "balance_point": True}
                rows.append(point)
                whole.append(point)
            else:
                with_figures += 1
        else:
            row = _row(h.payload)
            if h.status == PENDING and not _complete(row):
                blocking += 1
                whole.append({**row, "type": None})
            else:
                rows.append(row)
                whole.append(row)
    # One chain is one currency: a balance in another currency than the rows says nothing about them.
    if len({str(r["currency"]).strip().upper() for r in whole if str(r.get("currency") or "").strip()}) > 1:
        with_figures += sum(1 for r in whole if r.get("balance_point"))
        rows = [r for r in rows if not r.get("balance_point")]
        whole = [r for r in whole if not r.get("balance_point")]
    return rows, blocking, rejected, with_figures, whole


def _digest(proof: dict[str, Any] | None, closing: dict[str, Any] | None) -> dict[str, Any]:
    p = proof or {}
    return {
        "state": p.get("state"), "basis": p.get("basis"), "steps": p.get("steps"), "reason": p.get("reason"),
        "closing_cents": (closing or {}).get("balance_cents"), "closing_date": (closing or {}).get("date"),
    }


def _refresh_extent(
    job: AnalysisJob, meta: dict[str, Any], chain: dict[str, Any], rows: list[dict[str, Any]], proof: dict[str, Any],
) -> None:
    """Store on the job the days and balances the rows now cover, and the digests other statements are matched on."""
    from app.services.coverage import apply_period

    extent = apply_period(statement_extent(rows), chain.get("period"), job.filename)
    changed = extent is not None and extent != meta.get("statement_extent")
    if changed:
        meta["statement_extent"] = extent
    old = meta.get("balance_proof") or {}
    evidence = {k: proof[k] for k in ("content_sha", "points", "day_sha") if k in proof and k in old}
    if any(old[k] != v for k, v in evidence.items()):
        meta["balance_proof"] = {**old, **evidence}
        changed = True
    if changed:
        job.result_metadata = dict(meta)


async def _asked_elsewhere(db: AsyncSession, org_id: str, chain: dict[str, Any]) -> dict[Any, HeldTransaction]:
    """{place in this file: the row of another upload that asked the same question}. The row's identity leaves the balance
    out, so one whose balance or stated currency is not this file's is another account's row: its answer is not used."""
    asked = {a["held_id"]: a["pos"] for a in chain.get("answers") or []}
    if not asked:
        return {}
    entries = {e["pos"]: e for e in chain.get("rows") or []}
    out: dict[Any, HeldTransaction] = {}
    for h in (await db.execute(
        select(HeldTransaction).where(HeldTransaction.org_id == org_id, HeldTransaction.id.in_(asked))
        .execution_options(populate_existing=True)
    )).scalars():
        entry = entries.get(asked[h.id]) or {}
        mine, theirs = entry.get("currency"), h.payload.get("currency")
        if h.payload.get("balance_cents") == entry.get("balance_cents") and (not mine or not theirs or mine == theirs):
            out[asked[h.id]] = h
    return out


async def _with_repeats(db: AsyncSession, org_id: str, causes: dict[str, list[str]]) -> dict[str, list[str]]:
    """`causes`, and the statements whose chain names a row of those jobs (`answers`) with the same decisions."""
    out = {job_id: list(decisions) for job_id, decisions in causes.items()}
    for job_id, decisions in causes.items():
        found = await db.execute(select(AnalysisJob.id, AnalysisJob.result_metadata).where(
            AnalysisJob.org_id == org_id, AnalysisJob.id != job_id, cast(AnalysisJob.result_metadata, Text).contains(job_id),
        ))
        for other, meta in found.all():
            answers = ((meta or {}).get("statement_chain") or {}).get("answers") or []
            if any(a["job_id"] == job_id for a in answers):
                mine = out.setdefault(other, [])
                mine.extend(d for d in decisions if d not in mine)
    return out


async def reverify(db: AsyncSession, org_id: str, causes: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Read again the statements whose held rows were just answered (and those that repeat such a row). No commit.

    `causes` maps a job id to the decision ids of the answers on its rows. Returns, per statement whose
    proof changed, {job_id, state, basis, reason, decision_id}.
    """
    out: list[dict[str, Any]] = []
    causes = await _with_repeats(db, org_id, causes)
    for job_id in sorted(causes):
        job = await db.get(AnalysisJob, job_id)
        meta = dict(job.result_metadata or {}) if job is not None else {}
        chain = meta.get("statement_chain")
        if job is None or str(job.org_id) != org_id or not chain:
            continue
        held = await _asked_elsewhere(db, org_id, chain) | {
            h.payload.get("file_pos"): h
            for h in (await db.execute(
                # The answers were written with UPDATE statements: read the rows as they are now,
                # not as the session loaded them.
                select(HeldTransaction).where(HeldTransaction.job_id == job_id).order_by(HeldTransaction.created_at)
                .execution_options(populate_existing=True)
            )).scalars()
        }
        rows, blocking, rejected, with_figures, whole = _participants(chain, held)
        old = meta.get("balance_proof")
        identity = (old or {}).get("identity")
        if blocking:
            proof = {**assess([], None, identity=identity), "has_balances": True, "reason": f"{blocking} satır bekliyor"}
            # A statement that prints its balance on some rows only is proven by its segments: a waiting row that
            # lies outside them (before the first / after the last printed balance) does not stop that.
            segmented = assess(whole, meta.get("ingest"), recheck=True, identity=identity)
            if segmented.get("segments") and segmented["basis"]:
                proof, rows = segmented, whole
        else:
            proof = assess(rows, meta.get("ingest"), recheck=True, identity=identity)
            if proof["state"] == "unverified" and with_figures:
                proof["reason"] = (
                    f"{with_figures} satır reddedildi; bakiye zinciri bu satırlar olmadan kapanmıyor"
                )
        closing = closing_balance(rows) if proof["basis"] else None
        if _digest(proof, closing) == _digest(old, meta.get("closing_balance") if (old or {}).get("basis") else None):
            # Same proof, but an opening-balance answer (or taking it back) moves the balance the statement OPENS on,
            # which is what joins it to the statement before it. That is kept current; no new verdict, no record.
            if proof["basis"] and any(_asked_opening(h.payload) for h in held.values()):
                _refresh_extent(job, meta, chain, rows, proof)
            continue
        before = _digest(old, meta.get("closing_balance"))
        if proof["basis"]:
            meta["closing_balance"] = closing
            _refresh_extent(job, meta, chain, rows, proof)
        decision = await record_decision(
            db, org_id=org_id, kind=DecisionKind.BALANCE_REVERIFICATION, target_type="analysis_job",
            target_id=job_id, outcome=proof["state"], decided_via=DecidedVia.SYSTEM, reason=proof["reason"],
            evidence_refs=[{"type": "analysis_job", "id": job_id}, *({"type": "decision", "id": d} for d in causes[job_id][:40])],
            before=before, after=_digest(proof, closing),
        )
        meta["balance_proof"] = {
            **proof, "reverified_at": datetime.now(UTC).isoformat(), "waiting": blocking, "rejected": rejected,
            "decision_id": decision.id,
        }
        job.result_metadata = meta
        out.append({
            "job_id": job_id, "state": proof["state"], "basis": proof["basis"], "reason": proof["reason"],
            "decision_id": decision.id,
        })
    return out
