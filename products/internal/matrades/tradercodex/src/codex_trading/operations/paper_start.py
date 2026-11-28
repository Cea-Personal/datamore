"""Supervise the prepared PAPER stack in the existing interactive Windows session."""

import argparse
import signal
import sys
import threading
from collections.abc import Sequence
from pathlib import Path

from codex_trading.config import Settings
from codex_trading.execution.worker import WorkerConfig
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.monitoring import OperationsStore
from codex_trading.operations.prepared import prepared_environment
from codex_trading.operations.sidecar import ReadProcess
from codex_trading.operations.supervisor import supervise


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepared PAPER stack; broker orders disabled")
    parser.add_argument("--env-file", type=Path, default=Path(".env.windows"))
    parser.add_argument("--notifications", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    processes: list[ReadProcess] = []
    try:
        with prepared_environment() as report:
            settings = Settings(_env_file=args.env_file)
            path = Path(report["worker_config"])
            config = WorkerConfig.model_validate_json(path.read_text(encoding="utf-8"))
            if (
                settings.mode.value != "PAPER"
                or config.execution.mode.value != "PAPER"
                or config.execution.demo_enabled
                or not config.execution.account_ref
            ):
                raise ValueError("PAPER-only launcher")
            if args.notifications and (
                not settings.telegram.bot_token or not settings.telegram.chat_id
            ):
                raise ValueError("local Telegram secrets missing")
            if args.check:
                print('{"prepared_stack":"VALID","broker_connected":false,"trading_enabled":false}')
                return 0
            if (config.state_root / "STOP_REQUESTED").exists():
                raise ValueError("review persistent stop request before restarting")
            stop = threading.Event()
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: stop.set())
            with ProcessLock("paper-stack-" + config.execution.account_ref):
                ops = OperationsStore(config.state_root / "operations.sqlite3")
                definitions = [
                    (
                        "public_sources",
                        "SOURCES_STOP_REQUESTED",
                        [
                            sys.executable,
                            "-u",
                            "-m",
                            "codex_trading.news",
                            "--config",
                            report["news_config"],
                            "--calendar-config",
                            report["calendar_config"],
                            "--allow-network",
                            "--run",
                        ],
                    ),
                    (
                        "analysis_inputs",
                        "ANALYSIS_STOP_REQUESTED",
                        [
                            sys.executable,
                            "-u",
                            "-m",
                            "codex_trading.operations.analysis_worker",
                            "--config",
                            str(path),
                            "--env-file",
                            str(args.env_file),
                        ],
                    ),
                ]
                for name, filename, command in definitions:
                    stop_file = config.state_root / filename
                    stop_file.unlink(missing_ok=True)
                    process = ReadProcess(
                        name, command + ["--stop-file", str(stop_file)], stop_file, ops
                    )
                    processes.append(process)
                    process.tick()
                print(
                    '{"mode":"PAPER","public_sources":"STARTING","broker_orders_enabled":false}',
                    flush=True,
                )

                def maintain() -> None:
                    for process in processes:
                        process.tick()

                try:
                    return supervise(
                        path,
                        args.env_file,
                        notifications=args.notifications,
                        stop=stop,
                        maintenance=maintain,
                    )
                finally:
                    for process in reversed(processes):
                        process.close()
                    processes.clear()
    except Exception:
        print('{"error":"PAPER_START_FAILED","trading_enabled":false}')
        return 2
    finally:
        for process in reversed(processes):
            process.close()


if __name__ == "__main__":
    raise SystemExit(main())
