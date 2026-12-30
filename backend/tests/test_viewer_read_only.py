"""Salt okunur üye: davet edilen mali müşavir (rol `viewer`) hiçbir şeyi değiştiremez ve başka şirketi göremez.

An owner invites their accountant as a `viewer` (never `smmm`: that is a writer role that closes months).
What makes "read-only" true is on the server, so it is proved here over HTTP:

1. every state-changing route is refused to a viewer (403) unless the route is public or listed as open to any
   member with its reason (`PUBLIC_ROUTES`, `OPEN_ROUTES`). The structural half, that a new route cannot appear
   without a role decision, is `test_route_authorisation.py`; this is its behavioural twin, so a guard that is
   declared but does not run fails too. A route that is open to a viewer is named and reviewed below.
2. a viewer of company A reads nothing of company B, by id or after a switch of the acting company.
3. a viewer sees no other member's address, no company secret, no decision journal.
4. the invitation, the acceptance and the removal each leave a member-change decision record.
5. the viewer's READ surface is an allowlist (`api/viewer_scope.py`): every GET route outside it is 403, every
   route on it answers, and the list is pinned below as a literal, so widening it is a visible diff.
"""
from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.api.access import INLINE_GUARDED, OPEN_ROUTES, PUBLIC_ROUTES
from app.api.viewer_scope import VIEWER_READ_ROUTES
from app.main import app
from app.models.decision import Decision
from app.models.decision_log import DecisionLog
from app.models.open_item import OpenItem
from app.models.organization import Organization, OrgMembership
from app.models.outbox_message import OutboxMessage
from app.models.payment_plan_change import PaymentPlanChange
from app.models.user import User
from tests.api_helpers import bellek_istemcisi
from tests.radar_helpers import BURN, statement_meta, upload
from tests.test_route_access import ROUTES, _seed
from tests.test_route_access import _member as _owner_with_org
from tests.test_route_authorisation import STATE_CHANGING, _company, _member, _review_row

P = "/api/v1"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


# ── a minimal valid body for any route, from the OpenAPI schema ──────────────

def _sample(schema: dict[str, Any], spec: dict[str, Any], depth: int = 0) -> Any:
    if "$ref" in schema:
        return _sample(spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]], spec, depth + 1)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            options = [o for o in schema[key] if o.get("type") != "null"]
            return _sample(options[0], spec, depth + 1) if options else None
    if "allOf" in schema:
        return _sample(schema["allOf"][0], spec, depth + 1)
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        if depth > 4:
            return {}
        props = schema.get("properties", {})
        return {k: _sample(props[k], spec, depth + 1) for k in schema.get("required", []) if k in props}
    if kind == "array":
        return [_sample(schema.get("items", {}), spec, depth + 1)] if schema.get("minItems") else []
    if kind == "integer":
        return max(schema.get("minimum", 1), 1)
    if kind == "number":
        return max(schema.get("minimum", 1), 1)
    if kind == "boolean":
        return True
    fmt = schema.get("format")
    if fmt == "email":
        return "kisi@example.com"
    if fmt == "date":
        return "2026-12-31"
    if fmt == "date-time":
        return "2026-12-31T00:00:00Z"
    return "x" * max(schema.get("minLength", 1), 1)


def _body_for(method: str, path: str, spec: dict[str, Any]) -> Any:
    op = spec["paths"].get(path, {}).get(method.lower(), {})
    content = op.get("requestBody", {}).get("content", {})
    if "application/json" not in content:
        return None
    return _sample(content["application/json"]["schema"], spec)


def _fill(path: str) -> str:
    return re.sub(r"\{\w+\}", "nope", path)


# ── 1. every state-changing route, as a viewer ───────────────────────────────

# Routes with a state-changing method that a viewer may call, by design: they act on the caller's own
# account, or compute on what the caller may read and store nothing in the company. `OPEN_ROUTES` carries the
# reason; this list is the viewer-facing review of it. A new open route must be added here on purpose.
VIEWER_MAY_USE = frozenset(OPEN_ROUTES)

# Routes whose handler answers about the object before it looks at the role, so a made-up id is a 404 and
# the 403 is proved with a real object in the tests below.
ANSWERS_ABOUT_THE_OBJECT_FIRST = {
    ("POST", f"{P}/compliance/org-erasure/{{request_id}}/cancel"),
    ("POST", f"{P}/ledger/plan-changes/{{change_id}}/approve"),
    ("POST", f"{P}/ledger/plan-changes/{{change_id}}/reject"),
    ("POST", f"{P}/ledger/plan-changes/{{change_id}}/withdraw"),
    ("POST", f"{P}/smmm/onay/{{kayit_id}}/onayla"),
    ("POST", f"{P}/smmm/onay/{{kayit_id}}/duzeltle"),
    ("POST", f"{P}/smmm/onay/{{kayit_id}}/reddet"),
    ("POST", f"{P}/smmm/onay/toplu-onayla"),
}


@pytest.mark.asyncio
async def test_a_viewer_is_refused_every_state_changing_route_that_is_not_open_by_design(client) -> None:
    _, heads = await _company(client, "acme", roles=("viewer",))
    viewer = heads["viewer"]
    spec = app.openapi()
    allowed, refused, wrong = [], 0, []
    for (method, path), _route in ROUTES:
        if method not in STATE_CHANGING or (method, path) in PUBLIC_ROUTES:
            continue
        if (method, path) in VIEWER_MAY_USE:
            allowed.append((method, path))
            continue
        resp = await client.request(method, _fill(path), headers=viewer, json=_body_for(method, path, spec))
        if resp.status_code == 403 or (
            (method, path) in ANSWERS_ABOUT_THE_OBJECT_FIRST and resp.status_code in (400, 404)
        ):
            refused += 1
        else:
            wrong.append(f"{method} {path} -> {resp.status_code} {resp.text[:120]}")
    assert not wrong, "salt okunur üyeye 403 dönmeyen rota:\n  " + "\n  ".join(wrong)
    assert refused > 120, refused          # the sweep really ran over the registry
    assert len(allowed) == len(VIEWER_MAY_USE) and not set(INLINE_GUARDED) & VIEWER_MAY_USE


# An open route that acts on the caller's own account, said out loud: the viewer's own API key authenticates
# as the same viewer and nothing more.
@pytest.mark.asyncio
async def test_a_viewers_api_key_is_still_a_viewer(client) -> None:
    _, heads = await _company(client, "acme", roles=("viewer",))
    key = (await client.post(f"{P}/auth/api-key", headers=heads["viewer"])).json()["data"]
    secret = next(v for v in key.values() if isinstance(v, str) and len(v) > 20)
    r = await client.post(f"{P}/ledger/rows/nope/resolve", headers={"X-API-Key": secret}, json={"action": "keep"})
    assert r.status_code == 403, r.text


@pytest.mark.asyncio
async def test_the_refusals_with_a_real_object_are_403_too(client) -> None:
    org_id, heads = await _company(client, "acme", roles=("viewer", "owner", "analyst"))
    async with client._maker() as db:
        owner_id = (await db.execute(select(User.id).where(User.email == "u-owner@acme.com"))).scalar_one()
        change = PaymentPlanChange(org_id=org_id, open_item_id="oi-1", from_date=date(2026, 12, 1),
                                   to_date=date(2026, 12, 20), requested_by=str(owner_id))
        db.add(change)
        await db.commit()
        change_id = str(change.id)
    review_id = await _review_row(client, org_id)
    for role in ("viewer", "analyst"):
        h = heads[role]
        for url, body in (
            (f"{P}/ledger/plan-changes/{change_id}/approve", {}),
            (f"{P}/ledger/plan-changes/{change_id}/reject", {"note": "x"}),
            (f"{P}/ledger/plan-changes/{change_id}/withdraw", None),
            (f"{P}/smmm/onay/{review_id}/onayla", {}),
            (f"{P}/smmm/onay/{review_id}/duzeltle", {"hesap_kodu": "320", "hesap_adi": "Saticilar"}),
            (f"{P}/smmm/onay/{review_id}/reddet", {"neden": "x"}),
        ):
            r = await client.post(url, headers=h, json=body)
            assert r.status_code == 403, (role, url, r.status_code)
        # The bulk route checks each record against the approval matrix and skips what the caller may not
        # approve: nothing approved, and the row is still waiting (checked below).
        bulk = await client.post(f"{P}/smmm/onay/toplu-onayla", headers=h, json={"kayit_idler": [review_id]})
        assert bulk.status_code == 200 and bulk.json()["data"]["onaylandi_count"] == 0, (role, bulk.text)
    # A viewer cannot propose a payment date either; it is the analyst who may.
    propose = {"open_item_id": "oi-1", "to_date": "2026-12-30"}
    assert (await client.post(f"{P}/ledger/plan-changes", headers=heads["viewer"], json=propose)).status_code == 403
    async with client._maker() as db:
        assert (await db.get(PaymentPlanChange, change_id)).status == "pending"
        from app.models.smmm_onay import SMMMOnayKaydi

        assert (await db.get(SMMMOnayKaydi, review_id)).durum == "bekliyor"


# ── 2. another company ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_a_viewer_of_company_a_reads_nothing_of_company_b_by_id_or_by_switching(client) -> None:
    owner_a, org_a, user_a = await _owner_with_org(client, "a-sahip@example.com")
    _, org_b, user_b = await _owner_with_org(client, "b-sahip@example.com")
    ids_b = await _seed(client, org_b, user_b)
    await _seed(client, org_a, user_a)
    async with client._maker() as db:   # a decision of B's journal
        log = DecisionLog(job_id=ids_b["job"], org_id=org_b, topic="gizli", chosen_option_id="o", chosen_option_label="l",
                          rationale="r", expected={}, status="open", created_by=user_b)
        db.add(log)
        await db.commit()
        log_b = str(log.id)
    viewer = await _member(client, "musavir@example.com", org_a, "viewer")

    by_id = [
        f"/analysis/{ids_b['job']}", f"/analysis/{ids_b['job']}/transactions", f"/dashboard/{ids_b['job']}",
        f"/reports/{ids_b['job']}", f"/transactions/{ids_b['tx']}", f"/muhasebe/mizan/{ids_b['job']}",
        f"/smmm/onay/queue/{ids_b['job']}", f"/decisions/{log_b}",
        f"/decision-records?target_type=thing&target_id={org_b}",
    ]
    for url in by_id:
        r = await client.get(f"{P}{url}", headers=viewer)
        assert r.status_code in (403, 404) or (r.status_code == 200 and r.json()["data"] == []), (url, r.status_code)
        assert org_b not in r.text.replace(f"target_id={org_b}", ""), url
    listed = (await client.get(f"{P}/jobs", headers=owner_a)).json()["data"]
    assert ids_b["job"] not in [j["job_id"] for j in listed] and listed, "A's own job only"
    assert (await client.get(f"{P}/jobs", headers=viewer)).status_code == 403  # not on the viewer's list at all

    # Switching: a stranger's company is a 404 (and a made-up one the same), the viewer's own stays a viewer.
    assert (await client.post(f"{P}/org/switch", headers=viewer, json={"org_id": org_b})).status_code == 404
    assert (await client.post(f"{P}/org/switch", headers=viewer, json={"org_id": org_a})).status_code == 200
    assert (await client.post(f"{P}/ledger/rows/nope/resolve", headers=viewer, json={"action": "keep"})).status_code == 403


@pytest.mark.asyncio
async def test_switching_between_companies_never_carries_a_role_across(client) -> None:
    """Owner at home, viewer in the client: each switch re-reads the role of the company switched into."""
    owner_home, home, uid = await _owner_with_org(client, "muhasebeci@example.com")
    _, client_org, _ = await _owner_with_org(client, "musteri@example.com")
    async with client._maker() as db:
        db.add(OrgMembership(user_id=uid, org_id=client_org, role="viewer"))
        await db.commit()
    h = owner_home
    write = (f"{P}/ledger/rows/nope/resolve", {"action": "keep"})
    assert (await client.post(write[0], headers=h, json=write[1])).status_code != 403          # owner at home
    assert (await client.post(f"{P}/org/switch", headers=h, json={"org_id": client_org})).status_code == 200
    assert (await client.post(write[0], headers=h, json=write[1])).status_code == 403          # viewer in the client
    assert (await client.post(f"{P}/org/switch", headers=h, json={"org_id": home})).status_code == 200
    assert (await client.post(write[0], headers=h, json=write[1])).status_code != 403          # and back: owner again
    # The role in the signed token is not what is trusted: the viewer's membership decides, switched or not.
    assert (await client.post(f"{P}/org/switch", headers=h, json={"org_id": client_org})).status_code == 200
    assert (await client.post(f"{P}/actions/nope/approve", headers=h)).status_code == 403


# ── 3. what a viewer is shown ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_a_viewer_reads_no_member_list_and_an_analyst_sees_no_other_members_address(client) -> None:
    _, heads = await _company(client, "acme", roles=("owner", "viewer", "analyst", "cfo"))
    seen: dict[str, dict[str, str | None]] = {}
    for role, h in heads.items():
        if role == "viewer":   # the member list is not on the viewer's allowlist: closed, not just redacted
            assert (await client.get(f"{P}/org/members", headers=h)).status_code == 403
            continue
        body = (await client.get(f"{P}/org/members", headers=h)).json()["data"]
        assert body["total"] == 4
        seen[role] = {m["role"]: m["email"] for m in body["members"]}
        if role == "analyst":
            assert not any(m["last_login_at"] for m in body["members"]), role
    assert seen["analyst"] == {"owner": None, "viewer": None, "analyst": "u-analyst@acme.com", "cfo": None}
    for role in ("owner", "cfo"):
        assert seen[role]["viewer"] == "u-viewer@acme.com" and seen[role]["owner"] == "u-owner@acme.com", role
    assert (await client.get(f"{P}/org/invites", headers=heads["viewer"])).status_code == 403


@pytest.mark.asyncio
async def test_a_viewer_does_not_get_the_slack_webhook_the_ingest_address_or_the_journal(client) -> None:
    _, heads = await _company(client, "acme", roles=("owner", "viewer", "analyst"))
    secret_hook = "https://hooks.slack.com/services/T000/B000/SECRETSECRET"
    r = await client.put(f"{P}/notifications/preferences", headers=heads["owner"], json={
        "slack_webhook_url": secret_hook, "email_recipients": ["bilanco@example.com"], "channels": ["slack", "email"],
    })
    assert r.status_code == 200, r.text
    own = (await client.get(f"{P}/notifications/preferences", headers=heads["owner"])).json()["data"]
    assert own["slack_webhook_url"] == secret_hook and own["email_recipients"] == ["bilanco@example.com"]
    assert (await client.get(f"{P}/notifications/preferences", headers=heads["viewer"])).status_code == 403
    seen = await client.get(f"{P}/notifications/preferences", headers=heads["analyst"])   # a reader below the writers: redacted
    assert seen.status_code == 200
    assert "SECRETSECRET" not in seen.text and "bilanco@example.com" not in seen.text
    assert seen.json()["data"]["channels"] == ["slack", "email"], "the settings themselves stay readable"

    # The inbound mail address is a secret and its first read creates it: a viewer neither reads nor creates it.
    for url in ("/email/ingest-address", "/email/history"):
        assert (await client.get(f"{P}{url}", headers=heads["viewer"])).status_code == 403, url

    # The decision journal: owner and writers read it, a viewer does not (as for `/decision-records`).
    assert (await client.get(f"{P}/decisions", headers=heads["owner"])).status_code == 200
    assert (await client.get(f"{P}/decisions", headers=heads["viewer"])).status_code == 403
    assert (await client.get(f"{P}/decisions/nope", headers=heads["viewer"])).status_code == 403
    assert (await client.get(f"{P}/decision-records", headers=heads["viewer"])).status_code == 403


# ── 5. the read allowlist ────────────────────────────────────────────────────

# The literal list: what a viewer may read. Widening it must show up as a change to THIS list, in review.
THE_VIEWERS_READ_ROUTES = [
    f"{P}/auth/me",
    f"{P}/briefing/monday",
    f"{P}/briefing/monday/deliveries",
    f"{P}/ledger/cash-radar",
    f"{P}/ledger/cash-radar.csv",
    f"{P}/ledger/receivable-chases",
    f"{P}/org/me",
    f"{P}/org/memberships",
    f"{P}/pilot/me",
    f"{P}/privacy/my-data",
    f"{P}/privacy/notices",
    f"{P}/smmm/workload",
]

# Authenticated by something other than a bearer token or key: answers 401 to a caller without its own proof,
# so the sweep below cannot reach the viewer check. Proved with a real ticket in the test after it.
OWN_PROOF_ROUTES = {f"{P}/stream/{{job_id}}"}


def test_the_viewers_allowlist_is_exactly_this_list_and_every_entry_is_a_real_get_route() -> None:
    assert sorted(VIEWER_READ_ROUTES) == THE_VIEWERS_READ_ROUTES
    get_routes = {p for (m, p), _ in ROUTES if m == "GET"}
    assert set(THE_VIEWERS_READ_ROUTES) <= get_routes, "a stale entry: the route no longer exists"
    assert all(reason.strip() for reason in VIEWER_READ_ROUTES.values())


def test_the_browsers_copy_of_the_allowlist_is_the_backends() -> None:
    """The app shell must not ask a viewer for routes that answer 403: it keeps its own copy of this list."""
    from pathlib import Path

    ts = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "viewer-routes.ts"
    body = ts.read_text(encoding="utf-8").split("VIEWER_READ_ROUTES", 1)[1].split("];", 1)[0]
    assert sorted(re.findall(r'"(/api/v1/[^"]+)"', body)) == sorted(VIEWER_READ_ROUTES)


@pytest.mark.asyncio
async def test_a_viewer_is_refused_every_get_route_that_is_not_on_the_allowlist(client) -> None:
    _, heads = await _company(client, "acme", roles=("viewer",))
    viewer = heads["viewer"]
    allowed_ok, refused, wrong = 0, 0, []
    for (method, path), _route in ROUTES:
        if method != "GET" or (method, path) in PUBLIC_ROUTES or path in OWN_PROOF_ROUTES:
            continue
        resp = await client.get(_fill(path), headers=viewer)
        if path in VIEWER_READ_ROUTES:
            allowed_ok += resp.status_code != 403
            if resp.status_code == 403:
                wrong.append(f"izinli rota 403 verdi: {path} {resp.text[:100]}")
        elif resp.status_code == 403:
            refused += 1
        else:
            wrong.append(f"{path} -> {resp.status_code} {resp.text[:100]}")
    assert not wrong, "salt okunur üyeye 403 dönmeyen (izin listesinde olmayan) GET rotası:\n  " + "\n  ".join(wrong)
    assert allowed_ok == len(THE_VIEWERS_READ_ROUTES), allowed_ok
    assert refused > 150, refused   # the sweep really ran over the registry


@pytest.mark.asyncio
async def test_the_progress_stream_is_closed_to_a_viewer_even_with_a_valid_ticket(client) -> None:
    org_id, heads = await _company(client, "acme", roles=("viewer", "owner"))
    job = await upload(client, org_id, *BURN)
    for role, expected in (("owner", 200), ("viewer", 403)):
        ticket = await client.post(f"{P}/stream/{job}/ticket", headers=heads[role])
        assert ticket.status_code == 200, (role, ticket.text)
        data = ticket.json()
        token = (data.get("data") or data)["ticket"]
        async with client.stream("GET", f"{P}/stream/{job}", params={"ticket": token}) as r:
            assert r.status_code == expected, (role, r.status_code)


@pytest.mark.asyncio
async def test_the_other_roles_read_what_they_read_today(client) -> None:
    """The allowlist is for `viewer` only: an analyst and the writers still read the routes closed to a viewer."""
    _, heads = await _company(client, "acme", roles=("owner", "cfo", "smmm", "analyst", "viewer"))
    for role in ("owner", "cfo", "smmm", "analyst"):
        for url in ("/jobs", "/org/members", "/ledger/open-items", "/ledger/plan-changes", "/billing/subscription"):
            assert (await client.get(f"{P}{url}", headers=heads[role])).status_code == 200, (role, url)
    for url in ("/jobs", "/org/members", "/ledger/open-items", "/ledger/plan-changes", "/billing/subscription",
                "/held-rows", "/baslangic", "/notifications"):
        assert (await client.get(f"{P}{url}", headers=heads["viewer"])).status_code == 403, url


@pytest.mark.asyncio
async def test_the_pages_a_viewer_is_shown_read_with_real_data(client) -> None:
    """/nakit-radari, /bu-hafta and /bulten: the radar, the briefing, the payables and receivables (with
    counterparty names and amounts, and the ageing), the chase marks (read only) and the shell's own calls."""
    org_id, heads = await _company(client, "acme", roles=("viewer", "owner"))
    await upload(client, org_id, *BURN, meta=statement_meta("2026-01-01", "2026-03-31", 100_000_00, 500_000_00))
    today = date.today()
    async with client._maker() as db:
        late = OpenItem(org_id=org_id, direction="receivable", instrument="invoice", document_id="inv-late",
                        counterparty="Geciken Musteri AS", amount_cents=77_000_00, paid_cents=0, currency="TRY",
                        issue_date=today - timedelta(days=60), due_date=today - timedelta(days=40), status="open")
        soon = OpenItem(org_id=org_id, direction="payable", instrument="invoice", document_id="bill-soon",
                        counterparty="Yesil Ambalaj AS", amount_cents=12_500_00, paid_cents=0, currency="TRY",
                        issue_date=today - timedelta(days=10), due_date=today + timedelta(days=2), status="open")
        db.add_all([late, soon])
        await db.commit()
        late_id = str(late.id)
    assert (await client.put(f"{P}/ledger/open-items/{late_id}/chase", headers=heads["owner"], json={"note": "arandi"})).status_code == 200

    viewer = heads["viewer"]
    radar = await client.get(f"{P}/ledger/cash-radar", headers=viewer)
    assert radar.status_code == 200, radar.text
    text = radar.text
    assert "Geciken Musteri AS" in text and "Yesil Ambalaj AS" in text   # counterparty names, as promised
    assert "7700000" in text and "1250000" in text                         # and the amounts
    assert radar.json() == (await client.get(f"{P}/ledger/cash-radar", headers=heads["owner"])).json()

    briefing = await client.get(f"{P}/briefing/monday", headers=viewer)
    assert briefing.status_code == 200, briefing.text
    assert briefing.json()["data"]["has_data"] is True
    briefing_id = briefing.json()["data"]["briefing_id"]
    assert (await client.get(f"{P}/briefing/monday/deliveries", params={"briefing_id": briefing_id}, headers=viewer)).status_code == 200

    # The owner's own statement (a chase mark) is above a viewer's read class: none shown, none to make.
    assert (await client.get(f"{P}/ledger/receivable-chases", headers=viewer)).json()["data"] == {"can_mark": False, "marks": [], "customer_delays": []}
    assert (await client.get(f"{P}/ledger/receivable-chases", headers=heads["owner"])).json()["data"]["can_mark"] is True
    assert (await client.put(f"{P}/ledger/open-items/{late_id}/chase", headers=viewer, json={})).status_code == 403

    for url in ("/auth/me", "/org/me", "/org/memberships", "/privacy/notices", "/privacy/my-data", "/pilot/me"):
        r = await client.get(f"{P}{url}", headers=viewer)
        assert r.status_code == 200, (url, r.status_code, r.text[:160])
    # ...and the one write on that journey is refused.
    answer = await client.post(f"{P}/briefing/monday/respond", headers=viewer,
                               json={"response": "done", "week_start": "2026-12-07", "fingerprint": "x"})
    assert answer.status_code == 403


@pytest.mark.asyncio
async def test_the_decision_outcomes_are_a_writers_read_like_the_decision_journal(client) -> None:
    _, heads = await _company(client, "acme", roles=("owner", "cfo", "smmm", "admin", "analyst", "viewer"))
    for role in ("viewer", "analyst"):
        for url in ("/decision-outcomes", "/decisions"):
            assert (await client.get(f"{P}{url}", headers=heads[role])).status_code == 403, (role, url)
    for role in ("owner", "admin", "cfo", "smmm"):
        for url in ("/decision-outcomes", "/decisions"):
            assert (await client.get(f"{P}{url}", headers=heads[role])).status_code == 200, (role, url)


# ── 4. the member-change record ──────────────────────────────────────────────

async def _decisions(client, org_id: str) -> list[Decision]:
    async with client._maker() as db:
        rows = (await db.execute(select(Decision).where(Decision.org_id == org_id, Decision.kind == "member_change")
                                 .order_by(Decision.decided_at))).scalars().all()
    return list(rows)


@pytest.mark.asyncio
async def test_inviting_accepting_and_removing_a_viewer_each_leave_a_member_change_record(client) -> None:
    owner, org_id, owner_id = await _owner_with_org(client, "sahip@example.com")
    async with client._maker() as db:
        (await db.get(Organization, org_id)).locale = "tr-TR"
        await db.commit()
    sent = await client.post(f"{P}/org/invite", headers=owner, json={"email": "Musavir@Example.com", "role": "viewer"})
    assert sent.status_code == 201, sent.text
    assert sent.json()["data"]["role"] == "viewer"

    async with client._maker() as db:
        mail = (await db.execute(select(OutboxMessage).where(OutboxMessage.org_id == org_id, OutboxMessage.kind == "org_invite"))).scalar_one()
    assert mail.recipient == "musavir@example.com"
    assert "salt okunur" in mail.body and "Hiçbir şeyi değiştiremez" in mail.body
    token = re.search(r"token=([0-9a-f]{20,})", mail.body)
    assert token, mail.body

    accepted = await client.post(f"{P}/org/invite/accept", json={"token": token.group(1), "password": "StrongPassword123!"})
    assert accepted.status_code == 201, accepted.text
    viewer_id = accepted.json()["data"]["user"]["user_id"]
    viewer = {"Authorization": f"Bearer {accepted.json()['data']['access_token']}"}
    assert accepted.json()["data"]["user"]["role"] == "viewer"

    # What the invited accountant is, and is not.
    assert (await client.get(f"{P}/ledger/cash-radar", headers=viewer)).status_code == 200
    assert (await client.post(f"{P}/ledger/rows/nope/resolve", headers=viewer, json={"action": "keep"})).status_code == 403
    assert (await client.get(f"{P}/decisions", headers=viewer)).status_code == 403

    removed = await client.delete(f"{P}/org/members/{viewer_id}", headers=owner)
    assert removed.status_code == 200, removed.text
    # Out is out: the same token reads nothing of this company any more, and switching back is a 404.
    assert (await client.get(f"{P}/ledger/cash-radar", headers=viewer)).status_code == 400
    assert (await client.post(f"{P}/org/switch", headers=viewer, json={"org_id": org_id})).status_code == 404
    assert (await client.get(f"{P}/briefing/monday", headers=viewer)).status_code in (400, 404)

    records = await _decisions(client, org_id)
    by_outcome = {d.outcome: d for d in records}
    assert [d.outcome for d in records] == ["invited", "joined", "removed"], [d.outcome for d in records]
    assert by_outcome["invited"].target_type == "org_invite" and by_outcome["invited"].after == {"role": "viewer", "email": "musavir@example.com"}
    assert by_outcome["invited"].decided_by == owner_id
    assert by_outcome["joined"].target_type == "org_membership" and by_outcome["joined"].after == {"role": "viewer"}
    assert by_outcome["joined"].decided_by == viewer_id
    assert by_outcome["removed"].before == {"role": "viewer"} and by_outcome["removed"].after is None
    assert by_outcome["removed"].decided_by == owner_id
    assert by_outcome["removed"].evidence_refs == [{"type": "user", "id": viewer_id}]
    assert datetime.now(UTC).year >= 2026


@pytest.mark.asyncio
async def test_only_an_owner_or_admin_can_invite_and_never_as_owner_or_by_a_viewer(client) -> None:
    _, heads = await _company(client, "acme", roles=("owner", "admin", "cfo", "viewer"))
    body = {"email": "yeni@example.com", "role": "viewer"}
    for role in ("cfo", "viewer"):
        assert (await client.post(f"{P}/org/invite", headers=heads[role], json=body)).status_code == 403, role
    assert (await client.post(f"{P}/org/invite", headers=heads["owner"], json={**body, "role": "owner"})).status_code == 403
    for role in ("owner", "admin"):
        assert (await client.post(f"{P}/org/invite", headers=heads[role], json={**body, "email": f"{role}@example.com"})).status_code == 201
