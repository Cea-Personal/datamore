"""Causal indicators and explicit candle/participation patterns; no confidence voting."""

import math

import pandas as pd
from ta.momentum import RSIIndicator
from ta.trend import MACD, ADXIndicator, EMAIndicator
from ta.volatility import AverageTrueRange, BollingerBands

from codex_trading.intelligence.models import IntelligencePolicy
from codex_trading.mt5.schemas import Candle


def feature_history(candles: tuple[Candle, ...], policy: IntelligencePolicy) -> pd.DataFrame:
    frame = pd.DataFrame(
        [
            {
                "open": float(c.open),
                "high": float(c.high),
                "low": float(c.low),
                "close": float(c.close),
                "tick_volume": c.tick_volume,
            }
            for c in candles
        ]
    )
    if frame.empty:
        return frame
    close, high, low = frame.close, frame.high, frame.low
    for window in (20, 50, 200):
        frame[f"ema{window}"] = EMAIndicator(close, window).ema_indicator()
    frame["rsi"] = RSIIndicator(close, 14).rsi()
    macd = MACD(close)
    frame["macd"], frame["macd_signal"] = macd.macd(), macd.macd_signal()
    frame["macd_hist"] = macd.macd_diff()
    frame["atr"] = (
        AverageTrueRange(high, low, close, 14).average_true_range()
        if len(frame) >= 14
        else float("nan")
    )
    frame["adx"] = ADXIndicator(high, low, close, 14).adx() if len(frame) >= 28 else float("nan")
    bands = BollingerBands(close, 20, 2)
    frame["bb_upper"], frame["bb_lower"] = bands.bollinger_hband(), bands.bollinger_lband()
    frame["bb_middle"] = bands.bollinger_mavg()
    frame["bb_width"] = (frame.bb_upper - frame.bb_lower) / close
    frame["volatility_ratio"] = (
        frame.bb_width / frame.bb_width.shift(1).rolling(50, min_periods=50).median()
    )
    frame["relative_volume"] = frame.tick_volume / frame.tick_volume.shift(1).rolling(
        20
    ).mean().replace(0, float("nan"))
    body = (close - frame.open).abs()
    span = (high - low).replace(0, float("nan"))
    upper = high - frame[["open", "close"]].max(axis=1)
    lower = frame[["open", "close"]].min(axis=1) - low
    frame["bullish_rejection"] = (
        (lower >= 2 * body) & (lower / span >= 0.5) & (close > low + span * 0.6)
    ).astype(float)
    frame["bearish_rejection"] = (
        (upper >= 2 * body) & (upper / span >= 0.5) & (close < high - span * 0.6)
    ).astype(float)
    frame["bullish_engulfing"] = (
        (close > frame.open)
        & (close.shift(1) < frame.open.shift(1))
        & (frame.open <= close.shift(1))
        & (close >= frame.open.shift(1))
    ).astype(float)
    frame["bearish_engulfing"] = (
        (close < frame.open)
        & (close.shift(1) > frame.open.shift(1))
        & (frame.open >= close.shift(1))
        & (close <= frame.open.shift(1))
    ).astype(float)
    upper_range = high.shift(1).rolling(policy.range_bars).max()
    lower_range = low.shift(1).rolling(policy.range_bars).min()
    frame["range_upper"], frame["range_lower"] = upper_range, lower_range
    frame["breakout_up"], frame["breakout_down"] = (
        (close > upper_range).astype(float),
        (close < lower_range).astype(float),
    )
    frame["consolidation"] = ((upper_range - lower_range) <= frame.atr * 4).astype(float)
    frame["bullish_retest"] = (
        (close.shift(1) > upper_range.shift(1))
        & (low <= upper_range.shift(1))
        & (close > upper_range.shift(1))
    ).astype(float)
    frame["bearish_retest"] = (
        (close.shift(1) < lower_range.shift(1))
        & (high >= lower_range.shift(1))
        & (close < lower_range.shift(1))
    ).astype(float)
    frame["displacement_up"] = (
        (close - frame.open >= frame.atr.shift(1) * policy.displacement_atr)
        & (body / span >= policy.body_fraction)
    ).astype(float)
    frame["displacement_down"] = (
        (frame.open - close >= frame.atr.shift(1) * policy.displacement_atr)
        & (body / span >= policy.body_fraction)
    ).astype(float)
    # Broker real-volume provenance must be verified; this is a bar typical-price proxy.
    frame["real_volume_vwap_proxy"] = float("nan")
    if policy.real_volume_verified:
        weights = pd.Series(
            [float(c.real_volume) if c.real_volume is not None else float("nan") for c in candles]
        )
        dates = pd.Series([c.time.date() for c in candles])
        if weights.notna().all() and (weights > 0).all():
            typical = (high + low + close) / 3
            frame["real_volume_vwap_proxy"] = (typical * weights).groupby(
                dates
            ).cumsum() / weights.groupby(dates).cumsum()
    return frame


def latest_features(frame: pd.DataFrame) -> dict[str, float | None]:
    if frame.empty:
        return {}
    return {
        str(key): float(value) if math.isfinite(float(value)) else None
        for key, value in frame.iloc[-1].items()
    }
