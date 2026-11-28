"""Only native mutation boundary. LIVE accounts fail an independent SDK identity check."""

import importlib
import platform
import sys
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from types import ModuleType
from typing import Any, Protocol

from codex_trading.execution.models import BrokerResult, ExecutionPolicy, OrderRequest
from codex_trading.models import ExecutionMode
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.quality import record
from codex_trading.mt5.retcodes import DEFINITE_REJECTION_CODES
from codex_trading.mt5.timebase import BrokerTimeBasis


class DemoTransport(Protocol):
    def check(self, request: OrderRequest) -> bool: ...
    def send(self, request: OrderRequest) -> BrokerResult: ...


class OfficialDemoTransport:
    _sdk: ModuleType
    _fence: Callable[[], None]
    _clock: Callable[[], datetime]
    broker_time_basis: BrokerTimeBasis

    def __init__(
        self,
        policy: ExecutionPolicy,
        fence: Callable[[], None],
        clock: Callable[[], datetime],
        *,
        broker_time_basis: BrokerTimeBasis | None = None,
    ) -> None:
        self.policy = ExecutionPolicy.model_validate_json(policy.model_dump_json())
        if (
            self.policy.mode != ExecutionMode.DEMO
            or sys.platform != "win32"
            or platform.machine().upper() != "AMD64"
        ):
            raise ValueError("Windows demo execution only")
        self._sdk = importlib.import_module("MetaTrader5")
        self._fence, self._clock = fence, clock
        self.broker_time_basis = broker_time_basis or BrokerTimeBasis()

    def _guard(self) -> None:
        self._fence()
        terminal, account = record(self._sdk.terminal_info()), record(self._sdk.account_info())
        identity = MT5ReadOnlyAdapter._broker_identity(account)
        if (
            account.get("trade_mode") != 0  # official ACCOUNT_TRADE_MODE_DEMO
            or account.get("margin_mode") not in (0, 2)
            or not account.get("trade_allowed")
            or not account.get("trade_expert")
            or not terminal.get("connected")
            or not terminal.get("trade_allowed")
            or terminal.get("tradeapi_disabled", True)
            or identity.account_ref != self.policy.account_ref
            or identity.server_ref != self.policy.server_ref
        ):
            raise PermissionError("demo terminal/account verification failed")

    def _request(self, r: OrderRequest) -> dict[str, Any]:
        self._guard()
        if r.action == "ENTRY" and self._clock() >= r.expires_at:
            raise ValueError("expired order")
        sdk = self._sdk
        result: dict[str, Any] = {
            "symbol": r.broker_symbol,
            "magic": self.policy.magic,
            "comment": r.intent_token or r.token,
            "deviation": r.deviation_points,
            "type_filling": getattr(sdk, "ORDER_FILLING_" + r.filling),
        }
        if r.action == "CANCEL":
            if not r.ticket:
                raise ValueError("cancellation needs ticket")
            result.update(action=sdk.TRADE_ACTION_REMOVE, order=r.ticket)
        elif r.action == "STOP":
            if not r.ticket:
                raise ValueError("stop modification needs ticket")
            result.update(
                action=sdk.TRADE_ACTION_SLTP,
                position=r.ticket,
                sl=float(r.stop),
                tp=float(r.target),
            )
        else:
            name = "BUY" if r.side == 0 else "SELL"
            if r.action == "ENTRY" and r.order_type != "MARKET":
                name += "_" + r.order_type
                result.update(
                    action=sdk.TRADE_ACTION_PENDING,
                    type_time=sdk.ORDER_TIME_SPECIFIED,
                    expiration=int(self.broker_time_basis.encode(r.expires_at).timestamp()),
                    type_filling=sdk.ORDER_FILLING_RETURN,
                )
                if r.order_type == "STOP_LIMIT":
                    if r.stop_limit is None:
                        raise ValueError("stop-limit price unavailable")
                    result["stoplimit"] = float(r.stop_limit)
            else:
                result.update(action=sdk.TRADE_ACTION_DEAL, type_time=sdk.ORDER_TIME_GTC)
            result.update(
                type=getattr(sdk, "ORDER_TYPE_" + name),
                volume=float(r.volume),
                price=float(r.price),
            )
            if r.action == "ENTRY":
                result.update(sl=float(r.stop), tp=float(r.target))
            elif r.action == "CLOSE" and r.ticket:
                result["position"] = r.ticket
            else:
                raise ValueError("close requires position ticket")
        if r.action != "ENTRY":
            # Broker ownership check also covers netting positions modified outside this worker.
            rows = (
                self._sdk.orders_get(ticket=r.ticket)
                if r.action == "CANCEL"
                else self._sdk.positions_get(ticket=r.ticket)
            )
            if rows is None or len(rows) != 1:
                raise ValueError("managed broker ticket unavailable")
            item = record(rows[0])
            if (
                item.get("symbol") != r.broker_symbol
                or item.get("magic") != self.policy.magic
                or item.get("comment") != r.token
            ):
                raise PermissionError("position/order ownership not established")
            if r.action == "STOP":
                if r.side != int(item["type"]) or Decimal(str(item.get("tp", 0))) != r.target:
                    raise ValueError("protective position direction or target changed")
                old = Decimal(str(item.get("sl", 0)))
                if old <= 0 or (r.side == 0 and r.stop < old) or (r.side == 1 and r.stop > old):
                    raise ValueError("stop widening forbidden")
            if r.action == "CLOSE" and (
                r.volume > Decimal(str(item["volume"])) or r.side != 1 - int(item["type"])
            ):
                raise ValueError("close exceeds position or has incorrect direction")
        return result

    def check(self, request: OrderRequest) -> bool:
        result = self._sdk.order_check(self._request(request))
        return result is not None and int(result.retcode) == 0

    def send(self, request: OrderRequest) -> BrokerResult:
        # Exactly one submission. Exceptions/timeouts are UNKNOWN to the caller.
        result = self._sdk.order_send(self._request(request))
        if result is None:
            return BrokerResult(status="UNKNOWN")
        code = int(result.retcode)
        status = {10008: "ACCEPTED", 10009: "FILLED", 10010: "PARTIALLY_FILLED"}.get(code)
        if status is None:
            status = "REJECTED" if code in DEFINITE_REJECTION_CODES else "UNKNOWN"
        return BrokerResult.model_validate(
            {
                "status": status,
                "order_ticket": int(result.order) or None,
                "deal_ticket": int(result.deal) or None,
                "volume": str(result.volume),
                "price": str(result.price),
                "code": code,
            }
        )
