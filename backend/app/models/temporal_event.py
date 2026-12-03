"""`temporal_analysis_events`: the append-only analysis log, as migration 008 created it.

A model so that the erasure, the write guard and the personal-data registry see the table (they derive their table
list from `Base.metadata`; without one the rows of an erased organisation stayed, and the table holds narratives and
metrics). Columns, types, defaults and indexes are migration 008's, no schema change. `TemporalIntelligenceEngine`
still writes and reads it with SQL. `recorded_at` is a Unix timestamp (FLOAT): the readers sort and compare it as a
number, so the writer must give a number (`temporal_intelligence.AnalysisEvent.recorded_at`).
"""
from __future__ import annotations

from sqlalchemy import Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TemporalAnalysisEvent(Base):
    __tablename__ = "temporal_analysis_events"
    __table_args__ = (
        Index("ix_tae_org_agent", "org_id", "agent"),
        Index("ix_tae_org_recorded_at", "org_id", "recorded_at"),
        Index("ix_tae_period", "org_id", "agent", "period"),
    )

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent: Mapped[str] = mapped_column(String(50), nullable=False)
    period: Mapped[str] = mapped_column(String(20), nullable=False)
    period_type: Mapped[str] = mapped_column(String(20), nullable=False, server_default="monthly")
    metrics: Mapped[str] = mapped_column(Text, nullable=False)  # JSON text
    narrative: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, server_default="0.8")
    data_source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    recorded_at: Mapped[float] = mapped_column(Float, nullable=False)  # Unix timestamp
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
