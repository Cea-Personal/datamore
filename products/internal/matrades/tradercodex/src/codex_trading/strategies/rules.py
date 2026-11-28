"""Six closed-M15 predicates. These describe patterns, not established profitability."""

import hashlib
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from codex_trading.intelligence.models import (
    REQUIRED_TIMEFRAMES,
    Direction,
    IntelligencePolicy,
    MarketOutlook,
    Regime,
)
from codex_trading.intelligence.structure import identifier
from codex_trading.models import as_utc
from codex_trading.mt5.schemas import Timeframe
from codex_trading.strategies.geometry import normalize_brackets
from codex_trading.strategies.models import Family, StrategySpec, TradeCandidate
from codex_trading.strategies.registry import specification_digest


def session_at(
    stamp: datetime, permitted: tuple[str, ...], policy: IntelligencePolicy
) -> str | None:
    for name in permitted:  # Explicit manifest order breaks overlapping-session ties.
        for session in policy.sessions:
            local = stamp.astimezone(ZoneInfo(session.timezone))
            if session.name == name and session.start_hour <= local.hour < session.end_hour:
                return name
    return None


def evaluate_setup(
    spec: StrategySpec,
    outlook: MarketOutlook,
    as_of: datetime,
    policy: IntelligencePolicy,
    *,
    research: bool = False,
    tick_size: Decimal | None = None,
) -> tuple[TradeCandidate | None, tuple[str, ...]]:
    """Consume timestamp-valid Stage 2 observations; no provider or broker calls."""
    spec = StrategySpec.model_validate(spec.model_dump())
    frame_types = [frame.timeframe for frame in outlook.frames]
    if len(set(frame_types)) != len(frame_types) or not set(REQUIRED_TIMEFRAMES) <= set(
        frame_types
    ):
        return None, ("missing_or_duplicate_timeframe",)
    outlook = MarketOutlook.model_validate(outlook.model_dump())
    as_of = as_utc(as_of)
    frames = {frame.timeframe: frame for frame in outlook.frames}
    reasons: list[str] = []
    if outlook.policy_sha256 != hashlib.sha256(policy.model_dump_json().encode()).hexdigest():
        reasons.append("intelligence_policy_mismatch")
    if len(frames) != len(outlook.frames) or any(tf not in frames for tf in REQUIRED_TIMEFRAMES):
        return None, ("missing_or_duplicate_timeframe",)
    if outlook.symbol not in spec.symbols or outlook.regime not in spec.regimes:
        reasons.append("unsupported_instrument_or_regime")
    if not outlook.as_of <= as_of < outlook.valid_until or (outlook.replay and not research):
        reasons.append("expired_future_or_replayed_context")
    if any(
        not f.ready or f.issues or f.valid_until <= as_of
        for f in frames.values()
        if f.timeframe in REQUIRED_TIMEFRAMES
    ):
        reasons.append("unavailable_frame")
    if not outlook.replay and any(
        f.source.received_at > outlook.as_of
        for f in frames.values()
        if f.timeframe in REQUIRED_TIMEFRAMES
    ):
        reasons.append("future_source_unavailable")
    fundamental = outlook.fundamentals
    if (
        not fundamental.ready
        or fundamental.missing_categories
        or fundamental.issues
        or fundamental.conflicting_fact_ids
        or fundamental.valid_until <= as_of
        or fundamental.event_risk != "NO_PROHIBITED_EVENT_IN_COVERED_WINDOW"
    ):
        reasons.append("fundamental_or_event_risk_unavailable")
    # Stage 2's generic continuation scenarios are not prerequisites for range strategies.
    permitted_reasons = {"no_confirmed_scenario_levels"}
    range_context = all(frames[tf].regime == Regime.RANGING for tf in (Timeframe.D1, Timeframe.H4))
    if range_context:
        permitted_reasons.add("higher_timeframes_unconfirmed_or_conflicting")
    if any(reason not in permitted_reasons for reason in outlook.no_trade_reasons):
        reasons.append("market_context_blocked")
    frame = frames[Timeframe.M15]
    stamp = frame.last_closed_at
    if stamp is None or not stamp <= outlook.as_of < stamp + Timeframe.M15.duration:
        reasons.append("missing_or_stale_confirmation")
    if reasons:
        return None, tuple(reasons)
    assert stamp is not None
    session = session_at(stamp, spec.sessions, policy)
    if session is None:
        return None, ("outside_permitted_session",)
    f = frame.features
    required = ("open", "high", "low", "close", "atr")
    if any(f.get(key) is None for key in required):
        return None, ("missing_price_or_atr",)
    o, h, low, close, atr = (float(f[key]) for key in required)  # type: ignore[arg-type]
    if not 0 < low <= min(o, close) <= max(o, close) <= h or atr <= 0:
        return None, ("invalid_price_or_atr",)
    p = spec.parameters
    candidates: list[TradeCandidate] = []
    for direction, sign, prefix in (
        (Direction.BULLISH, 1, "bullish"),
        (Direction.BEARISH, -1, "bearish"),
    ):
        trend_family = spec.family in {Family.TREND_PULLBACK, Family.BOS_RETEST, Family.BREAKOUT}
        higher = [frames[tf].direction for tf in (Timeframe.D1, Timeframe.H4)]
        if trend_family and (
            outlook.higher_timeframe_direction != direction or any(d != direction for d in higher)
        ):
            continue
        if not trend_family and not range_context and any(d != direction for d in higher):
            continue
        intermediate = frames[Timeframe.H1]
        if intermediate.direction not in {direction, Direction.UNKNOWN}:
            continue
        structural = [e for e in frame.events if e.kind in {"BOS", "CHoCH"}]
        if structural and max(structural, key=lambda e: e.confirmed_at).direction != direction:
            continue
        confirmation = f.get(prefix + "_rejection") == 1 or f.get(prefix + "_engulfing") == 1
        extreme = low if sign == 1 else h
        evidence: list[str] = []
        distance: float | None = None
        reference_level: float | None = None
        matched = False
        if spec.family == Family.TREND_PULLBACK:
            ema20, ema50, rsi = (f.get(key) for key in ("ema20", "ema50", "rsi"))
            if ema20 is not None and ema50 is not None and rsi is not None:
                matched = (
                    confirmation
                    and sign * (ema20 - ema50) > 0
                    and sign * (close - ema20) > 0
                    and (low <= ema20 <= close if sign == 1 else close <= ema20 <= h)
                    and (40 <= rsi <= 70 if sign == 1 else 30 <= rsi <= 60)
                )
                evidence.append(
                    "EMA20 pullback/close recovery, EMA20/50 alignment and directional candle"
                )
        elif spec.family == Family.LEVEL_REJECTION:
            kinds = (
                {"SUPPORT", "DEMAND", "RANGE_LOWER"}
                if sign == 1
                else {"RESISTANCE", "SUPPLY", "RANGE_UPPER"}
            )
            levels = sorted(
                (
                    level
                    for level in outlook.significant_levels
                    if level.symbol == outlook.symbol
                    and level.timeframe in {Timeframe.H1, Timeframe.H4, Timeframe.D1}
                    and level.level_type in kinds
                    and level.status == "ACTIVE"
                    and level.confirmed_at < stamp < level.expires_at
                ),
                key=lambda level: (abs(close - (level.low + level.high) / 2), level.level_id),
            )
            for level in levels:
                distance = abs(close - (level.low + level.high) / 2) / atr
                touched = low <= level.high and h >= level.low
                held = close > level.high if sign == 1 else close < level.low
                if confirmation and touched and held and distance <= p.max_level_distance_atr:
                    extreme = min(low, level.low) if sign == 1 else max(h, level.high)
                    evidence.append("Confirmed level rejection:" + level.level_id)
                    reference_level = (level.low + level.high) / 2
                    matched = True
                    break
        elif spec.family in {Family.SWEEP_SHIFT, Family.BOS_RETEST}:
            since = stamp - Timeframe.M15.duration * p.event_lookback_bars
            events = sorted(
                (
                    e
                    for e in frame.events
                    if since <= e.confirmed_at <= stamp and e.direction == direction
                ),
                key=lambda e: (e.confirmed_at, e.event_id),
            )
            breaks = [e for e in events if e.kind in {"BOS", "CHoCH"}]
            if spec.family == Family.SWEEP_SHIFT:
                pairs = [
                    (s, b)
                    for s in events
                    if s.kind == "LIQUIDITY_SWEEP"
                    for b in breaks
                    if s.confirmed_at < b.confirmed_at == stamp
                ]
                if pairs and sign * (close - o) > 0:
                    sweep, shift = pairs[-1]
                    if sweep.bar_low is None or sweep.bar_high is None:
                        continue
                    extreme = min(low, sweep.bar_low) if sign == 1 else max(h, sweep.bar_high)
                    reference_level = shift.price
                    distance = abs(close - reference_level) / atr
                    evidence.extend(
                        (
                            "Sweep:" + sweep.event_id,
                            "Subsequent close-confirmed shift:" + shift.event_id,
                        )
                    )
                    matched = True
            else:
                for event in reversed(breaks):
                    distance = abs(close - event.price) / atr
                    touched = low <= event.price <= h
                    if (
                        event.confirmed_at < stamp
                        and touched
                        and sign * (close - event.price) > 0
                        and confirmation
                        and distance <= p.max_level_distance_atr
                    ):
                        evidence.append(
                            "Prior close break and subsequent held retest:" + event.event_id
                        )
                        reference_level = event.price
                        matched = True
                        break
        elif spec.family == Family.BREAKOUT:
            relative = f.get("relative_volume")
            matched = (
                f.get("breakout_up" if sign == 1 else "breakout_down") == 1
                and f.get("displacement_up" if sign == 1 else "displacement_down") == 1
                and relative is not None
                and relative >= p.min_relative_volume
            )
            evidence.append("Prior-range close breakout with displacement and relative tick volume")
        elif spec.family == Family.MEAN_REVERSION:
            rsi, band = f.get("rsi"), f.get("bb_lower" if sign == 1 else "bb_upper")
            matched = (
                range_context
                and confirmation
                and rsi is not None
                and band is not None
                and (
                    rsi <= 30 and low < band < close
                    if sign == 1
                    else rsi >= 70 and close < band < h
                )
            )
            evidence.append(
                "D1/H4 range; RSI extreme and same-bar Bollinger re-entry with directional candle"
            )
        if not matched:
            continue
        if reference_level is None:
            levels = [
                level
                for level in outlook.significant_levels
                if level.symbol == outlook.symbol
                and level.status == "ACTIVE"
                and level.confirmed_at <= stamp < level.expires_at
            ]
            if levels:
                nearest = min(
                    levels,
                    key=lambda level: (abs(close - (level.low + level.high) / 2), level.level_id),
                )
                reference_level = (nearest.low + nearest.high) / 2
                distance = abs(close - reference_level) / atr
        entry_decimal = Decimal(str(close))
        stop_decimal = Decimal(str(extreme)) - sign * Decimal(str(p.stop_atr_buffer)) * Decimal(
            str(atr)
        )
        risk_decimal = sign * (entry_decimal - stop_decimal)
        stop, risk = float(stop_decimal), float(risk_decimal)
        target = float(entry_decimal + sign * risk_decimal * Decimal(str(p.target_r_multiple)))
        expiry = min(outlook.valid_until, stamp + Timeframe.M15.duration * p.expiry_bars)
        if risk <= 0 or stop <= 0 or target <= 0 or expiry <= as_of:
            continue
        digest = specification_digest(spec)
        candidates.append(
            TradeCandidate(
                signal_id=identifier(
                    outlook.symbol, spec.strategy_id, spec.version, digest, stamp, direction
                ),
                symbol=outlook.symbol,
                strategy_id=spec.strategy_id,
                strategy_version=spec.version,
                specification_sha256=digest,
                regime=outlook.regime,
                session=session,
                direction=direction,
                entry_trigger=spec.entry_trigger,
                order_type=spec.entry_order_type,
                entry=close,
                entry_low=max(close - p.entry_tolerance_atr * atr, close * 1e-8),
                entry_high=close + p.entry_tolerance_atr * atr,
                stop_loss=stop,
                targets=(target,),
                reward_risk=p.target_r_multiple,
                signal_at=stamp,
                expires_at=expiry,
                market_report_id=outlook.report_id,
                evidence=tuple(evidence),
                observation_hashes=tuple(
                    item.used_candles_sha256
                    for item in outlook.frames
                    if item.timeframe in REQUIRED_TIMEFRAMES
                ),
                historical_evidence=spec.validation_references,
                validation_status=spec.state,
                conditions={
                    "atr_fraction": atr / close,
                    "adx": f.get("adx"),
                    "relative_volume": f.get("relative_volume"),
                    "level_distance_atr": distance,
                    "reference_level_price": reference_level,
                },
                research_only=research,
            )
        )
    if len(candidates) != 1:
        return None, ("conflicting_family_patterns" if candidates else "setup_conditions_not_met",)
    candidate = candidates[0]
    return (normalize_brackets(candidate, tick_size) if tick_size is not None else candidate), ()
