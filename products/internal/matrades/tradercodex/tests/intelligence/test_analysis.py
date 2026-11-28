from datetime import UTC, datetime, timedelta
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from codex_trading.intelligence.engine import (
    MarketIntelligenceEngine,
    analyze_frame,
    classify,
    closed_candles,
)
from codex_trading.intelligence.models import (
    REQUIRED_TIMEFRAMES,
    Direction,
    IntelligencePolicy,
    Regime,
)
from codex_trading.intelligence.report import chart_svg, markdown, write_report
from codex_trading.intelligence.structure import period_levels
from codex_trading.intelligence.technical import feature_history
from codex_trading.models import Symbol
from codex_trading.mt5.schemas import Completeness, Timeframe

from .conftest import series_from_prices


@pytest.mark.parametrize("timeframe", list(Timeframe))
@pytest.mark.parametrize("symbol", list(Symbol))
def test_indicators_all_instruments_and_timeframes(now, timeframe, symbol, intelligence_policy):
    data = series_from_prices([100 + i * 0.2 for i in range(230)], now, timeframe, symbol)
    result = analyze_frame(data, now, intelligence_policy)
    for key in (
        "ema20",
        "ema50",
        "ema200",
        "rsi",
        "macd",
        "macd_signal",
        "atr",
        "bb_upper",
        "bb_lower",
        "adx",
        "relative_volume",
    ):
        assert result.features[key] is not None
    assert result.features["real_volume_vwap_proxy"] is None
    assert result.as_of == now


def test_closed_candle_replay_cannot_see_future(intelligence_series, intelligence_policy, now):
    cutoff = now - Timeframe.H1.duration * 5
    original = analyze_frame(intelligence_series, cutoff, intelligence_policy, replay=True)
    changed = list(intelligence_series.candles)
    changed[-1] = changed[-1].model_copy(
        update={"high": Decimal("99999"), "close": Decimal("99998")}
    )
    with_future = intelligence_series.model_copy(update={"candles": tuple(changed)})
    later = analyze_frame(with_future, cutoff, intelligence_policy, replay=True)
    assert original == later
    assert original.last_closed_at == cutoff
    assert all(s.confirmed_at <= cutoff for s in original.swings)
    assert all(e.confirmed_at <= cutoff for e in original.events)


def test_forming_bar_and_late_availability(intelligence_series, now):
    cutoff = now - timedelta(minutes=30)
    closed = closed_candles(intelligence_series, cutoff, replay=True)
    assert len(closed) == len(intelligence_series.candles) - 1
    availability = tuple(
        c.time + Timeframe.H1.duration + timedelta(minutes=10) for c in intelligence_series.candles
    )
    delayed = intelligence_series.model_copy(update={"available_at": availability})
    assert len(closed_candles(delayed, now, replay=True)) == len(closed)
    with pytest.raises(ValueError):
        closed_candles(intelligence_series, cutoff)


def test_swing_confirmation_not_backdated(now):
    policy = IntelligencePolicy(pivot_left=1, pivot_right=1)
    data = series_from_prices([10, 12, 11, 13, 12, 14, 13], now)
    result = analyze_frame(data, now, policy)
    highs = [s for s in result.swings if s.kind == "HIGH"]
    assert [s.classification for s in highs] == ["INITIAL", "HH", "HH"]
    assert highs[0].formed_at == data.candles[1].time
    assert highs[0].confirmed_at == data.candles[2].time + Timeframe.H1.duration
    early = analyze_frame(data, highs[0].confirmed_at - timedelta(seconds=1), policy, replay=True)
    assert not any(s.swing_id == highs[0].swing_id for s in early.swings)


def test_bos_choch_and_failed_breakout(now):
    policy = IntelligencePolicy(pivot_left=1, pivot_right=1)
    data = series_from_prices([10, 12, 10.5, 13, 11.5, 14, 12.5, 10.5, 13], now)
    result = analyze_frame(data, now, policy)
    assert any(e.kind == "BOS" and e.direction == Direction.BULLISH for e in result.events)
    assert any(e.kind == "CHoCH" and e.direction == Direction.BEARISH for e in result.events)
    assert any(e.kind == "FAILED_BREAKOUT" for e in result.events)
    assert all(e.confirmed_at <= now for e in result.events)


def test_liquidity_equal_highs_sweep_and_reclaim(now):
    policy = IntelligencePolicy(pivot_left=1, pivot_right=1)
    data = series_from_prices([10, 12, 11, 12, 11, 12], now)
    last = data.candles[-1].model_copy(
        update={"high": Decimal("13"), "close": Decimal("12"), "open": Decimal("11.9")}
    )
    data = data.model_copy(update={"candles": (*data.candles[:-1], last)})
    result = analyze_frame(data, now, policy)
    assert any("EQUAL_HIGHS" in level.level_type for level in result.levels)
    assert any(
        e.kind == "LIQUIDITY_SWEEP" and e.direction == Direction.BEARISH for e in result.events
    )
    assert any(e.kind == "LEVEL_RECLAIM" for e in result.events)
    assert any(s.classification == "EQH" for s in result.swings)


def test_displacement_supply_demand_imbalance(now):
    prices = [100.0] * 30 + [99.9, 105, 106, 105]
    data = series_from_prices(prices, now)
    prior = data.candles[30].model_copy(update={"open": Decimal("100.1")})
    thrust = data.candles[31].model_copy(
        update={"open": Decimal("100"), "low": Decimal("99.9"), "high": Decimal("105.1")}
    )
    data = data.model_copy(
        update={"candles": (*data.candles[:30], prior, thrust, *data.candles[32:])}
    )
    result = analyze_frame(data, now, IntelligencePolicy())
    assert any(e.kind == "DISPLACEMENT" for e in result.events)
    assert any(level.level_type == "DEMAND" for level in result.levels)
    assert any(level.level_type == "BULLISH_IMBALANCE" for level in result.levels)


@pytest.mark.parametrize(
    "features,expected",
    [
        (
            {"adx": 30, "ema50": 110, "ema200": 100, "close": 115, "volatility_ratio": 1},
            Regime.BULLISH,
        ),
        (
            {"adx": 30, "ema50": 90, "ema200": 100, "close": 85, "volatility_ratio": 1},
            Regime.BEARISH,
        ),
        (
            {"adx": 10, "ema50": 100, "ema200": 100, "close": 100, "volatility_ratio": 1},
            Regime.RANGING,
        ),
        (
            {"adx": 10, "ema50": 100, "ema200": 100, "close": 100, "volatility_ratio": 0.5},
            Regime.COMPRESSION,
        ),
        (
            {"adx": 30, "ema50": 110, "ema200": 100, "close": 115, "volatility_ratio": 2},
            Regime.EXPANSION,
        ),
        (
            {"adx": 23, "ema50": 100, "ema200": 100, "close": 100, "volatility_ratio": 1},
            Regime.UNKNOWN,
        ),
        ({}, Regime.UNKNOWN),
    ],
)
def test_reproducible_regimes(features, expected):
    assert classify(features, IntelligencePolicy())[0] == expected


def test_regime_configuration_changes_boundary():
    f = {"adx": 23.0, "ema50": 110.0, "ema200": 100.0, "close": 115.0, "volatility_ratio": 1.0}
    assert classify(f, IntelligencePolicy(adx_trend=22))[0] == Regime.BULLISH
    assert classify(f, IntelligencePolicy())[0] == Regime.UNKNOWN


def test_period_and_session_levels_complete_only():
    end = datetime(2026, 1, 6, tzinfo=UTC)
    data = series_from_prices([100 + i * 0.1 for i in range(24)], end)
    levels = period_levels(data.symbol, data.timeframe, data.candles, end, IntelligencePolicy())
    high = next(level for level in levels if level.level_type == "PREVIOUS_DAY_HIGH")
    assert high.high == float(data.candles[-1].high)
    assert high.confirmed_at == end
    assert any(level.level_type == "LONDON_SESSION_HIGH" for level in levels)
    missing = period_levels(
        data.symbol, data.timeframe, data.candles[1:], end, IntelligencePolicy()
    )
    assert not any(level.level_type == "PREVIOUS_DAY_HIGH" for level in missing)


@pytest.mark.parametrize("day,utc_hour", [(2, 17), (9, 16)])
def test_new_york_session_dst(day, utc_hour):
    end = datetime(2026, 3, day, 23, tzinfo=UTC)
    data = series_from_prices([100 + i * 0.1 for i in range(48)], end)
    levels = period_levels(data.symbol, data.timeframe, data.candles, end, IntelligencePolicy())
    level = next(level for level in levels if level.level_type == "NEW_YORK_SESSION_HIGH")
    # Session ends at 17:00 New York: 22 UTC before DST, 21 UTC after DST.
    assert level.confirmed_at.hour == utc_hour + 5


def test_multi_timeframe_context_and_reports(all_frames, covered_fundamentals, now, tmp_path):
    engine = MarketIntelligenceEngine()
    report = engine.analyze(Symbol.EURUSD, all_frames, now, covered_fundamentals)
    assert len(report.frames) == len(REQUIRED_TIMEFRAMES)
    assert report.higher_timeframe_direction == Direction.BULLISH
    assert report.ready and not report.no_trade_reasons
    assert all(not s.executable for s in report.scenarios)
    assert report == engine.analyze(Symbol.EURUSD, all_frames, now, covered_fundamentals)
    directory = write_report(report, all_frames, tmp_path)
    assert write_report(report, all_frames, tmp_path) == directory
    assert "Sourced facts" in markdown(report)
    assert len(list(directory.glob("*.svg"))) == len(all_frames)
    ElementTree.fromstring(chart_svg(all_frames[0], report))
    assert '"report_id"' in (directory / "outlook.json").read_text()


def test_missing_and_conflicting_timeframes_fail_closed(all_frames, covered_fundamentals, now):
    engine = MarketIntelligenceEngine()
    missing = engine.analyze(Symbol.EURUSD, all_frames[:-1], now, covered_fundamentals)
    assert not missing.ready and "missing_timeframe_M15" in missing.no_trade_reasons
    bearish = series_from_prices([200 - i * 0.2 for i in range(240)], now, Timeframe.D1)
    conflict = engine.analyze(Symbol.EURUSD, (bearish, *all_frames[1:]), now, covered_fundamentals)
    assert conflict.higher_timeframe_direction == Direction.UNKNOWN
    assert not conflict.ready
    with pytest.raises(ValueError):
        engine.analyze(Symbol.EURUSD, (all_frames[0], all_frames[0]), now)


def test_missing_news_never_means_no_risk(all_frames, now):
    report = MarketIntelligenceEngine().analyze(Symbol.EURUSD, all_frames, now)
    assert report.fundamentals.event_risk == "UNKNOWN"
    assert not report.ready and report.fundamentals.missing_categories


def test_stale_incomplete_and_warmup(intelligence_series, now):
    policy = IntelligencePolicy()
    assert (
        "stale_closed_candles"
        in analyze_frame(intelligence_series, now + timedelta(days=1), policy).issues
    )
    incomplete = intelligence_series.model_copy(update={"completeness": Completeness.UNKNOWN})
    assert not analyze_frame(incomplete, now, policy).ready
    short = intelligence_series.model_copy(update={"candles": intelligence_series.candles[-10:]})
    assert "indicator_warmup_incomplete" in analyze_frame(short, now, policy).issues


def test_volume_proxy_requires_real_volume_and_method(intelligence_series):
    assert (
        feature_history(intelligence_series.candles, IntelligencePolicy())
        .real_volume_vwap_proxy.isna()
        .all()
    )
    candles = tuple(c.model_copy(update={"real_volume": 20}) for c in intelligence_series.candles)
    result = feature_history(candles, IntelligencePolicy(real_volume_verified=True))
    assert result.real_volume_vwap_proxy.notna().all()


def test_historical_replay_prefixes_consistent(intelligence_series, now):
    engine = MarketIntelligenceEngine()
    for count in (30, 70, 201, 230):
        cutoff = intelligence_series.candles[count - 1].time + Timeframe.H1.duration
        full = engine.analyze(Symbol.EURUSD, (intelligence_series,), cutoff, replay=True)
        prefix = intelligence_series.model_copy(
            update={"candles": intelligence_series.candles[:count]}
        )
        truncated = engine.analyze(Symbol.EURUSD, (prefix,), cutoff, replay=True)
        assert full.frames == truncated.frames


def test_recorded_latency_moves_confirmation_forward(now):
    policy = IntelligencePolicy(pivot_left=1, pivot_right=1)
    data = series_from_prices([10, 12, 11, 13, 12], now)
    availability = tuple(
        c.time + data.timeframe.duration + timedelta(minutes=5) for c in data.candles
    )
    data = data.model_copy(update={"available_at": availability})
    result = analyze_frame(data, now + timedelta(minutes=5), policy)
    high = next(s for s in result.swings if s.kind == "HIGH")
    assert high.confirmed_at == availability[2]


def test_level_statuses_and_current_session(now):
    policy = IntelligencePolicy(pivot_left=1, pivot_right=1, level_lifetime_bars=2)
    data = series_from_prices([10, 12, 11, 13, 12, 10], now)
    result = analyze_frame(data, now, policy)
    assert any(level.status in {"INVALIDATED", "EXPIRED"} for level in result.levels)
    intraday = series_from_prices([100 + i * 0.1 for i in range(48)], now)
    levels = period_levels(intraday.symbol, intraday.timeframe, intraday.candles, now, policy)
    assert any(level.level_type == "LONDON_CURRENT_SESSION_HIGH" for level in levels)


def test_report_failure_does_not_publish_partial_directory(all_frames, now, tmp_path, monkeypatch):
    report = MarketIntelligenceEngine().analyze(Symbol.EURUSD, all_frames, now)

    def broken(*args, **kwargs):
        raise OSError("SYNTHETIC_WRITE_FAILURE")

    monkeypatch.setattr("codex_trading.intelligence.report.chart_svg", broken)
    with pytest.raises(OSError):
        write_report(report, all_frames, tmp_path)
    assert not list(tmp_path.rglob("outlook.json"))
    assert not list(tmp_path.rglob(".partial-*"))


def test_previous_week_with_verified_closed_weekend():
    end = datetime(2026, 1, 12, tzinfo=UTC)
    data = series_from_prices([100 + i * 0.1 for i in range(7 * 24)], end)
    weekday_bars = tuple(c for c in data.candles if c.time.weekday() < 5)
    policy = IntelligencePolicy()
    unknown = period_levels(data.symbol, data.timeframe, weekday_bars, end, policy)
    verified = period_levels(
        data.symbol,
        data.timeframe,
        weekday_bars,
        end,
        policy,
        verified_coverage=(end - timedelta(days=7), end),
    )
    assert not any(lv.level_type == "PREVIOUS_WEEK_HIGH" for lv in unknown)
    high = next(lv for lv in verified if lv.level_type == "PREVIOUS_WEEK_HIGH")
    assert high.high == float(max(c.high for c in weekday_bars))
