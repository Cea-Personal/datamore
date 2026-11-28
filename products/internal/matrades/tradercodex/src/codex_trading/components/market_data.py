from datetime import datetime
from typing import Protocol

from codex_trading.models import Model, Provenance, Quote, Symbol, Text


class DatasetReference(Model):
    dataset_id: Text
    source: Provenance


class MarketDataProvider(Protocol):
    def quote(self, symbol: Symbol) -> Quote | None: ...

    def bars(
        self,
        symbol: Symbol,
        start: datetime,
        end: datetime,
        timeframe: str,
    ) -> DatasetReference | None: ...
