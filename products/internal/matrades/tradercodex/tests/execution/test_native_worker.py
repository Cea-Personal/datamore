from decimal import Decimal
from types import SimpleNamespace

import pytest

from codex_trading.execution.models import ExecutionPolicy, OrderState
from codex_trading.execution.native import OfficialDemoTransport
from codex_trading.execution.worker import TradingWorker
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.timebase import BrokerTimeBasis


def native(case, mode=0):
    sdk = SimpleNamespace()
    account = dict(
        company="SYNTHETIC",
        login=123,
        server="SYNTHETIC",
        trade_mode=mode,
        margin_mode=2,
        trade_allowed=True,
        trade_expert=True,
    )
    identity = MT5ReadOnlyAdapter._broker_identity(account)
    transport = object.__new__(OfficialDemoTransport)
    transport.policy = ExecutionPolicy(
        mode="DEMO",
        demo_enabled=True,
        account_ref=identity.account_ref,
        server_ref=identity.server_ref,
    )
    sdk.account_info = lambda: account
    sdk.terminal_info = lambda: dict(connected=True, trade_allowed=True, tradeapi_disabled=False)
    transport._sdk = sdk
    transport._fence = lambda: None
    transport._clock = lambda: case["now"]
    transport.broker_time_basis = BrokerTimeBasis()
    for i, name in enumerate(
        [
            "ORDER_FILLING_FOK",
            "ORDER_FILLING_IOC",
            "ORDER_FILLING_RETURN",
            "TRADE_ACTION_DEAL",
            "TRADE_ACTION_SLTP",
            "TRADE_ACTION_REMOVE",
            "TRADE_ACTION_PENDING",
            "ORDER_TIME_GTC",
            "ORDER_TIME_SPECIFIED",
            "ORDER_TYPE_BUY",
            "ORDER_TYPE_SELL",
            "ORDER_TYPE_BUY_LIMIT",
            "ORDER_TYPE_BUY_STOP",
            "ORDER_TYPE_BUY_STOP_LIMIT",
        ]
    ):
        setattr(sdk, name, i)
    return transport, sdk, account


@pytest.mark.parametrize("mode", [1, 2, 99])
def test_native_rejects_non_demo_account(execution_case, mode):
    t, _, _ = native(execution_case, mode)
    with pytest.raises(PermissionError):
        t._guard()


@pytest.mark.parametrize(
    "code,status",
    [
        (10008, "ACCEPTED"),
        (10009, "FILLED"),
        (10010, "PARTIALLY_FILLED"),
        (10019, "REJECTED"),
        (10012, "UNKNOWN"),
        (10031, "UNKNOWN"),
    ],
)
def test_native_result_classification(execution_case, code, status):
    c = execution_case
    rec = c["executor"].submit(c["decision"])
    t, sdk, _ = native(c)
    sdk.order_send = lambda _: SimpleNamespace(
        retcode=code, order=1, deal=2, volume=0.01, price=101
    )
    assert t.send(rec.request).status == status


@pytest.mark.parametrize("kind", ["LIMIT", "STOP", "STOP_LIMIT"])
def test_pending_request_has_broker_expiry(execution_case, kind):
    c = execution_case
    rec = c["executor"].submit(c["decision"])
    t, sdk, _ = native(c)
    request = rec.request.model_copy(update={"order_type": kind, "stop_limit": Decimal(100)})
    payload = t._request(request)
    assert payload["action"] == sdk.TRADE_ACTION_PENDING
    assert payload["expiration"] == int(request.expires_at.timestamp())
    assert payload["type_filling"] == sdk.ORDER_FILLING_RETURN
    assert payload["sl"] > 0 and payload["tp"] > 0


def test_broker_local_pending_expiration_is_encoded_without_sending(execution_case):
    rec = execution_case["executor"].submit(execution_case["decision"])
    transport, sdk, _ = native(execution_case)
    transport.broker_time_basis = BrokerTimeBasis("Europe/Helsinki")
    request = rec.request.model_copy(update={"order_type": "LIMIT"})
    payload = transport._request(request)
    assert payload["expiration"] == int(request.expires_at.timestamp()) + 7200
    assert not hasattr(sdk, "order_send")


def test_native_closes_only_opposite_direction_and_never_widens(execution_case):
    c = execution_case
    rec = c["executor"].submit(c["decision"])
    t, sdk, _ = native(c)
    sdk.positions_get = lambda **_: (
        dict(
            symbol=rec.request.broker_symbol,
            magic=t.policy.magic,
            comment=rec.request.token,
            type=0,
            volume=float(rec.request.volume),
            sl=float(rec.request.stop),
            tp=float(rec.request.target),
        ),
    )
    wrong = rec.request.model_copy(update={"action": "CLOSE", "ticket": 1})
    with pytest.raises(ValueError):
        t._request(wrong)
    assert t._request(wrong.model_copy(update={"side": 1}))["type"] == sdk.ORDER_TYPE_SELL
    with pytest.raises(ValueError):
        t._request(
            rec.request.model_copy(
                update={"action": "STOP", "ticket": 1, "stop": rec.request.stop - 1}
            )
        )


def test_scanner_candle_close_debounce_and_three_instruments(execution_case):
    c = execution_case
    worker = object.__new__(TradingWorker)
    worker.config = SimpleNamespace(execution=c["executor"].policy)
    worker.state = c["execution_store"]
    worker.clock = lambda: c["now"]
    from codex_trading.operations.monitoring import OperationsStore

    worker.ops = OperationsStore(c["execution_store"].path.parent / "operations.sqlite3")
    worker.book = lambda: c["book"]
    worker.risk = c["risk_engine"]()
    worker.risk_store = c["store"]
    worker.risk_policy = c["risk_policy"]
    worker.adapter = c["executor"].adapter
    worker.config = SimpleNamespace(
        execution=c["executor"].policy,
        emergency_disable=c["execution_store"].path.parent / "EMERGENCY_DISABLE",
        inline_analysis=True,
        read_snapshot=None,
    )
    worker.owner = "unit-worker"
    worker.last_scan = None
    worker._manage = lambda: None
    seen = []
    worker.scan = lambda symbol, now: seen.append(symbol)
    worker.step()
    worker.step()
    assert len(seen) == 3 and len(set(seen)) == 3


def test_unknown_order_suspends_scanning(execution_case):
    c = execution_case
    rec = c["executor"].submit(c["decision"])
    c["execution_store"].save(rec.model_copy(update={"state": OrderState.UNKNOWN}))
    worker = object.__new__(TradingWorker)
    worker.config = SimpleNamespace(execution=c["executor"].policy)
    worker.state = c["execution_store"]
    worker.clock = lambda: c["now"]
    from codex_trading.operations.monitoring import OperationsStore

    worker.ops = OperationsStore(c["execution_store"].path.parent / "operations.sqlite3")
    worker.book = lambda: c["book"]
    worker.risk = c["risk_engine"]()
    worker.risk_store = c["store"]
    worker.risk_policy = c["risk_policy"]
    worker.adapter = c["executor"].adapter
    worker.config = SimpleNamespace(
        execution=c["executor"].policy,
        emergency_disable=c["execution_store"].path.parent / "EMERGENCY_DISABLE",
        inline_analysis=True,
        read_snapshot=None,
    )
    worker.owner = "unit-worker"
    worker._manage = lambda: None
    worker.scan = lambda *_: pytest.fail("unknown orders must block new scanning")
    worker.step()
    health = {item.component: item for item in worker.ops.observations(c["now"])}
    assert health["worker"].status == "DEGRADED"
    assert health["worker"].reason == "UNKNOWN_ORDER_MANAGEMENT_ONLY"
    assert health["scanner"].status == "BLOCKED"
    assert health["journal"].status == "OK"
    assert c["execution_store"].get(rec.signal_id).state == OrderState.UNKNOWN
