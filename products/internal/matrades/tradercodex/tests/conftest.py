"""All prices/accounts/sources below are explicit synthetic unit-test fixtures."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest

from codex_trading.config import ProductionConfig, RiskSettings
from codex_trading.models import (
    AnalysisKind,
    AnalysisSnapshot,
    MarketContext,
    PortfolioSnapshot,
    Provenance,
    Quote,
    RiskEstimate,
    Side,
    SignalCandidate,
    StrategyDefinition,
    StrategyStatus,
    Symbol,
)


@pytest.fixture(autouse=True)
def block_network(monkeypatch, request):
    import socket

    if request.node.get_closest_marker("integration") and request.config.getoption(
        "mt5_integration"
    ):
        return
    if request.node.get_closest_marker("calendar_integration") and request.config.getoption(
        "calendar_integration"
    ):
        return

    def disabled(*args, **kwargs):
        raise AssertionError("network access is forbidden in offline foundation tests")

    monkeypatch.setattr(socket, "create_connection", disabled)
    monkeypatch.setattr(socket.socket, "connect", disabled)
    monkeypatch.setattr(socket.socket, "connect_ex", disabled)


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, request):
    import os

    if request.node.get_closest_marker("integration") and request.config.getoption(
        "mt5_integration"
    ):
        return

    for key in os.environ:
        if key.startswith("CODEX_TRADING_"):
            monkeypatch.delenv(key)


def pytest_addoption(parser):
    parser.addoption("--mt5-integration", action="store_true", default=False)
    parser.addoption("--mt5-env-file", default=None)
    parser.addoption(
        "--mt5-symbols",
        default="EURUSD,XAUUSD,BTCUSD",
        help="Explicit read-only acceptance scope; default tests all three instruments",
    )
    parser.addoption("--mt5-demo-acceptance", action="store_true", default=False)
    parser.addoption("--demo-worker-config", default=None)
    parser.addoption("--calendar-integration", action="store_true", default=False)
    parser.addoption("--calendar-config", default=None)


def pytest_configure(config):
    try:
        symbols = tuple(
            Symbol(value.strip()) for value in config.getoption("mt5_symbols").split(",")
        )
    except ValueError:
        raise pytest.UsageError(
            "--mt5-symbols requires supported comma-separated instruments"
        ) from None
    if len(set(symbols)) != len(symbols) or Symbol.EURUSD not in symbols:
        raise pytest.UsageError(
            "--mt5-symbols must be unique and include EURUSD for the timeframe suite"
        )
    config._codex_mt5_symbols = symbols


def pytest_report_header(config):
    return "MT5 acceptance instrument scope: " + ",".join(
        symbol.value for symbol in config._codex_mt5_symbols
    )


def pytest_collection_modifyitems(config, items):
    import sys

    enabled = config.getoption("mt5_integration") and sys.platform == "win32"
    calendar_enabled = config.getoption("calendar_integration") and sys.platform == "win32"
    for item in items:
        if item.get_closest_marker("integration") and not enabled:
            item.add_marker(pytest.mark.skip(reason="requires opt-in and Windows MT5 terminal"))
        if item.get_closest_marker("calendar_integration") and not calendar_enabled:
            item.add_marker(
                pytest.mark.skip(reason="requires opt-in and Windows public-calendar configuration")
            )


@pytest.fixture
def now():
    return datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


@pytest.fixture
def source(now):
    return Provenance(
        provider="SYNTHETIC_TEST_ONLY",
        dataset_id="test-fixture",
        record_id="quote-1",
        observed_at=now,
        received_at=now,
        sha256="a" * 64,
    )


@pytest.fixture
def signal(now, source):
    return SignalCandidate(
        signal_id=UUID("00000000-0000-4000-8000-000000000001"),
        strategy_id="synthetic-test",
        strategy_version="1",
        symbol=Symbol.EURUSD,
        side=Side.BUY,
        entry=Decimal("1.10"),
        stop=Decimal("1.09"),
        target=Decimal("1.12"),
        created_at=now,
        expires_at=now + timedelta(seconds=30),
        evidence=(source,),
    )


@pytest.fixture
def strategy():
    return StrategyDefinition(
        strategy_id="synthetic-test",
        version="1",
        status=StrategyStatus.APPROVED,
        symbols=(Symbol.EURUSD,),
        entry_rule="Synthetic test entry rule",
        stop_rule="Synthetic test stop rule",
        target_rule="Synthetic test target rule",
        exit_rule="Synthetic test exit rule",
        expiration_rule="Synthetic test expiration rule",
        invalidation_rule="Synthetic test invalidation rule",
        validation_report_sha256="b" * 64,
        operator_approval_reference="SYNTHETIC_TEST_ONLY",
    )


@pytest.fixture
def production(strategy):
    return ProductionConfig(strategies=(strategy,))


@pytest.fixture
def policy():
    return RiskSettings(max_spread_bps={Symbol.EURUSD: Decimal("5")})


@pytest.fixture
def market(now, source):
    return MarketContext(
        quote=Quote(
            symbol=Symbol.EURUSD, bid=Decimal("1.1000"), ask=Decimal("1.1001"), source=source
        ),
        **{
            kind.value: AnalysisSnapshot(
                kind=kind,
                symbol=Symbol.EURUSD,
                ready=True,
                valid_until=now + timedelta(seconds=30),
                sources=(source,),
            )
            for kind in AnalysisKind
        },
    )


@pytest.fixture
def portfolio(now, source):
    return PortfolioSnapshot(
        observed_at=now,
        currency="USD",
        equity=Decimal("10000"),
        peak_equity=Decimal("10000"),
        available_margin=Decimal("8000"),
        open_risk=Decimal("0"),
        pending_risk=Decimal("0"),
        daily_loss=Decimal("0"),
        open_positions=0,
        exposure_complete=True,
        sources=(source,),
    )


@pytest.fixture
def estimate(now, source, signal):
    return RiskEstimate(
        signal_id=signal.signal_id,
        quote_sha256=source.sha256,
        observed_at=now,
        currency="USD",
        loss_at_stop=Decimal("20"),
        transaction_cost=Decimal("2"),
        required_margin=Decimal("100"),
        sources=(source,),
    )
