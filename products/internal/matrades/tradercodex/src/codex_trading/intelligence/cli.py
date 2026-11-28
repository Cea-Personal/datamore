"""Offline report generation from Stage 1 history. Never initializes MT5."""

import argparse
import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from codex_trading.calendar.fundamental import StoredCalendarSource, merge_bundles
from codex_trading.calendar.models import CalendarConfig
from codex_trading.config import Settings
from codex_trading.intelligence.data import read_series
from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.intelligence.fundamental import FileFundamentalSource
from codex_trading.intelligence.models import (
    OBSERVED_TIMEFRAMES,
    FundamentalBundle,
    IntelligencePolicy,
)
from codex_trading.intelligence.report import write_report
from codex_trading.models import Symbol, as_utc
from codex_trading.mt5.history import HistoryStore


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline, sourced market outlook; never orders")
    parser.add_argument("--env-file")
    parser.add_argument("--config", type=Path, default=Path("config/intelligence.json"))
    parser.add_argument("--history-root", type=Path)
    parser.add_argument("--account-ref", required=True)
    parser.add_argument("--symbol", choices=[s.value for s in Symbol] + ["ALL"], default="ALL")
    parser.add_argument("--as-of", required=True, help="Aware ISO UTC analysis cutoff")
    parser.add_argument("--fundamentals", type=Path)
    parser.add_argument(
        "--calendar-config", type=Path, help="Explicit optional read-only calendar store"
    )
    parser.add_argument("--output-root", type=Path, default=Path("research/output/intelligence"))
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args(argv)
    try:
        settings = Settings(_env_file=args.env_file)
        cutoff = as_utc(datetime.fromisoformat(args.as_of))
        policy = IntelligencePolicy.model_validate_json(args.config.read_text(encoding="utf-8"))
        store = HistoryStore(args.history_root or settings.storage.parquet_root / "mt5")
        symbols = tuple(Symbol) if args.symbol == "ALL" else (Symbol(args.symbol),)
        calendar_source = (
            StoredCalendarSource(
                CalendarConfig.model_validate_json(args.calendar_config.read_text())
            )
            if args.calendar_config
            else None
        )
        output = []
        for symbol in symbols:
            series = tuple(
                item
                for tf in OBSERVED_TIMEFRAMES
                if (
                    item := read_series(
                        store, args.account_ref, symbol, tf, cutoff, replay=args.replay
                    )
                )
                is not None
            )
            bundle = (
                FileFundamentalSource(args.fundamentals).collect(symbol, cutoff)
                if args.fundamentals
                else None
            )
            if calendar_source:
                bundle = merge_bundles(
                    bundle or FundamentalBundle(), calendar_source.collect(symbol, cutoff)
                )
            report = MarketIntelligenceEngine(policy).analyze(
                symbol, series, cutoff, bundle, replay=args.replay
            )
            directory = write_report(report, series, args.output_root)
            output.append(
                {
                    "symbol": symbol.value,
                    "report_id": report.report_id,
                    "ready": report.ready,
                    "directory": str(directory),
                }
            )
        print(json.dumps({"reports": output, "trading_enabled": False}))
        return 0  # Success means report produced, not a trade or readiness approval.
    except Exception:
        print(json.dumps({"error": "intelligence_report_failed", "trading_enabled": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
