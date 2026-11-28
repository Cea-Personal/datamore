"""Fixed 18-case research register/run workflow; never writes runtime approvals."""

import argparse
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from codex_trading.assurance.models import CurrentCosts
from codex_trading.config import Settings
from codex_trading.execution.worker import FRAMES
from codex_trading.intelligence.data import read_series
from codex_trading.intelligence.models import (
    REQUIRED_TIMEFRAMES,
    FundamentalBundle,
    IntelligencePolicy,
)
from codex_trading.models import Symbol
from codex_trading.mt5.history import HistoryStore
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.research_data import ResearchArchive, file_digest
from codex_trading.strategies.evidence import implementation_digest
from codex_trading.strategies.models import StrategyManifest, VerificationPlan
from codex_trading.strategies.registry import StrategyCatalog
from codex_trading.strategies.replay import FundamentalSnapshot, bundle_at
from codex_trading.strategies.verification import verify_strategy


def required_history_issue(symbol: Symbol, issue: str) -> bool:
    """Only an explicitly identified optional M5 defect is supplementary.

    Unknown formats and unknown timeframe labels remain blocking.
    """
    parts = issue.split(":")
    return parts[0] == symbol.value and not (len(parts) >= 3 and parts[1] == "M5")


def register(dataset: Path, registry: Path, policy_file: Path, output: Path, now: datetime) -> Path:
    """Freeze the complete experiment before reading candle data or testing holdouts."""
    manifest = ResearchArchive.model_validate_json((dataset / "manifest.json").read_text())
    if manifest.requested_end > now:
        raise ValueError("future research data")
    catalog = StrategyCatalog.load(registry)
    if len(catalog.manifest.strategies) != 6 or any(
        set(s.symbols) != set(Symbol) for s in catalog.manifest.strategies
    ):
        raise ValueError("six hypotheses across all three instruments required")
    IntelligencePolicy.model_validate_json(policy_file.read_text())
    # Reserve the first year for indicator warmup. Insufficient intervals remain
    # blocked, rather than shortening the warmup or fishing for favourable dates.
    start = manifest.requested_start + timedelta(days=365)
    end = manifest.requested_end
    if end - start < timedelta(days=300):
        raise ValueError("at least 665 elapsed days needed for this fixed protocol")
    split1, split2 = start + (end - start) / 2, start + (end - start) * 3 / 4
    plan = VerificationPlan(
        development={"start": start, "end": split1},
        out_of_sample={"start": split1, "end": split2},
        walk_forward=({"start": split2, "end": end},),
        declared_at=now,
        criteria_reference="fixed-18-case-retrospective-v1",
        min_oos_trades=50,
        min_profit_factor=1.2,
        max_drawdown_fraction=0.10,
    )
    directory = output / (now.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "registry.json").write_text(catalog.manifest.model_dump_json(), encoding="utf-8")
    (directory / "policy.json").write_text(policy_file.read_text(), encoding="utf-8")
    (directory / "plan.json").write_text(plan.model_dump_json(), encoding="utf-8")
    protocol = {
        "registered_at": now.isoformat(),
        "dataset": str(dataset.resolve()),
        "dataset_manifest_sha256": file_digest(dataset / "manifest.json"),
        "implementation_sha256": implementation_digest(),
        "prior_holdout_access": "UNKNOWN",
        "research_class": "RETROSPECTIVE_EXPLORATORY",
        "files": {
            name: file_digest(directory / name)
            for name in ("registry.json", "policy.json", "plan.json")
        },
        "activation_allowed": False,
    }
    (directory / "protocol.json").write_text(json.dumps(protocol, indent=2), encoding="utf-8")
    return directory


def run(directory: Path, now: datetime) -> dict[str, object]:
    protocol = json.loads((directory / "protocol.json").read_text())
    if (
        now < datetime.fromisoformat(protocol["registered_at"])
        or implementation_digest() != protocol["implementation_sha256"]
    ):
        raise ValueError("protocol execution date or code mismatch")
    for name, expected in protocol["files"].items():
        if (
            name not in {"registry.json", "policy.json", "plan.json"}
            or file_digest(directory / name) != expected
        ):
            raise ValueError("frozen protocol changed")
    if (directory / "run-started.json").exists():
        raise ValueError("experiment already attempted; preserve its outcomes")
    with (directory / "run-started.json").open("x", encoding="utf-8") as stream:
        json.dump(
            {
                "started_at": now.isoformat(),
                "protocol_sha256": file_digest(directory / "protocol.json"),
            },
            stream,
        )
    dataset = Path(protocol["dataset"])
    if file_digest(dataset / "manifest.json") != protocol["dataset_manifest_sha256"]:
        raise ValueError("dataset manifest changed")
    manifest = ResearchArchive.model_validate_json((dataset / "manifest.json").read_text())
    for name, expected in manifest.files.items():
        if file_digest(dataset / name) != expected:
            raise ValueError("dataset content changed")
    # Explicit research deserialization; the runtime loader still rejects research paths.
    catalog = StrategyCatalog(
        StrategyManifest.model_validate_json((directory / "registry.json").read_text())
    )
    policy = IntelligencePolicy.model_validate_json((directory / "policy.json").read_text())
    plan = VerificationPlan.model_validate_json((directory / "plan.json").read_text())
    observations = json.loads((dataset / "observations.json").read_text())
    snapshots = tuple(
        FundamentalSnapshot.model_validate(s)
        for s in json.loads((dataset / "fundamentals.json").read_text())
    )
    cases: list[dict[str, object]] = []
    store = HistoryStore(dataset / "history")
    for symbol in Symbol:
        for spec in catalog.manifest.strategies:
            case: dict[str, object] = {
                "symbol": symbol.value,
                "strategy_id": spec.strategy_id,
                "version": spec.version,
            }
            reasons = []
            costs = observations.get("costs", {}).get(symbol.value)
            if not costs or not CurrentCosts.model_validate(costs).costs.verified:
                reasons.append("VERIFIED_INSTRUMENT_COSTS_MISSING")
            if not snapshots:
                reasons.append("POINT_IN_TIME_FUNDAMENTALS_MISSING")
            if any(required_history_issue(symbol, i) for i in manifest.incomplete_inputs):
                reasons.append("HISTORICAL_SESSION_OR_CANDLE_COMPLETENESS_UNESTABLISHED")
            if protocol["prior_holdout_access"] != "NONE":
                reasons.append("PRIOR_HOLDOUT_ACCESS_UNKNOWN_EXPLORATORY_ONLY")
            case["input_issues"] = reasons
            if any(r != "PRIOR_HOLDOUT_ACCESS_UNKNOWN_EXPLORATORY_ONLY" for r in reasons):
                case["status"] = "BLOCKED_MISSING_INPUTS"
            else:
                frames = tuple(
                    f
                    for tf in FRAMES
                    if (f := read_series(store, manifest.account_ref, symbol, tf, now, replay=True))
                    is not None
                )
                if not set(REQUIRED_TIMEFRAMES) <= {frame.timeframe for frame in frames}:
                    case.update(
                        status="BLOCKED_MISSING_INPUTS",
                        input_issues=[*reasons, "REQUIRED_TIMEFRAME_MISSING"],
                    )
                else:
                    report = verify_strategy(
                        spec,
                        frames,
                        FundamentalBundle(),
                        CurrentCosts.model_validate(costs).costs,
                        plan,
                        now,
                        now + timedelta(days=30),
                        policy,
                        fundamental_source=lambda at: bundle_at(snapshots, at),
                        fundamental_history_sha256=manifest.files["fundamentals.json"],
                    )
                    if reasons:
                        from codex_trading.strategies.evidence import report_digest

                        report = report.model_copy(
                            update={
                                "reliable": False,
                                "passed": False,
                                "data_quality_issues": (*report.data_quality_issues, *reasons),
                            }
                        )
                        report = report.model_copy(update={"report_sha256": report_digest(report)})
                    name = symbol.value + "-" + spec.strategy_id + "-" + spec.version + ".json"
                    (directory / name).write_text(report.model_dump_json(), encoding="utf-8")
                    case.update(
                        status="REVIEWABLE_EVIDENCE"
                        if report.passed
                        else "REJECTED_OR_EXPLORATORY",
                        report=name,
                        trades=report.out_of_sample.metrics.trades,
                        expectancy=report.out_of_sample.metrics.net_expectancy,
                        trades_per_day=report.out_of_sample.metrics.trades_per_day,
                    )
            cases.append(case)
    result: dict[str, object] = {
        "at": now.isoformat(),
        "cases": cases,
        "case_count": len(cases),
        "activation_allowed": False,
        "trading_enabled": False,
    }
    temporary = directory / "results.partial"
    temporary.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    os.replace(temporary, directory / "results.json")
    lines = [
        "# Strategy research results",
        "",
        "Research evidence only. No versions activated.",
        "",
    ]
    lines += [
        f"- {c['symbol']} / {c['strategy_id']}@{c['version']}: {c['status']} — {c['input_issues']}"
        for c in cases
    ]
    (directory / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Register and run fixed strategy research; no activation"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    reg = sub.add_parser("register")
    reg.add_argument("--dataset", type=Path, required=True)
    reg.add_argument("--registry", type=Path, default=Path("config/strategies.json"))
    reg.add_argument("--policy", type=Path, default=Path("config/intelligence.json"))
    run_cmd = sub.add_parser("run")
    run_cmd.add_argument("--experiment", type=Path, required=True)
    args = parser.parse_args()
    try:
        root = Settings(_env_file=None).research_root.resolve()
        now = datetime.now(UTC)
        if args.command == "register":
            if not args.dataset.resolve().is_relative_to(root / "intake"):
                raise ValueError("import a verified archive first")
            directory = register(
                args.dataset, args.registry, args.policy, root / "experiments", now
            )
            print(json.dumps({"experiment": str(directory), "trading_enabled": False}))
        else:
            if not args.experiment.resolve().is_relative_to(root / "experiments"):
                raise ValueError("registered research experiment required")
            with ProcessLock("research-" + file_digest(args.experiment / "protocol.json")[:32]):
                print(json.dumps(run(args.experiment, now)))
        return 0
    except Exception:
        print('{"error":"REGISTERED_RESEARCH_FAILED","trading_enabled":false}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
