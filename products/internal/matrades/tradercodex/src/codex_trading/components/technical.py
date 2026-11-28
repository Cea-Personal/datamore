from __future__ import annotations

from typing import Protocol

import numpy as np
import pandas as pd
from ta.momentum import RSIIndicator
from ta.trend import SMAIndicator

from codex_trading.models import AnalysisSnapshot


class TechnicalAnalyzer(Protocol):
    def analyze(self, bars: pd.DataFrame) -> AnalysisSnapshot | None: ...


def indicators(close: pd.Series[float], window: int = 14) -> pd.DataFrame:
    """SMA and Wilder RSI using ta; warm-up remains NaN and cannot imply readiness."""
    if type(window) is not int or window < 2:
        raise ValueError("window must be an integer >= 2")
    if len(close) < window or not np.isfinite(close.to_numpy(dtype=float)).all():
        raise ValueError("sufficient finite close observations required")
    if (close <= 0).any():
        raise ValueError("close observations must be positive")
    if not close.index.is_unique or not close.index.is_monotonic_increasing:
        raise ValueError("observations must have a unique ascending index")
    return pd.DataFrame(
        {
            "sma": SMAIndicator(close, window=window, fillna=False).sma_indicator(),
            "rsi": RSIIndicator(close, window=window, fillna=False).rsi(),
        }
    )
