import importlib
import io
import platform
import sys
from datetime import timedelta
from types import ModuleType

import pytest

from codex_trading.config import MT5Settings
from codex_trading.logging import configure_logging
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.backend import OfficialMT5Backend
from codex_trading.mt5.errors import ErrorKind, MT5Error, classify
from codex_trading.mt5.policy import ReadOnlyPolicy
from codex_trading.mt5.schemas import AccountTradeMode, Availability

from .fake import instrument


def test_connection_identity_and_health(adapter, fake):
    health = adapter.health()
    assert health.identity_verified and health.broker_connected
    assert health.terminal_build == 6000
    assert adapter.identity.login.get_secret_value() == "101"
    assert "SYNTHETIC_SERVER" not in adapter.identity.model_dump_json()
    assert "login" not in adapter.identity.model_dump_json()
    initialization = next(call for call in fake.calls if call[0] == "initialize")
    assert initialization[2] == {"timeout": 10000}


def test_missing_connection_configuration_denies(fake):
    with pytest.raises(MT5Error) as failure:
        MT5ReadOnlyAdapter(MT5Settings(), fake).connect()
    assert failure.value.kind == ErrorKind.CONFIGURATION
    assert fake.calls == []


def test_reconnect_is_bounded_and_no_stale_fallback(adapter, fake):
    fake.failures["symbol_info_tick"].extend([-10005, -10005, -10005])
    with pytest.raises(MT5Error) as failure:
        adapter.current_quote(Symbol.EURUSD)
    assert failure.value.kind == ErrorKind.TIMEOUT
    assert sum(op == "symbol_info_tick" for op, _, _ in fake.calls) == 3
    assert adapter.quote(Symbol.EURUSD) is None  # unknown session still cannot become a quote


def test_transient_error_recovers(adapter, fake):
    fake.failures["symbol_info_tick"].append(-10002)
    assert adapter.current_quote(Symbol.EURUSD).tick.bid > 0
    assert sum(op == "initialize" for op, _, _ in fake.calls) == 2


@pytest.mark.parametrize(
    "code,kind",
    [
        (-6, ErrorKind.AUTHENTICATION),
        (-2, ErrorKind.CONFIGURATION),
        (-4, ErrorKind.NO_HISTORY),
        (-7, ErrorKind.UNSUPPORTED),
    ],
)
def test_permanent_errors_not_retried(code, kind, adapter, fake):
    fake.failures["symbols_get"].append(code)
    with pytest.raises(MT5Error) as failure:
        adapter.discover_symbols()
    assert failure.value.kind == kind
    assert sum(op == "symbols_get" for op, _, _ in fake.calls) == 1


def test_wrong_account_cannot_reconnect(adapter, fake):
    fake.account["login"] = 202
    with pytest.raises(MT5Error) as failure:
        adapter.account()
    assert failure.value.kind == ErrorKind.IDENTITY
    assert not adapter.health().identity_verified


def test_account_change_during_request_rejects_result(adapter, fake):
    def change_account(operation):
        if operation == "positions_get":
            fake.account["server"] = "OTHER_SYNTHETIC_SERVER"

    fake.hook = change_account
    with pytest.raises(MT5Error) as failure:
        adapter.positions()
    assert failure.value.kind == ErrorKind.IDENTITY


def test_disconnected_health_and_no_orders(adapter, fake):
    fake.connected = False
    assert not adapter.health().broker_connected
    assert all(op not in {"order_send", "order_check", "login"} for op, _, _ in fake.calls)


def test_normalized_account_mode_and_margin(adapter, fake):
    account = adapter.account()
    assert account.trade_mode == AccountTradeMode.DEMO
    assert account.equity == 10010
    assert account.free_margin == 9010 and account.used_margin == 1000
    assert account.currency == "USD"
    fake.account["margin"] = 0
    assert adapter.account().margin_level is None
    fake.account["trade_mode"] = 2
    assert adapter.account().trade_mode == AccountTradeMode.REAL  # reads remain allowed


def test_discovers_suffix_and_alias_using_currency_metadata(adapter):
    assert adapter.mapping(Symbol.EURUSD).broker_symbol == "EURUSD.a"
    assert adapter.mapping(Symbol.XAUUSD).broker_symbol == "GOLD.a"
    assert adapter.mapping(Symbol.BTCUSD).broker_symbol == "BTCUSD.a"


def test_ambiguity_and_wrong_currency_fail_closed(adapter, fake):
    fake.symbols.append(instrument("EURUSD", "EUR"))
    with pytest.raises(MT5Error) as failure:
        adapter.mapping(Symbol.EURUSD)
    assert failure.value.kind == ErrorKind.SYMBOL_MAPPING
    fake.symbols = [instrument("EURUSD", "GBP")]
    with pytest.raises(MT5Error):
        adapter.mapping(Symbol.EURUSD)


def test_explicit_override_still_requires_matching_metadata(fake, mt5_settings, now):
    fake.symbols.append(instrument("EURUSD", "EUR"))
    policy = ReadOnlyPolicy(symbol_overrides={Symbol.EURUSD: "EURUSD.a"})
    adapter = MT5ReadOnlyAdapter(
        mt5_settings.model_copy(update={"read_only": policy}), fake, clock=lambda: now
    )
    assert adapter.mapping(Symbol.EURUSD).broker_symbol == "EURUSD.a"
    fake.symbols[0]["currency_base"] = "GBP"
    with pytest.raises(MT5Error):
        adapter.mapping(Symbol.EURUSD)
    adapter.disconnect()


def test_marketwatch_selection_and_specification(adapter, fake):
    fake.symbols[0]["select"] = False
    spec = adapter.specification(Symbol.EURUSD)
    assert spec.contract_size == 100000
    assert spec.volume_min.as_tuple().exponent == -2
    assert spec.tick_value == 1 and spec.stops_level_points == 20
    assert set(spec.supported_order_types) == {
        "MARKET",
        "LIMIT",
        "STOP",
        "STOP_LIMIT",
        "STOP_LOSS",
        "TAKE_PROFIT",
        "CLOSE_BY",
    }
    assert any(op == "symbol_select" for op, _, _ in fake.calls)


@pytest.mark.parametrize(
    "change,kind",
    [
        ({"ask": 1.0}, ErrorKind.DATA_QUALITY),
        ({"bid": 0}, ErrorKind.DATA_QUALITY),
        ({"ask": 1.2}, ErrorKind.DATA_QUALITY),
        ({"bid": float("nan")}, ErrorKind.DATA_QUALITY),
    ],
)
def test_bad_current_quotes_rejected(change, kind, adapter, fake):
    fake.tick.update(change)
    with pytest.raises(MT5Error) as failure:
        adapter.current_quote(Symbol.EURUSD)
    assert failure.value.kind == kind


@pytest.mark.parametrize("offset,kind", [(-6, ErrorKind.STALE_PRICE), (10, ErrorKind.DATA_QUALITY)])
def test_stale_and_future_tick_rejected(offset, kind, adapter, fake, now):
    stamp = now + timedelta(seconds=offset)
    fake.tick.update(time=int(stamp.timestamp()), time_msc=int(stamp.timestamp() * 1000))
    with pytest.raises(MT5Error) as failure:
        adapter.current_quote(Symbol.EURUSD)
    assert failure.value.kind == kind


def test_millisecond_timestamp_inconsistency_rejected(adapter, fake):
    fake.tick["time_msc"] += 5000
    with pytest.raises(MT5Error):
        adapter.current_quote(Symbol.EURUSD)


def test_fresh_price_unknown_session_not_executable(adapter, scheduled_adapter):
    assert adapter.current_quote(Symbol.EURUSD).session.availability == Availability.UNKNOWN
    assert adapter.quote(Symbol.EURUSD) is None
    assert scheduled_adapter.quote(Symbol.EURUSD) is not None


def test_disabled_symbol_is_closed(adapter, fake):
    fake.symbols[0]["trade_mode"] = 0
    assert adapter.session(Symbol.EURUSD).availability == Availability.CLOSED
    with pytest.raises(MT5Error) as failure:
        adapter.current_quote(Symbol.EURUSD)
    assert failure.value.kind == ErrorKind.MARKET_CLOSED


def test_safe_error_logging(adapter, fake):
    stream = io.StringIO()
    configure_logging("DEBUG", stream)
    fake.failures["account_info"].append(-6)
    with pytest.raises(MT5Error):
        adapter.account()
    assert "authentication" in stream.getvalue()
    assert "SYNTHETIC_SERVER" not in stream.getvalue()
    assert classify(-10001) == ErrorKind.CONNECTION


def test_native_backend_allowlist_and_constants(monkeypatch):
    sdk = ModuleType("SYNTHETIC_MT5_MODULE")
    sdk.COPY_TICKS_ALL = -1
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(importlib, "import_module", lambda _: sdk)
    backend = OfficialMT5Backend()
    assert backend.constant("COPY_TICKS_ALL") == -1
    for operation in ("order_send", "order_check", "login", "market_book_add"):
        with pytest.raises(MT5Error):
            backend.call(operation)
    with pytest.raises(MT5Error):
        backend.constant("ORDER_TYPE_BUY")
