"""Synthetic contract checks, never strategy performance evidence."""

import pytest

from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.models import Symbol
from codex_trading.mt5.schemas import Completeness, Timeframe

from .conftest import series_from_prices


def test_absent_or_incomplete_optional_m5_does_not_change_required_decision(
    all_frames, covered_fundamentals, now
):
    engine = MarketIntelligenceEngine()
    baseline = engine.analyze(Symbol.EURUSD, all_frames, now, covered_fundamentals)
    optional = series_from_prices([100 + i * 0.2 for i in range(30)], now, Timeframe.M5)
    optional = optional.model_copy(
        update={"completeness": Completeness.INCOMPLETE, "quality_issues": ("optional_gap",)}
    )
    result = engine.analyze(Symbol.EURUSD, (*all_frames, optional), now, covered_fundamentals)
    assert baseline.no_trade_reasons == result.no_trade_reasons
    assert baseline.ready == result.ready
    assert baseline.significant_levels == result.significant_levels
    assert baseline.liquidity_zones == result.liquidity_zones
    assert baseline.valid_until == result.valid_until
    assert result.frames[-1].timeframe == Timeframe.M5
    assert not result.frames[-1].ready
    assert "optional_gap" in result.frames[-1].issues


@pytest.mark.parametrize("missing", [Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15])
def test_missing_core_frame_still_blocks(all_frames, covered_fundamentals, now, missing):
    report = MarketIntelligenceEngine().analyze(
        Symbol.EURUSD,
        tuple(f for f in all_frames if f.timeframe != missing),
        now,
        covered_fundamentals,
    )
    assert not report.ready
    assert "missing_timeframe_" + missing.value in report.no_trade_reasons


def test_healthy_optional_levels_are_not_entry_evidence(all_frames, covered_fundamentals, now):
    engine = MarketIntelligenceEngine()
    optional = series_from_prices([100 + i * .2 for i in range(250)], now, Timeframe.M5)
    baseline = engine.analyze(Symbol.EURUSD, all_frames, now, covered_fundamentals)
    result = engine.analyze(Symbol.EURUSD, (*all_frames, optional), now, covered_fundamentals)
    assert result.frames[-1].ready
    assert result.frames[-1].levels
    assert result.significant_levels == baseline.significant_levels
    assert result.liquidity_zones == baseline.liquidity_zones
    assert all(level.timeframe != Timeframe.M5 for level in result.significant_levels)
