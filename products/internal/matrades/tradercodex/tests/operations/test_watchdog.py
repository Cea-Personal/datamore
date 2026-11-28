from contextlib import nullcontext
from datetime import timedelta

from codex_trading.execution.models import ExecutionPolicy
from codex_trading.execution.worker import WorkerConfig
from codex_trading.operations import supervisor


def test_hung_worker_without_first_heartbeat_is_disabled(tmp_path, monkeypatch, now):
    config = WorkerConfig(
        execution=ExecutionPolicy(account_ref="a" * 64, server_ref="b" * 64),
        state_root=tmp_path / "state",
        emergency_disable=tmp_path / "state" / "EMERGENCY_DISABLE",
    )
    path = tmp_path / "worker.json"
    path.write_text(config.model_dump_json())
    env = tmp_path / "environment"
    env.write_text("")
    current = [now]

    class Stop:
        stopped = False

        def is_set(self):
            return self.stopped

        def wait(self, _):
            current[0] += timedelta(seconds=151)
            return self.stopped

    stop = Stop()

    class Hung:
        pid = 123
        dead = False

        def poll(self):
            return 1 if self.dead else None

        def terminate(self):
            self.dead = True
            stop.stopped = True

    child = Hung()
    monkeypatch.setattr(supervisor.subprocess, "Popen", lambda *_args, **_kwargs: child)
    monkeypatch.setattr(supervisor, "ProcessLock", lambda *_: nullcontext())
    assert supervisor.supervise(path, env, stop=stop, clock=lambda: current[0]) == 0
    assert child.dead and config.emergency_disable.exists()
