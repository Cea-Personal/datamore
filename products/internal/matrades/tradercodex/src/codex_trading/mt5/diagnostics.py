"""Operator-invoked read-only diagnostics; credentials are never command-line arguments."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from codex_trading.config import Settings
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import MT5Error
from codex_trading.mt5.history import HistoryStore, HistorySynchronizer
from codex_trading.mt5.schemas import Timeframe

COMMANDS = (
    "mt5-health",
    "mt5-symbols",
    "mt5-catalog",
    "mt5-clock",
    "mt5-quote",
    "mt5-spec",
    "mt5-account",
    "mt5-positions",
    "mt5-orders",
    "mt5-history-orders",
    "mt5-history-deals",
    "mt5-ticks",
    "mt5-sync",
)


def diagnostic(settings: Settings, args: argparse.Namespace) -> int:
    symbol = Symbol(args.symbol) if args.symbol else None
    start = datetime.fromisoformat(args.start) if args.start else None
    end = datetime.fromisoformat(args.end) if args.end else None
    if args.command in {"mt5-quote", "mt5-spec", "mt5-ticks", "mt5-sync"} and symbol is None:
        raise ValueError("--symbol required")
    if args.command in {"mt5-history-orders", "mt5-history-deals", "mt5-ticks", "mt5-sync"} and (
        start is None or end is None or start.tzinfo is None or end.tzinfo is None or start >= end
    ):
        raise ValueError("aware increasing --start and --end required")
    output: object
    if args.command == "mt5-catalog" and (
        not args.search
        or len(args.search) > 520
        or len(args.search.split(",")) > 8
        or any(not term.strip() or len(term.strip()) > 64 for term in args.search.split(","))
    ):
        raise ValueError("bounded --search terms required")
    try:
        with MT5ReadOnlyAdapter(settings.mt5) as adapter:
            if args.command == "mt5-health":
                health = adapter.health()
                output = health.model_dump(mode="json")
                print(json.dumps(output))
                return 0 if health.identity_verified and health.broker_connected else 2
            if args.command == "mt5-symbols":
                output = {
                    key.value: [item.model_dump(mode="json") for item in values]
                    for key, values in adapter.discover_symbols().items()
                }
            elif args.command == "mt5-catalog":
                matches = adapter.symbol_catalog(args.search)
                output = {
                    "kind": "MT5_SYMBOL_CATALOG_DIAGNOSTIC",
                    "source": "MetaTrader5.symbols_get",
                    "observed_at": datetime.now(UTC).isoformat(),
                    "trading_enabled": False,
                    "executable": False,
                    "matches": matches[:200],
                    "total_matches": len(matches),
                    "truncated": len(matches) > 200,
                }
            elif args.command == "mt5-clock":
                output = {
                    "kind": "MT5_CLOCK_DIAGNOSTIC",
                    "trading_enabled": False,
                    "executable": False,
                    "observations": [
                        adapter.clock_diagnostic(item) for item in ((symbol,) if symbol else Symbol)
                    ],
                }
            elif args.command == "mt5-account":
                output = adapter.account().model_dump(mode="json")
            elif args.command == "mt5-positions":
                output = [item.model_dump(mode="json") for item in adapter.positions()]
            elif args.command == "mt5-orders":
                output = [item.model_dump(mode="json") for item in adapter.pending_orders()]
            elif args.command == "mt5-history-orders" and start and end:
                output = [
                    item.model_dump(mode="json") for item in adapter.historical_orders(start, end)
                ]
            elif args.command == "mt5-history-deals" and start and end:
                output = [
                    item.model_dump(mode="json") for item in adapter.historical_deals(start, end)
                ]
            elif args.command == "mt5-spec" and symbol:
                output = adapter.specification(symbol).model_dump(mode="json")
            elif args.command == "mt5-quote" and symbol:
                output = adapter.current_quote(symbol).model_dump(mode="json")
            elif args.command == "mt5-ticks" and symbol and start and end:
                output = [
                    item.model_dump(mode="json") for item in adapter.ticks(symbol, start, end)
                ]
            elif args.command == "mt5-sync" and symbol and start and end:
                root = (
                    Path(args.history_root)
                    if args.history_root
                    else settings.storage.parquet_root / "mt5"
                )
                result = HistorySynchronizer(adapter, HistoryStore(root)).sync(
                    symbol,
                    Timeframe(args.timeframe),
                    start,
                    end,
                    chunk_bars=args.chunk_bars,
                )
                output = result.model_dump(mode="json")
            else:
                raise ValueError("invalid diagnostic parameters")
    except MT5Error as error:
        print(json.dumps({"error_kind": error.kind.value, "trading_enabled": False}))
        return 2
    print(json.dumps(output))
    return 0
