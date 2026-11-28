from typing import Protocol

from codex_trading.config import ProductionConfig
from codex_trading.models import MarketContext, SignalCandidate, StrategyDefinition


class Strategy(Protocol):
    @property
    def definition(self) -> StrategyDefinition: ...

    def evaluate(self, context: MarketContext) -> tuple[SignalCandidate, ...]: ...


class StrategyRegistry:
    """Read-only operator manifest. No promotion API and no research-output discovery."""

    def __init__(self, production: ProductionConfig) -> None:
        self._definitions = {
            (item.strategy_id, item.version): item for item in production.strategies
        }

    def get(self, strategy_id: str, version: str) -> StrategyDefinition | None:
        return self._definitions.get((strategy_id, version))

    def definitions(self) -> tuple[StrategyDefinition, ...]:
        return tuple(self._definitions.values())
