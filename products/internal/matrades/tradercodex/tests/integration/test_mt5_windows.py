"""Real read-only terminal tests. Never enabled by normal pytest or hosted unit CI."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from codex_trading.config import Settings
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.backend import READ_OPERATIONS, OfficialMT5Backend
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.history import HistoryStore, HistorySynchronizer
from codex_trading.mt5.schemas import Timeframe

pytestmark = pytest.mark.integration


def pytest_generate_tests(metafunc):
    if "symbol" in metafunc.fixturenames:
        metafunc.parametrize("symbol", metafunc.config._codex_mt5_symbols)


@pytest.fixture
def terminal(request):
    env_file = request.config.getoption("mt5_env_file")
    if not env_file or not Path(env_file).is_file():
        pytest.fail("explicit --mt5-env-file is required; configure it locally, never in CI")
    settings = Settings(_env_file=env_file)
    config = settings.mt5
    if not config.login or not config.server or not config.terminal_path:
        pytest.fail("expected account identity and terminal path must be configured locally")
    if not config.terminal_path.is_file():
        pytest.fail("configured local Windows terminal executable is missing")

    class AuditedBackend(OfficialMT5Backend):
        def call(self, operation, *args, **kwargs):
            assert operation in READ_OPERATIONS
            return super().call(operation, *args, **kwargs)

    with MT5ReadOnlyAdapter(config, AuditedBackend()) as adapter:
        yield adapter


def test_real_health_account_and_all_exposure(terminal, request):
    assert terminal.health().identity_verified
    account = terminal.account()
    assert account.currency and account.identity.account_ref
    assert account.observed_at.tzinfo is UTC
    for symbol in request.config._codex_mt5_symbols:
        terminal.mapping(symbol)
    assert isinstance(terminal.positions(), tuple)
    assert isinstance(terminal.pending_orders(), tuple)
    end = datetime.now(UTC)
    assert isinstance(terminal.historical_orders(end - timedelta(days=7), end), tuple)
    assert isinstance(terminal.historical_deals(end - timedelta(days=7), end), tuple)


def test_real_symbol_specifications_and_current_quote(terminal, symbol):
    spec = terminal.specification(symbol)
    assert spec.contract_size > 0 and spec.volume_step > 0
    try:
        quote = terminal.current_quote(symbol)
    except MT5Error as error:
        if error.kind in {ErrorKind.STALE_PRICE, ErrorKind.MARKET_CLOSED}:
            pytest.skip("current quote unavailable while feed is stale or market is closed")
        raise
    assert quote.tick.ask >= quote.tick.bid > 0
    # UNKNOWN session is a diagnostic observation, never executable evidence.
    assert quote.tick.time.tzinfo is UTC


@pytest.mark.parametrize("timeframe", list(Timeframe))
def test_real_candles_all_timeframes(terminal, timeframe):
    end = datetime.now(UTC)
    batch = terminal.history(Symbol.EURUSD, timeframe, end - timeframe.duration * 4, end)
    if not batch.candles:
        pytest.skip("no completed candles returned in selected interval; inspect broker history")
    assert all(candle.time.tzinfo is UTC for candle in batch.candles)
    assert all(candle.high >= candle.low > 0 for candle in batch.candles)


def test_real_history_each_instrument(terminal, symbol):
    end = datetime.now(UTC)
    batch = terminal.history(symbol, Timeframe.H1, end - timedelta(days=3), end)
    if not batch.candles:
        pytest.skip("no completed candles returned; inspect this instrument's broker history")
    assert batch.mapping.symbol == symbol
    assert batch.identity.account_ref == terminal.identity.account_ref


def test_real_ticks_and_resumable_parquet(terminal, tmp_path):
    end = datetime.now(UTC).replace(microsecond=0)
    ticks = terminal.ticks(Symbol.EURUSD, end - timedelta(minutes=1), end)
    assert all(tick.time.tzinfo is UTC for tick in ticks)
    store = HistoryStore(tmp_path / "observed-history")
    sync = HistorySynchronizer(terminal, store)
    first = sync.sync(Symbol.EURUSD, Timeframe.H1, end - timedelta(days=3), end, chunk_bars=24)
    assert first.downloaded_chunks > 0
    for manifest in first.manifests:
        assert len(store.read(manifest)) == manifest.rows
    # Retry may request genuinely missing or truncated chunks; verified complete ones are skipped.
    second = sync.sync(Symbol.EURUSD, Timeframe.H1, end - timedelta(days=3), end, chunk_bars=24)
    assert second.downloaded_chunks <= first.downloaded_chunks
