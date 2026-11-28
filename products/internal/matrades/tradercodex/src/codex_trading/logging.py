"""JSON events with an allowlist: raw text, exception messages and secrets are suppressed."""

import json
import logging
from datetime import UTC, datetime
from enum import StrEnum
from typing import TextIO
from uuid import UUID

from codex_trading.models import ExecutionMode, Symbol
from codex_trading.mt5.errors import ErrorKind


class LogEvent(StrEnum):
    CONFIG_VALIDATED = "config_validated"
    JOURNAL_INITIALIZED = "journal_initialized"
    FOUNDATION_STATUS = "foundation_status"
    OPERATION_FAILED = "operation_failed"
    DECISION_RECORDED = "decision_recorded"
    MT5_CONNECTED = "mt5_connected"
    MT5_DISCONNECTED = "mt5_disconnected"
    MT5_DISCONNECT_FAILED = "mt5_disconnect_failed"
    MT5_REQUEST_FAILED = "mt5_request_failed"
    MT5_RETRY = "mt5_retry"
    MT5_HISTORY_STORED = "mt5_history_stored"
    CALENDAR_STARTED = "calendar_started"
    CALENDAR_COLLECTED = "calendar_collected"
    CALENDAR_UNAVAILABLE = "calendar_unavailable"
    CALENDAR_STOPPED = "calendar_stopped"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, str] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": logging.getLevelName(record.levelno),
            "event": record.msg.value
            if isinstance(record.msg, LogEvent)
            else "unstructured_log_suppressed",
        }
        for key, kind in (
            ("mode", ExecutionMode),
            ("symbol", Symbol),
            ("correlation_id", UUID),
            ("decision_id", UUID),
            ("error_kind", ErrorKind),
        ):
            value = getattr(record, key, None)
            if isinstance(value, kind):
                payload[key] = str(value)
        if record.exc_info and record.exc_info[0]:
            # Error text/tracebacks can include passwords, tokens, URLs and account details.
            payload["exception"] = "suppressed"
        return json.dumps(payload, ensure_ascii=True, allow_nan=False)


def configure_logging(level: str = "INFO", stream: TextIO | None = None) -> logging.Logger:
    logger = logging.getLogger("codex_trading")
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger
