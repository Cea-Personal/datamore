"""Opt-in native DEMO readiness/protection checks. These tests never submit orders."""

from pathlib import Path

import pytest

from codex_trading.config import Settings
from codex_trading.execution.worker import WorkerConfig
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.schemas import AccountTradeMode

pytestmark = pytest.mark.integration


@pytest.fixture
def demo_terminal(request):
    if not request.config.getoption("mt5_demo_acceptance"):
        pytest.skip("requires additional explicit DEMO acceptance opt-in")
    env = request.config.getoption("mt5_env_file")
    config_path = request.config.getoption("demo_worker_config")
    if not env or not config_path:
        pytest.fail("explicit environment and demo worker config required")
    config = WorkerConfig.model_validate_json(Path(config_path).read_text())
    assert config.execution.mode.value == "DEMO" and config.execution.demo_enabled
    settings = Settings(_env_file=env)
    with MT5ReadOnlyAdapter(settings.mt5) as adapter:
        account = adapter.account()
        assert account.trade_mode == AccountTradeMode.DEMO
        assert account.identity.account_ref == config.execution.account_ref
        assert account.identity.server_ref == config.execution.server_ref
        yield adapter, config


def test_native_demo_account_and_connection(demo_terminal):
    adapter, _ = demo_terminal
    assert adapter.health().broker_connected
    assert adapter.account().trade_allowed


def test_existing_demo_worker_positions_have_broker_brackets(demo_terminal):
    adapter, config = demo_terminal
    owned = [p for p in adapter.positions() if p.magic == config.execution.magic]
    if not owned:
        pytest.skip("no broker-confirmed worker DEMO position available to verify")
    assert all(p.stop_loss and p.take_profit for p in owned)
