"""Synthetic correctness fixtures only; no observed prices, events or performance."""

from datetime import timedelta

import numpy as np
import pytest

from codex_trading.intelligence.fundamental import FOCUS
from codex_trading.intelligence.models import (
    REQUIRED_TIMEFRAMES,
    BarSeries,
    FeedStatus,
    FundamentalBundle,
    IntelligencePolicy,
)
from codex_trading.models import Provenance, Symbol
from codex_trading.mt5.schemas import Candle, Completeness, Timeframe


def series_from_prices(prices, now, timeframe=Timeframe.H1, symbol=Symbol.EURUSD):
    start = now - timeframe.duration * len(prices)
    candles = tuple(
        Candle(
            time=start + timeframe.duration * i,
            open=str(price - 0.1),
            high=str(price + 0.5),
            low=str(price - 0.5),
            close=str(price),
            tick_volume=100 + i % 10,
            real_volume=None,
            spread_points=10,
        )
        for i, price in enumerate(prices)
    )
    source = Provenance(
        provider="SYNTHETIC_TEST_ONLY",
        dataset_id="synthetic",
        record_id="synthetic",
        observed_at=now,
        received_at=now,
        sha256="a" * 64,
    )
    return BarSeries(
        symbol=symbol,
        timeframe=timeframe,
        candles=candles,
        source=source,
        completeness=Completeness.COMPLETE,
    )


@pytest.fixture
def intelligence_policy():
    return IntelligencePolicy()


@pytest.fixture
def intelligence_series(now):
    prices = [100 + i * 0.2 + np.sin(i * 0.5) * 0.4 for i in range(240)]
    return series_from_prices(prices, now)


@pytest.fixture
def all_frames(now):
    prices = [100 + i * 0.2 + np.sin(i * 0.5) * 0.4 for i in range(240)]
    return tuple(series_from_prices(prices, now, tf) for tf in REQUIRED_TIMEFRAMES)


@pytest.fixture
def covered_fundamentals(now):
    return FundamentalBundle(
        feeds=tuple(
            FeedStatus(
                provider="SYNTHETIC_TEST_ONLY",
                symbols=(symbol,),
                categories=FOCUS[symbol],
                checked_at=now - timedelta(minutes=1),
                valid_until=now + timedelta(hours=1),
                coverage_start=now - timedelta(days=1),
                coverage_end=now + timedelta(days=2),
                available=True,
                reference="SYNTHETIC_EMPTY_COVERAGE_TEST_ONLY",
            )
            for symbol in Symbol
        )
    )
