import json
import sys
from contextlib import nullcontext

from codex_trading.execution.models import ExecutionPolicy
from codex_trading.execution.worker import WorkerConfig
from codex_trading.operations import cli, supervisor


def test_supervisor_restarts_only_within_budget(tmp_path, monkeypatch, now):
    config = WorkerConfig(
        execution=ExecutionPolicy(account_ref="a" * 64, server_ref="b" * 64),
        state_root=tmp_path / "state",
        emergency_disable=tmp_path / "state" / "EMERGENCY_DISABLE",
    )
    path = tmp_path / "worker.json"
    path.write_text(config.model_dump_json())
    env = tmp_path / "environment"
    env.write_text("")
    launched = []

    class CrashedProcess:
        pid = 123

        def poll(self):
            return 1

    monkeypatch.setattr(
        supervisor.subprocess,
        "Popen",
        lambda args, **kwargs: launched.append(args) or CrashedProcess(),
    )
    monkeypatch.setattr(supervisor, "ProcessLock", lambda *_: nullcontext())

    class NoSleep:
        def is_set(self):
            return False

        def wait(self, _):
            return False

    assert supervisor.supervise(path, env, stop=NoSleep(), clock=lambda: now) == 2
    assert len(launched) == 6 and config.emergency_disable.exists()
    assert all("codex_trading.execution.worker" in command for command in launched)


def test_operations_cli_backup_verify_restore_and_health(tmp_path, monkeypatch, capsys):
    root = tmp_path / "state"
    root.mkdir()
    (root / "source.json").write_text('{"synthetic":true}')

    def command(*args):
        monkeypatch.setattr(sys, "argv", ["ops", *map(str, args)])
        result = cli.main()
        return result, json.loads(capsys.readouterr().out)

    result, out = command("health", "--state-root", root)
    assert result == 0 and not out["ready"]
    result, out = command("backup", "--state-root", root, "--destination", tmp_path / "backups")
    assert result == 0
    saved = out["backup"]
    assert command("verify-backup", saved)[0] == 0
    assert command("restore", saved, "--destination", tmp_path / "restore")[0] == 0
    assert (tmp_path / "restore" / "EMERGENCY_DISABLE").exists()
    assert command("restore", saved, "--destination", tmp_path / "restore")[0] == 2
    assert command("retain", "--destination", tmp_path / "backups")[0] == 0
