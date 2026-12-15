"""`scripts/seed_demo_org.py` runs on the current session API and can be run twice (it broke once, silently, when
`AsyncSessionLocal` left `app.database`; nothing ran it, so nothing noticed)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from sqlalchemy import func, select

from app.models.canonical_transaction import CanonicalTransaction
from app.models.company_semantic_snapshot import CompanySemanticSnapshotRow
from app.models.organization import Organization
from tests.db_helpers import gecici_veritabani

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "seed_demo_org.py"


def _load():
    """Import the script by path (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("seed_demo_org_under_test", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def test_seed_creates_demo_company_with_its_statement_data() -> None:
    mod = _load()
    async with gecici_veritabani() as maker:
        out = await mod.seed(maker)
        assert out["created"] is True
        assert out["transactions_added"] == 2
        async with maker() as db:
            org = await db.get(Organization, mod.DEMO_ORG_ID)
            assert org is not None
            assert org.name == "Acme Contradiction Demo Corp"
            rows = (await db.execute(select(CanonicalTransaction).where(CanonicalTransaction.org_id == mod.DEMO_ORG_ID))).scalars().all()
            snapshots = await db.scalar(select(func.count()).select_from(CompanySemanticSnapshotRow).where(CompanySemanticSnapshotRow.org_id == mod.DEMO_ORG_ID))
    assert {(r.direction, r.amount_cents) for r in rows} == {("inflow", 1_000_000), ("outflow", 800_000)}
    assert snapshots is not None
    assert snapshots >= 1


async def test_seed_twice_changes_nothing() -> None:
    mod = _load()
    async with gecici_veritabani() as maker:
        await mod.seed(maker)
        second = await mod.seed(maker)
        assert second["created"] is False
        assert second["transactions_added"] == 0
        async with maker() as db:
            orgs = await db.scalar(select(func.count()).select_from(Organization).where(Organization.id == mod.DEMO_ORG_ID))
            txs = await db.scalar(select(func.count()).select_from(CanonicalTransaction).where(CanonicalTransaction.org_id == mod.DEMO_ORG_ID))
    assert orgs == 1
    assert txs == 2
