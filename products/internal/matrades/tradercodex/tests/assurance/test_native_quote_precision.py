from decimal import Decimal

import pytest

from codex_trading.assurance.execution import check_execution
from codex_trading.mt5.adapter import _native_price


@pytest.mark.parametrize("ask,rejected", [(101.1, False), (101.100000001, True), (101.11, True)])
def test_native_float_cleanup_does_not_relax_the_exact_spread_cap(assurance_case, ask, rejected):
    case = assurance_case
    inputs = case["request"].execution
    tick = inputs.quote.tick.model_copy(
        update={
            "bid": Decimal(str(_native_price(101.00000000000001, 2))),
            "ask": Decimal(str(_native_price(ask, 2))),
        }
    )
    spread = tick.ask - tick.bid
    quote = inputs.quote.model_copy(
        update={
            "tick": tick,
            "calculated_spread": spread,
            "spread_bps": spread / tick.bid * Decimal(10000),
        }
    )
    inputs = inputs.model_copy(update={"quote": quote})
    policy = case["policy"].model_copy(update={"max_spread_points": {tick.symbol: 10}})
    reasons, _, _, _ = check_execution(case["request"].candidate, inputs, case["now"], policy)
    assert ("excessive_broker_spread" in reasons) == rejected
    assert policy.max_spread_points[tick.symbol] == 10
