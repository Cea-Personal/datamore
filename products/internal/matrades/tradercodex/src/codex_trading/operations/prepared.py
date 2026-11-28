"""The single account-bound prepared environment used by startup and data export."""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ENVIRONMENT_KEYS = {
    "CODEX_TRADING_MODE",
    "CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE",
    "CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_REFERENCE",
    "CODEX_TRADING_MT5__READ_ONLY__BAR_ANCHORS",
    "CODEX_TRADING_MT5__READ_ONLY__SCHEDULE_FILE",
    "CODEX_TRADING_MT5__READ_ONLY__SYMBOL_OVERRIDES",
}


@contextmanager
def prepared_environment() -> Iterator[dict[str, Any]]:
    report = json.loads(Path("config/paper-setup.windows.json").read_text(encoding="utf-8"))
    environment = report["environment"]
    if set(environment) != ENVIRONMENT_KEYS or environment["CODEX_TRADING_MODE"] != "PAPER":
        raise ValueError("invalid PAPER environment overlay")
    generated = (Path.cwd() / "config/paper-generated").resolve()
    for field in ("worker_config", "news_config", "calendar_config"):
        if not Path(report[field]).resolve().is_relative_to(generated):
            raise ValueError("prepared configuration path outside generated directory")
    previous = {key: os.environ.get(key) for key in environment}
    try:
        os.environ.update(environment)
        yield report
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
