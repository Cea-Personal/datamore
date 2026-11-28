"""Offline foundation tools and explicit read-only MT5 diagnostics. No trading command."""

import argparse
import json
from collections.abc import Sequence

from codex_trading.config import Settings, configuration_digest, load_production_config
from codex_trading.logging import LogEvent, configure_logging
from codex_trading.models import Symbol
from codex_trading.mt5.diagnostics import COMMANDS, diagnostic
from codex_trading.mt5.schemas import Timeframe
from codex_trading.persistence import SQLiteJournal


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Codex Trading foundation and read-only MT5 tools")
    parser.add_argument("--env-file", default=None, help="Explicit optional dotenv path")
    parser.add_argument("command", choices=("check-config", "init-db", "status", *COMMANDS))
    parser.add_argument("--symbol", choices=[item.value for item in Symbol])
    parser.add_argument("--search", help="Literal catalog search terms separated by commas")
    parser.add_argument("--timeframe", choices=[item.value for item in Timeframe], default="M1")
    parser.add_argument("--start", help="Inclusive ISO timestamp with UTC offset")
    parser.add_argument("--end", help="Exclusive ISO timestamp with UTC offset")
    parser.add_argument("--history-root")
    parser.add_argument("--chunk-bars", type=int, default=1000)
    args = parser.parse_args(argv)
    logger = configure_logging()
    try:
        settings = Settings(_env_file=args.env_file)
        if args.command in COMMANDS:
            configure_logging(settings.log_level)
            return diagnostic(settings, args)
        production = load_production_config(settings)
        logger = configure_logging(settings.log_level)
        if args.command == "init-db":
            with SQLiteJournal(settings.storage.sqlite_path):
                pass
            logger.info(LogEvent.JOURNAL_INITIALIZED, extra={"mode": settings.mode})
        elif args.command == "check-config":
            logger.info(LogEvent.CONFIG_VALIDATED, extra={"mode": settings.mode})
        else:
            print(
                json.dumps(
                    {
                        "stage": "read_only_mt5",
                        "mode": settings.mode.value,
                        "trading_enabled": False,
                        "broker_connected": False,
                        "telegram_connected": False,
                        "strategies": len(production.strategies),
                        "config_sha256": configuration_digest(settings, production),
                    }
                )
            )
            logger.info(LogEvent.FOUNDATION_STATUS, extra={"mode": settings.mode})
        return 0
    except Exception:
        # Never print settings ValidationError inputs, MT5 responses or raw exception text.
        logger.error(LogEvent.OPERATION_FAILED)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
