from typing import Protocol

from codex_trading.models import AnalysisSnapshot, MarketContext


class RegimeClassifier(Protocol):
    def classify(self, context: MarketContext) -> AnalysisSnapshot | None: ...
