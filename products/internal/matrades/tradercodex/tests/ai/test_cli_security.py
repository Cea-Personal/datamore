import json
import sys

import pytest

from codex_trading.ai import cli, credentials
from codex_trading.ai.models import MARKET_TOOLS, BridgeConfig
from codex_trading.ai.server import MCPServer


@pytest.mark.parametrize("scope", ["market", "portfolio", "all"])
def test_acl_setup_prints_no_secrets(bridge_case, tmp_path, monkeypatch, capsys, scope):
    c = bridge_case
    path = tmp_path / (scope + ".json")
    monkeypatch.setenv("CODEX_READ_TOKEN", c["token"].get_secret_value())
    monkeypatch.setenv("CODEX_READ_SIGNING_KEY", c["key"].get_secret_value())
    monkeypatch.setattr(sys, "argv", ["acl", "--output", str(path), "--scope", scope])
    assert credentials.main() == 0
    output = capsys.readouterr().out
    config = BridgeConfig.model_validate_json(path.read_text())
    assert c["token"].get_secret_value() not in output + path.read_text()
    assert c["key"].get_secret_value() not in output + path.read_text()
    if scope == "market":
        assert "get_account_risk" not in config.principals[0].tools
    elif scope == "portfolio":
        assert not set(config.principals[0].tools) & MARKET_TOOLS
    assert credentials.main() == 2  # Existing operator ACL is not overwritten.


def test_mcp_example_uses_actual_paths_and_variable_names(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["acl", "--mcp-example"])
    assert credentials.main() == 0
    output = capsys.readouterr().out
    assert json.dumps(sys.executable) in output and "CODEX_READ_TOKEN" in output


def test_report_cli_handles_missing_data_and_timezone_listing(
    bridge_case, tmp_path, monkeypatch, capsys
):
    c = bridge_case
    config_path = tmp_path / "bridge.json"
    config_path.write_text(c["config"].model_dump_json())
    monkeypatch.setenv("CODEX_READ_TOKEN", c["token"].get_secret_value())
    monkeypatch.setenv("CODEX_READ_SIGNING_KEY", c["key"].get_secret_value())
    output = tmp_path / "research" / "output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "report",
            "--config",
            str(config_path),
            "--workflow",
            "daily-market-intelligence",
            "--output",
            str(output),
        ],
    )
    assert cli.main() == 0
    assert (
        json.loads(capsys.readouterr().out)["status"] == "BLOCKED"
    )  # Fixture is historical, not current.
    monkeypatch.setattr(sys, "argv", ["report", "--next-runs"])
    assert cli.main() == 0 and len(json.loads(capsys.readouterr().out)) == 5


def test_access_audit_failure_returns_no_data(bridge_case, monkeypatch):
    c = bridge_case

    def failure():
        raise OSError("SYNTHETIC_DISK_FAILURE")

    monkeypatch.setattr(c["adapter"], "database", failure)
    server = MCPServer(c["adapter"])
    server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    result = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "get_system_health", "arguments": {}},
        }
    )
    assert "error" in result and "result" not in result
    assert "SYNTHETIC_DISK_FAILURE" not in str(result)


def test_json_bridge_path_default_is_valid():
    assert (
        BridgeConfig.model_validate_json('{"snapshot_path":"snapshot.json"}').audit_path.name
        == "ai-read-audit.sqlite3"
    )
