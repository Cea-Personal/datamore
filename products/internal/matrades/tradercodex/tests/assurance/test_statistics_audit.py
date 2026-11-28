import json
import sqlite3
from datetime import timedelta

import pytest
from pydantic import ValidationError

from codex_trading.assurance.cli import main, write_report
from codex_trading.assurance.models import AssurancePolicy
from codex_trading.assurance.statistics import block_interval, expected_value, wilson_interval
from codex_trading.assurance.store import SQLiteAssuranceJournal, report_digest
from codex_trading.intelligence.models import IntelligencePolicy
from codex_trading.strategies.models import StrategyManifest
from tests.assurance.conftest import reseal


def test_variable_outcome_distribution_includes_partial_and_timeout(assurance_case):
    c = assurance_case
    original = c["record"].out_of_sample.outcomes[0]
    outcomes = tuple(
        original.model_copy(
            update={
                "net_pnl": value,
                "gross_pnl": value + 0.1,
                "net_r": value,
                "outcome": "TIMEOUT_PARTIAL",
                "partial_exits": 1,
            }
        )
        for value in (2.0, -1.0, 0.2)
    )
    result = expected_value(
        (outcomes,),
        c["request"].candidate,
        c["request"].execution.costs,
        101.1,
        0.1,
        c["now"],
        c["policy"],
    )
    current_target_r = (c["request"].candidate.targets[-1] - 101.1) / (
        101.1 - c["request"].candidate.stop_loss
    )
    assert result.expected_net_return == pytest.approx((current_target_r - 1 + 0.2) / 3)
    assert result.samples == 3 and result.uncertainty_interval is None
    assert result.expected_net_return != pytest.approx(2 / 3 * 2 - 1 / 3)


def test_uncertainty_reproducible_and_insufficient_samples_block(assurance_case):
    policy = assurance_case["policy"]
    groups = ((2.0, -1.0, 0.2, 1.0, -2.0) * 20,)
    first = block_interval(groups, policy)
    assert first == block_interval(groups, policy)
    assert first[0][0] <= first[0][1]
    assert block_interval(((1.0, -1.0),), policy)[0] is None
    assert wilson_interval(0, 0, 0.95) is None
    low, high = wilson_interval(60, 100, 0.95)
    assert 0 <= low < 0.6 < high <= 1


def test_restart_audit_append_only_and_content_integrity(assurance_case, tmp_path):
    c = assurance_case
    first = c["engine"]().evaluate(c["request"], c["now"])
    assert first == c["engine"]().evaluate(c["request"], c["now"])
    second = c["engine"]().evaluate(c["request"], c["now"] + timedelta(seconds=1))
    assert first.report_id != second.report_id
    reopened = SQLiteAssuranceJournal(c["journal"].path)
    envelope = reopened.get(first.report_id)
    assert envelope.report == first
    assert reopened.get("0" * 64) is None
    with sqlite3.connect(c["journal"].path) as db:
        assert db.execute("SELECT COUNT(*) FROM assurance_reports").fetchone()[0] == 2
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM assurance_reports")
    modified = envelope.model_copy(
        update={"request": envelope.request.model_copy(update={"fundamentals": None})}
    )
    with pytest.raises(ValueError, match="integrity"):
        reopened.append(modified)
    corrupted = first.model_copy(update={"confidence_rating": "A"})
    with pytest.raises(ValueError, match="integrity"):
        reopened.append(envelope.model_copy(update={"report": corrupted}))
    directory = write_report(first, tmp_path / "reports")
    assert write_report(first, tmp_path / "reports") == directory
    assert "PROBABILITY_NOT_ESTABLISHED" in (directory / "report.md").read_text()
    (directory / "report.json").write_text("altered")
    with pytest.raises(ValueError, match="collision"):
        write_report(first, tmp_path / "reports")


def test_audit_hash_detects_host_side_corruption(assurance_case):
    c = assurance_case
    report = c["engine"]().evaluate(c["request"], c["now"])
    with sqlite3.connect(c["journal"].path) as db:
        db.execute("DROP TRIGGER assurance_no_update")  # Simulate a privileged host attacker.
        db.execute("UPDATE assurance_reports SET payload='altered'")
    with pytest.raises(ValueError, match="integrity"):
        c["journal"].get(report.report_id)


def test_cli_persists_rejection_and_reports_errors_safely(assurance_case, tmp_path, capsys):
    c = assurance_case
    for name, model in {
        "request": c["request"],
        "policy": c["policy"],
        "analysis": IntelligencePolicy(),
        "registry": StrategyManifest(strategies=(c["spec"],), authorizations=(c["authorization"],)),
        "evidence": c["record"],
    }.items():
        (tmp_path / f"{name}.json").write_text(model.model_dump_json())
    args = [
        "--request",
        str(tmp_path / "request.json"),
        "--registry",
        str(tmp_path / "registry.json"),
        "--evidence",
        str(tmp_path / "evidence.json"),
        "--policy",
        str(tmp_path / "policy.json"),
        "--intelligence-policy",
        str(tmp_path / "analysis.json"),
        "--as-of",
        c["now"].isoformat(),
        "--journal",
        str(tmp_path / "cli.sqlite"),
        "--report-root",
        str(tmp_path / "reports"),
    ]
    assert main(args) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["trading_enabled"] is False
    assert SQLiteAssuranceJournal(tmp_path / "cli.sqlite").get(output["report_id"])
    (tmp_path / "request.json").write_text("malformed SECRET_INPUT_SHOULD_NOT_PRINT")
    assert main(args) == 2
    assert "SECRET_INPUT" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "mutation", ["expired", "corrupt", "old_code", "insufficient", "missing_conditions"]
)
def test_inadequate_validation_cannot_be_approved(mutation, assurance_case):
    c = assurance_case
    record = c["record"]
    if mutation == "expired":
        record = record.model_copy(update={"expires_at": c["now"] - timedelta(seconds=1)})
    elif mutation == "corrupt":
        record = record.model_copy(update={"data_provider": "ALTERED_AFTER_REVIEW"})
    elif mutation == "old_code":
        record = record.model_copy(update={"code_sha256": "0" * 64})
    elif mutation == "insufficient":
        settings = c["policy"].model_copy(
            update={"min_conditional_trades": 150, "min_oos_trades": 150}
        )
        report = c["engine"](settings=settings).evaluate(c["request"], c["now"])
        assert report.decision == "PAPER_ONLY"
        return
    else:
        record = record.model_copy(update={"condition_bounds": {}})
    if mutation == "corrupt":
        spec, authorization = c["spec"], c["authorization"]
    else:
        spec, record, authorization = reseal(c["spec"], record, c["authorization"])
    candidate = c["request"].candidate.model_copy(
        update={"historical_evidence": spec.validation_references}
    )
    request = c["request"].model_copy(update={"candidate": candidate})
    report = c["engine"](specification=spec, evidence=record, approval=authorization).evaluate(
        request, c["now"]
    )
    assert report.decision != "APPROVE_FOR_RISK_REVIEW"
    assert report.layers["strategy_evidence"]


def test_policy_and_report_invariants(assurance_case):
    with pytest.raises(ValidationError):
        AssurancePolicy(max_spread_points={"EURUSD": -1})
    with pytest.raises(ValidationError):
        AssurancePolicy(min_conditional_trades=300, a_min_conditional_trades=200)
    c = assurance_case
    report = c["engine"]().evaluate(c["request"], c["now"])
    with pytest.raises(ValidationError):
        type(report).model_validate({**report.model_dump(), "confidence_rating": "BLOCKED"})
    with pytest.raises(ValidationError):
        type(report.probability).model_validate(
            {**report.probability.model_dump(), "conditional_probability": 0.99}
        )
    assert report.report_id == report_digest(report)


def test_wrong_database_and_unknown_schema_fail_closed(tmp_path):
    path = tmp_path / "other.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE other_component (id INTEGER)")
    with pytest.raises(ValueError, match="not an assurance"):
        SQLiteAssuranceJournal(path).get("0" * 64)
    with sqlite3.connect(path) as db:
        assert not db.execute(
            "SELECT name FROM sqlite_master WHERE name='assurance_reports'"
        ).fetchall()
    path2 = tmp_path / "future.sqlite"
    with sqlite3.connect(path2) as db:
        db.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="unsupported"):
        SQLiteAssuranceJournal(path2).get("0" * 64)


def test_quote_from_before_confirmation_is_not_executable(assurance_case):
    c = assurance_case
    execution = c["request"].execution
    tick = execution.quote.tick.model_copy(update={"time": c["now"] - timedelta(seconds=1)})
    execution = execution.model_copy(
        update={"quote": execution.quote.model_copy(update={"tick": tick})}
    )
    report = c["engine"]().evaluate(
        c["request"].model_copy(update={"execution": execution}), c["now"]
    )
    assert "quote_precedes_entry_confirmation" in report.reasons
    assert report.decision == "MONITOR"
