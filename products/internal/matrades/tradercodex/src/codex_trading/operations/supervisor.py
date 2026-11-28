"""Interactive-session supervisor; no Session 0 service or automatic Windows login."""

import argparse
import json
import signal
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from codex_trading.config import Settings
from codex_trading.execution.worker import WorkerConfig, load_json
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.monitoring import AlertKind, OperationsStore
from codex_trading.operations.telegram import TelegramDelivery


class RestartBudget:
    def __init__(self, limit: int = 5, window_seconds: int = 600) -> None:
        self.limit, self.window_seconds = limit, window_seconds
        self.failures: list[datetime] = []

    def failed(self, now: datetime) -> float | None:
        self.failures = [
            t for t in self.failures if t > now - timedelta(seconds=self.window_seconds)
        ]
        self.failures.append(now)
        return None if len(self.failures) > self.limit else min(60, 2 ** len(self.failures))


def supervise(
    config_path: Path,
    env_file: Path,
    *,
    notifications: bool = False,
    stop: threading.Event | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    maintenance: Callable[[], None] | None = None,
) -> int:
    config = WorkerConfig.model_validate_json(load_json(config_path))
    settings = Settings(_env_file=env_file)
    if not config.execution.account_ref:
        raise ValueError("account scope missing")
    stopped = stop or threading.Event()
    ops = OperationsStore(config.state_root / "operations.sqlite3")
    delivery = TelegramDelivery(
        ops, settings.telegram.bot_token, settings.telegram.chat_id, notifications
    )
    budget = RestartBudget()
    stop_file = config.state_root / "STOP_REQUESTED"
    with ProcessLock("supervisor-" + config.execution.account_ref):
        while not stopped.is_set() and not stop_file.exists():
            if maintenance:
                maintenance()
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "codex_trading.execution.worker",
                    "--config",
                    str(config_path.resolve()),
                    "--env-file",
                    str(env_file.resolve()),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            started = clock()
            while child.poll() is None and not stopped.wait(1):
                if maintenance:
                    maintenance()
                ops.health("supervisor", "OK", "PROCESS_SUPERVISED", clock())
                delivery.deliver(clock())
                worker = next(r for r in ops.observations(clock()) if r.component == "worker")
                if (clock() - started).total_seconds() > 300 and (
                    worker.reason == "HEALTH_NOT_OBSERVED"
                    or (clock() - worker.observed_at).total_seconds() > 120
                ):
                    config.emergency_disable.touch()
                    ops.alert(str(child.pid), AlertKind.CRITICAL, clock())
                    child.terminate()
                    break
                if stop_file.exists():
                    try:
                        child.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        child.terminate()
                    break
            if child.poll() is None:
                stop_file.touch()
                try:
                    child.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=10)
            if stopped.is_set() or stop_file.exists():
                break
            now = clock()
            ops.alert(str(child.pid), AlertKind.STOPPED, now)
            pause = budget.failed(now)
            if pause is None:
                config.emergency_disable.parent.mkdir(parents=True, exist_ok=True)
                config.emergency_disable.touch()
                ops.health("supervisor", "BLOCKED", "RESTART_BUDGET_EXHAUSTED", now)
                ops.alert("restart-budget-" + now.isoformat(), AlertKind.CRITICAL, now)
                delivery.deliver(now)
                return 2
            for _ in range(int(pause)):
                if stopped.wait(1):
                    break
                if maintenance:
                    maintenance()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Windows interactive-session worker supervision")
    parser.add_argument("--config", type=Path, default=Path("config/worker.json"))
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--notifications", action="store_true")
    args = parser.parse_args()
    try:
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        return supervise(args.config, args.env_file, notifications=args.notifications, stop=stop)
    except Exception:
        print(json.dumps({"error": "SUPERVISOR_FAILED"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
