import io
import json
import logging
import sys
from uuid import uuid4

import pytest

from codex_trading.cli import main
from codex_trading.components.execution import (
    DemoAccountEvidence,
    DisabledMT5Execution,
    IntegrationDisabledError,
    require_demo_account,
)
from codex_trading.components.monitoring import DisabledTelegramNotifier
from codex_trading.logging import LogEvent, configure_logging
from codex_trading.models import ComponentHealth, ExecutionMode, HealthStatus


def demo_evidence(**changes):
    return DemoAccountEvidence(
        **{
            "account_present": True,
            "expected_identity_matches": True,
            "trade_mode_is_demo": True,
            "trade_allowed": True,
            "expert_trading_allowed": True,
            "terminal_connected": True,
            **changes,
        }
    )


@pytest.mark.parametrize(
    "field",
    [
        "account_present",
        "expected_identity_matches",
        "trade_mode_is_demo",
        "trade_allowed",
        "expert_trading_allowed",
        "terminal_connected",
    ],
)
def test_demo_guard_requires_every_check(field):
    with pytest.raises(IntegrationDisabledError):
        require_demo_account(ExecutionMode.DEMO, demo_evidence(**{field: False}))


@pytest.mark.parametrize("mode", [ExecutionMode.PAPER, ExecutionMode.LIVE])
def test_demo_guard_rejects_other_modes(mode):
    with pytest.raises(IntegrationDisabledError):
        require_demo_account(mode, demo_evidence())


def test_demo_guard_requires_account_data():
    with pytest.raises(IntegrationDisabledError):
        require_demo_account(ExecutionMode.DEMO, None)
    require_demo_account(ExecutionMode.DEMO, demo_evidence())


def test_mt5_adapter_unconditionally_disabled():
    sdk_before = sys.modules.get("MetaTrader5")
    with pytest.raises(IntegrationDisabledError):
        DisabledMT5Execution().submit(None)
    assert sys.modules.get("MetaTrader5") is sdk_before


def test_telegram_adapter_disabled(now):
    health = ComponentHealth(
        component="synthetic-test", status=HealthStatus.HEALTHY, checked_at=now
    )
    with pytest.raises(IntegrationDisabledError):
        DisabledTelegramNotifier().notify(health)


def test_json_logs_exclude_raw_messages_extra_fields_and_exceptions():
    stream = io.StringIO()
    logger = configure_logging("DEBUG", stream)
    logger.info("password=%s", "synthetic-secret", extra={"token": "synthetic-token"})
    correlation_id = uuid4()
    logger.info(
        LogEvent.CONFIG_VALIDATED,
        extra={
            "mode": ExecutionMode.PAPER,
            "correlation_id": correlation_id,
            "password": "synthetic-secret",
            "symbol": "synthetic-secret",
        },
    )
    try:
        raise ValueError("synthetic-secret")
    except ValueError:
        logger.exception(LogEvent.OPERATION_FAILED)
    text = stream.getvalue()
    assert "synthetic-secret" not in text
    assert "synthetic-token" not in text
    rows = [json.loads(line) for line in text.splitlines()]
    assert rows[0]["event"] == "unstructured_log_suppressed"
    assert rows[1]["correlation_id"] == str(correlation_id)
    assert rows[1]["mode"] == "PAPER"
    assert "symbol" not in rows[1]
    assert rows[2]["exception"] == "suppressed"
    assert rows[0]["timestamp"].endswith("+00:00")
    logging.getLogger("codex_trading").handlers.clear()


def test_config_and_status_commands_are_offline(capsys):
    assert main(["check-config"]) == 0
    assert main(["status"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "PAPER"
    assert result["trading_enabled"] is False
    assert result["broker_connected"] is False
    assert result["strategies"] == 0


def test_init_db_command_is_explicit_and_local(tmp_path, monkeypatch):
    path = tmp_path / "journal.sqlite3"
    monkeypatch.setenv("CODEX_TRADING_STORAGE__SQLITE_PATH", str(path))
    assert not path.exists()
    assert main(["check-config"]) == 0
    assert not path.exists()
    assert main(["init-db"]) == 0
    assert path.exists()


def test_bad_cli_environment_never_prints_input(monkeypatch, capsys):
    monkeypatch.setenv("CODEX_TRADING_MODE", "synthetic-sensitive-input")
    assert main(["check-config"]) == 2
    captured = capsys.readouterr()
    assert "synthetic-sensitive-input" not in captured.out + captured.err
    assert "operation_failed" in captured.err
