"""Optional M5 cannot change a core-frame candidate or excuse a core failure."""

from datetime import timedelta

import pytest

from codex_trading.intelligence.models import IntelligencePolicy
from codex_trading.mt5.schemas import Timeframe
from codex_trading.strategies.models import Family
from codex_trading.strategies.rules import evaluate_setup


@pytest.mark.parametrize("family", list(Family))
def test_optional_m5_cannot_change_candidate(context_for, spec_for, now, family):
    context = context_for(family)
    policy = IntelligencePolicy()
    spec = spec_for(family)
    baseline = evaluate_setup(spec, context, now, policy, research=True)
    optional = context.frames[-1].model_copy(
        update={"timeframe": Timeframe.M5, "ready": False, "issues": ("missing_history",)}
    )
    supplemented = context.model_copy(update={"frames": (*context.frames, optional)})
    result = evaluate_setup(spec, supplemented, now, policy, research=True)
    assert result[1] == baseline[1]
    assert (result[0] is None) == (baseline[0] is None)
    if result[0] is not None:
        assert result[0].model_dump(exclude={"market_report_id"}) == baseline[0].model_dump(
            exclude={"market_report_id"}
        )


@pytest.mark.parametrize("timeframe", [Timeframe.D1, Timeframe.H4, Timeframe.H1, Timeframe.M15])
def test_bad_core_frame_remains_blocked(context_for, spec_for, now, timeframe):
    context = context_for()
    frames = tuple(
        f.model_copy(update={"ready": False, "issues": ("unverified_history",)})
        if f.timeframe == timeframe
        else f
        for f in context.frames
    )
    context = context.model_copy(update={"frames": frames, "ready": False})
    candidate, reasons = evaluate_setup(
        spec_for(Family.TREND_PULLBACK), context, now, IntelligencePolicy(), research=True
    )
    assert candidate is None
    assert "unavailable_frame" in reasons


@pytest.mark.parametrize(
    "issue,expected",
    [
        ("XAUUSD:M5:INCOMPLETE", False),
        ("XAUUSD:H1:INCOMPLETE", True),
        ("XAUUSD:M15:UNKNOWN", True),
        ("XAUUSD:UNKNOWN:INCOMPLETE", True),
        ("XAUUSD:BAD_FORMAT", True),
        ("XAUUSD:M5", True),
        ("EURUSD:H1:INCOMPLETE", False),
    ],
)
def test_archive_quality_gate_distinguishes_optional_frame(issue, expected):
    from codex_trading.models import Symbol
    from codex_trading.strategies.research import required_history_issue

    assert required_history_issue(Symbol.XAUUSD, issue) is expected


def test_optional_m5_quality_is_not_a_performance_waiver(spec_for, now, source, plan, costs):
    from codex_trading.intelligence.models import FundamentalBundle
    from codex_trading.mt5.schemas import Completeness
    from codex_trading.strategies.verification import verify_strategy

    from .test_verification import history

    data = history(now, source)
    optional = data.model_copy(
        update={"timeframe": Timeframe.M5, "completeness": Completeness.INCOMPLETE}
    )
    report = verify_strategy(
        spec_for(Family.TREND_PULLBACK),
        (data, optional),
        FundamentalBundle(),
        costs,
        plan,
        now,
        now + timedelta(days=30),
    )
    assert "history_completeness_not_established" not in report.data_quality_issues
    assert "required_timeframe_missing" in report.data_quality_issues
    assert not report.passed and not report.reliable
    assert report.out_of_sample.metrics.trades == 0
