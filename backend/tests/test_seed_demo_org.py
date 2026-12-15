"""`scripts/seed_demo_org.py`: the one path that builds the Turkish pilot demo company (tr-TR, TRY).

It runs on the current session API and can be run twice (it broke once, silently, when `AsyncSessionLocal` left
`app.database`; nothing ran it, so nothing noticed). The company it leaves behind must fill the screens a pilot is
shown: the APIs behind /bu-hafta, /baglan (recent uploads), the cash radar, çek-senet, takvim and kararlar answer
with data, not with empty lists.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

from sqlalchemy import func, select

from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import Decision
from app.models.open_item import OpenItem
from app.models.organization import Organization
from app.models.user import User
from app.services.demo_nakit import NAKIT_DOSYALARI
from tests.api_helpers import PAROLA, arka_plan_bitsin
from tests.test_demo_nakit import (
    ortam,  # noqa: F401  (fixture: demo clock, storage and the in-memory app)
)

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "seed_demo_org.py"
EPOSTA = "sahip@ornek-ticaret.com"


def _load():
    """Import the script by path (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("seed_demo_org_under_test", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _kur(c, mod):
    out = await mod.seed(c._maker, owner_email=EPOSTA, owner_password=PAROLA)
    await arka_plan_bitsin()
    resp = await c.post("/api/v1/auth/login", json={"email": EPOSTA, "password": PAROLA})
    assert resp.status_code == 200, resp.text
    return out, {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


async def _veri(c, yol: str, basliklar: dict):
    resp = await c.get(f"/api/v1{yol}", headers=basliklar)
    assert resp.status_code == 200, f"{yol}: {resp.text}"
    return resp.json()["data"]


async def test_demo_company_is_turkish_try_and_owned(ortam) -> None:  # noqa: F811
    mod = _load()
    out, _ = await _kur(ortam, mod)
    assert out["created"] is True
    async with ortam._maker() as db:
        org = await db.get(Organization, out["org_id"])
        owner = (await db.execute(select(User).where(User.email == EPOSTA))).scalar_one()
    assert org is not None
    assert org.name == "Örnek Ticaret A.Ş."
    assert org.locale == "tr-TR"
    assert org.base_currency == "TRY"
    assert org.country_code == "TR"
    assert org.regional_packs == ["tr"]
    assert org.slug != "demo-golden"   # the guests' template is not touched
    assert owner.org_id == org.id
    assert owner.role == "owner"


async def test_the_screens_apis_return_data(ortam) -> None:  # noqa: F811
    c = ortam
    mod = _load()
    _, kimlik = await _kur(c, mod)

    # /baglan "son yüklemeler": both sample statements went through the real upload gate and finished.
    isler = await _veri(c, "/jobs", kimlik)
    assert {j["filename"] for j in isler} >= set(NAKIT_DOSYALARI)
    assert all(j["status"] == "completed" for j in isler if j["filename"] in NAKIT_DOSYALARI)

    # Nakit rotası (and /takvim, which reads the same radar): a proven opening balance, dated payables and receivables.
    radar = await _veri(c, "/ledger/cash-radar", kimlik)
    assert radar["currency"] == "TRY"
    assert radar["starting_cash_cents"] is not None
    assert radar["opening_cash"] is not None
    hafta_alacak = [i for w in radar["weeks"] for i in w["receivables"]]
    hafta_borc = [i for w in radar["weeks"] for i in w["payables"]]
    assert hafta_alacak
    assert hafta_borc
    assert radar["overdue_receivables"]
    assert {i["instrument"] for i in hafta_alacak + hafta_borc} >= {"invoice", "cheque"}
    # The USD export receivable is named as left out, never added into the lira plan.
    assert radar["other_currency_items"] >= 1
    assert radar["other_currency_totals"]

    # /bu-hafta: the Monday briefing has something to say, and the çek-senet line has its entries.
    bulten = await _veri(c, "/briefing/monday", kimlik)
    assert bulten["has_data"] is True
    assert bulten["starting_cash_cents"] is not None
    assert bulten["sentence_radar"]

    cek = await _veri(c, "/cek-senet", kimlik)
    assert {i["instrument"] for i in cek["items"]} == {"cheque", "promissory_note"}
    assert {i["direction"] for i in cek["items"]} == {"receivable", "payable"}
    assert all(i["owner_stated"] for i in cek["items"])

    # /kararlar: every çek-senet statement left a decision record.
    gecmis = await _veri(c, "/decision-history", kimlik)
    assert len(gecmis) >= len(mod.CEK_SENETLER)


async def test_seed_twice_changes_nothing(ortam) -> None:  # noqa: F811
    c = ortam
    mod = _load()
    ilk, _ = await _kur(c, mod)
    async with c._maker() as db:
        once = {
            "orgs": await db.scalar(select(func.count()).select_from(Organization).where(Organization.slug == mod.DEMO_ORG_SLUG)),
            "items": await db.scalar(select(func.count()).select_from(OpenItem).where(OpenItem.org_id == ilk["org_id"])),
            "decisions": await db.scalar(select(func.count()).select_from(Decision).where(Decision.org_id == ilk["org_id"])),
            "ledger": await db.scalar(select(func.count()).select_from(CanonicalTransaction).where(CanonicalTransaction.org_id == ilk["org_id"])),
        }
    ikinci = await mod.seed(c._maker, owner_email=EPOSTA, owner_password=PAROLA)
    await arka_plan_bitsin()
    assert ikinci["created"] is False
    assert ikinci["invoices_added"] == 0
    assert ikinci["cek_senet_added"] == 0
    async with c._maker() as db:
        sonra = {
            "orgs": await db.scalar(select(func.count()).select_from(Organization).where(Organization.slug == mod.DEMO_ORG_SLUG)),
            "items": await db.scalar(select(func.count()).select_from(OpenItem).where(OpenItem.org_id == ilk["org_id"])),
            "decisions": await db.scalar(select(func.count()).select_from(Decision).where(Decision.org_id == ilk["org_id"])),
            "ledger": await db.scalar(select(func.count()).select_from(CanonicalTransaction).where(CanonicalTransaction.org_id == ilk["org_id"])),
        }
    assert sonra == once
    assert once["orgs"] == 1
    assert once["ledger"] > 0


async def test_demo_company_currency_is_confirmed_through_the_decision_path(ortam) -> None:  # noqa: F811
    """The demo shows the cash radar, not the "confirm the currency" prompt: confirmed the way an owner does it."""
    c = ortam
    mod = _load()
    out, kimlik = await _kur(c, mod)
    assert out["currency_confirmed"] is True
    radar = await _veri(c, "/ledger/cash-radar", kimlik)
    assert radar["base_state"] == "confirmed"
    para = await _veri(c, "/org/base-currency", kimlik)
    assert para["confirmed"] is True
    assert para["currency"] == "TRY"
    async with c._maker() as db:
        kararlar = (await db.execute(
            select(Decision).where(Decision.org_id == out["org_id"], Decision.kind == "base_currency_confirmation")
        )).scalars().all()
    assert len(kararlar) == 1
    assert kararlar[0].outcome == "TRY"
    ikinci = await mod.seed(c._maker, owner_email=EPOSTA, owner_password=PAROLA)
    await arka_plan_bitsin()
    assert ikinci["currency_confirmed"] is False
