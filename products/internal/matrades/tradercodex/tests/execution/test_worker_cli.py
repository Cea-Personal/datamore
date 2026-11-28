import json
import sys

from codex_trading.execution import worker
from codex_trading.execution.worker import WorkerConfig


def test_default_json_paths_and_offline_check(monkeypatch, capsys):
    assert WorkerConfig.model_validate_json("{}").registry.name == "strategies.json"
    monkeypatch.setattr(sys, "argv", ["worker", "--check"])
    assert worker.main() == 0
    assert json.loads(capsys.readouterr().out) == {
        "configuration": "VALID",
        "broker_connected": False,
    }


def test_invalid_configuration_redacted(monkeypatch, capsys, tmp_path):
    path = tmp_path / "worker.json"
    path.write_text('{"execution":{"mode":"LIVE"},"secret":"NEVER_PRINT_THIS"}')
    monkeypatch.setattr(sys, "argv", ["worker", "--config", str(path), "--check"])
    assert worker.main() == 2
    assert "NEVER_PRINT_THIS" not in capsys.readouterr().out
