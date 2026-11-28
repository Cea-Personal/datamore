from datetime import datetime, timedelta
from decimal import Decimal
from typing import Protocol

from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.schemas import Order, Position
from codex_trading.portfolio.models import BrokerBook


class BrokerCalculator(Protocol):
    def calculate_profit(
        self, side: int, broker_symbol: str, volume: Decimal, entry: Decimal, exit: Decimal
    ) -> Decimal: ...

    def calculate_margin(
        self, side: int, broker_symbol: str, volume: Decimal, entry: Decimal
    ) -> Decimal: ...


def collect_book(
    adapter: MT5ReadOnlyAdapter, now: datetime, history_start: datetime | None = None
) -> BrokerBook:
    """Double-read detects changes; MT5 has no atomic portfolio snapshot API."""
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now.weekday())
    if history_start is not None:
        start = min(start, history_start)
    first = adapter.account()
    positions = adapter.positions()
    orders = adapter.pending_orders()
    deals = adapter.historical_deals(start, now)
    health = adapter.health()
    last = adapter.account()
    again_positions = adapter.positions()
    again_orders = adapter.pending_orders()

    def stable(items: tuple[Position | Order, ...]) -> str:
        # Exclude collection timestamps, retain price/profit and broker update times.
        return str([p.model_dump(exclude={"observed_at"}) for p in items])

    complete = (
        first.identity == last.identity
        and first.balance == last.balance
        and first.currency == last.currency
        and stable(positions) == stable(again_positions)
        and stable(orders) == stable(again_orders)
    )
    return BrokerBook(
        account=last,
        health=health,
        positions=again_positions,
        orders=again_orders,
        deals=deals,
        history_start=start,
        observed_at=now,
        complete=complete,
    )
