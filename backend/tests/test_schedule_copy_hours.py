"""The hour the screens and docs promise for the morning jobs is the hour the scheduler really runs them.

The scheduler runs in UTC (`AsyncIOScheduler(timezone="UTC")`); Turkey is UTC+3 all year. Any visible sentence that
names a clock time next to the Monday bulletin or the morning digest must name the scheduler's hour, either as
UTC or as Istanbul time. Moving a job without moving the sentence (or the other way round) fails here.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app import scheduler
from app.services import schedule_runner

REPO = Path(__file__).resolve().parents[2]
ISTANBUL_OFFSET = 3  # Europe/Istanbul is UTC+3 with no daylight saving since 2016

# Files whose sentences a person reads: both language dictionaries and the operator runbook.
COPY_FILES = [
    REPO / "frontend/src/lib/i18n/messages/tr.ts",
    REPO / "frontend/src/lib/i18n/messages/en.ts",
    REPO / "docs/ops/runbooks/briefing-not-sent.md",
]
MONDAY_WORDS = re.compile(r"pazartesi|monday", re.IGNORECASE)
MORNING_WORDS = re.compile(r"sabah|morning|günlük özet|daily digest", re.IGNORECASE)
# "until 12:00" in the runbook is the end of a catch-up window, not a time a job is promised to run.
CLOCK = re.compile(r"(?<!until )(?<![\d.,])([01]?\d|2[0-3])[.:]([0-5]\d)(?![\d.,]\d)(\s*UTC)?")


def _cron_hour(job_id: str, field: str = "hour") -> int:
    job = scheduler.get_scheduler().get_job(job_id)
    assert job is not None, job_id
    fields = {f.name: str(f) for f in job.trigger.fields}
    return int(fields[field])


def _stated_times(words: re.Pattern[str]) -> list[tuple[Path, int, str, int, bool]]:
    """(file, line number, line, hour, is_utc) for every clock time on a line that names `words`."""
    found = []
    for path in COPY_FILES:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not words.search(line):
                continue
            for match in CLOCK.finditer(line):
                found.append((path, number, line.strip(), int(match.group(1)), bool(match.group(3))))
    return found


def test_monday_bulletin_runs_on_monday_at_the_documented_hour() -> None:
    job = scheduler.get_scheduler().get_job("weekly_summary")
    assert job is not None
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert fields["day_of_week"] == "mon"
    assert (_cron_hour("weekly_summary"), fields["minute"]) == (7, "0")
    # The catch-up window after a restart uses the same moment, not a second copy of the hour that could drift.
    monday_noon = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    assert schedule_runner.latest_weekly(monday_noon, 0, _cron_hour("weekly_summary")) == datetime(
        2026, 12, 21, 7, 0, tzinfo=UTC
    )
    spec = schedule_runner.SPECS[schedule_runner.MONDAY_BRIEFING]
    assert spec.due(monday_noon) == datetime(2026, 12, 21, _cron_hour("weekly_summary"), 0, tzinfo=UTC)


def test_morning_digest_and_morning_brief_share_the_hour() -> None:
    assert _cron_hour("morning_brief") == _cron_hour("weekly_summary")


@pytest.mark.parametrize("words", [MONDAY_WORDS, MORNING_WORDS], ids=["pazartesi", "sabah"])
def test_visible_hours_match_the_scheduler(words: re.Pattern[str]) -> None:
    utc_hour = _cron_hour("weekly_summary")
    istanbul_hour = (utc_hour + ISTANBUL_OFFSET) % 24
    stated = _stated_times(words)
    wrong = [
        f"{path.relative_to(REPO)}:{number}: {line}"
        for path, number, line, hour, is_utc in stated
        if hour != (utc_hour if is_utc else istanbul_hour)
    ]
    assert not wrong, (
        f"the scheduler runs at {utc_hour:02d}:00 UTC = {istanbul_hour:02d}.00 Istanbul; these sentences say otherwise:\n"
        + "\n".join(wrong)
    )


def test_the_check_sees_the_sentences_it_guards() -> None:
    """A regex that quietly matched nothing would let every future drift pass."""
    sentences = [line for *_, line, _h, _u in _stated_times(MORNING_WORDS)]
    assert any("Her sabah" in s for s in sentences)
    assert any("every morning" in s for s in sentences)
    assert len(_stated_times(MONDAY_WORDS)) >= 1
