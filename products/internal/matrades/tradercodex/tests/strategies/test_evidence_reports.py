"""Fabricated evidence here exercises gates only; never persisted as project validation."""

import json
import sqlite3
from datetime import timedelta

import pytest
from pydantic import ValidationError

from codex_trading.intelligence.models import Direction, IntelligencePolicy, Regime
from codex_trading.intelligence.structure import identifier
from codex_trading.models import ExecutionMode, Symbol
from codex_trading.strategies.cli import main
from codex_trading.strategies.evidence import implementation_digest, performance, report_digest
from codex_trading.strategies.models import (
    Authorization,
    Family,
    SelectionResult,
    StrategyManifest,
    StrategyState,
    StrategyValidation,
    TradeOutcome,
    VerificationWindow,
)
from codex_trading.strategies.registry import StrategyCatalog, specification_digest
from codex_trading.strategies.report import save_artifact, validation_markdown
from codex_trading.strategies.selection import StrategySelector


@pytest.fixture
def approved_fixture(spec_for, plan, costs, now):
    spec = spec_for(Family.TREND_PULLBACK)

    def window(period):
        outcomes = tuple(
            TradeOutcome(
                signal_id=identifier("MOCK_ONLY", period.start, i),
                entered_at=period.start + timedelta(minutes=15 * i),
                exited_at=period.start + timedelta(minutes=15 * i + 5),
                direction=Direction.BULLISH,
                entry=100.0,
                exit=102.0 if i % 5 < 3 else 99.0,
                lots=0.02,
                gross_pnl=2.5 if i % 5 < 3 else -0.5,
                trading_costs=0.5,
                net_pnl=2.0 if i % 5 < 3 else -1.0,
                initial_risk=1.0,
                net_r=2.0 if i % 5 < 3 else -1.0,
                outcome="MOCK_ONLY",
                session="LONDON",
                regime=Regime.BULLISH,
                partial_exits=0,
                ambiguous=False,
            )
            for i in range(20)
        )
        equity = [costs.cash]
        for trade in outcomes:
            equity.append(equity[-1] + trade.net_pnl)
        metrics = performance(
            outcomes, tuple(equity), (period.end - period.start).total_seconds() / 86400
        )
        return VerificationWindow(
            period=period,
            outcomes=outcomes,
            metrics=metrics,
            by_session={"LONDON": metrics},
            by_regime={Regime.BULLISH: metrics},
            issues=(),
            equity=tuple(equity),
        )

    report = StrategyValidation(
        report_sha256="0" * 64,
        strategy_id=spec.strategy_id,
        strategy_version=spec.version,
        specification_sha256=specification_digest(spec),
        symbol=Symbol.EURUSD,
        created_at=now,
        expires_at=now + timedelta(days=30),
        data_sha256="a" * 64,
        data_provider="MOCK_OPERATOR_SOURCE_FOR_GATE_TEST_ONLY",
        code_sha256=implementation_digest(),
        costs=costs.model_copy(update={"verified": True}),
        plan=plan,
        development=window(plan.development),
        out_of_sample=window(plan.out_of_sample),
        walk_forward=(),
        condition_bounds={
            "atr_fraction": (0.001, 0.1),
            "adx": (20.0, 50.0),
            "relative_volume": (1.0, 3.0),
        },
        data_quality_issues=(),
        reliable=True,
        passed=True,
        limitations=("FABRICATED UNIT TEST EVIDENCE; NOT ACTUAL PERFORMANCE",),
    )
    report = report.model_copy(update={"report_sha256": report_digest(report)})
    spec = spec.model_copy(
        update={"state": StrategyState.PAPER, "validation_references": (report.report_sha256,)}
    )
    authorization = Authorization(
        strategy_id=spec.strategy_id,
        version=spec.version,
        specification_sha256=specification_digest(spec),
        symbol=Symbol.EURUSD,
        mode=ExecutionMode.PAPER,
        approved_at=now + timedelta(seconds=30),
        expires_at=now + timedelta(hours=1),
        operator_reference="MOCK_OPERATOR_AUTHORIZATION",
        validation_sha256=report.report_sha256,
    )
    return spec, report, authorization


def test_authorized_exact_version_can_propose_but_never_execute(approved_fixture, context_for, now):
    spec, report, authorization = approved_fixture
    manifest = StrategyManifest(strategies=(spec,), authorizations=(authorization,))
    result = StrategySelector(StrategyCatalog(manifest), (report,)).select(
        context_for(), now + timedelta(minutes=1)
    )
    assert len(result.candidates) == 1
    assert not result.candidates[0].executable
    assert not result.candidates[0].research_only
    assert (
        not StrategySelector(StrategyCatalog(manifest), (report,))
        .select(context_for(), now + timedelta(minutes=1), mode=ExecutionMode.DEMO)
        .candidates
    )


@pytest.mark.parametrize(
    "change",
    ["expired", "digest", "costs", "source", "negative", "sample", "bounds", "code", "version"],
)
def test_evidence_failures_block_even_with_operator_reference(
    change, approved_fixture, context_for, now
):
    spec, report, authorization = approved_fixture
    if change == "expired":
        report = report.model_copy(update={"expires_at": now + timedelta(seconds=10)})
    elif change == "digest":
        report = report.model_copy(update={"data_provider": "ALTERED"})
    elif change == "costs":
        report = report.model_copy(
            update={"costs": report.costs.model_copy(update={"verified": False})}
        )
    elif change == "source":
        report = report.model_copy(update={"data_provider": "SYNTHETIC_TEST_ONLY"})
    elif change in {"negative", "sample"}:
        window = report.out_of_sample
        metrics = window.metrics.model_copy(
            update={"net_expectancy": -1.0} if change == "negative" else {"trades": 1}
        )
        report = report.model_copy(
            update={"out_of_sample": window.model_copy(update={"metrics": metrics})}
        )
    elif change == "bounds":
        report = report.model_copy(
            update={"condition_bounds": {**report.condition_bounds, "adx": (60.0, 70.0)}}
        )
    elif change == "code":
        report = report.model_copy(update={"code_sha256": "f" * 64})
    elif change == "version":
        report = report.model_copy(update={"strategy_version": "9.0.0"})
    if change != "digest":
        report = report.model_copy(update={"report_sha256": report_digest(report)})
        spec = spec.model_copy(update={"validation_references": (report.report_sha256,)})
        authorization = authorization.model_copy(update={"validation_sha256": report.report_sha256})
    result = StrategySelector(
        StrategyCatalog(StrategyManifest(strategies=(spec,), authorizations=(authorization,))),
        (report,),
    ).select(context_for(), now + timedelta(minutes=1))
    assert not result.candidates and result.rejections


def test_append_only_reports_and_manifest_snapshot(approved_fixture, tmp_path):
    spec, report, authorization = approved_fixture
    manifest = StrategyManifest(strategies=(spec,), authorizations=(authorization,))
    directory = save_artifact(report, manifest, tmp_path)
    assert save_artifact(report, manifest, tmp_path) == directory
    assert StrategyValidation.model_validate_json((directory / "report.json").read_text()) == report
    assert "not activate" in validation_markdown(report)
    with sqlite3.connect(tmp_path / "audit.sqlite") as db:
        assert db.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 1
        for table in ("artifacts", "manifests"):
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.execute(f"DELETE FROM {table}")
    (directory / "report.json").write_text("altered")
    with pytest.raises(ValueError, match="collision"):
        save_artifact(report, manifest, tmp_path)


def test_scan_cli_and_failures(tmp_path, context_for, spec_for, now, monkeypatch, capsys):
    monkeypatch.setenv("CODEX_TRADING_RESEARCH_ROOT", str(tmp_path / "research"))
    manifest = StrategyManifest(strategies=(spec_for(Family.TREND_PULLBACK),))
    registry = tmp_path / "registry.json"
    registry.write_text(manifest.model_dump_json())
    policy = tmp_path / "policy.json"
    policy.write_text(IntelligencePolicy().model_dump_json())
    outlook = tmp_path / "outlook.json"
    outlook.write_text(context_for().model_dump_json())
    args = [
        "--registry",
        str(registry),
        "--intelligence-policy",
        str(policy),
        "--output-root",
        str(tmp_path / "research"),
        "scan",
        "--outlook",
        str(outlook),
        "--as-of",
        now.isoformat(),
        "--research",
    ]
    assert main(args) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["trading_enabled"] is False
    from pathlib import Path

    result = SelectionResult.model_validate_json(
        (Path(output["directory"]) / "report.json").read_text()
    )
    assert len(result.candidates) == 1
    outlook.write_text("malformed with secret_should_not_print")
    assert main(args) == 2
    assert "secret_should_not_print" not in capsys.readouterr().out


def test_trade_accounting_and_partial_duplication_rejected(approved_fixture):
    _, report, _ = approved_fixture
    trade = report.out_of_sample.outcomes[0]
    with pytest.raises(ValidationError, match="accounting"):
        TradeOutcome.model_validate({**trade.model_dump(), "net_pnl": 9000.0})
    with pytest.raises(ValidationError, match="duplicate"):
        VerificationWindow.model_validate(
            {**report.out_of_sample.model_dump(), "outcomes": (trade, trade)}
        )


def test_verify_cli_uses_existing_history_reader(
    tmp_path, now, source, costs, plan, spec_for, monkeypatch, capsys
):
    from codex_trading.intelligence.models import FundamentalBundle
    from codex_trading.strategies import cli
    from tests.strategies.test_verification import history

    monkeypatch.setenv("CODEX_TRADING_RESEARCH_ROOT", str(tmp_path / "research"))
    monkeypatch.setattr(
        cli,
        "read_series",
        lambda store, account, symbol, tf, stamp, replay: (
            history(now, source) if tf.value == "M15" else None
        ),
    )
    files = {
        "registry": StrategyManifest(strategies=(spec_for(Family.TREND_PULLBACK),)),
        "policy": IntelligencePolicy(),
        "costs": costs,
        "plan": plan,
        "fundamentals": FundamentalBundle(),
    }
    for name, model in files.items():
        (tmp_path / f"{name}.json").write_text(model.model_dump_json())
    args = [
        "--registry",
        str(tmp_path / "registry.json"),
        "--intelligence-policy",
        str(tmp_path / "policy.json"),
        "--output-root",
        str(tmp_path / "research"),
        "verify",
        "--strategy-id",
        "trend-pullback",
        "--version",
        "1.0.0",
        "--symbol",
        "EURUSD",
        "--account-ref",
        "a" * 64,
        "--history-root",
        str(tmp_path / "history"),
        "--costs",
        str(tmp_path / "costs.json"),
        "--plan",
        str(tmp_path / "plan.json"),
        "--fundamentals",
        str(tmp_path / "fundamentals.json"),
        "--created-at",
        now.isoformat(),
        "--expires-at",
        (now + timedelta(days=30)).isoformat(),
    ]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["trading_enabled"] is False
    args[args.index("1.0.0")] = "unknown-version"
    assert main(args) == 2


def test_joint_group_cannot_be_replaced_by_overall_metrics(approved_fixture, context_for, now):
    spec, report, authorization = approved_fixture
    # Overall evidence is bullish; merely naming a compatible bearish regime cannot reuse it.
    result = StrategySelector(
        StrategyCatalog(StrategyManifest(strategies=(spec,), authorizations=(authorization,))),
        (report,),
    ).select(context_for(direction=Direction.BEARISH), now + timedelta(minutes=1))
    assert not result.candidates
    assert any(
        "joint_session_regime" in reason
        for reasons in result.rejections.values()
        for reason in reasons
    )
