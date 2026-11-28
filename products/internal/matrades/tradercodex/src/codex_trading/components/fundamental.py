from datetime import datetime
from typing import Protocol

from codex_trading.models import AnalysisSnapshot, Symbol


class FundamentalAnalyzer(Protocol):
    """Unavailable calendar/news data yields None, never an invented neutral reading."""

    def analyze(self, symbol: Symbol, as_of: datetime) -> AnalysisSnapshot | None: ...
