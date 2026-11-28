from decimal import Decimal

import pytest

from codex_trading.assurance.execution import check_execution
from codex_trading.mt5.schemas import Timeframe
from codex_trading.strategies.geometry import normalize_brackets
from codex_trading.strategies.rules import evaluate_setup


@pytest.mark.parametrize("tick", ["0.00001", "0.01", "0.5"])
def test_non_round_atr_geometry_is_deterministic_and_bound_to_tick(assurance_case, tick):
    c = assurance_case
    original = c["request"].context
    frames = tuple(
        f.model_copy(update={"features": {**f.features, "atr": 2.013}})
        if f.timeframe == Timeframe.M15
        else f
        for f in original.frames
    )
    context = original.model_copy(update={"frames": frames})
    candidate, reasons = evaluate_setup(
        c["spec"], context, c["now"], c["engine"]().intelligence_policy, tick_size=Decimal(tick)
    )
    assert not reasons
    assert normalize_brackets(candidate, Decimal(tick)) == candidate
    assert all(
        Decimal(str(p)) % Decimal(tick) == 0 for p in (candidate.stop_loss, *candidate.targets)
    )
    # Float DTO arithmetic can differ by machine precision; the validator itself
    # permits 1e-8. Assert more tightly without demanding bitwise equality.
    assert candidate.reward_risk == pytest.approx(
        abs(candidate.targets[-1] - candidate.entry) / abs(candidate.entry - candidate.stop_loss),
        abs=1e-10,
    )
    if tick == "0.01":
        failures, *_ = check_execution(candidate, c["request"].execution, c["now"], c["policy"])
        assert "protective_price_off_broker_tick_grid" not in failures
