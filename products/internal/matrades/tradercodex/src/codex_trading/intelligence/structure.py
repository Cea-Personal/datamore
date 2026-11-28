"""Confirmed pivots, close-based structure, inferred liquidity and explicit zone lifecycles."""

import hashlib
import json
from datetime import datetime, timedelta

import pandas as pd

from codex_trading.intelligence.models import (
    Direction,
    IntelligencePolicy,
    KeyLevel,
    StructureEvent,
    Swing,
)
from codex_trading.models import Symbol, as_utc
from codex_trading.mt5.schemas import Candle, Timeframe


def identifier(*parts: object) -> str:
    return hashlib.sha256(
        json.dumps(parts, default=str, separators=(",", ":")).encode()
    ).hexdigest()


def zone(
    symbol: Symbol,
    timeframe: Timeframe,
    kind: str,
    low: float,
    high: float,
    formed: datetime,
    confirmed: datetime,
    policy: IntelligencePolicy,
    sources: tuple[str, ...] = (),
) -> KeyLevel:
    return KeyLevel(
        level_id=identifier(symbol, timeframe, kind, low, high, formed, confirmed),
        symbol=symbol,
        timeframe=timeframe,
        level_type=kind,
        low=low,
        high=high,
        formed_at=formed,
        confirmed_at=confirmed,
        expires_at=confirmed + timeframe.duration * policy.level_lifetime_bars,
        invalidation_rule=(
            "Close below support/demand/bull gap or above resistance/supply/bear gap. "
            "Reference highs/lows expire only."
        ),
        expiration_rule=f"Expire after {policy.level_lifetime_bars} timeframe bars in elapsed time",
        source_ids=sources,
    )


def detect_structure(
    symbol: Symbol,
    timeframe: Timeframe,
    candles: tuple[Candle, ...],
    features: pd.DataFrame,
    as_of: datetime,
    policy: IntelligencePolicy,
    available_at: dict[datetime, datetime] | None = None,
) -> tuple[
    tuple[Swing, ...],
    tuple[StructureEvent, ...],
    tuple[KeyLevel, ...],
    Direction,
    dict[str, float | None],
]:
    swings: list[Swing] = []
    events: list[StructureEvent] = []
    levels: list[KeyLevel] = []
    last: dict[str, Swing] = {}
    broken: set[str] = set()
    swept: set[str] = set()
    trend = Direction.UNKNOWN
    prior_pair: tuple[str, str] | None = None
    n = len(candles)

    def event(kind: str, direction: Direction, level: str, price: float, stamp: datetime) -> None:
        events.append(
            StructureEvent(
                event_id=identifier(kind, direction, level, stamp),
                kind=kind,
                direction=direction,
                level_id=level,
                price=price,
                confirmed_at=stamp,
                bar_low=float(candle.low),
                bar_high=float(candle.high),
            )
        )

    for i, candle in enumerate(candles):
        confirmed = max(
            candle.end_time(timeframe), (available_at or {}).get(candle.time, candle.time)
        )
        p = i - policy.pivot_right
        if p >= policy.pivot_left:
            window = candles[p - policy.pivot_left : i + 1]
            for kind, field in (("HIGH", "high"), ("LOW", "low")):
                values = [float(getattr(item, field)) for item in window]
                price = float(getattr(candles[p], field))
                extreme = max(values) if kind == "HIGH" else min(values)
                if price == extreme and values.count(price) == 1:
                    previous = last.get(kind)
                    classification = "INITIAL"
                    if previous:
                        classification = (
                            ("HH" if price > previous.price else "LH")
                            if kind == "HIGH"
                            else ("HL" if price > previous.price else "LL")
                        )
                        if price == previous.price:
                            classification = "EQH" if kind == "HIGH" else "EQL"
                    pivot = Swing(
                        swing_id=identifier(symbol, timeframe, kind, candles[p].time),
                        kind=kind,
                        price=price,
                        formed_at=candles[p].time,
                        confirmed_at=confirmed,
                        classification=classification,
                    )
                    swings.append(pivot)
                    atr = float(features.atr.iloc[i]) if pd.notna(features.atr.iloc[i]) else 0
                    width = min(max(atr * policy.zone_atr, price * 1e-8), price * 0.5)
                    levels.append(
                        zone(
                            symbol,
                            timeframe,
                            "RESISTANCE" if kind == "HIGH" else "SUPPORT",
                            price - width,
                            price + width,
                            pivot.formed_at,
                            confirmed,
                            policy,
                            (pivot.swing_id,),
                        )
                    )
                    if previous and abs(price - previous.price) <= max(
                        atr * policy.equal_level_atr, price * 1e-8
                    ):
                        levels.append(
                            zone(
                                symbol,
                                timeframe,
                                "EQUAL_HIGHS_BUY_SIDE_INFERENCE"
                                if kind == "HIGH"
                                else "EQUAL_LOWS_SELL_SIDE_INFERENCE",
                                min(price, previous.price),
                                max(price, previous.price),
                                previous.formed_at,
                                confirmed,
                                policy,
                                (previous.swing_id, pivot.swing_id),
                            )
                        )
                    last[kind] = pivot
        if "HIGH" in last and "LOW" in last:
            pair = (last["HIGH"].classification, last["LOW"].classification)
            pair_ids = (last["HIGH"].swing_id, last["LOW"].swing_id)
            if pair_ids != prior_pair:
                if pair == ("HH", "HL"):
                    trend = Direction.BULLISH
                elif pair == ("LH", "LL"):
                    trend = Direction.BEARISH
                prior_pair = pair_ids
        for kind, direction in (("HIGH", Direction.BULLISH), ("LOW", Direction.BEARISH)):
            confirmed_pivot = last.get(kind)
            if confirmed_pivot is None:
                continue
            pivot = confirmed_pivot
            if not pivot or pivot.confirmed_at >= confirmed:
                continue
            close = float(candle.close)
            crossed = close > pivot.price if kind == "HIGH" else close < pivot.price
            wick = (
                float(candle.high) > pivot.price and close <= pivot.price
                if kind == "HIGH"
                else float(candle.low) < pivot.price and close >= pivot.price
            )
            if wick and pivot.swing_id not in swept and pivot.swing_id not in broken:
                event(
                    "LIQUIDITY_SWEEP",
                    Direction.BEARISH if kind == "HIGH" else Direction.BULLISH,
                    pivot.swing_id,
                    pivot.price,
                    confirmed,
                )
                event(
                    "LEVEL_RECLAIM",
                    Direction.BEARISH if kind == "HIGH" else Direction.BULLISH,
                    pivot.swing_id,
                    pivot.price,
                    confirmed,
                )
                swept.add(pivot.swing_id)
            if crossed and pivot.swing_id not in broken:
                opposite = trend != Direction.UNKNOWN and trend != direction
                event(
                    "CHoCH" if opposite else "BOS",
                    direction,
                    pivot.swing_id,
                    pivot.price,
                    confirmed,
                )
                event(
                    "STRUCTURAL_REVERSAL"
                    if opposite
                    else (
                        "TREND_ESTABLISHMENT"
                        if trend == Direction.UNKNOWN
                        else "TREND_CONTINUATION"
                    ),
                    direction,
                    pivot.swing_id,
                    pivot.price,
                    confirmed,
                )
                trend = direction
                broken.add(pivot.swing_id)
        # A failed breakout requires a previously confirmed close break, then a close back.
        for prior in [
            item
            for item in events
            if item.kind in {"BOS", "CHoCH"}
            and confirmed - timeframe.duration * 3 <= item.confirmed_at < confirmed
        ]:
            failed = (
                float(candle.close) < prior.price
                if prior.direction == Direction.BULLISH
                else float(candle.close) > prior.price
            )
            if failed and not any(
                e.kind == "FAILED_BREAKOUT" and e.level_id == prior.level_id for e in events
            ):
                event(
                    "FAILED_BREAKOUT",
                    Direction.BEARISH
                    if prior.direction == Direction.BULLISH
                    else Direction.BULLISH,
                    prior.level_id,
                    prior.price,
                    confirmed,
                )
        up = bool(features.displacement_up.iloc[i])
        down = bool(features.displacement_down.iloc[i])
        if up or down:
            direction = Direction.BULLISH if up else Direction.BEARISH
            event(
                "DISPLACEMENT",
                direction,
                identifier(symbol, timeframe, candle.time),
                float(candle.close),
                confirmed,
            )
            if i > 0:
                base = candles[i - 1]
                opposite_base = base.close < base.open if up else base.close > base.open
                if opposite_base:
                    levels.append(
                        zone(
                            symbol,
                            timeframe,
                            "DEMAND" if up else "SUPPLY",
                            float(base.low),
                            float(base.high),
                            base.time,
                            confirmed,
                            policy,
                        )
                    )
        if i >= 2:
            if candle.low > candles[i - 2].high and bool(features.displacement_up.iloc[i - 1]):
                levels.append(
                    zone(
                        symbol,
                        timeframe,
                        "BULLISH_IMBALANCE",
                        float(candles[i - 2].high),
                        float(candle.low),
                        candles[i - 2].time,
                        confirmed,
                        policy,
                    )
                )
            if candle.high < candles[i - 2].low and bool(features.displacement_down.iloc[i - 1]):
                levels.append(
                    zone(
                        symbol,
                        timeframe,
                        "BEARISH_IMBALANCE",
                        float(candle.high),
                        float(candles[i - 2].low),
                        candles[i - 2].time,
                        confirmed,
                        policy,
                    )
                )
    if n >= policy.range_bars:
        window = candles[-policy.range_bars :]
        confirmed = max(
            candles[-1].end_time(timeframe),
            (available_at or {}).get(candles[-1].time, candles[-1].time),
        )
        for kind, field in (("RANGE_UPPER", "high"), ("RANGE_LOWER", "low")):
            price = float(
                max(item.high for item in window)
                if field == "high"
                else min(item.low for item in window)
            )
            levels.append(
                zone(symbol, timeframe, kind, price, price, window[0].time, confirmed, policy)
            )
    revised = []
    for level in levels:
        status = "EXPIRED" if as_of >= level.expires_at else "ACTIVE"
        support = level.level_type in {
            "SUPPORT",
            "DEMAND",
            "BULLISH_IMBALANCE",
            "EQUAL_LOWS_SELL_SIDE_INFERENCE",
        }
        resistance = level.level_type in {
            "RESISTANCE",
            "SUPPLY",
            "BEARISH_IMBALANCE",
            "EQUAL_HIGHS_BUY_SIDE_INFERENCE",
        }
        for candle in candles:
            if (
                max(
                    candle.end_time(timeframe),
                    (available_at or {}).get(candle.time, candle.time),
                )
                <= level.confirmed_at
            ):
                continue
            if (support and float(candle.close) < level.low) or (
                resistance and float(candle.close) > level.high
            ):
                status = "INVALIDATED"
                break
        revised.append(level.model_copy(update={"status": status}))
    extra: dict[str, float | None] = {
        "bullish_divergence": 0,
        "bearish_divergence": 0,
        "support_trendline": None,
        "resistance_trendline": None,
    }
    for kind in ("LOW", "HIGH"):
        same = [item for item in swings if item.kind == kind]
        if len(same) < 2:
            continue
        a, b = same[-2:]
        ai = next(j for j, c in enumerate(candles) if c.time == a.formed_at)
        bi = next(j for j, c in enumerate(candles) if c.time == b.formed_at)
        ar, br = features.rsi.iloc[ai], features.rsi.iloc[bi]
        if pd.notna(ar) and pd.notna(br):
            if kind == "LOW":
                extra["bullish_divergence"] = float(b.price < a.price and br > ar)
            else:
                extra["bearish_divergence"] = float(b.price > a.price and br < ar)
        slope = (b.price - a.price) / (bi - ai)
        projected = b.price + slope * (n - 1 - bi)
        # A two-confirmed-pivot line is reported only if all later closes respect it.
        respected = all(
            float(candles[j].close) >= a.price + slope * (j - ai)
            if kind == "LOW"
            else float(candles[j].close) <= a.price + slope * (j - ai)
            for j in range(ai, n)
        )
        if respected and projected > 0:
            extra["support_trendline" if kind == "LOW" else "resistance_trendline"] = projected
    return tuple(swings), tuple(events), tuple(revised), trend, extra


def period_levels(
    symbol: Symbol,
    timeframe: Timeframe,
    candles: tuple[Candle, ...],
    as_of: datetime,
    policy: IntelligencePolicy,
    available_at: dict[datetime, datetime] | None = None,
    verified_coverage: tuple[datetime, datetime] | None = None,
) -> tuple[KeyLevel, ...]:
    from datetime import UTC
    from zoneinfo import ZoneInfo

    as_of = as_utc(as_of)
    output = []
    midnight = as_of.replace(hour=0, minute=0, second=0, microsecond=0)
    periods = [("PREVIOUS_DAY", midnight - timedelta(days=1), midnight)]
    week = midnight - timedelta(days=midnight.weekday())
    periods.append(("PREVIOUS_WEEK", week - timedelta(days=7), week))
    current_expiry: dict[str, datetime] = {}
    for session in policy.sessions:
        zone_info = ZoneInfo(session.timezone)
        local = as_of.astimezone(zone_info)
        local_day = local.replace(hour=0, minute=0, second=0, microsecond=0)
        opening = local_day + timedelta(hours=session.start_hour)
        closing = local_day + timedelta(hours=session.end_hour)
        if opening <= local < closing:
            current_end = opening + ((local - opening) // timeframe.duration) * timeframe.duration
            current_name = session.name + "_CURRENT_SESSION"
            periods.append((current_name, opening.astimezone(UTC), current_end.astimezone(UTC)))
            current_expiry[current_name] = closing.astimezone(UTC)
        if closing > local:
            opening -= timedelta(days=1)
            closing -= timedelta(days=1)
        periods.append(
            (session.name + "_SESSION", opening.astimezone(UTC), closing.astimezone(UTC))
        )
    for name, start, end in periods:
        selected = [c for c in candles if start <= c.time and c.end_time(timeframe) <= end]
        # No partial-session / missing-period extremes presented as completed levels.
        covered = (
            verified_coverage is not None
            and verified_coverage[0] <= start < end <= verified_coverage[1]
        )
        if not selected or (
            not covered
            and (
                selected[0].time != start
                or selected[-1].end_time(timeframe) != end
                or any(
                    a.end_time(timeframe) != b.time
                    for a, b in zip(selected, selected[1:], strict=False)
                )
            )
        ):
            continue
        for suffix, price in (
            ("HIGH", float(max(c.high for c in selected))),
            ("LOW", float(min(c.low for c in selected))),
        ):
            level = zone(
                symbol,
                timeframe,
                name + "_" + suffix,
                price,
                price,
                start,
                max(end, *[(available_at or {}).get(c.time, end) for c in selected]),
                policy,
            )
            if name in current_expiry:
                level = level.model_copy(
                    update={
                        "expires_at": current_expiry[name],
                        "expiration_rule": "Expire at the configured analytical session close",
                    }
                )
            output.append(level)
    return tuple(output)
