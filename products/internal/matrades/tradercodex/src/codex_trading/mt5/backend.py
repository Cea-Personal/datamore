"""Single allowlisted boundary to the untyped native SDK; no trading methods exposed."""

import importlib
import platform
import sys
from types import ModuleType
from typing import Any, Protocol

from codex_trading.mt5.errors import ErrorKind, MT5Error

READ_OPERATIONS = frozenset(
    {
        "initialize",
        "shutdown",
        "terminal_info",
        "account_info",
        "symbols_get",
        "symbol_info",
        "symbol_info_tick",
        "symbol_select",
        "copy_rates_range",
        "copy_ticks_range",
        "positions_get",
        "orders_get",
        "history_orders_get",
        "history_deals_get",
        "order_calc_profit",
        "order_calc_margin",
    }
)


class ReadOnlyBackend(Protocol):
    def call(self, operation: str, *args: Any, **kwargs: Any) -> Any: ...

    def error_code(self) -> int: ...

    def constant(self, name: str) -> int: ...


class OfficialMT5Backend:
    __sdk: ModuleType

    def __init__(self) -> None:
        if sys.platform != "win32" or platform.machine().upper() != "AMD64":
            raise MT5Error(ErrorKind.UNSUPPORTED)
        try:
            self.__sdk = importlib.import_module("MetaTrader5")
        except ImportError:
            raise MT5Error(ErrorKind.UNSUPPORTED) from None

    def call(self, operation: str, *args: Any, **kwargs: Any) -> Any:
        if operation not in READ_OPERATIONS:
            raise MT5Error(ErrorKind.UNSUPPORTED)
        return getattr(self.__sdk, operation)(*args, **kwargs)

    def error_code(self) -> int:
        return int(self.__sdk.last_error()[0])

    def constant(self, name: str) -> int:
        names = {
            "COPY_TICKS_ALL",
            *(
                f"TIMEFRAME_{value}"
                for value in (
                    "M1",
                    "M5",
                    "M15",
                    "M30",
                    "H1",
                    "H4",
                    "D1",
                    "W1",
                )
            ),
        }
        if name not in names:
            raise MT5Error(ErrorKind.UNSUPPORTED)
        return int(getattr(self.__sdk, name))
