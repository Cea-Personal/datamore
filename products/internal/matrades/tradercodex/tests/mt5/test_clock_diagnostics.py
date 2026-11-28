import json
from datetime import timedelta

import pytest

from codex_trading.cli import main
from codex_trading.models import Symbol
from codex_trading.mt5.errors import ErrorKind, MT5Error

from .fake import instrument


@pytest.mark.parametrize("offset,status", [(7200, "FUTURE_TICK"), (-20, "STALE_TICK")])
def test_clock_observations_expose_offset_without_relaxing_quote_gates(
    adapter, fake, now, offset, status
):
    stamp = now + timedelta(seconds=offset)
    fake.tick.update(time=int(stamp.timestamp()), time_msc=int(stamp.timestamp() * 1000))
    value = adapter.clock_diagnostic(Symbol.EURUSD)
    assert value["status"] == status
    assert value["tick_minus_windows_seconds"] == offset
    assert not value["executable"]
    assert value["windows_utc"] == now.isoformat()
    with pytest.raises(MT5Error) as error:
        adapter.current_quote(Symbol.EURUSD)
    assert error.value.kind == (ErrorKind.DATA_QUALITY if offset > 0 else ErrorKind.STALE_PRICE)
    assert adapter.quote(Symbol.EURUSD) is None


def test_clock_inspection_never_changes_market_watch(adapter, fake):
    fake.symbols[0]["select"] = False
    value = adapter.clock_diagnostic(Symbol.EURUSD)
    assert value["status"] == "WITHIN_CLOCK_BOUNDS" and not value["market_watch_selected"]
    assert not value["executable"]
    assert all(op not in {"symbol_select", "order_send", "login"} for op, _, _ in fake.calls)


@pytest.mark.parametrize("problem", ["missing", "ambiguous", "wrong_override"])
def test_clock_reports_unresolved_mapping_without_guessing(adapter, fake, problem):
    if problem == "missing":
        fake.symbols = [item for item in fake.symbols if item["currency_base"] != "BTC"]
    elif problem == "ambiguous":
        fake.symbols.append(instrument("BTCUSD.second", "BTC"))
    else:
        adapter._policy = adapter._policy.model_copy(
            update={"symbol_overrides": {Symbol.BTCUSD: "UNOBSERVED_SYMBOL"}}
        )
    value = adapter.clock_diagnostic(Symbol.BTCUSD)
    assert value["status"] == "SYMBOL_MAPPING_UNRESOLVED"
    assert not value["executable"]
    assert all(op not in {"symbol_info_tick", "symbol_select"} for op, _, _ in fake.calls)


def test_clock_reports_inconsistent_broker_timestamp_fields(adapter, fake):
    fake.tick["time_msc"] += 5000
    assert adapter.clock_diagnostic(Symbol.EURUSD)["status"] == "INCONSISTENT_TICK_TIMESTAMPS"
    with pytest.raises(MT5Error):
        adapter.current_quote(Symbol.EURUSD)


def test_clock_shift_during_request_is_reported(adapter, monkeypatch, now):
    stamps = iter((now, now - timedelta(seconds=2)))
    monkeypatch.setattr(adapter, "_clock", lambda: next(stamps))
    value = adapter.clock_diagnostic(Symbol.EURUSD)
    assert value["status"] == "LOCAL_CLOCK_MOVED_BACKWARDS"
    assert value["request_elapsed_seconds"] == -2 and not value["executable"]


def test_clock_cli_rejects_invalid_tick_data_without_dumping_responses(
    adapter, fake, monkeypatch, capsys
):
    fake.tick["time"] = "SENSITIVE_INVALID_INPUT"
    monkeypatch.setattr("codex_trading.mt5.diagnostics.MT5ReadOnlyAdapter", lambda _: adapter)
    assert main(["mt5-clock", "--symbol", "EURUSD"]) == 2
    output = capsys.readouterr().out
    assert json.loads(output) == {"error_kind": "data_quality", "trading_enabled": False}
    assert "SENSITIVE" not in output
    assert fake.calls[-1][0] == "shutdown"


def test_clock_rejects_account_switch_during_tick_read(adapter, fake):
    def change(operation):
        if operation == "symbol_info_tick":
            fake.account["login"] = 202

    fake.hook = change
    with pytest.raises(MT5Error) as error:
        adapter.clock_diagnostic(Symbol.EURUSD)
    assert error.value.kind == ErrorKind.IDENTITY


def test_clock_cli_reports_all_markets_without_account_identifiers(adapter, monkeypatch, capsys):
    monkeypatch.setattr("codex_trading.mt5.diagnostics.MT5ReadOnlyAdapter", lambda _: adapter)
    assert main(["mt5-clock"]) == 0
    output = capsys.readouterr().out
    value = json.loads(output)
    assert {item["symbol"] for item in value["observations"]} == {item.value for item in Symbol}
    assert value["executable"] is False and value["trading_enabled"] is False
    assert "SYNTHETIC_SERVER" not in output and '"login"' not in output
