"""The model writes the P&L narrative without a sector figure to compare with, so none is offered and none is kept."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from app.services import llm_structured
from app.services.llm_structured import ActionItem, PnLNarrative, get_pnl_narrative

PNL = {"revenue": 1_000_000, "net_income": 600_000, "net_margin": 0.6, "gross_margin": 1.0, "ebitda_margin": 0.6}


async def test_the_model_gets_no_sector_figure_and_its_note_is_dropped(monkeypatch):
    asked: dict[str, Any] = {}

    async def answer(**kwargs: Any) -> PnLNarrative:
        asked.update(kwargs)
        return PnLNarrative(summary="Kârlı bir dönem.", actions=[ActionItem(action="Takip edin.")],
                            benchmark_note="Sektör medyanı ~%35-40.")

    monkeypatch.setattr(llm_structured, "_structured", answer)
    monkeypatch.setattr(llm_structured, "_is_placeholder_key", lambda key: False)
    narrative = await get_pnl_narrative(PNL, SimpleNamespace(openai_api_key="k"))
    assert "medyan" not in asked["system_prompt"].casefold()
    assert "Sektörle ya da ortalamayla karşılaştırma yapma" in asked["system_prompt"]
    assert "sektör" not in str(PnLNarrative.model_json_schema()["properties"]["summary"]).casefold()
    assert narrative.benchmark_note is None
