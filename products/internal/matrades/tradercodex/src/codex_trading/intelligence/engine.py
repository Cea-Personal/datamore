"""Closed-candle multi-timeframe intelligence with explicit unavailable states."""

import hashlib
from datetime import datetime

from codex_trading.intelligence.fundamental import analyze_fundamentals
from codex_trading.intelligence.models import (
    REQUIRED_TIMEFRAMES,
    BarSeries,
    Direction,
    FrameAnalysis,
    FundamentalBundle,
    IntelligencePolicy,
    MarketOutlook,
    Regime,
    Scenario,
    duration_validity,
)
from codex_trading.intelligence.structure import detect_structure, identifier, period_levels
from codex_trading.intelligence.technical import feature_history, latest_features
from codex_trading.models import Symbol, as_utc
from codex_trading.mt5.schemas import Candle, Completeness, Timeframe


def closed_candles(
    series: BarSeries, as_of: datetime, *, replay: bool = False
) -> tuple[Candle, ...]:
    series = BarSeries.model_validate(series.model_dump())
    as_of = as_utc(as_of)
    if not replay and series.source.received_at > as_of:
        raise ValueError(
            "dataset was not available at analysis time; explicit historical replay required"
        )
    return tuple(
        c
        for index, c in enumerate(series.candles)
        if c.end_time(series.timeframe) <= as_of
        and (not series.available_at or series.available_at[index] <= as_of)
    )


def classify(
    features: dict[str, float | None], policy: IntelligencePolicy
) -> tuple[Regime, Direction, str]:
    adx, fast, slow, price = (features.get(key) for key in ("adx", "ema50", "ema200", "close"))
    ratio = features.get("volatility_ratio")
    if any(value is None for value in (adx, fast, slow, price, ratio)):
        return Regime.UNKNOWN, Direction.UNKNOWN, "UNKNOWN"
    assert (
        adx is not None
        and fast is not None
        and slow is not None
        and price is not None
        and ratio is not None
    )
    direction = (
        Direction.BULLISH
        if fast > slow and price > fast
        else (Direction.BEARISH if fast < slow and price < fast else Direction.UNKNOWN)
    )
    if ratio >= policy.expansion_ratio:
        return Regime.EXPANSION, direction, "EXPANSION"
    if ratio <= policy.compression_ratio:
        return Regime.COMPRESSION, direction, "COMPRESSION"
    if adx >= policy.adx_trend and direction != Direction.UNKNOWN:
        return (
            (Regime.BULLISH if direction == Direction.BULLISH else Regime.BEARISH),
            direction,
            "NORMAL",
        )
    if adx <= policy.adx_range:
        return Regime.RANGING, Direction.UNKNOWN, "NORMAL"
    return Regime.UNKNOWN, direction, "NORMAL"


def analyze_frame(
    series: BarSeries, as_of: datetime, policy: IntelligencePolicy, *, replay: bool = False
) -> FrameAnalysis:
    as_of = as_utc(as_of)
    candles = closed_candles(series, as_of, replay=replay)
    issues = []
    if series.completeness != Completeness.COMPLETE:
        issues.append("history_completeness_not_established")
        issues.extend(series.quality_issues)
    if series.available_at and any(
        candle.end_time(series.timeframe) <= as_of < available
        for candle, available in zip(series.candles, series.available_at, strict=True)
    ):
        issues.append("closed_candle_not_yet_available")
    if not candles:
        issues.append("no_closed_candles")
    last_closed = candles[-1].end_time(series.timeframe) if candles else None
    if (
        last_closed is not None
        and as_of - last_closed > series.timeframe.duration * policy.max_age_bars
    ):
        issues.append("stale_closed_candles")
    frame = feature_history(candles, policy)
    features = latest_features(frame)
    if len(candles) < 200 or any(
        features.get(key) is None for key in ("ema200", "atr", "adx", "rsi", "macd_hist")
    ):
        issues.append("indicator_warmup_incomplete")
    regime, direction, volatility = classify(features, policy)
    if regime == Regime.UNKNOWN:
        issues.append("regime_uncertain")
    availability = {
        c.time: stamp for c, stamp in zip(series.candles, series.available_at, strict=False)
    }
    swings, events, levels, structure_direction, extra = detect_structure(
        series.symbol, series.timeframe, candles, frame, as_of, policy, availability
    )
    features.update(extra)
    features["structure_bullish"] = float(structure_direction == Direction.BULLISH)
    features["structure_bearish"] = float(structure_direction == Direction.BEARISH)
    coverage = (
        (series.coverage_start, series.coverage_end)
        if (
            series.completeness == Completeness.COMPLETE
            and series.coverage_start is not None
            and series.coverage_end is not None
        )
        else None
    )
    levels += period_levels(
        series.symbol, series.timeframe, candles, as_of, policy, availability, coverage
    )
    used = "[" + ",".join(c.model_dump_json() for c in candles) + "]"
    return FrameAnalysis(
        symbol=series.symbol,
        timeframe=series.timeframe,
        as_of=as_of,
        last_closed_at=last_closed,
        valid_until=duration_validity(as_of, policy),
        ready=not issues,
        direction=direction,
        regime=regime,
        volatility=volatility,
        features=features,
        swings=swings,
        events=events,
        levels=levels,
        issues=tuple(issues),
        used_candles_sha256=hashlib.sha256(used.encode()).hexdigest(),
        source=series.source,
    )


class MarketIntelligenceEngine:
    def __init__(self, policy: IntelligencePolicy | None = None) -> None:
        self.policy = policy or IntelligencePolicy()

    def analyze(
        self,
        symbol: Symbol,
        series: tuple[BarSeries, ...],
        as_of: datetime,
        fundamentals: FundamentalBundle | None = None,
        *,
        replay: bool = False,
    ) -> MarketOutlook:
        as_of = as_utc(as_of)
        if len({item.timeframe for item in series}) != len(series) or any(
            item.symbol != symbol for item in series
        ):
            raise ValueError("one series per timeframe, all for the requested instrument")
        frames = tuple(
            analyze_frame(item, as_of, self.policy, replay=replay)
            for item in sorted(series, key=lambda item: item.timeframe.duration, reverse=True)
        )
        by_frame = {frame.timeframe: frame for frame in frames}
        reasons = [
            "missing_timeframe_" + timeframe.value
            for timeframe in REQUIRED_TIMEFRAMES
            if timeframe not in by_frame
        ]
        reasons.extend(
            f"{f.timeframe.value}:{issue}"
            for f in frames
            if f.timeframe in REQUIRED_TIMEFRAMES
            for issue in f.issues
        )
        fundamental = analyze_fundamentals(symbol, as_of, self.policy, fundamentals)
        if not fundamental.ready:
            reasons.append("fundamental_sources_missing_unconfirmed_or_conflicting")
        if fundamental.event_risk != "NO_PROHIBITED_EVENT_IN_COVERED_WINDOW":
            reasons.append("event_risk_" + fundamental.event_risk.lower())
        higher = [by_frame[tf].direction for tf in (Timeframe.D1, Timeframe.H4) if tf in by_frame]
        higher_direction = (
            higher[0] if len(higher) == 2 and higher[0] == higher[1] else Direction.UNKNOWN
        )
        if higher_direction == Direction.UNKNOWN:
            reasons.append("higher_timeframes_unconfirmed_or_conflicting")
        primary = by_frame.get(Timeframe.H4)
        regime = primary.regime if primary is not None else Regime.UNKNOWN
        active = [
            level
            for f in frames
            if f.timeframe in REQUIRED_TIMEFRAMES
            for level in f.levels
            if level.status == "ACTIVE" and level.confirmed_at <= as_of < level.expires_at
        ]
        intermediate = by_frame.get(Timeframe.H1)
        reference = intermediate.features.get("close") if intermediate else None
        active.sort(
            key=lambda item: (
                abs((item.low + item.high) / 2 - reference) if reference is not None else 0,
                item.level_id,
            )
        )
        significant = tuple(active[:24])
        liquidity = tuple(
            level
            for level in active
            if any(word in level.level_type for word in ("EQUAL_", "IMBALANCE"))
        )[:24]
        valid_until = min(
            duration_validity(as_of, self.policy),
            fundamental.valid_until,
            *[f.valid_until for f in frames if f.timeframe in REQUIRED_TIMEFRAMES],
        )
        scenarios = []
        for direction, kind in (
            (Direction.BULLISH, "RANGE_UPPER"),
            (Direction.BEARISH, "RANGE_LOWER"),
        ):
            boundary = next(
                (
                    level
                    for level in active
                    if level.timeframe == Timeframe.H1 and level.level_type == kind
                ),
                None,
            )
            if boundary:
                relation = "above" if direction == Direction.BULLISH else "below"
                scenarios.append(
                    Scenario(
                        direction=direction,
                        thesis=(
                            f"Conditional {direction.value.lower()} response at H1 "
                            f"{kind.lower()} {boundary.low:.10g}–{boundary.high:.10g}"
                        ),
                        confirmation=(
                            f"A subsequent closed M15 candle must close {relation} the zone",
                            "D1/H4 direction and H1 structure must agree",
                            "Fresh quotes, known broker session, covered event calendar "
                            "and separately validated strategy are required",
                        ),
                        invalidation=(
                            "Closed M15 candle returns through the opposite edge",
                            "Higher-timeframe structure conflicts, source expires "
                            "or prohibited event window begins",
                        ),
                        expires_at=valid_until,
                        level_ids=(boundary.level_id,),
                    )
                )
        if not scenarios:
            reasons.append("no_confirmed_scenario_levels")
        policy_hash = hashlib.sha256(self.policy.model_dump_json().encode()).hexdigest()
        return MarketOutlook(
            report_id=identifier(
                symbol,
                as_of,
                policy_hash,
                [f.model_dump(mode="json") for f in frames],
                fundamental.model_dump(mode="json"),
                replay,
            ),
            symbol=symbol,
            as_of=as_of,
            valid_until=valid_until,
            replay=replay,
            policy_sha256=policy_hash,
            frames=frames,
            fundamentals=fundamental,
            regime=regime,
            higher_timeframe_direction=higher_direction,
            significant_levels=significant,
            liquidity_zones=liquidity,
            scenarios=tuple(scenarios),
            no_trade_reasons=tuple(reasons),
            ready=not reasons,
            assumptions=(
                "D1/H4/H1/M15 are required. M5 is supplementary and cannot supply entry levels.",
                "Analytical sessions are research definitions, not broker permissions.",
                "Correlated indicators are not independent evidence of profitability.",
                "Liquidity/supply/demand/imbalance are price inferences, not verified orders.",
                "Replay assumes bar-close availability unless recorded timestamps are supplied; "
                "news retains actual receipt times.",
            ),
        )
