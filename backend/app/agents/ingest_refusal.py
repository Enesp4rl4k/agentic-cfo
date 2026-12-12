"""The ingestion step's answer for a file nothing could be read from (see app.services.ingest.tablo_kontrol)."""
from __future__ import annotations

from app.agents.state import SkillResult
from app.services.ingest.tablo_kontrol import Okunamayan


def okunamadi(why: Okunamayan) -> SkillResult:
    """A finished, explained refusal: not a run held for a person, so nothing is offered for approval."""
    return SkillResult(
        ok=False, needs_review=False, confidence=0.0, halt=True,
        patch={"unreadable": why.as_dict()}, detail=why.message(),
    )
