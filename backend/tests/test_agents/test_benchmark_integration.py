"""
Integration tests for benchmark system.

Tests cover:
- TCMB API client
- Benchmark engine
- Gap analysis
- Caching layer
- Error handling
"""

import pytest

from app.services.benchmark import (
    BenchmarkEngine,
    TCMBClient,
    get_benchmark_engine,
    get_benchmark_engine_async,
)

# ═══════════════════════════════════════════════════════════════════════════
# TCMB Client Tests
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_tcmb_client_initialization():
    """Test TCMB client initialization."""
    client = TCMBClient(api_key="test-key")
    assert client.api_key == "test-key"
    await client.close()


@pytest.mark.asyncio
async def test_tcmb_client_no_api_key():
    """Test TCMB client graceful handling when no API key."""
    client = TCMBClient(api_key=None)
    series = await client.get_series("TP.DK.USD.A.YTL")
    assert series == []
    await client.close()


# ═══════════════════════════════════════════════════════════════════════════
# Benchmark Engine Tests
# ═══════════════════════════════════════════════════════════════════════════


def test_benchmark_engine_initialization():
    """Test benchmark engine initialization."""
    engine = BenchmarkEngine(tcmb_client=None, redis_client=None)
    assert engine is not None


def test_get_sector_benchmark_valid_metric():
    """Test getting benchmark for valid metric and sector."""
    engine = get_benchmark_engine()

    benchmark = engine.get_sector_benchmark("net_margin", "banking")

    assert benchmark["metric"] == "net_margin"
    assert benchmark["sector"] == "banking"
    assert "median" in benchmark
    assert "p25" in benchmark
    assert "p50" in benchmark
    assert "p75" in benchmark
    assert benchmark["p25"] <= benchmark["p50"] <= benchmark["p75"]


def test_get_sector_benchmark_default_sector():
    """Test default sector fallback."""
    engine = get_benchmark_engine()

    benchmark = engine.get_sector_benchmark("net_margin", "invalid_sector")

    assert benchmark["sector"] == "invalid_sector"
    # Should use default values
    assert benchmark["median"] is not None


def test_get_sector_benchmark_invalid_metric():
    """Test invalid metric returns error."""
    engine = get_benchmark_engine()

    result = engine.get_sector_benchmark("invalid_metric", "banking")

    assert "error" in result


def test_compare_to_benchmark_top_25():
    """Test comparison when company is in top 25."""
    engine = get_benchmark_engine()

    # Net margin: p75 for banking is around 0.12, so 0.13 should be top_25
    comparison = engine.compare_to_benchmark("net_margin", 0.13, "banking")

    assert comparison["company_value"] == 0.13
    assert comparison["percentile_position"] == "top_25"
    assert comparison["vs_median_pct"] > 0


def test_compare_to_benchmark_bottom_25():
    """Test comparison when company is in bottom 25."""
    engine = get_benchmark_engine()

    # Net margin: p25 for banking is around 0.05, so 0.03 should be bottom_25
    comparison = engine.compare_to_benchmark("net_margin", 0.03, "banking")

    assert comparison["company_value"] == 0.03
    assert comparison["percentile_position"] == "bottom_25"
    assert comparison["vs_median_pct"] < 0


def test_compare_to_benchmark_p50_p75():
    """Test comparison when company is between p50-p75."""
    engine = get_benchmark_engine()

    # Net margin for banking: p50=0.08, p75=0.12
    # So 0.10 should be p50_p75
    comparison = engine.compare_to_benchmark("net_margin", 0.10, "banking")

    assert comparison["percentile_position"] == "p50_p75"


def test_build_full_comparison():
    """Test building full comparison report."""
    engine = get_benchmark_engine()

    pnl = {
        "revenue": 1_000_000,
        "gross_margin": 0.40,
        "net_margin": 0.08,
        "ebitda_margin": 0.12,
        "total_opex": 250_000,
    }

    comparison = engine.build_full_comparison(pnl, sector="banking")

    assert comparison["sector"] == "banking"
    assert "metrics" in comparison
    assert "gross_margin" in comparison["metrics"]
    assert "net_margin" in comparison["metrics"]
    assert "ebitda_margin" in comparison["metrics"]
    assert "overall_score" in comparison
    assert "overall_label" in comparison


def test_calculate_gap_analysis():
    """Test gap analysis calculation."""
    engine = get_benchmark_engine()

    gap = engine.calculate_gap_analysis(
        company_value=0.08,
        benchmark_median=0.12,
        metric_name="Net Margin",
        sector="banking",
    )

    assert gap["company_value"] == 0.08
    assert gap["benchmark_median"] == 0.12
    assert gap["gap_absolute"] == -0.04
    assert gap["gap_percentage"] == -33.3
    assert gap["direction"] == "behind"
    assert gap["severity"] in ("high", "critical")
    assert "gap_interpretation" in gap


def test_calculate_gap_analysis_ahead():
    """Test gap analysis when ahead of benchmark."""
    engine = get_benchmark_engine()

    gap = engine.calculate_gap_analysis(
        company_value=0.15,
        benchmark_median=0.12,
        metric_name="Net Margin",
        sector="banking",
    )

    assert gap["direction"] == "ahead"
    assert gap["severity"] == "good"


# ═══════════════════════════════════════════════════════════════════════════
# Sector Coverage Tests
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.parametrize("sector", [
    "retail", "manufacturing", "technology", "construction",
    "services", "food_beverage", "logistics", "banking",
    "insurance", "leasing", "default"
])
def test_all_sectors_supported(sector):
    """Test all sectors are supported."""
    engine = get_benchmark_engine()

    benchmark = engine.get_sector_benchmark("net_margin", sector)

    assert benchmark["sector"] == sector
    assert "median" in benchmark


@pytest.mark.parametrize("metric", [
    "gross_margin", "net_margin", "ebitda_margin", "opex_to_revenue",
    "revenue_growth_yoy", "roa", "roe", "debt_to_equity", "current_ratio",
    "headcount_growth_yoy", "revenue_per_headcount", "cac_payback_months",
    "ltv_to_cac_ratio"
])
def test_all_metrics_supported(metric):
    """Test all metrics are supported."""
    engine = get_benchmark_engine()

    benchmark = engine.get_sector_benchmark(metric, "default")

    assert benchmark["metric"] == metric
    assert "median" in benchmark


# ═══════════════════════════════════════════════════════════════════════════
# Edge Cases & Error Handling
# ═══════════════════════════════════════════════════════════════════════════


def test_gap_analysis_zero_median():
    """Test gap analysis with zero median returns error."""
    engine = get_benchmark_engine()

    gap = engine.calculate_gap_analysis(0.5, 0.0, "Test", "default")

    assert "error" in gap


# ═══════════════════════════════════════════════════════════════════════════
# Caching Tests
# ═══════════════════════════════════════════════════════════════════════════


def test_cache_key_generation():
    """Test cache key generation."""
    engine = get_benchmark_engine()

    key = engine._cache_key("net_margin", "banking")

    assert key == "benchmark:net_margin:banking"


@pytest.mark.asyncio
async def test_get_redis_client_not_available():
    """Test graceful handling when Redis not available."""
    engine = BenchmarkEngine(tcmb_client=None, redis_client=None)

    # Should work without Redis
    result = await engine._get_cached("benchmark:net_margin:banking")

    assert result is None


# ═══════════════════════════════════════════════════════════════════════════
# Module Singleton Tests
# ═══════════════════════════════════════════════════════════════════════════


def test_get_benchmark_engine_singleton():
    """Test benchmark engine is singleton."""
    engine1 = get_benchmark_engine()
    engine2 = get_benchmark_engine()

    assert engine1 is engine2


@pytest.mark.asyncio
async def test_get_benchmark_engine_async_singleton():
    """Test async benchmark engine is singleton."""
    engine1 = await get_benchmark_engine_async()
    engine2 = await get_benchmark_engine_async()

    assert engine1 is engine2
