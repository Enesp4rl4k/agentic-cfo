"""The recorded analyses of a company compared over time: what changed since the last period, and which way it goes.

The log itself (writing and reading `temporal_analysis_events`) is `temporal_intelligence`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.services.tech_risk import scale_of
from app.services.temporal_intelligence import AnalysisEvent, TemporalIntelligenceEngine

# How many recorded events one comparison reads: re-analyses of a period share it, so more than the periods asked for.
_HISTORY_EVENTS = 100


# ── Delta sonucu ──────────────────────────────────────────────────────────────

@dataclass
class MetricDelta:
    """Tek bir metrigin iki donem arasındaki degisimi."""
    metric:       str
    current:      float
    previous:     float
    abs_change:   float
    pct_change:   float | None   # yuzde degisim; None: the previous value was 0, there is no percentage of it
    direction:    str     # "up" | "down" | "stable"
    is_positive:  bool    # bu metrik icin yukselis iyi mi?


@dataclass
class DeltaAnalysis:
    """Iki analiz arasındaki tam delta raporu."""
    org_id:         str
    agent:          str
    current_period: str
    previous_period: str
    deltas:         list[MetricDelta]
    summary:        str
    regime_changed: bool   # ani ve buyuk degisim mi?
    flags:          list[str]   # dikkat gerektiren degisimler

    def to_dict(self) -> dict[str, Any]:
        return {
            "org_id":           self.org_id,
            "agent":            self.agent,
            "current_period":   self.current_period,
            "previous_period":  self.previous_period,
            "regime_changed":   self.regime_changed,
            "flags":            self.flags,
            "summary":          self.summary,
            "deltas": [
                {
                    "metric":      d.metric,
                    "current":     d.current,
                    "previous":    d.previous,
                    "abs_change":  round(d.abs_change, 4),
                    "pct_change":  None if d.pct_change is None else round(d.pct_change, 2),
                    "direction":   d.direction,
                    "is_positive": d.is_positive,
                }
                for d in self.deltas
            ],
        }


@dataclass
class TrendResult:
    """Bir metrigin zaman icindeki trendi."""
    metric:         str
    values:         list[float]
    periods:        list[str]
    trend:          str          # "rising" | "falling" | "stable" | "volatile"
    slope:          float        # dogrusal regresyon egimi
    r_squared:      float        # trend ne kadar guclu? (0-1)
    seasonal_pattern: bool | None = None   # None: not computed (it takes the same months of several years)


def _shape(period: str) -> str:
    """"2026-11" -> "0000-00", "2026-Q4" -> "0000-Q0": a month, a quarter and a week are not compared with each other."""
    return re.sub(r"\d", "0", period)


async def _by_period(
    engine: TemporalIntelligenceEngine, org_id: str, agent: str, like: str | None = None,
) -> list[AnalysisEvent]:
    """One event per period, oldest period first, all of the kind of `like` (default: of the last recorded one).

    The log is append-only: a period analysed again has several events, and the latest is the one that counts. Records
    can arrive out of order, so the period orders them."""
    events = sorted(await engine.get_history(org_id, agent, limit=_HISTORY_EVENTS), key=lambda e: e.recorded_at)
    if not events:
        return []
    shape = _shape(like or events[-1].period)
    latest = {e.period: e for e in events if _shape(e.period) == shape}
    return [latest[period] for period in sorted(latest)]


def _holder(engine: TemporalIntelligenceEngine, metrics: dict[str, Any], key: str) -> dict[str, Any] | None:
    """The dict `_extract_metric` reads `key` from: the scale is stated beside the figure."""
    if key in metrics:
        return metrics
    nested = (v for v in metrics.values() if isinstance(v, dict) and engine._extract_metric(v, key) is not None)
    return next((_holder(engine, v, key) for v in nested), None)


def _figure(engine: TemporalIntelligenceEngine, agent: str, metrics: dict[str, Any], metric: str) -> float | None:
    """A recorded figure that can be compared with another period's, or None.

    The technology score was written on two scales: one whose record does not state the CTO's is not comparable."""
    if agent == "cto" and metric == "overall_health_score" and scale_of(_holder(engine, metrics, metric)) is None:
        return None
    return engine._extract_metric(metrics, metric)


async def delta_from_history(
    engine: TemporalIntelligenceEngine, org_id: str, agent: str, current_metrics: dict[str, Any],
    current_period: str = "current",
) -> DeltaAnalysis | None:
    """The given metrics against the last recorded period before them; None when there is none.

    A metric missing on either side has no row: a missing figure is not a fall to 0."""
    if any(c.isdigit() for c in current_period):
        earlier = [e for e in await _by_period(engine, org_id, agent, current_period) if e.period < current_period]
    else:   # "current": no period was named, so every recorded one is before it
        earlier = await _by_period(engine, org_id, agent)
    if not earlier:
        return None
    previous = earlier[-1]

    deltas: list[MetricDelta] = []
    flags: list[str] = []
    for metric, is_positive in engine._get_metric_config(agent).items():
        now, before = _figure(engine, agent, current_metrics, metric), _figure(engine, agent, previous.metrics, metric)
        if now is None or before is None:
            continue
        change = now - before
        pct = change / abs(before) * 100 if before else None
        moved = change != 0 if pct is None else abs(pct) > 2
        direction = "stable" if not moved else "up" if change > 0 else "down"
        if pct is not None and abs(pct) > 15 and (change > 0) != is_positive:
            flags.append(f"{metric}: {pct:+.1f}%")
        deltas.append(MetricDelta(
            metric=metric, current=round(now, 4), previous=round(before, 4), abs_change=change, pct_change=pct,
            direction=direction, is_positive=is_positive,
        ))

    return DeltaAnalysis(
        org_id=org_id, agent=agent, current_period=current_period, previous_period=previous.period, deltas=deltas,
        summary="",   # no sentence is written here: the rows carry the figures
        regime_changed=sum(d.pct_change is not None and abs(d.pct_change) > 20 for d in deltas) >= 3,
        flags=flags,
    )


async def trends_from_history(
    engine: TemporalIntelligenceEngine, org_id: str, agent: str, window: int = 6, metrics: list[str] | None = None,
) -> list[TrendResult]:
    """A straight line through each metric over the last `window` recorded periods. Under three values there is no
    trend to state, and the metric is left out."""
    history = (await _by_period(engine, org_id, agent))[-window:]
    results: list[TrendResult] = []
    for metric in metrics or list(engine._get_metric_config(agent)):
        points = [(e.period, v) for e in history if (v := _figure(engine, agent, e.metrics, metric)) is not None]
        if len(points) < 3:
            continue
        values = [v for _, v in points]
        n = len(values)
        x_bar, y_bar = (n - 1) / 2, sum(values) / n
        slope = sum((x - x_bar) * (y - y_bar) for x, y in enumerate(values)) / sum((x - x_bar) ** 2 for x in range(n))
        total = sum((y - y_bar) ** 2 for y in values)
        left = sum((y - (y_bar + slope * (x - x_bar))) ** 2 for x, y in enumerate(values))
        r2 = 1 - left / total if total else 0.0

        if y_bar and (total / n) ** 0.5 / abs(y_bar) > 0.3 and r2 < 0.5:
            trend = "volatile"
        elif abs(slope) / max(abs(y_bar), 0.001) < 0.02:
            trend = "stable"
        else:
            trend = "rising" if slope > 0 else "falling"
        results.append(TrendResult(
            metric=metric, values=[round(v, 4) for v in values], periods=[p for p, _ in points], trend=trend,
            slope=round(slope, 6), r_squared=round(r2, 3),
        ))
    return results
