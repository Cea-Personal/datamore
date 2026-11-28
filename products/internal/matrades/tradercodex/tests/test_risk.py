from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from codex_trading.components.risk import PortfolioRiskEngine
from codex_trading.models import Reason


def assess(policy, signal, market, portfolio, estimate, now, kill_switch=False):
    return PortfolioRiskEngine(policy).assess(
        signal,
        market,
        portfolio,
        estimate,
        now,
        kill_switch=kill_switch,
    )


def test_complete_synthetic_portfolio_passes(policy, signal, market, portfolio, estimate, now):
    assert assess(policy, signal, market, portfolio, estimate, now).allowed


@pytest.mark.parametrize(
    "absent,reason",
    [
        ("signal", Reason.MISSING_SIGNAL),
        ("portfolio", Reason.MISSING_PORTFOLIO),
        ("estimate", Reason.MISSING_RISK_ESTIMATE),
    ],
)
def test_missing_input_denies(absent, reason, policy, signal, market, portfolio, estimate, now):
    inputs = dict(signal=signal, portfolio=portfolio, estimate=estimate)
    inputs[absent] = None
    result = assess(policy=policy, market=market, now=now, **inputs)
    assert not result.allowed
    assert reason in result.reasons


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"exposure_complete": False}, Reason.INCOMPLETE_EXPOSURE),
        ({"open_risk": Decimal("80")}, Reason.TOTAL_RISK_LIMIT),
        ({"pending_risk": Decimal("80")}, Reason.TOTAL_RISK_LIMIT),
        ({"daily_loss": Decimal("178")}, Reason.DAILY_LOSS_LIMIT),
        ({"peak_equity": Decimal("10600")}, Reason.DRAWDOWN_LIMIT),
        ({"open_positions": 3}, Reason.POSITION_LIMIT),
        ({"available_margin": Decimal("99")}, Reason.INSUFFICIENT_MARGIN),
    ],
)
def test_portfolio_limits(change, reason, policy, signal, market, portfolio, estimate, now):
    result = assess(policy, signal, market, portfolio.model_copy(update=change), estimate, now)
    assert not result.allowed
    assert reason in result.reasons


def test_costs_count_against_risk(policy, signal, market, portfolio, estimate, now):
    estimate = estimate.model_copy(update={"loss_at_stop": Decimal("24")})
    assert (
        Reason.TRADE_RISK_LIMIT
        in assess(
            policy,
            signal,
            market,
            portfolio,
            estimate,
            now,
        ).reasons
    )


def test_exact_trade_risk_boundary(policy, signal, market, portfolio, estimate, now):
    estimate = estimate.model_copy(update={"loss_at_stop": Decimal("23")})
    assert assess(policy, signal, market, portfolio, estimate, now).allowed


@pytest.mark.parametrize(
    "change",
    [
        {"signal_id": uuid4()},
        {"currency": "EUR"},
        {"quote_sha256": "c" * 64},
    ],
)
def test_estimate_bound_to_signal_quote_currency(
    change, policy, signal, market, portfolio, estimate, now
):
    result = assess(policy, signal, market, portfolio, estimate.model_copy(update=change), now)
    assert Reason.ESTIMATE_MISMATCH in result.reasons


@pytest.mark.parametrize("seconds,reason", [(-6, Reason.STALE_INPUT), (1, Reason.FUTURE_INPUT)])
@pytest.mark.parametrize("field", ["portfolio", "estimate"])
def test_snapshot_freshness(
    field, seconds, reason, policy, signal, market, portfolio, estimate, now
):
    changes = {"observed_at": now + timedelta(seconds=seconds)}
    if field == "portfolio":
        portfolio = portfolio.model_copy(update=changes)
    else:
        estimate = estimate.model_copy(update=changes)
    assert reason in assess(policy, signal, market, portfolio, estimate, now).reasons


def test_kill_switch(policy, signal, market, portfolio, estimate, now):
    assert (
        Reason.KILL_SWITCH
        in assess(
            policy,
            signal,
            market,
            portfolio,
            estimate,
            now,
            kill_switch=True,
        ).reasons
    )
