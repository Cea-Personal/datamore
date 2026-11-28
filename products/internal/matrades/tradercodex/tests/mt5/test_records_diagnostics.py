import json
from datetime import UTC, timedelta

import pytest

from codex_trading.cli import main
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.history import HistoryStore


def position(now, symbol="EURUSD.a"):
    return dict(
        ticket=12,
        identifier=13,
        symbol=symbol,
        type=0,
        time_msc=int(now.timestamp() * 1000) - 1000,
        time_update_msc=int(now.timestamp() * 1000),
        volume=0.01,
        price_open=1.1,
        price_current=1.11,
        sl=0,
        tp=1.2,
        profit=-2,
        swap=-1,
        magic=123,
    )


def order(now):
    return dict(
        ticket=14,
        symbol="EURUSD.a",
        type=2,
        state=1,
        time_setup_msc=int(now.timestamp() * 1000) - 1000,
        time_done_msc=0,
        time_expiration=0,
        volume_initial=0.01,
        volume_current=0.01,
        price_open=1.09,
        price_current=0,
        sl=0,
        tp=0,
        position_id=0,
        magic=123,
    )


def deal(now):
    return dict(
        ticket=15,
        order=14,
        position_id=13,
        symbol="EURUSD.a",
        type=0,
        entry=1,
        time_msc=int(now.timestamp() * 1000) - 500,
        volume=0.01,
        price=1.1,
        profit=2,
        commission=-0.1,
        swap=-0.2,
        fee=-0.3,
        magic=123,
    )


def test_all_account_records_normalized_and_other_exposure_preserved(adapter, fake, now):
    from codex_trading.models import Symbol

    adapter.mapping(Symbol.EURUSD)
    fake.position_rows = [position(now), position(now, "OTHER_MARKET")]
    fake.order_rows = [order(now)]
    fake.deal_rows = [deal(now), dict(deal(now), ticket=16, symbol="", type=2, volume=0, price=0)]
    positions = adapter.positions()
    assert positions[0].symbol == Symbol.EURUSD
    assert positions[0].opened_at.tzinfo is UTC
    assert positions[0].stop_loss is None
    assert positions[1].broker_symbol == "OTHER_MARKET" and positions[1].symbol is None
    assert adapter.pending_orders()[0].done_at is None
    assert adapter.historical_orders(now - timedelta(days=1), now)[0].order_type == 2
    deals = adapter.historical_deals(now - timedelta(days=1), now)
    assert deals[0].commission < 0
    assert deals[1].broker_symbol == "" and deals[1].volume == 0
    assert next(args for op, args, _ in fake.calls if op == "history_deals_get") == (
        now - timedelta(days=1),
        now - timedelta(microseconds=1),
    )


@pytest.mark.parametrize(
    "method,operation",
    [
        ("positions", "positions_get"),
        ("pending_orders", "orders_get"),
        ("historical_orders", "history_orders_get"),
        ("historical_deals", "history_deals_get"),
    ],
)
def test_empty_records_vs_failed_requests(adapter, fake, now, method, operation):
    args = (now - timedelta(days=1), now) if method.startswith("historical") else ()
    assert getattr(adapter, method)(*args) == ()
    fake.failures[operation].append(-2)
    with pytest.raises(MT5Error) as failure:
        getattr(adapter, method)(*args)
    assert failure.value.kind == ErrorKind.CONFIGURATION


@pytest.mark.parametrize("kind", ["position", "order", "deal", "account"])
def test_invalid_records_fail_closed(adapter, fake, now, kind):
    if kind == "position":
        fake.position_rows = [dict(position(now), volume=-1)]
        method, args = adapter.positions, ()
    elif kind == "order":
        fake.order_rows = [dict(order(now), time_setup_msc=-1)]
        method, args = adapter.pending_orders, ()
    elif kind == "deal":
        fake.deal_rows = [dict(deal(now), profit=float("nan"))]
        method, args = adapter.historical_deals, (now - timedelta(days=1), now)
    else:
        fake.account["equity"] = float("nan")
        method, args = adapter.account, ()
    with pytest.raises(MT5Error) as failure:
        method(*args)
    assert failure.value.kind == ErrorKind.DATA_QUALITY


@pytest.mark.parametrize(
    "command",
    [
        "mt5-health",
        "mt5-symbols",
        "mt5-catalog",
        "mt5-clock",
        "mt5-account",
        "mt5-positions",
        "mt5-orders",
        "mt5-quote",
        "mt5-spec",
        "mt5-ticks",
        "mt5-history-orders",
        "mt5-history-deals",
        "mt5-sync",
    ],
)
def test_read_only_cli_dispatch(command, fake, mt5_settings, now, tmp_path, monkeypatch, capsys):
    from codex_trading.mt5.adapter import MT5ReadOnlyAdapter

    monkeypatch.setattr(
        "codex_trading.mt5.diagnostics.MT5ReadOnlyAdapter",
        lambda _: MT5ReadOnlyAdapter(mt5_settings, fake, clock=lambda: now),
    )
    args = [
        command,
        "--symbol",
        "EURUSD",
        "--search",
        "EURUSD",
        "--start",
        (now - timedelta(minutes=1)).isoformat(),
        "--end",
        now.isoformat(),
        "--history-root",
        str(tmp_path),
    ]
    assert main(args) == 0
    output = capsys.readouterr().out
    json.loads(output)
    assert "SYNTHETIC_SERVER" not in output and '"login"' not in output
    assert fake.calls[-1][0] == "shutdown"


def test_cli_errors_are_redacted_and_cleanup(fake, mt5_settings, now, monkeypatch, capsys):
    from codex_trading.mt5.adapter import MT5ReadOnlyAdapter

    fake.account["login"] = 999
    monkeypatch.setattr(
        "codex_trading.mt5.diagnostics.MT5ReadOnlyAdapter",
        lambda _: MT5ReadOnlyAdapter(mt5_settings, fake, clock=lambda: now),
    )
    assert main(["mt5-account"]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "error_kind": "identity",
        "trading_enabled": False,
    }
    assert fake.calls[-1][0] == "shutdown"


def test_cli_invalid_window_never_connects(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("must validate before connecting")

    monkeypatch.setattr("codex_trading.mt5.diagnostics.MT5ReadOnlyAdapter", forbidden)
    assert (
        main(["mt5-sync", "--symbol", "EURUSD", "--start", "2026-01-01", "--end", "2026-01-02"])
        == 2
    )


def test_storage_rejects_path_escape(tmp_path):
    from codex_trading.models import Symbol
    from codex_trading.mt5.schemas import Timeframe

    with pytest.raises(MT5Error):
        HistoryStore(tmp_path)._series("../bad", Symbol.EURUSD, Timeframe.M1)
