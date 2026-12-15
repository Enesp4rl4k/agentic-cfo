"""Karar geçmişi: the decision record joined with what was shown and what the records show since.

Pinned clock: the session instant is 2026-11-25 10:00 UTC (a Wednesday), so every date below is fixed.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
import sqlalchemy as sa

from app.core.clock import business_month
from app.models.analysis_job import AnalysisJob
from app.models.decision import DecisionKind
from app.models.decision_log import DecisionLog
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.organization import Organization, OrgMembership
from app.models.payment_plan_change import PaymentPlanChange
from app.models.user import User
from app.services import decision_history as hist
from app.services.decision_history_export import UNDETERMINED_TEXT, build_csv, safe_text
from app.services.decision_history_labels import FACT_LABELS, KIND_LABELS
from app.services.decisions import record_decision
from tests.api_helpers import PAROLA, bellek_istemcisi
from tests.db_helpers import gecici_oturum

API = "/api/v1/decision-history"
ORG = "org-a"
OTHER_ORG = "org-b"
BOSS = "user-boss"
MESSAGES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "i18n" / "messages"
D1 = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
D2 = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)
D3 = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def item(**over: Any) -> OpenItem:
    base: dict[str, Any] = {
        "org_id": ORG, "direction": "receivable", "instrument": "invoice", "document_id": f"doc-{over.get('id', 'x')}",
        "counterparty": "Kaya Tekstil", "amount_cents": 125_000, "paid_cents": 0, "currency": "TRY",
        "issue_date": date(2026, 10, 1), "due_date": date(2026, 11, 1), "status": "open",
    }
    return OpenItem(**(base | over))


def decision(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "org_id": ORG, "kind": DecisionKind.PLAN_CHANGE, "target_type": "payment_plan_change", "target_id": "pc-1",
        "outcome": "approved", "decided_via": "human", "decided_by": BOSS, "decided_at": D1,
        "evidence_refs": [{"type": "open_item", "id": "oi-1"}],
    }
    return base | over


async def page(db, **filters: Any) -> list[dict[str, Any]]:
    rows, _, _ = await hist.history_page(db, ORG, hist.Filters(**filters), limit=100, offset=0)
    return rows


# ── Every kind renders; a new kind cannot be added unlabelled ──────────────────

@pytest.mark.parametrize("kind", list(DecisionKind))
async def test_every_decision_kind_renders_in_the_list_and_the_export(kind: DecisionKind) -> None:
    async with gecici_oturum() as db:
        await record_decision(db, **decision(kind=kind, target_type="thing", target_id="t-1", outcome="done", evidence_refs=[]))
        await db.commit()
        rows = await page(db)
        assert [r["kind"] for r in rows] == [kind.value]
        row = rows[0]
        assert row["state"] == (hist.UNDETERMINED if kind.value in hist.TRACKED_KINDS else hist.NOT_TRACKED)
        assert row["subject"]["currency"] is None and row["shown_text"] is None
        cells = build_csv(rows, {BOSS: "Ayşe Kaya"}).decode("utf-8-sig")
        assert KIND_LABELS[kind.value] in cells and "Ayşe Kaya" in cells and "kayıt yok" in cells


def test_every_kind_and_fact_type_has_a_word_in_both_languages_and_the_server_agrees_with_the_screen() -> None:
    assert set(KIND_LABELS) == {k.value for k in DecisionKind}
    for lang in ("tr", "en"):
        text = (MESSAGES / f"{lang}.ts").read_text(encoding="utf-8")
        facts = re.search(r"decisionLog: \{.*?\n    facts: \{(.*?)\n    \},", text, re.S)
        assert facts, f"{lang}.ts has no decisionLog.facts"
        assert set(re.findall(r"^\s+(\w+): ", facts.group(1), re.M)) == set(FACT_LABELS), lang
    tr = (MESSAGES / "tr.ts").read_text(encoding="utf-8")
    block = re.search(r"decisionLog: \{.*?\n    kinds: \{(.*?)\n    \},", tr, re.S)
    assert block
    on_screen = dict(re.findall(r'^\s+(\w+): "(.*)",$', block.group(1), re.M))
    assert on_screen == KIND_LABELS  # one fact, one wording


def test_the_fact_types_the_code_can_emit_all_have_a_label() -> None:
    emitted = set(hist._RELATED_FACT.values()) | {"payment_matched", "plan_change_requested"}
    emitted |= {f"plan_change_{s}" for s in ("approved", "rejected", "withdrawn")}
    assert emitted == set(FACT_LABELS)


# ── Later facts, per kind ────────────────────────────────────────────────────

async def test_a_plan_change_shows_the_request_the_approval_and_the_payment_that_came_after() -> None:
    async with gecici_oturum() as db:
        db.add(item(id="oi-1"))
        db.add(PaymentPlanChange(
            id="pc-1", org_id=ORG, open_item_id="oi-1", from_date=date(2026, 11, 1), to_date=date(2026, 11, 20),
            status="approved", requested_by="u-req", requested_at=datetime(2026, 11, 1, 8, 0, tzinfo=UTC),
            decided_by="u-dec", decided_at=datetime(2026, 11, 3, 8, 0, tzinfo=UTC),
        ))
        db.add(OpenItemMatch(id="m-1", org_id=ORG, open_item_id="oi-1", ledger_row_id="l-1", amount_cents=125_000,
                             method="manual", status="confirmed", matched_on=date(2026, 11, 21)))
        db.add(OpenItemMatch(id="m-2", org_id=ORG, open_item_id="oi-1", ledger_row_id="l-2", amount_cents=500,
                             method="manual", status="proposed", matched_on=date(2026, 11, 22)))  # never a fact
        await record_decision(db, **decision(outcome="proposed", decided_by="u-req", decided_at=datetime(2026, 11, 1, 8, 1, tzinfo=UTC)))
        await db.commit()
        (row,) = await page(db)
        assert [(f["type"], f["on"]) for f in row["facts"]] == [
            ("plan_change_approved", "2026-11-03"), ("payment_matched", "2026-11-21"),
        ]
        paid = row["facts"][1]
        assert (paid["amount_cents"], paid["currency"]) == (125_000, "TRY") and row["facts"][0]["to_date"] == "2026-11-20"
        assert row["state"] == hist.KNOWN
        assert row["subject"] | {} == {
            "item_id": "oi-1", "counterparty": "Kaya Tekstil", "title": None, "direction": "receivable",
            "amount_cents": 125_000, "currency": "TRY", "amount_kind": "item",
        }


async def test_a_settlement_decision_lists_later_payments_but_not_its_own_match() -> None:
    async with gecici_oturum() as db:
        db.add(item(id="oi-1", counterparty="Demir Ltd"))
        for mid, day in (("m-1", 5), ("m-2", 12)):
            db.add(OpenItemMatch(id=mid, org_id=ORG, open_item_id="oi-1", ledger_row_id=f"l-{mid}", amount_cents=50_000,
                                 method="manual", status="confirmed", matched_on=date(2026, 11, day)))
        await record_decision(db, **decision(
            kind=DecisionKind.SETTLEMENT_MATCH, target_type="open_item_match", target_id="m-1", outcome="confirmed",
            before={"status": "proposed", "amount_cents": 50_000, "counterparty": "Demir Ltd"},
            after={"status": "confirmed"},
        ))
        await db.commit()
        (row,) = await page(db)
        assert [f["on"] for f in row["facts"]] == ["2026-11-12"]
        assert (row["subject"]["amount_cents"], row["subject"]["amount_kind"]) == (50_000, "match")


async def test_a_chase_mark_shows_the_later_payment_and_the_later_marks_with_the_promised_day() -> None:
    async with gecici_oturum() as db:
        db.add(item(id="oi-1"))
        owner = dict(kind=DecisionKind.OWNER_STATEMENT, target_type="open_item", target_id="oi-1")  # noqa: C408
        first = await record_decision(db, **decision(**owner, outcome="chased", decided_at=D1, after={"promised_on": "2026-11-12"}))
        await record_decision(db, **decision(**owner, outcome="chased", decided_at=D2, after={"promised_on": "2026-11-28"},
                                             supersedes_id=first.id))
        db.add(OpenItemMatch(id="m-1", org_id=ORG, open_item_id="oi-1", ledger_row_id="l-1", amount_cents=125_000,
                             method="manual", status="confirmed", matched_on=date(2026, 11, 26)))
        await db.commit()
        newest, oldest = await page(db, kind=DecisionKind.OWNER_STATEMENT.value)
        assert [(f["type"], f["on"], f["to_date"]) for f in oldest["facts"]] == [
            ("chase_marked", "2026-11-10", "2026-11-28"), ("payment_matched", "2026-11-26", None)]
        assert [f["type"] for f in newest["facts"]] == ["payment_matched"]
        assert oldest["subject"]["counterparty"] == "Kaya Tekstil"


async def test_an_entered_and_cancelled_cheque_keeps_its_subject_from_the_snapshot_after_the_item_is_gone() -> None:
    async with gecici_oturum() as db:
        snap = {"counterparty": "Aksoy A.Ş.", "amount_cents": 80_000, "currency": "USD", "direction": "payable"}
        first = await record_decision(db, **decision(
            kind=DecisionKind.OWNER_STATEMENT, target_type="cek_senet", target_id="oi-9", outcome="entered",
            evidence_refs=[{"type": "open_item", "id": "oi-9"}], after=snap, decided_at=D1,
        ))
        await record_decision(db, **decision(
            kind=DecisionKind.OWNER_STATEMENT, target_type="cek_senet", target_id="oi-9", outcome="cancelled",
            evidence_refs=[{"type": "open_item", "id": "oi-9"}], before=snap, after={"cancelled": True},
            supersedes_id=first.id, decided_at=D2, reason="yanlış girildi",
        ))
        await db.commit()
        newest, oldest = await page(db)
        assert newest["outcome"] == "cancelled" and oldest["outcome"] == "entered"
        assert (oldest["subject"]["counterparty"], oldest["subject"]["currency"], oldest["subject"]["amount_cents"]) == ("Aksoy A.Ş.", "USD", 80_000)
        assert [f["type"] for f in oldest["facts"]] == ["entry_cancelled"] and oldest["superseded_by_id"] == newest["id"]
        assert newest["subject"]["direction"] == "payable" and newest["state"] == hist.UNDETERMINED


async def _briefing(db, *, shown: str | None = "Bu hafta Kaya Tekstil'den 1.250,00 TRY tahsilat beklenir.") -> str:
    job = AnalysisJob(org_id=ORG, filename="a.csv", file_path="/tmp/a.csv", file_type="csv")
    db.add(job)
    await db.flush()
    db.add(DecisionLog(
        org_id=ORG, job_id=job.id, topic="Pazartesi Bülteni: x", chosen_option_id="briefing_done", chosen_option_label="Yaptım",
        status="closed", actual={"owner_response": "done", "responded_at": D1.isoformat()},
        expected={
            "source": "monday_briefing", "briefing_id": "b-1", "week_start": "2026-11-02", "action_type": "collection_followup",
            "expected_amount_cents": 125_000, "shown_text": shown, "shown_on": "2026-11-02",
            "open_items": [{"id": "oi-1", "direction": "receivable", "due_date": "2026-11-01", "expected_date": "2026-11-01",
                            "amount_cents": 125_000, "currency": "TRY"}],
        },
    ))
    await record_decision(db, **decision(
        kind=DecisionKind.OWNER_STATEMENT, target_type="briefing", target_id="b-1", outcome="done", evidence_refs=[],
        after={"action_type": "collection_followup", "action_title": "Kaya Tekstil'i ara", "action_amount_cents": 125_000},
    ))
    return job.id


async def test_a_briefing_answer_carries_the_frozen_sentence_and_the_bank_fact_after_it() -> None:
    async with gecici_oturum() as db:
        db.add(item(id="oi-1"))
        db.add(OpenItemMatch(id="m-1", org_id=ORG, open_item_id="oi-1", ledger_row_id="l-1", amount_cents=125_000,
                             method="manual", status="confirmed", matched_on=date(2026, 11, 9)))
        await _briefing(db)
        await db.commit()
        (row,) = await page(db)
        assert row["shown_text"] == "Bu hafta Kaya Tekstil'den 1.250,00 TRY tahsilat beklenir." and row["shown_week_start"] == "2026-11-02"
        assert [(f["on"], f["amount_cents"], f["currency"]) for f in row["facts"]] == [("2026-11-09", 125_000, "TRY")]
        assert row["subject"]["title"] == "Kaya Tekstil'i ara" and row["subject"]["currency"] == "TRY"


async def test_a_briefing_answer_with_no_frozen_sentence_says_so_and_no_bank_match_is_undetermined() -> None:
    async with gecici_oturum() as db:
        db.add(item(id="oi-1"))
        await _briefing(db, shown=None)
        await db.commit()
        (row,) = await page(db)
        assert row["shown_text"] is None and row["facts"] == [] and row["state"] == hist.UNDETERMINED
        assert "kayıt yok" in build_csv([row], {}).decode("utf-8-sig") and UNDETERMINED_TEXT in build_csv([row], {}).decode("utf-8-sig")


# ── Supersede chain ──────────────────────────────────────────────────────────

async def test_the_detail_gives_the_supersede_chain_oldest_first_with_the_current_one_marked(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        a = await record_decision(db, **decision(org_id=client._org, kind=DecisionKind.OWNER_STATEMENT, target_type="open_item",
                                                 target_id="oi-1", outcome="chased", decided_at=D1, reason="aradım"))
        b = await record_decision(db, **decision(org_id=client._org, kind=DecisionKind.OWNER_STATEMENT, target_type="open_item",
                                                 target_id="oi-1", outcome="chased", decided_at=D2, supersedes_id=a.id))
        c = await record_decision(db, **decision(org_id=client._org, kind=DecisionKind.OWNER_STATEMENT, target_type="open_item",
                                                 target_id="oi-1", outcome="chase_withdrawn", decided_at=D3, supersedes_id=b.id))
        await db.commit()
    got = (await client.get(f"{API}/{b.id}", headers=headers)).json()["data"]
    assert [e["id"] for e in got["chain"]] == [a.id, b.id, c.id]
    assert [e["current"] for e in got["chain"]] == [False, True, False]
    assert got["supersedes_id"] == a.id and got["superseded_by_id"] == c.id and got["chain"][0]["reason"] == "aradım"
    lst = (await client.get(API, headers=headers, params={"kind": "owner_statement"})).json()
    assert [r["id"] for r in lst["data"]] == [c.id, b.id, a.id]


# ── Filters ──────────────────────────────────────────────────────────────────

async def _seed_mixed(db) -> None:
    db.add_all([item(id="oi-1", counterparty="İstanbul Plastik"), item(id="oi-2", counterparty="Kaya Tekstil", currency="USD"),
                item(id="oi-3", counterparty="Demir Ltd", direction="payable")])
    await db.flush()
    for n, (day, who, cp) in enumerate([(D1, "u-a", "oi-1"), (D2, "u-b", "oi-2"), (D3, "u-a", "oi-3")], 1):
        await record_decision(db, **decision(target_id=f"pc-{n}", decided_at=day, decided_by=who,
                                             evidence_refs=[{"type": "open_item", "id": cp}]))
    await record_decision(db, **decision(kind=DecisionKind.CATEGORY_CORRECTION, target_type="transaction", target_id="t-1",
                                         outcome="corrected", evidence_refs=[], decided_at=D3, decided_by="u-b"))
    db.add(OpenItemMatch(id="m-9", org_id=ORG, open_item_id="oi-2", ledger_row_id="l-9", amount_cents=1_000, method="manual",
                         status="confirmed", matched_on=date(2026, 11, 12)))
    await db.commit()


@pytest.mark.parametrize(
    ("filters", "expected_targets"),
    [
        ({}, {"pc-1", "pc-2", "pc-3", "t-1"}),
        ({"kind": "plan_change"}, {"pc-1", "pc-2", "pc-3"}),
        ({"decided_by": "u-a"}, {"pc-1", "pc-3"}),
        ({"since": datetime(2026, 11, 5, tzinfo=UTC), "until": datetime(2026, 11, 15, tzinfo=UTC)}, {"pc-2"}),
        ({"q": "kaya"}, {"pc-2"}),
        ({"q": "ISTANBUL"}, {"pc-1"}),      # Turkish dotted İ and a capital I meet the same name
        ({"q": "ıstanbul"}, {"pc-1"}),
        ({"currency": "usd"}, {"pc-2"}),
        ({"currency": "TRY"}, {"pc-1", "pc-3"}),
        ({"state": "known"}, {"pc-2"}),
        ({"state": "undetermined"}, {"pc-1", "pc-3"}),  # a kind nothing follows is neither known nor undetermined
        ({"q": "yok böyle bir cari"}, set()),
    ],
)
async def test_filters_narrow_the_list(filters: dict[str, Any], expected_targets: set[str]) -> None:
    async with gecici_oturum() as db:
        await _seed_mixed(db)
        assert {r["target_id"] for r in await page(db, **filters)} == expected_targets


async def test_a_search_cut_at_the_scan_limit_says_so(monkeypatch) -> None:
    monkeypatch.setattr(hist, "SCAN_LIMIT", 2)
    async with gecici_oturum() as db:
        await _seed_mixed(db)
        _, total, truncated = await hist.history_page(db, ORG, hist.Filters(q="a"), limit=10, offset=0)
        assert truncated and total <= 2
        _, _, plain = await hist.history_page(db, ORG, hist.Filters(), limit=10, offset=0)
        assert not plain  # without a subject filter the SQL pages; nothing is cut


# ── Digest ───────────────────────────────────────────────────────────────────

def test_the_digest_adds_within_one_currency_and_direction_each_item_once_and_never_across() -> None:
    def row(kind: str, item_id: str | None, cents: int | None, currency: str | None, direction: str | None, state: str) -> dict[str, Any]:
        return {"kind": kind, "state": state, "subject": {"item_id": item_id, "amount_cents": cents, "currency": currency,
                                                          "direction": direction, "amount_kind": "item" if item_id else None}}
    out = hist.digest_of([
        row("plan_change", "i1", 100_00, "TRY", "payable", hist.KNOWN),
        row("plan_change", "i1", 100_00, "TRY", "payable", hist.KNOWN),   # the proposal and its approval: one item
        row("plan_change", "i2", 50_00, "TRY", "payable", hist.UNDETERMINED),
        row("plan_change", "i3", 70_00, "USD", "payable", hist.UNDETERMINED),
        row("plan_change", "i4", 30_00, "TRY", "receivable", hist.UNDETERMINED),
        row("category_correction", None, None, None, None, hist.NOT_TRACKED),
    ])
    assert out["total"] == 6 and out["known"] == 2
    assert out["amounts"] == [
        {"currency": "TRY", "direction": "payable", "amount_cents": 150_00, "item_count": 2},
        {"currency": "TRY", "direction": "receivable", "amount_cents": 30_00, "item_count": 1},
        {"currency": "USD", "direction": "payable", "amount_cents": 70_00, "item_count": 1},
    ]
    assert out["by_kind"][0] == {"kind": "plan_change", "count": 5, "known": 2}


async def test_the_digest_endpoint_reads_one_month_and_defaults_to_the_pinned_business_month(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        await record_decision(db, **decision(org_id=client._org, target_id="pc-1", decided_at=datetime(2026, 10, 31, 21, 30, tzinfo=UTC)))
        await record_decision(db, **decision(org_id=client._org, target_id="pc-2", decided_at=D2))
        await db.commit()
    now = (await client.get(f"{API}/digest", headers=headers)).json()["data"]
    assert now["month"] == business_month() == "2026-11"
    assert now["total"] == 2  # 21:30 UTC on 31 Oct is 00:30 on 1 Nov in Istanbul: November's
    october = (await client.get(f"{API}/digest", headers=headers, params={"month": "2026-10"})).json()["data"]
    assert october["total"] == 0
    assert (await client.get(f"{API}/digest", headers=headers, params={"month": "2026-13"})).status_code == 422


# ── Access ───────────────────────────────────────────────────────────────────

async def _login(client, role: str, *, org_id: str | None = None) -> dict[str, str]:
    from app.api.auth import create_access_token, hash_password

    async with client._maker() as db:
        if org_id is None:
            org = Organization(name="acme", slug=f"acme-{role}", regional_packs=["tr"])
            db.add(org)
            await db.flush()
            org_id = org.id
            client._org = org_id
        user = User(email=f"{role}@acme.com", hashed_password=hash_password(PAROLA), full_name="Ayşe Kaya", role=role, org_id=org_id)
        db.add(user)
        await db.flush()
        db.add(OrgMembership(user_id=user.id, org_id=org_id, role=role))
        await db.commit()
        client._user = user.id
        return {"Authorization": f"Bearer {create_access_token(user.id, user.email, role)}"}


ROUTES = ["", "/digest", "/export", "/some-id"]


@pytest.mark.parametrize("path", ROUTES)
async def test_a_viewer_is_refused_every_route(client, path: str) -> None:
    headers = await _login(client, "viewer")
    assert (await client.get(API + path, headers=headers)).status_code == 403


@pytest.mark.parametrize("path", ROUTES[:3])
async def test_no_token_no_history(client, path: str) -> None:
    assert (await client.get(API + path)).status_code in (401, 403)


@pytest.mark.parametrize("role", ["owner", "admin", "cfo", "smmm", "analyst"])
async def test_the_five_roles_read_and_each_sees_only_the_kinds_it_may(client, role: str) -> None:
    headers = await _login(client, role)
    async with client._maker() as db:
        await record_decision(db, **decision(org_id=client._org, target_id="pc-1"))                                  # member kind
        await record_decision(db, **decision(org_id=client._org, kind=DecisionKind.OWNER_STATEMENT, target_type="open_item",
                                             target_id="oi-1", outcome="chased"))                                       # writer kind
        await record_decision(db, **decision(org_id=client._org, kind=DecisionKind.DATA_EXPORT, target_type="data_export",
                                             target_id="e-1", outcome="requested", evidence_refs=[]))                   # decider kind
        await db.commit()
    got = (await client.get(API, headers=headers)).json()
    seen = {r["kind"] for r in got["data"]}
    expected = {
        "owner": {"plan_change", "owner_statement", "data_export"}, "admin": {"plan_change", "owner_statement", "data_export"},
        "cfo": {"plan_change", "owner_statement"}, "smmm": {"plan_change", "owner_statement"}, "analyst": {"plan_change"},
    }[role]
    assert seen == expected and got["meta"]["total"] == len(expected)
    if role == "analyst":
        assert (await client.get(API, headers=headers, params={"kind": "owner_statement"})).status_code == 403
    assert (await client.get(f"{API}/export", headers=headers)).status_code == 200


async def test_another_companys_decision_is_not_found_and_not_listed(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        theirs = await record_decision(db, **decision(org_id=OTHER_ORG))
        await db.commit()
    assert (await client.get(f"{API}/{theirs.id}", headers=headers)).status_code == 404
    assert (await client.get(API, headers=headers)).json()["data"] == []


async def test_a_member_without_a_company_is_told_so(client) -> None:
    from app.api.auth import create_access_token, hash_password

    async with client._maker() as db:
        user = User(email="solo@x.com", hashed_password=hash_password(PAROLA), full_name="S", role="owner")
        db.add(user)
        await db.commit()
        headers = {"Authorization": f"Bearer {create_access_token(user.id, user.email, 'owner')}"}
    assert (await client.get(API, headers=headers)).status_code == 400


async def test_contact_like_and_note_keys_of_a_snapshot_never_leave(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        await record_decision(db, **decision(org_id=client._org, after={
            "status": "approved", "contact_email": "a@b.com", "phone": "0555", "note": "borcu var", "to_date": "2026-11-20"}))
        await db.commit()
    body = (await client.get(API, headers=headers)).text
    assert "a@b.com" not in body and "0555" not in body and "borcu var" not in body and "2026-11-20" in body


# ── Export ───────────────────────────────────────────────────────────────────

async def test_the_csv_carries_the_shown_text_the_later_facts_and_no_free_text_note(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        db.add(item(id="oi-1", org_id=client._org))
        db.add(OpenItemMatch(id="m-1", org_id=client._org, open_item_id="oi-1", ledger_row_id="l-1", amount_cents=125_000,
                             method="manual", status="confirmed", matched_on=date(2026, 11, 9)))
        await record_decision(db, **decision(org_id=client._org, decided_by=client._user, reason="gizli not metni"))
        await db.commit()
    resp = await client.get(f"{API}/export", headers=headers, params={"format": "csv"})
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/csv")
    assert "karar-gecmisi-20261125.csv" in resp.headers["content-disposition"] and "filename*=UTF-8''" in resp.headers["content-disposition"]
    assert resp.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))
    header, body = rows[0], rows[1]
    cell = dict(zip(header, body, strict=True))
    assert cell["Kim"] == "Ayşe Kaya" and cell["Tür"] == KIND_LABELS["plan_change"] and cell["Karşı taraf / konu"] == "Kaya Tekstil"
    assert cell["Tutar"] == "1250.00" and cell["Para birimi"] == "TRY" and cell["Sonucu belli mi"] == "Evet"
    assert "2026-11-09 Banka hareketi eşleşti 1.250,00 TRY" in cell["Sonra olanlar"] and cell["O an gösterilen"] == "kayıt yok"
    assert "gizli not metni" not in resp.text


async def test_the_xlsx_is_a_real_workbook_with_a_notice_that_the_numbers_are_not_a_measure_of_success(client) -> None:
    from openpyxl import load_workbook

    headers = await _login(client, "owner")
    async with client._maker() as db:
        await record_decision(db, **decision(org_id=client._org))
        await db.commit()
    resp = await client.get(f"{API}/export", headers=headers, params={"format": "xlsx", "kind": "plan_change"})
    assert resp.status_code == 200 and "spreadsheetml" in resp.headers["content-type"] and ".xlsx" in resp.headers["content-disposition"]
    book = load_workbook(io.BytesIO(resp.content))
    assert book.sheetnames == ["Karar geçmişi", "Açıklama"]
    assert book["Karar geçmişi"].max_row == 2 and "başarı ölçüsü değildir" in book["Açıklama"]["A1"].value


async def test_the_export_and_the_screen_read_the_snapshots_in_turkish_with_one_currency_mark(client) -> None:
    from openpyxl import load_workbook

    headers = await _login(client, "owner")
    raw_before = {"status": "awaiting_review"}
    raw_after = {
        "action_type": "early_collection", "action_title": "Tahsilatı öne çek", "action_amount_cents": 745_000,
        "currency": "USD", "verification": "owner_stated", "status": "mystery_state",
    }
    async with client._maker() as db:
        db.add(item(id="oi-1", org_id=client._org))
        await record_decision(db, **decision(org_id=client._org, decided_by=client._user, before=raw_before, after=raw_after,
                                             outcome="never_heard_of_it"))
        await db.commit()
    resp = await client.get(f"{API}/export", headers=headers, params={"format": "csv"})
    cell = dict(zip(*list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))[:2], strict=True))
    assert cell["Önce"] == "Durum: İnceleme bekliyor"
    assert set(cell["Sonra"].split("; ")) == {
        "Eylem: Tahsilatı öne çek", "Eylem türü: Tahsilatı öne çek", "Önerilen tutar: 7.450,00 USD",
        "Doğrulama: Sahibi bildirdi", "Durum: belirsiz",
    }
    assert cell["Karar"] == "Kayda geçti"  # an outcome with no word: a neutral phrase, not "never_heard_of_it"
    for raw in ("action_type", "early_collection", "awaiting_review", "owner_stated", "mystery_state", "never_heard", "status:"):
        assert raw not in resp.text
    sheet = load_workbook(io.BytesIO((await client.get(f"{API}/export", headers=headers, params={"format": "xlsx"})).content))["Karar geçmişi"]
    assert "Durum: İnceleme bekliyor" in [c.value for c in sheet[2]]
    # The screen's API carries the same words: before_lines / after_lines.
    row = (await client.get(API, headers=headers)).json()["data"][0]
    assert row["before_lines"] == ["Durum: İnceleme bekliyor"]
    assert "Doğrulama: Sahibi bildirdi" in row["after_lines"]
    assert "₺" not in " ".join(row["after_lines"])


@pytest.mark.parametrize("evil", ["=HYPERLINK(\"http://x\",\"a\")", "+1+1", "-2+3", "@SUM(A1)", "\t=1", "\r=1"])
def test_a_cell_that_would_be_evaluated_is_made_text(evil: str) -> None:
    assert safe_text(evil) == "'" + evil
    assert safe_text("Kaya Tekstil") == "Kaya Tekstil" and safe_text(None) == ""


async def test_a_counterparty_named_like_a_formula_is_inert_in_both_files(client) -> None:
    from openpyxl import load_workbook

    headers = await _login(client, "owner")
    async with client._maker() as db:
        db.add(item(id="oi-1", org_id=client._org, counterparty="=cmd|' /C calc'!A0"))
        await record_decision(db, **decision(org_id=client._org))
        await db.commit()
    csv_text = (await client.get(f"{API}/export", headers=headers)).content.decode("utf-8-sig")
    assert "'=cmd" in csv_text and ",=cmd" not in csv_text
    sheet = load_workbook(io.BytesIO((await client.get(f"{API}/export", headers=headers, params={"format": "xlsx"})).content))["Karar geçmişi"]
    assert sheet["E2"].value.startswith("'=") and sheet["E2"].data_type == "s"


# ── Empty company, cost ──────────────────────────────────────────────────────

async def test_an_empty_company_gets_an_honest_empty_answer_on_every_route(client) -> None:
    headers = await _login(client, "owner")
    lst = (await client.get(API, headers=headers)).json()
    assert lst["data"] == [] and lst["meta"] == {"total": 0, "limit": 25, "offset": 0, "truncated": False}
    dg = (await client.get(f"{API}/digest", headers=headers)).json()["data"]
    assert (dg["total"], dg["known"], dg["by_kind"], dg["amounts"]) == (0, 0, [], [])
    csv_text = (await client.get(f"{API}/export", headers=headers)).content.decode("utf-8-sig")
    assert len(list(csv.reader(io.StringIO(csv_text)))) == 1  # the header row only
    assert (await client.get(f"{API}/nope", headers=headers)).status_code == 404


async def test_the_number_of_queries_does_not_grow_with_the_number_of_rows(client) -> None:
    headers = await _login(client, "owner")
    engine = client._maker.kw["bind"].sync_engine
    seen: list[str] = []

    def count(_conn, _cursor, statement, *_a):
        seen.append(statement)

    async def run(params: dict[str, Any]) -> int:
        seen.clear()
        sa.event.listen(engine, "before_cursor_execute", count)
        try:
            assert (await client.get(API, headers=headers, params=params)).status_code == 200
        finally:
            sa.event.remove(engine, "before_cursor_execute", count)
        return len([s for s in seen if "decisions" in s or "open_item" in s or "payment_plan" in s or "decision_logs" in s])

    async with client._maker() as db:
        db.add(item(id="oi-1", org_id=client._org))
        for n in range(3):
            await record_decision(db, **decision(org_id=client._org, target_id=f"pc-{n}"))
        await db.commit()
    few = {"limit": 100}, {"limit": 100, "q": "kaya"}
    before = [await run(p) for p in few]
    async with client._maker() as db:
        for n in range(3, 40):
            await record_decision(db, **decision(org_id=client._org, target_id=f"pc-{n}"))
        await db.commit()
    assert all(n >= 3 for n in before)  # the counter does see the queries
    assert [await run(p) for p in few] == before


# ── Tenancy: nothing another company owns is returned, followed or revealed ─────

async def test_another_companys_decision_answers_exactly_like_a_missing_one(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        theirs = await record_decision(db, **decision(org_id=OTHER_ORG))
        await db.commit()
    other = await client.get(f"{API}/{theirs.id}", headers=headers)
    missing = await client.get(f"{API}/00000000-0000-0000-0000-000000000000", headers=headers)
    assert (other.status_code, other.json()) == (missing.status_code, missing.json()) == (404, missing.json())


async def test_a_chain_that_points_into_another_company_is_not_followed_either_way(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        foreign = await record_decision(db, **decision(org_id=OTHER_ORG, kind=DecisionKind.OWNER_STATEMENT,
                                                       target_type="open_item", target_id="oi-x", outcome="chased"))
        mine = await record_decision(db, **decision(org_id=client._org, kind=DecisionKind.OWNER_STATEMENT,
                                                    target_type="open_item", target_id="oi-x", outcome="chased"))
        later = await record_decision(db, **decision(org_id=OTHER_ORG, kind=DecisionKind.OWNER_STATEMENT,
                                                     target_type="open_item", target_id="oi-x", outcome="chase_withdrawn"))
        await db.commit()
    # fixtures written around the service's own checks: mine points back at theirs, theirs points at mine
    async with client._maker() as db:
        await db.execute(sa.text("UPDATE decisions SET supersedes_id = :f WHERE id = :m"), {"f": foreign.id, "m": mine.id})
        await db.execute(sa.text("UPDATE decisions SET supersedes_id = :m WHERE id = :l"), {"m": mine.id, "l": later.id})
        await db.commit()
    got = (await client.get(f"{API}/{mine.id}", headers=headers)).json()["data"]
    assert [e["id"] for e in got["chain"]] == [mine.id]
    assert got["superseded_by_id"] is None
    listed = (await client.get(API, headers=headers)).json()["data"]
    assert [r["id"] for r in listed] == [mine.id] and listed[0]["superseded_by_id"] is None


async def test_later_facts_never_come_from_another_companys_rows(client) -> None:
    headers = await _login(client, "owner")
    async with client._maker() as db:
        db.add(item(id="oi-1", org_id=client._org))
        # the same open-item id, written by another company: its matches, plans and marks are not mine
        db.add(OpenItemMatch(id="m-x", org_id=OTHER_ORG, open_item_id="oi-1", ledger_row_id="l-x", amount_cents=9_900,
                             method="manual", status="confirmed", matched_on=date(2026, 11, 21)))
        db.add(PaymentPlanChange(id="pc-x", org_id=OTHER_ORG, open_item_id="oi-1", from_date=date(2026, 11, 1),
                                 to_date=date(2026, 11, 30), status="approved", requested_by="x",
                                 requested_at=datetime(2026, 11, 3, tzinfo=UTC), decided_by="y",
                                 decided_at=datetime(2026, 11, 4, tzinfo=UTC)))
        await record_decision(db, **decision(org_id=OTHER_ORG, kind=DecisionKind.OWNER_STATEMENT, target_type="open_item",
                                             target_id="oi-1", outcome="chased", decided_at=D3))
        mine = await record_decision(db, **decision(org_id=client._org))
        await db.commit()
    got = (await client.get(f"{API}/{mine.id}", headers=headers)).json()["data"]
    assert got["facts"] == [] and got["state"] == "undetermined"
    assert got["subject"]["counterparty"] == "Kaya Tekstil"  # my own item, not theirs
