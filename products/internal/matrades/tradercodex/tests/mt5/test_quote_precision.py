from decimal import Decimal

import pytest

from codex_trading.models import Symbol
from codex_trading.mt5.adapter import _native_price


@pytest.mark.parametrize(
    "bid,ask,expected_bid,expected_ask",
    [
        (1.1207799999999999, 1.12092, "1.12078", "1.12092"),
        (1.12081, 1.1209500000000001, "1.12081", "1.12095"),
    ],
)
def test_supplied_eurusd_float_artifacts_have_exact_fourteen_point_spread(
    adapter, fake, bid, ask, expected_bid, expected_ask
):
    fake.tick.update(bid=bid, ask=ask)
    quote = adapter.current_quote(Symbol.EURUSD)
    assert quote.tick.bid == Decimal(expected_bid)
    assert quote.tick.ask == Decimal(expected_ask)
    assert quote.calculated_spread == Decimal("0.00014")
    assert quote.calculated_spread / adapter.specification(Symbol.EURUSD).point == 14
    assert fake.tick["bid"] == bid and fake.tick["ask"] == ask  # Native inputs untouched.


@pytest.mark.parametrize("value", [1.120920001, 1.120925, Decimal("1.120920000000001")])
def test_genuine_extra_precision_is_not_rounded_into_the_spread_limit(value):
    assert Decimal(str(_native_price(value, 5))) == Decimal(str(value))


def test_historical_ticks_without_precision_metadata_are_preserved():
    value = 1.1207799999999999
    assert _native_price(value, None) == value
