from datetime import timedelta

import pytest

from codex_trading.assurance.models import ProbabilityModelClaim
from codex_trading.models import ExecutionMode
from codex_trading.strategies.models import StrategyState
from tests.assurance.conftest import reseal


def reasons(report):
    return " ".join(report.reasons)


def test_validated_setup_proceeds_only_to_risk_review(assurance_case):
    c = assurance_case
    report = c["engine"]().evaluate(c["request"], c["now"])
    assert report.decision == "APPROVE_FOR_RISK_REVIEW", report.reasons
    assert report.confidence_rating == "B"
    assert not report.executable
    assert report.evidence.historical_win_rate == 0.6
    assert report.evidence.conditional_trades == 100
    assert report.probability.status == "PROBABILITY_NOT_ESTABLISHED"
    assert report.probability.conditional_probability is None
    assert report.expected_value.expected_net_return > 0
    assert report.expected_value.uncertainty_interval[0] > 0
    envelope = c["journal"].get(report.report_id)
    assert envelope.report == report and envelope.request == c["request"]
    assert report.valid_until == c["now"] + timedelta(seconds=5)


def test_attractive_setup_no_evidence_is_paper_only(assurance_case):
    c = assurance_case
    spec = c["spec"].model_copy(update={"state": StrategyState.DRAFT, "validation_references": ()})
    from codex_trading.intelligence.models import IntelligencePolicy
    from codex_trading.strategies.rules import evaluate_setup

    candidate, _ = evaluate_setup(
        spec, c["request"].context, c["now"], IntelligencePolicy(), research=True
    )
    request = c["request"].model_copy(update={"candidate": candidate})
    report = c["engine"](specification=spec, evidence=None, approval=None).evaluate(
        request, c["now"]
    )
    assert report.decision == "PAPER_ONLY"
    assert report.confidence_rating == "C"
    assert report.expected_value.expected_net_return is None
    assert report.probability.conditional_probability is None
    assert c["journal"].get(report.report_id) is not None


def test_current_cost_stress_negative_ev_rejected(assurance_case):
    c = assurance_case
    execution = c["request"].execution
    costs = execution.costs.model_copy(
        update={
            "costs": execution.costs.costs.model_copy(
                update={"commission_per_lot_per_side": 10000.0}
            )
        }
    )
    request = c["request"].model_copy(
        update={"execution": execution.model_copy(update={"costs": costs})}
    )
    report = c["engine"]().evaluate(request, c["now"])
    assert report.decision == "REJECT" and report.confidence_rating == "BLOCKED"
    assert report.expected_value.expected_net_return < 0
    assert "nonpositive_expected_net_return" in reasons(report)


@pytest.mark.parametrize("calibrated", [True, False])
def test_unverified_model_claim_never_becomes_probability(calibrated, assurance_case):
    c = assurance_case
    claim = ProbabilityModelClaim(
        model_id="MOCK_MODEL",
        version="1",
        artifact_sha256="a" * 64,
        prediction=0.99,
        calibrated=calibrated,
        outcome_definition="MOCK_TARGET_FIRST",
        generated_at=c["now"],
    )
    report = c["engine"]().evaluate(
        c["request"].model_copy(update={"probability_claim": claim}), c["now"]
    )
    assert report.probability.conditional_probability is None
    assert report.confidence_rating != "A"
    assert report.probability.model_reference == claim.artifact_sha256
    strict = c["policy"].model_copy(update={"require_probability_for_approval": True})
    blocked = c["engine"](settings=strict).evaluate(
        c["request"].model_copy(update={"probability_claim": claim}), c["now"]
    )
    assert blocked.decision == "MONITOR" and blocked.confidence_rating == "BLOCKED"


@pytest.mark.parametrize(
    "condition", ["adx", "atr_fraction", "relative_volume", "levels", "spread", "missing"]
)
def test_out_of_distribution_conditions_fail_closed(condition, assurance_case):
    c = assurance_case
    record = c["record"]
    if condition in {"adx", "atr_fraction", "relative_volume"}:
        record = record.model_copy(
            update={"condition_bounds": {**record.condition_bounds, condition: (100.0, 200.0)}}
        )
    elif condition == "levels":
        record = record.model_copy(
            update={
                "validation_context": record.validation_context.model_copy(
                    update={"level_distance_atr_bounds": (10.0, 20.0)}
                )
            }
        )
    elif condition == "spread":
        record = record.model_copy(
            update={
                "validation_context": record.validation_context.model_copy(
                    update={"max_spread_points": 1.0}
                )
            }
        )
    else:
        record = record.model_copy(update={"validation_context": None})
    spec, record, authorization = reseal(c["spec"], record, c["authorization"])
    request = c["request"].model_copy(
        update={
            "candidate": c["request"].candidate.model_copy(
                update={"historical_evidence": spec.validation_references}
            )
        }
    )
    report = c["engine"](specification=spec, evidence=record, approval=authorization).evaluate(
        request, c["now"]
    )
    assert report.decision != "APPROVE_FOR_RISK_REVIEW"
    assert report.layers["conditional_evidence"]


@pytest.mark.parametrize(
    "kind",
    [
        "stale_price",
        "expired_signal",
        "poor_reward",
        "spread",
        "calendar",
        "conflict",
        "health",
        "costs",
        "schedule",
    ],
)
def test_mandatory_failure_cases(kind, assurance_case):
    c = assurance_case
    request = c["request"]
    execution = request.execution
    settings = c["policy"]
    now = c["now"]
    if kind == "stale_price":
        tick = execution.quote.tick.model_copy(update={"time": now - timedelta(seconds=6)})
        execution = execution.model_copy(
            update={"quote": execution.quote.model_copy(update={"tick": tick})}
        )
    elif kind == "expired_signal":
        now += timedelta(minutes=15)
    elif kind == "poor_reward":
        settings = settings.model_copy(update={"min_reward_risk": 4.0})
    elif kind == "spread":
        settings = settings.model_copy(
            update={"max_spread_points": {request.candidate.symbol: 1.0}}
        )
    elif kind == "calendar":
        request = request.model_copy(update={"fundamentals": None})
    elif kind == "conflict":
        context = request.context
        frame = context.frames[0].model_copy(
            update={"ready": False, "issues": ("conflicting_evidence",)}
        )
        request = request.model_copy(
            update={
                "context": context.model_copy(
                    update={"frames": (frame, *context.frames[1:]), "ready": False}
                )
            }
        )
    elif kind == "health":
        execution = execution.model_copy(update={"health": None})
    elif kind == "costs":
        execution = execution.model_copy(update={"costs": None})
    elif kind == "schedule":
        execution = execution.model_copy(update={"schedule": None})
    report = c["engine"](settings=settings).evaluate(
        request.model_copy(update={"execution": execution}), now
    )
    assert report.decision in {"REJECT", "MONITOR"}
    assert report.confidence_rating == "BLOCKED"
    assert c["journal"].get(report.report_id).report == report


def test_ai_commentary_cannot_replace_measured_evidence(assurance_case):
    c = assurance_case
    candidate = c["request"].candidate.model_copy(
        update={"evidence": ("AI says 99 percent convincing",)}
    )
    report = c["engine"]().evaluate(
        c["request"].model_copy(update={"candidate": candidate}), c["now"]
    )
    assert report.decision == "REJECT"
    assert "does_not_match" in reasons(report)


def test_live_and_suspended_versions_block(assurance_case):
    c = assurance_case
    assert (
        c["engine"]().evaluate(c["request"], c["now"], mode=ExecutionMode.LIVE).decision == "REJECT"
    )
    spec = c["spec"].model_copy(update={"state": StrategyState.SUSPENDED})
    assert c["engine"](specification=spec).evaluate(c["request"], c["now"]).decision == "REJECT"


def test_failure_to_persist_never_returns_approval(assurance_case):
    c = assurance_case

    class FailedJournal:
        def append(self, envelope):
            raise OSError("MOCK_DISK_FAILURE")

    with pytest.raises(OSError, match="MOCK_DISK"):
        c["engine"](store=FailedJournal()).evaluate(c["request"], c["now"])


def test_component_failure_is_persisted_as_rejection(monkeypatch, assurance_case):
    c = assurance_case
    from codex_trading.assurance import engine

    def failure(*args, **kwargs):
        raise RuntimeError("SECRET_SHOULD_NOT_APPEAR")

    monkeypatch.setattr(engine, "check_execution", failure)
    report = c["engine"]().evaluate(c["request"], c["now"])
    assert report.decision == "REJECT"
    assert "SECRET" not in report.model_dump_json()
    assert c["journal"].get(report.report_id) is not None
