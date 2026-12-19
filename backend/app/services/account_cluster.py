"""Statements nothing links or separates: who is asked, and what waits (prova 8, finding 1).

`bank_accounts.resolve_accounts` finds clusters of statement groups that are not provably different accounts. A cluster is
read here:

- A statement that STATES its account (an IBAN or account number) is a known account. A statement that states none (a CSV
  without a header IBAN) is an account nobody knows: its balance is NOT added to the cash and does not replace another
  account's balance until a person says which account it is. It is listed, with its reason, among the statements the
  starting cash does not hold, and the cash it would change is said to be unconfirmed.
- Each such file asks ONE question ("aynı hesaba mı ait?") against the account it most plausibly continues, however many
  accounts the company has. Answering "different accounts" is the file's own answer: it is recorded against every other
  account of the cluster in the same step (`fan_out`), so the file is not asked again once per account.
- Statements that all state nothing keep the older rule: the newest balance is used as an assumption, and every other file
  asks once.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

HELD_REASON = (
    "hesabı belli değil: aynı banka hesabının ekstresi mi, başka bir hesap mı yanıtlanana kadar bakiyesi kasaya eklenmez"
)
FUTURE_REASON = "bugünden ileri tarihli ({date}): bugünkü kasa sayılmaz; tarih geldiğinde hesaba katılır"
UNCERTAIN_NOTE = "{n} ekstrenin aynı hesaba mı ait olduğu bilinmiyor; yalnızca en güncel bakiye ({date}) kullanıldı"
HELD_NOTE = "{n} ekstrenin hangi hesaba ait olduğu bilinmiyor; bakiyesi yanıtlanana kadar kasaya eklenmedi"


@dataclass
class Plan:
    dropped: set[int] = field(default_factory=set)       # groups that are not an account of the cash
    flagged: set[int] = field(default_factory=set)       # accounts whose figure still depends on an unanswered question
    held: list[dict[str, Any]] = field(default_factory=list)
    questions: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def future_split(
    proven: list[dict[str, Any]], today: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(statements that close on or before `today`, one unproven entry per statement closing after it)."""
    kept = [r for r in proven if str(r["date"])[:10] <= today]
    later = [
        {"job_id": r["job_id"], "filename": r["filename"], "reason": FUTURE_REASON.format(date=str(r["date"])[:10])}
        for r in proven if str(r["date"])[:10] > today
    ]
    return kept, later


def states_account(group: list[dict[str, Any]]) -> bool:
    return any(str(r.get("identity") or "").startswith(("iban:", "acct:")) for r in group)


def _newest(members: list[int], entries: list[dict[str, Any]]) -> int:
    return max(members, key=lambda k: (entries[k]["as_of"], -entries[k]["balance_cents"], entries[k]["job_id"]))


def plan_cluster(
    cluster: list[int], groups: list[list[dict[str, Any]]], entries: list[dict[str, Any]],
    separate: set[tuple[int, int]], make_question: Callable[..., dict[str, Any]],
) -> Plan:
    def apart(i: int, j: int) -> bool:
        return (min(i, j), max(i, j)) in separate

    def ids(k: int) -> list[str]:
        return sorted(r["job_id"] for r in groups[k])

    def ask(subject: int, other: int, rest: list[int]) -> dict[str, Any]:
        first, second = sorted((subject, other))
        q = make_question(entries[first], entries[second], groups[first], groups[second])
        q["fan_out"] = [{"job_ids_a": ids(subject), "job_ids_b": ids(k)} for k in rest]
        return q

    plan = Plan()
    named = [k for k in cluster if states_account(groups[k])]
    unnamed = [k for k in cluster if k not in named]
    if named and unnamed:
        plan.flagged.update(named)
        for k in unnamed:
            plan.dropped.add(k)
            plan.held.append({"job_id": entries[k]["job_id"], "filename": entries[k]["name"], "reason": HELD_REASON})
            near = [j for j in cluster if j != k and not apart(k, j)]
            pool = [j for j in near if j in named] or near
            candidate = _newest(pool, entries)
            plan.questions.append(ask(k, candidate, [j for j in near if j != candidate]))
        plan.notes.append(HELD_NOTE.format(n=len(unnamed)))
        # Named accounts that are not provably apart from each other (an IBAN against an account number) are one
        # uncertain account of the cash, the newest of them; the others are not in the sum.
        rest = list(named)
        sub = [k for k in rest if any(j != k and not apart(k, j) for j in rest)]
        if sub:
            win = _newest(sub, entries)
            plan.dropped.update(set(sub) - {win})
            plan.notes.append(UNCERTAIN_NOTE.format(n=len(sub), date=entries[win]["as_of"]))
            for k in sub:
                if k != win:
                    plan.questions.append(ask(k, win, [j for j in sub if j not in (k, win) and not apart(k, j)]))
        return plan
    winner = _newest(cluster, entries)
    plan.dropped.update(set(cluster) - {winner})
    plan.flagged.add(winner)
    plan.notes.append(UNCERTAIN_NOTE.format(n=len(cluster), date=entries[winner]["as_of"]))
    for k in cluster:
        if k == winner:
            continue
        near = [j for j in cluster if j != k and not apart(k, j)]
        candidate = winner if winner in near else _newest(near, entries)
        plan.questions.append(ask(k, candidate, [j for j in near if j != candidate]))
    plan.questions = _once(plan.questions)
    return plan


def _once(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each pair of statement groups is asked once (two files may name each other as their candidate)."""
    seen: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
    out: list[dict[str, Any]] = []
    for q in questions:
        key = (tuple(q["job_ids_a"]), tuple(q["job_ids_b"]))
        if key not in seen:
            seen.add(key)
            out.append(q)
    return out
