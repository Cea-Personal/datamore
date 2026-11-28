"""Offline strategy research commands. No MT5 backend imports or activation commands."""

import argparse
import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from codex_trading.config import Settings
from codex_trading.intelligence.data import read_series
from codex_trading.intelligence.models import (
    OBSERVED_TIMEFRAMES,
    FundamentalBundle,
    IntelligencePolicy,
    MarketOutlook,
)
from codex_trading.models import ExecutionMode, Symbol, as_utc
from codex_trading.mt5.history import HistoryStore
from codex_trading.strategies.models import (
    ExecutionCosts,
    SelectionResult,
    StrategyValidation,
    VerificationPlan,
)
from codex_trading.strategies.registry import StrategyCatalog
from codex_trading.strategies.report import save_artifact
from codex_trading.strategies.selection import StrategySelector
from codex_trading.strategies.verification import verify_strategy


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline strategy scan/verification; execution disabled"
    )
    parser.add_argument("--registry", type=Path, default=Path("config/strategies.json"))
    parser.add_argument(
        "--intelligence-policy", type=Path, default=Path("config/intelligence.json")
    )
    parser.add_argument("--output-root", type=Path, default=Path("research/output/strategies"))
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan")
    scan.add_argument("--outlook", type=Path, required=True)
    scan.add_argument("--as-of", required=True)
    scan.add_argument("--mode", choices=["PAPER", "DEMO"], default="PAPER")
    scan.add_argument("--research", action="store_true")
    scan.add_argument("--evidence", type=Path, action="append", default=[])
    verify = sub.add_parser("verify")
    verify.add_argument("--strategy-id", required=True)
    verify.add_argument("--version", required=True)
    verify.add_argument("--symbol", choices=[s.value for s in Symbol], required=True)
    verify.add_argument("--account-ref", required=True)
    verify.add_argument("--history-root", type=Path, required=True)
    verify.add_argument("--fundamentals", type=Path, required=True)
    verify.add_argument("--costs", type=Path, required=True)
    verify.add_argument("--plan", type=Path, required=True)
    verify.add_argument("--created-at", required=True)
    verify.add_argument("--expires-at", required=True)
    args = parser.parse_args(argv)
    try:
        settings = Settings(_env_file=None)
        if not args.output_root.resolve().is_relative_to(settings.research_root.resolve()):
            raise ValueError("artifacts must remain inside configured research output")
        if args.registry.resolve().is_relative_to(settings.research_root.resolve()):
            raise ValueError("registry must be operator-owned outside research output")
        catalog = StrategyCatalog.load(args.registry)
        result: SelectionResult | StrategyValidation
        policy = IntelligencePolicy.model_validate_json(
            args.intelligence_policy.read_text(encoding="utf-8")
        )
        if args.command == "scan":
            if not args.research and any(
                p.resolve().is_relative_to(settings.research_root.resolve()) for p in args.evidence
            ):
                raise ValueError(
                    "runtime evidence must be explicitly reviewed outside research output"
                )
            records = tuple(
                StrategyValidation.model_validate_json(p.read_text(encoding="utf-8"))
                for p in args.evidence
            )
            outlook = MarketOutlook.model_validate_json(args.outlook.read_text(encoding="utf-8"))
            result = StrategySelector(catalog, records, policy).select(
                outlook,
                as_utc(datetime.fromisoformat(args.as_of)),
                mode=ExecutionMode(args.mode),
                research=args.research,
            )
        else:
            spec = catalog.get(args.strategy_id, args.version)
            if spec is None:
                raise ValueError("unknown exact strategy version")
            created = as_utc(datetime.fromisoformat(args.created_at))
            store = HistoryStore(args.history_root)
            frames = tuple(
                item
                for tf in OBSERVED_TIMEFRAMES
                if (
                    item := read_series(
                        store, args.account_ref, Symbol(args.symbol), tf, created, replay=True
                    )
                )
                is not None
            )
            result = verify_strategy(
                spec,
                frames,
                FundamentalBundle.model_validate_json(
                    args.fundamentals.read_text(encoding="utf-8")
                ),
                ExecutionCosts.model_validate_json(args.costs.read_text(encoding="utf-8")),
                VerificationPlan.model_validate_json(args.plan.read_text(encoding="utf-8")),
                created,
                as_utc(datetime.fromisoformat(args.expires_at)),
                policy,
            )
        directory = save_artifact(result, catalog.manifest, args.output_root)
        print(json.dumps({"directory": str(directory), "trading_enabled": False}))
        return 0  # Artifact produced; not validation success or trading approval.
    except Exception:
        print(json.dumps({"error": "strategy_research_failed", "trading_enabled": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
