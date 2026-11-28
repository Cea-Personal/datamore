from datetime import timedelta
from decimal import Decimal

import pytest

from codex_trading.assurance.execution import check_execution
from codex_trading.mt5.schemas import Availability


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("identity_policy", "identity_not_configured"),
        ("spec_missing", "specification_unavailable"),
        ("spec_stale", "specification_stale"),
        ("quote_missing", "quote_unavailable"),
        ("future_quote", "quote_stale_or_future"),
        ("zero_bid", "invalid_bid_ask"),
        ("symbol", "symbol_mismatch"),
        ("spread_fields", "spread_fields_inconsistent"),
        ("session_closed", "session_not_open"),
        ("session_stale", "session_stale"),
        ("mapping", "mapping_mismatch"),
        ("account", "identity_or_mapping"),
        ("schedule_binding", "schedule_binding"),
        ("no_spread_limit", "spread_limit_not_configured"),
        ("entry_gap", "entry_outside"),
        ("direction_disabled", "direction_or_trading"),
        ("unsupported_order", "protection_types"),
        ("minimum_stop", "stop_distance"),
        ("tick_grid", "off_broker_tick_grid"),
        ("cost_binding", "cost_specification_binding"),
    ],
)
def test_read_only_execution_boundaries(kind, expected, assurance_case):
    c = assurance_case
    candidate, execution, policy, now = (
        c["request"].candidate,
        c["request"].execution,
        c["policy"],
        c["now"],
    )
    quote, spec = execution.quote, execution.specification
    if kind == "identity_policy":
        policy = policy.model_copy(update={"expected_account_ref": None})
    elif kind == "spec_missing":
        execution = execution.model_copy(update={"specification": None})
    elif kind == "spec_stale":
        execution = execution.model_copy(
            update={
                "specification": spec.model_copy(update={"observed_at": now - timedelta(hours=1)})
            }
        )
    elif kind == "quote_missing":
        quote = None
    elif kind == "future_quote":
        quote = quote.model_copy(
            update={"tick": quote.tick.model_copy(update={"time": now + timedelta(seconds=1)})}
        )
    elif kind == "zero_bid":
        quote = quote.model_copy(update={"tick": quote.tick.model_copy(update={"bid": Decimal(0)})})
    elif kind == "symbol":
        from codex_trading.models import Symbol

        quote = quote.model_copy(
            update={"tick": quote.tick.model_copy(update={"symbol": Symbol.BTCUSD})}
        )
    elif kind == "spread_fields":
        quote = quote.model_copy(update={"calculated_spread": Decimal(1)})
    elif kind == "session_closed":
        quote = quote.model_copy(
            update={
                "session": quote.session.model_copy(update={"availability": Availability.CLOSED})
            }
        )
    elif kind == "session_stale":
        quote = quote.model_copy(
            update={
                "session": quote.session.model_copy(
                    update={"observed_at": now - timedelta(seconds=20)}
                )
            }
        )
    elif kind == "mapping":
        execution = execution.model_copy(
            update={
                "specification": spec.model_copy(
                    update={"mapping": spec.mapping.model_copy(update={"broker_symbol": "WRONG"})}
                )
            }
        )
    elif kind == "account":
        execution = execution.model_copy(
            update={
                "specification": spec.model_copy(
                    update={"identity": spec.identity.model_copy(update={"account_ref": "f" * 64})}
                )
            }
        )
    elif kind == "schedule_binding":
        execution = execution.model_copy(
            update={"schedule": execution.schedule.model_copy(update={"broker_symbol": "WRONG"})}
        )
    elif kind == "no_spread_limit":
        policy = policy.model_copy(update={"max_spread_points": {}})
    elif kind == "entry_gap":
        candidate = candidate.model_copy(update={"entry_high": candidate.entry + 0.05})
    elif kind == "direction_disabled":
        execution = execution.model_copy(
            update={"specification": spec.model_copy(update={"trade_mode": 2})}
        )
    elif kind == "unsupported_order":
        execution = execution.model_copy(
            update={"specification": spec.model_copy(update={"supported_order_types": ("MARKET",)})}
        )
    elif kind == "minimum_stop":
        execution = execution.model_copy(
            update={"specification": spec.model_copy(update={"stops_level_points": 10000})}
        )
    elif kind == "tick_grid":
        execution = execution.model_copy(
            update={"specification": spec.model_copy(update={"tick_size": Decimal(".7")})}
        )
    elif kind == "cost_binding":
        execution = execution.model_copy(
            update={"costs": execution.costs.model_copy(update={"broker_symbol": "WRONG"})}
        )
    execution = execution.model_copy(update={"quote": quote})
    failures, *_ = check_execution(candidate, execution, now, policy)
    assert any(expected in reason for reason in failures), failures
