from typing import Protocol

import pandas as pd

from codex_trading.models import AnalysisSnapshot


class MarketStructureAnalyzer(Protocol):
    """Liquidity/structure classifications require explicit, testable definitions."""

    def analyze(self, bars: pd.DataFrame) -> AnalysisSnapshot | None: ...
