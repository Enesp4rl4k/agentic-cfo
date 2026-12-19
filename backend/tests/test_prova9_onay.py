"""Prova 9, bulgu 3: onay ekranı kasaya girmeyecek ileri tarihli dosya için "kasa buradan başlar" demez.

Saat testte 2026-11-25'e sabit (`tests/conftest.py`).
"""
from __future__ import annotations

from app.models.analysis_job import AnalysisJob, JobStatus
from app.services import held_analysis


def _job(closing_day: str | None) -> AnalysisJob:
    meta = {"closing_balance": {"date": closing_day, "balance_cents": 1_000_00}} if closing_day else {}
    return AnalysisJob(filename="g1.csv", file_path="/g1.csv", file_type="csv", org_id="o", status=JobStatus.AWAITING_REVIEW, result_metadata=meta)


def test_a_statement_dated_after_today_says_so_and_a_current_one_does_not():
    assert held_analysis.describe(_job("2026-12-30"))["balance_future_date"] == "2026-12-30"
    assert held_analysis.describe(_job("2026-11-25"))["balance_future_date"] is None  # today's own statement is today's cash
    assert held_analysis.describe(_job("2026-11-20"))["balance_future_date"] is None
    assert held_analysis.describe(_job(None))["balance_future_date"] is None
