"""Summarise canonical engineering signals from the Connector Platform.

Aggregates recent rows in `canonical_eng_signals` (commits, pull requests,
incidents, issues) into raw engineering activity metrics for the CTO view and
connector sync responses.
"""
from __future__ import annotations

import statistics
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.canonical_eng_signal import CanonicalEngSignal

DEFAULT_WINDOW_DAYS = 30


def _aware(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes even for tz=True columns."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


async def summarize_eng_signals(
    org_id: str, db: AsyncSession, *, window_days: int = DEFAULT_WINDOW_DAYS
) -> dict[str, Any] | None:
    """Return a raw metrics summary, or None if the org has no signals."""
    since = datetime.now(UTC) - timedelta(days=window_days)
    rows = (
        await db.execute(
            select(CanonicalEngSignal).where(
                CanonicalEngSignal.org_id == org_id,
                CanonicalEngSignal.occurred_at >= since,
            )
        )
    ).scalars().all()
    if not rows:
        return None

    commits = [r for r in rows if r.signal_type == "commit"]
    prs = [r for r in rows if r.signal_type == "pull_request"]
    incidents = [r for r in rows if r.signal_type == "incident"]
    issues = [r for r in rows if r.signal_type == "issue"]

    active_days = len({_aware(r.occurred_at).date() for r in commits})
    code_churn = sum(r.magnitude or 0 for r in commits)
    merged_prs = [r for r in prs if (r.attributes or {}).get("merged")]
    cycle_hours = [r.magnitude for r in merged_prs if isinstance(r.magnitude, int)]
    median_cycle = statistics.median(cycle_hours) if cycle_hours else None

    # Velocity trend: commit count in the recent half vs the earlier half.
    midpoint = since + timedelta(days=window_days / 2)
    recent = sum(1 for r in commits if _aware(r.occurred_at) >= midpoint)
    earlier = sum(1 for r in commits if _aware(r.occurred_at) < midpoint)
    # None = no commit to compare, not "stable".
    trend: str | None
    if not commits:
        trend = None
    elif recent >= earlier * 1.15:
        trend = "improving"
    elif recent <= earlier * 0.85:
        trend = "deteriorating"
    else:
        trend = "stable"

    return {
        "source": "github",
        "window_days": window_days,
        "commit_count": len(commits),
        "active_dev_days": active_days,
        "code_churn_lines": code_churn,
        "pr_count": len(prs),
        "pr_merged_count": len(merged_prs),
        "median_pr_cycle_hours": median_cycle,
        "incident_count": len(incidents),
        "issue_count": len(issues),
        "velocity_trend": trend,
    }
