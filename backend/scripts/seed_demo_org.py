"""
Seed Script — Contradiction Demo Org
Populates an organization with contradictory financial and marketing data:
- CFO: Inflow $10,000 vs Claimed Revenue $16,000, Runway 3.0 months
- CMO: Claimed ROAS 4.0x, High growth narrative
- Automatically runs rebuild_semantic_snapshot to generate ConflictCards and Decision Brief.

Usage:
  python backend/scripts/seed_demo_org.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import now as clock_now
from app.database import get_session_factory
from app.models.canonical_transaction import CanonicalTransaction
from app.models.organization import Organization
from app.services.company_context import CompanyContext, save_company_context
from app.services.semantic.rebuild import rebuild_semantic_snapshot

DEMO_ORG_ID = "demo-org-contradiction-001"
DEMO_ORG_SLUG = "acme-demo-contradiction"
# Fixed record ids: running the script again finds these rows instead of adding a second pair.
DEMO_TX_IDS = {"crm_export": "demo-contradiction-crm-001", "bank_feed": "demo-contradiction-bank-001"}


async def _ensure_org(db: AsyncSession) -> bool:
    if await db.get(Organization, DEMO_ORG_ID) is not None:
        return False
    db.add(Organization(
        id=DEMO_ORG_ID, name="Acme Contradiction Demo Corp", slug=DEMO_ORG_SLUG,
        base_currency="USD", locale="en-US", regional_packs=["tr"],
    ))
    await db.flush()
    return True


async def _ensure_transactions(db: AsyncSession) -> int:
    """The two demo transactions, each added only when it is not there yet; returns how many were added."""
    tx_date = clock_now()
    wanted = [
        ("crm_export", 1_000_000, "inflow", "revenue", "CRM closed-won deal (Cash Inflow $10k)"),
        ("bank_feed", 800_000, "outflow", "payroll", "Engineering payroll"),
    ]
    added = 0
    for source_type, cents, direction, category, description in wanted:
        found = await db.scalar(select(CanonicalTransaction.id).where(
            CanonicalTransaction.org_id == DEMO_ORG_ID, CanonicalTransaction.source_type == source_type,
            CanonicalTransaction.source_record_id == DEMO_TX_IDS[source_type],
        ))
        if found is not None:
            continue
        db.add(CanonicalTransaction(
            org_id=DEMO_ORG_ID, source_type=source_type, source_record_id=DEMO_TX_IDS[source_type],
            transaction_date=tx_date, amount_cents=cents, direction=direction, category=category, description=description,
        ))
        added += 1
    return added


def _build_context(period_key: str) -> CompanyContext:
    """CompanyContext with contradictory agent reports."""
    ctx = CompanyContext(org_id=DEMO_ORG_ID)
    ctx.company_name = "Acme Contradiction Demo Corp"
    ctx.reporting_period = period_key
    ctx.last_cfo_result = {
        "pnl": {
            "revenue_cents": 1_600_000,
            "net_margin": 0.05,
            "gross_margin": 0.40,
            "ebitda_cents": 100_000,
        },
        "cashflow": {
            "operating": 10_000,
            "net_change": -50_000,
        },
        "forecast": {
            "scenarios": {
                "base": {
                    "runway_months": 3.0,
                    "growth_rate": 1.01,
                },
                "pessimistic": {
                    "runway_months": 1.8,
                    "growth_rate": 0.95,
                },
            }
        },
        "anomalies": [
            {
                "title": "Vendor Double Billing",
                "severity": "high",
                "description": "Software vendor billed twice in the same month.",
            }
        ],
    }
    ctx.last_cmo_result = {
        "campaigns": {
            "overall_roas": 4.0,
            "cac_cents": 15_000,
            "ltv_cac": 4.5,
        }
    }
    ctx.last_cto_result = {
        "tech_debt_score": 6.8,
        "overall_health_score": 7.2,
    }
    return ctx


async def seed(factory: async_sessionmaker[AsyncSession] | None = None) -> dict[str, object]:
    """Build (or complete) the demo organisation. Safe to run again: nothing is duplicated.

    `factory`: the session factory to write through; by default the app's own (`get_session_factory()`).
    """
    period_key = clock_now().strftime("%Y-%m")
    print(f"[*] Starting Demo Org seeding (Period: {period_key})...")
    async with (factory or get_session_factory())() as db:
        created = await _ensure_org(db)
        print(f"[{'+' if created else '*'}] Organization {DEMO_ORG_ID} {'created' if created else 'already exists'}.")

        await save_company_context(_build_context(period_key), db)
        print("[+] Seeded CompanyContext (CFO runway 3.0 mo vs CMO 4.0x ROAS)")

        added = await _ensure_transactions(db)
        await db.commit()
        print(f"[+] Canonical Transactions: {added} added")

        print("[*] Rebuilding semantic snapshot and detecting metric conflicts...")
        snapshot = await rebuild_semantic_snapshot(DEMO_ORG_ID, db, include_brief=True, strict=True)
        await db.commit()

        print("[OK] Demo Org seeded successfully!")
        print(f"    - Org ID: {DEMO_ORG_ID}")
        print(f"    - Period: {snapshot.period.key if snapshot else 'N/A'}")
        print(f"    - Metrics Count: {len(snapshot.metrics) if snapshot else 0}")
        print("    - Conflicts: CFO Revenue ($16k) vs Inflow ($10k) detected.")
        return {"org_id": DEMO_ORG_ID, "created": created, "transactions_added": added, "period": period_key}


if __name__ == "__main__":
    asyncio.run(seed())
