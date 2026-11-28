"""Explicit calendar diagnostics/collection. No command connects to a broker."""

import argparse
import json
import logging
import os
import signal
import tempfile
import threading
from collections.abc import Sequence
from datetime import timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from codex_trading.calendar.collector import CalendarCollector, utc_now
from codex_trading.calendar.fundamental import StoredCalendarSource
from codex_trading.calendar.models import CalendarConfig, CalendarFailure
from codex_trading.calendar.parser import aware
from codex_trading.calendar.store import CalendarStore, import_legacy_archive
from codex_trading.intelligence.models import FundamentalBundle
from codex_trading.logging import JsonFormatter, LogEvent
from codex_trading.models import Symbol
from codex_trading.operations.lock import ProcessLock


def run_collector(collector: CalendarCollector, stop: threading.Event) -> int:
    """One collector per OS user; bounded failures and interruptible graceful shutdown."""
    failures = 0
    with ProcessLock("calendar-collector"):
        log_path = collector.config.database.parent / "logs" / "calendar.jsonl"
        if log_path.is_symlink() or log_path.parent.is_symlink():
            raise ValueError("unsafe calendar log path")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        handler.setFormatter(JsonFormatter())
        logger = logging.Logger("codex_calendar")
        logger.addHandler(handler)
        logger.info(LogEvent.CALENDAR_STARTED)
        print('{"event":"CALENDAR_STARTED","trading_enabled":false}', flush=True)
        try:
            while not stop.is_set():
                try:
                    snap = collector.collect()
                    failures = 0
                    logger.info(LogEvent.CALENDAR_COLLECTED)
                    print(
                        json.dumps(
                            {
                                "event": "CALENDAR_COLLECTED",
                                "at": collector.clock().isoformat(),
                                "checked_at": snap.collected_at.isoformat(),
                                "snapshot_id": snap.snapshot_id,
                            }
                        ),
                        flush=True,
                    )
                    if collector.config.history_days:
                        now = collector.clock()
                        result = collector.backfill(
                            now - timedelta(days=collector.config.history_days), now
                        )
                        print(
                            json.dumps(
                                {
                                    "event": "CALENDAR_BACKFILL",
                                    "downloaded_weeks": len(result.downloaded_weeks),
                                    "missing_weeks": len(result.missing_weeks),
                                    "complete": result.complete,
                                }
                            ),
                            flush=True,
                        )
                except CalendarFailure as error:
                    logger.warning(LogEvent.CALENDAR_UNAVAILABLE)
                    print(
                        json.dumps({"event": "CALENDAR_UNAVAILABLE", "code": error.code}),
                        flush=True,
                    )
                    if error.code != "COOLDOWN":
                        failures += 1
                    if failures >= collector.config.max_consecutive_failures:
                        return 2
                stop.wait(
                    min(collector.config.refresh_seconds, collector.config.request_interval_seconds)
                )
            return 0
        finally:
            logger.info(LogEvent.CALENDAR_STOPPED)
            logger.removeHandler(handler)
            handler.close()
            print('{"event":"CALENDAR_STOPPED","trading_enabled":false}', flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Forex Factory calendar; network opt-in")
    parser.add_argument(
        "command",
        choices=(
            "check",
            "status",
            "collect",
            "backfill",
            "import-archive",
            "export",
            "run",
            "reset-failures",
        ),
    )
    parser.add_argument("--config", type=Path, default=Path("config/forex-factory.json"))
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--accept-retrospective-coverage", action="store_true")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--as-of")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path, default=Path("var/fundamentals-calendar.json"))
    args = parser.parse_args(argv)
    try:
        if "research" in args.config.resolve().parts:
            raise ValueError("calendar settings require reviewed configuration")
        config = CalendarConfig.model_validate_json(args.config.read_text(encoding="utf-8"))
        if args.command == "check":
            print(
                json.dumps(
                    {
                        "configuration": "VALID",
                        "collection_enabled": config.enabled,
                        "network_used": False,
                        "trading_enabled": False,
                    }
                )
            )
            return 0
        if args.command in {"collect", "backfill", "run"} and (
            not args.allow_network or not config.enabled
        ):
            raise CalendarFailure("EXPLICIT_NETWORK_OPT_IN_REQUIRED")
        store = CalendarStore(config.database)
        collector = CalendarCollector(config, store=store)
        if args.command == "status":
            print(json.dumps(store.status(aware(args.as_of) if args.as_of else utc_now())))
        elif args.command == "collect":
            snap = collector.collect()
            print(
                json.dumps(
                    {
                        "snapshot_id": snap.snapshot_id,
                        "events": len(snap.events),
                        "coverage_verified": snap.coverage_verified,
                        "trading_enabled": False,
                    }
                )
            )
        elif args.command == "backfill":
            result = collector.backfill(aware(args.start), aware(args.end))
            print(result.model_dump_json())
            return 0 if result.complete else 2
        elif args.command == "import-archive":
            if not args.input or not config.calendar_timezone:
                raise ValueError("archive input and verified timezone required")
            with args.input.open("rb") as stream:
                raw = stream.read(config.max_response_bytes + 1)
            if len(raw) > config.max_response_bytes:
                raise ValueError("archive too large")
            if args.accept_retrospective_coverage and not config.verified_unfiltered_source:
                raise ValueError("retrospective coverage needs reviewed source scope")
            snap = import_legacy_archive(
                raw,
                collected_at=utc_now(),
                timezone=config.calendar_timezone,
                verified=args.accept_retrospective_coverage,
                covered_currencies=config.covered_currencies,
            )
            store.save(snap, raw)
            print(
                json.dumps(
                    {
                        "snapshot_id": snap.snapshot_id,
                        "retrospective": True,
                        "coverage_verified": snap.coverage_verified,
                    }
                )
            )
        elif args.command == "reset-failures":
            collector.reset_failures()
            print('{"failures_reset":true,"cooldown_preserved":true,"trading_enabled":false}')
        elif args.command == "export":
            cutoff = aware(args.as_of) if args.as_of else utc_now()
            source = StoredCalendarSource(config)
            bundles = [source.collect(symbol, cutoff) for symbol in Symbol]
            bundle = FundamentalBundle(
                facts=tuple(f for b in bundles for f in b.facts),
                feeds=tuple(f for b in bundles for f in b.feeds),
            )
            if args.output.is_symlink() or args.output.parent.is_symlink():
                raise ValueError("unsafe projection path")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=args.output.parent, delete=False
            ) as stream:
                stream.write(bundle.model_dump_json(indent=2))
                temporary = Path(stream.name)
            try:
                os.replace(temporary, args.output)
            finally:
                temporary.unlink(missing_ok=True)
            print(
                json.dumps(
                    {"facts": len(bundle.facts), "calendar_only": True, "trading_enabled": False}
                )
            )
        elif args.command == "run":
            stop = threading.Event()
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: stop.set())
            return run_collector(collector, stop)
        return 0
    except CalendarFailure as error:
        print(json.dumps({"error": error.code, "trading_enabled": False}))
        return 2
    except Exception:
        # Do not echo untrusted archive rows, URLs, file content or configuration inputs.
        print('{"error":"CALENDAR_OPERATION_FAILED","trading_enabled":false}')
        return 2
