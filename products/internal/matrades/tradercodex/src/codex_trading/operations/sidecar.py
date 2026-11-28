"""Bounded, independently supervised read-only input processes."""

import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from codex_trading.operations.monitoring import OperationsStore


class ReadProcess:
    def __init__(
        self,
        name: str,
        args: list[str],
        stop_file: Path,
        ops: OperationsStore,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if name not in {"public_sources", "analysis_inputs"}:
            raise ValueError("unknown read-only process")
        self.name, self.args, self.stop_file, self.ops, self.clock = (
            name,
            args,
            stop_file,
            ops,
            clock,
        )
        self.child: subprocess.Popen[bytes] | None = None
        self.retry_at = clock()
        with ops.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS input_process_failures (name TEXT, at TEXT)")

    def tick(self) -> None:
        now = self.clock()
        if self.child is not None and self.child.poll() is None:
            self.ops.health(self.name, "OK", "PROCESS_SUPERVISED", now)
            return
        if self.child is not None:
            self.child.wait(timeout=1)
            self.child = None
            with self.ops.connect() as db:
                db.execute(
                    "INSERT INTO input_process_failures VALUES(?,?)", (self.name, now.isoformat())
                )
                count = db.execute(
                    "SELECT count(*) FROM input_process_failures WHERE name=? AND at>?",
                    (self.name, (now - timedelta(minutes=10)).isoformat()),
                ).fetchone()[0]
            self.retry_at = now + timedelta(seconds=min(60, 2 ** min(count, 6)))
        with self.ops.connect() as db:
            failures = db.execute(
                "SELECT count(*) FROM input_process_failures WHERE name=? AND at>?",
                (self.name, (now - timedelta(minutes=10)).isoformat()),
            ).fetchone()[0]
        if failures > 5:
            self.ops.health(self.name, "BLOCKED", "RESTART_BUDGET_EXHAUSTED", now)
            return
        if now < self.retry_at:
            self.ops.health(self.name, "DEGRADED", "RESTART_BACKOFF", now)
            return
        try:
            self.child = subprocess.Popen(
                self.args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.ops.health(self.name, "DEGRADED", "PROCESS_STARTING", now)
        except OSError:
            with self.ops.connect() as db:
                db.execute(
                    "INSERT INTO input_process_failures VALUES(?,?)", (self.name, now.isoformat())
                )
            self.retry_at = now + timedelta(seconds=30)
            self.ops.health(self.name, "BLOCKED", "PROCESS_START_FAILED", now)

    def close(self) -> None:
        if self.child is None:
            return
        self.stop_file.parent.mkdir(parents=True, exist_ok=True)
        self.stop_file.touch()
        try:
            self.child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.child.terminate()
            try:
                self.child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait(timeout=5)
