from typing import Protocol
from uuid import UUID

from codex_trading.models import TradeDecision


class TradingJournal(Protocol):
    def append(self, decision: TradeDecision) -> TradeDecision: ...

    def find_signal(self, signal_id: UUID) -> TradeDecision | None: ...
