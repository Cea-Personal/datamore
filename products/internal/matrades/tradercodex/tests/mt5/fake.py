"""Explicit synthetic broker responses, not observed prices, accounts or results."""

from collections import defaultdict, deque
from datetime import timedelta

from codex_trading.mt5.backend import READ_OPERATIONS
from codex_trading.mt5.schemas import Timeframe


def rates(start, count, duration=timedelta(minutes=1)):
    return [
        dict(
            time=int((start + duration * index).timestamp()),
            open=1.10,
            high=1.12,
            low=1.09,
            close=1.11,
            tick_volume=20,
            real_volume=0,
            spread=10,
        )
        for index in range(count)
    ]


def instrument(name, base, profit="USD"):
    return dict(
        name=name,
        currency_base=base,
        currency_profit=profit,
        trade_calc_mode=0 if base in {"EUR", "GBP"} else 1,
        custom=False,
        select=True,
        digits=5,
        point=0.00001,
        trade_contract_size=100000,
        trade_tick_size=0.00001,
        trade_tick_value=1.0,
        trade_tick_value_profit=1.0,
        trade_tick_value_loss=1.0,
        volume_min=0.01,
        volume_max=100.0,
        volume_step=0.01,
        trade_stops_level=20,
        trade_freeze_level=10,
        spread=10,
        spread_float=True,
        trade_mode=4,
        order_mode=127,
        filling_mode=3,
        expiration_mode=15,
    )


class FakeMT5:
    def __init__(self, now):
        self.now = now
        self.calls = []
        self.failures = defaultdict(deque)
        self.last_code = 1
        self.connected = True
        self.account = dict(
            login=101,
            server="SYNTHETIC_SERVER",
            company="SYNTHETIC_BROKER",
            trade_mode=0,
            currency="USD",
            balance=10000.0,
            equity=10010.0,
            margin_free=9010.0,
            margin=1000.0,
            margin_level=1001.0,
            leverage=100,
            trade_allowed=True,
            trade_expert=False,
        )
        self.symbols = [
            instrument("EURUSD.a", "EUR"),
            instrument("GOLD.a", "XAU"),
            instrument("BTCUSD.a", "BTC"),
            instrument("GBPUSD.a", "GBP"),
        ]
        self.tick = dict(
            time=int(now.timestamp()),
            time_msc=int(now.timestamp() * 1000),
            bid=1.1000,
            ask=1.1001,
            last=0.0,
            volume=0,
            volume_real=0.0,
            flags=6,
        )
        self.rate_rows = []
        self.tick_rows = []
        self.position_rows = []
        self.order_rows = []
        self.deal_rows = []
        self.hook = None

    def constant(self, name):
        return (
            -1 if name == "COPY_TICKS_ALL" else Timeframe(name.removeprefix("TIMEFRAME_")).sdk_value
        )

    def error_code(self):
        return self.last_code

    def call(self, operation, *args, **kwargs):
        assert operation in READ_OPERATIONS, f"Forbidden SDK operation: {operation}"
        self.calls.append((operation, args, kwargs))
        if self.failures[operation]:
            code = self.failures[operation].popleft()
            if code is not None:
                self.last_code = code
                return None
        self.last_code = 1
        if self.hook:
            self.hook(operation)
        if operation == "initialize":
            return True
        if operation == "shutdown":
            return None
        if operation == "terminal_info":
            return dict(connected=self.connected, build=6000)
        if operation == "account_info":
            return dict(self.account)
        if operation == "symbols_get":
            return self.symbols
        if operation == "symbol_info":
            return next((dict(item) for item in self.symbols if item["name"] == args[0]), None)
        if operation == "symbol_select":
            return True
        if operation == "symbol_info_tick":
            return dict(self.tick)
        if operation == "copy_rates_range":
            return self.rate_rows
        if operation == "copy_ticks_range":
            return self.tick_rows
        if operation == "positions_get":
            return self.position_rows
        if operation in ("orders_get", "history_orders_get"):
            return self.order_rows
        if operation == "history_deals_get":
            return self.deal_rows
        raise AssertionError(operation)
