"""Offline assurance of supplied snapshots. Does not initialize or connect to MT5."""

import argparse
import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from codex_trading.assurance.engine import TradeAssuranceEngine
from codex_trading.assurance.models import AssurancePolicy, AssuranceReport, AssuranceRequest
from codex_trading.assurance.store import SQLiteAssuranceJournal
from codex_trading.config import Settings
from codex_trading.intelligence.models import IntelligencePolicy
from codex_trading.models import ExecutionMode, as_utc
from codex_trading.strategies.models import StrategyValidation
from codex_trading.strategies.registry import StrategyCatalog


def markdown(report: AssuranceReport) -> str:
    lines = [
        f"# Trade Assurance — {report.instrument}",
        f"{report.strategy_id}@{report.strategy_version} / {report.direction} / {report.regime}",
        f"Assessed {report.assessed_at.isoformat()}; valid until {report.valid_until.isoformat()}",
        f"Decision: **{report.decision}**. Evidence rating: **{report.confidence_rating}**.",
        f"Entry zone {report.entry_zone}; current side price {report.current_entry}; "
        f"stop {report.stop_loss}; targets {report.targets}; R/R {report.reward_risk}.",
        f"Observed historical win rate: {report.evidence.historical_win_rate}; "
        f"descriptive interval {report.evidence.historical_win_rate_interval}.",
        f"Probability: **{report.probability.status}**. No model percentage is established.",
        f"Expected net R: {report.expected_value.expected_net_return}; "
        f"block-bootstrap interval {report.expected_value.uncertainty_interval}.",
        "Reasons:",
        *("- " + reason for reason in report.reasons),
        "Limitations:",
        *("- " + item for item in report.limitations),
        f"Report hash: {report.report_id}; input hash: {report.input_sha256}.",
        "No portfolio allocation or execution is authorized.",
    ]
    return "\n\n".join(lines) + "\n"


def write_report(report: AssuranceReport, root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    destination = root / report.report_id
    payload = report.model_dump_json(indent=2)
    if destination.exists():
        if (destination / "report.json").read_text(encoding="utf-8") != payload:
            raise ValueError("assurance artifact identity collision")
        return destination
    with TemporaryDirectory(dir=root, prefix=".assurance-") as temporary:
        stage = Path(temporary) / "report"
        stage.mkdir()
        (stage / "report.json").write_text(payload, encoding="utf-8")
        (stage / "report.md").write_text(markdown(report), encoding="utf-8")
        stage.rename(destination)
    return destination


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline Trade Assurance; no execution")
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=Path("config/strategies.json"))
    parser.add_argument("--evidence", type=Path, action="append", default=[])
    parser.add_argument("--policy", type=Path, default=Path("config/assurance.json"))
    parser.add_argument(
        "--intelligence-policy", type=Path, default=Path("config/intelligence.json")
    )
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--mode", choices=["PAPER", "DEMO"], default="PAPER")
    parser.add_argument("--journal", type=Path, default=Path("var/assurance.sqlite3"))
    parser.add_argument("--report-root", type=Path, default=Path("var/assurance-reports"))
    args = parser.parse_args(argv)
    try:
        settings = Settings(_env_file=None)
        if any(
            p.resolve().is_relative_to(settings.research_root.resolve())
            for p in (args.registry, args.policy, *args.evidence)
        ):
            raise ValueError(
                "assurance requires explicit operator-owned configuration and reviewed evidence"
            )
        request = AssuranceRequest.model_validate_json(args.request.read_text(encoding="utf-8"))
        records = tuple(
            StrategyValidation.model_validate_json(p.read_text(encoding="utf-8"))
            for p in args.evidence
        )
        journal = SQLiteAssuranceJournal(args.journal)
        engine = TradeAssuranceEngine(
            StrategyCatalog.load(args.registry),
            records,
            AssurancePolicy.model_validate_json(args.policy.read_text(encoding="utf-8")),
            journal,
            IntelligencePolicy.model_validate_json(
                args.intelligence_policy.read_text(encoding="utf-8")
            ),
        )
        report = engine.evaluate(
            request, as_utc(datetime.fromisoformat(args.as_of)), mode=ExecutionMode(args.mode)
        )
        directory = write_report(report, args.report_root)
        print(
            json.dumps(
                {
                    "report_id": report.report_id,
                    "decision": report.decision,
                    "rating": report.confidence_rating,
                    "directory": str(directory),
                    "trading_enabled": False,
                }
            )
        )
        return 0  # Assessment was persisted, including rejection; never means trade approval.
    except Exception:
        print(json.dumps({"error": "assurance_failed", "trading_enabled": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
