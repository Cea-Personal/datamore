"""Read-only Stage 1 DTO checks. No terminal calls or cached quote fallbacks."""

from datetime import datetime
from decimal import Decimal

from codex_trading.assurance.models import AssurancePolicy, ExecutionInputs
from codex_trading.assurance.statistics import entry_side
from codex_trading.intelligence.models import Direction
from codex_trading.mt5.schemas import Availability
from codex_trading.strategies.models import TradeCandidate


def check_execution(
    candidate: TradeCandidate, inputs: ExecutionInputs, now: datetime, policy: AssurancePolicy
) -> tuple[tuple[str, ...], dict[str, float | str | None], float | None, float | None]:
    reasons: list[str] = []
    details: dict[str, float | str | None] = {
        "entry": None,
        "spread_points": None,
        "reward_risk": None,
        "broker_session": "UNKNOWN",
        "liquidity": "UNVERIFIED_DEPTH; TICK_VOLUME_PROXY_ONLY",
    }
    quote, spec, health, schedule, current = (
        inputs.quote,
        inputs.specification,
        inputs.health,
        inputs.schedule,
        inputs.costs,
    )
    if policy.expected_account_ref is None or policy.expected_server_ref is None:
        reasons.append("expected_broker_identity_not_configured")

    def fresh(stamp: datetime, age: int) -> bool:
        return 0 <= (now - stamp).total_seconds() < age

    account = inputs.account
    if (
        account is None
        or not fresh(account.observed_at, policy.health_max_age_seconds)
        or not account.trade_allowed
        or not account.expert_trading_allowed
    ):
        reasons.append("account_identity_currency_or_permissions_unavailable")

    if (
        health is None
        or not (
            health.terminal_connected
            and health.broker_connected
            and health.identity_verified
            and health.error is None
        )
        or not fresh(health.checked_at, policy.health_max_age_seconds)
    ):
        reasons.append("broker_health_unavailable_or_stale")
    if spec is None:
        reasons.append("broker_specification_unavailable")
    elif not fresh(spec.observed_at, policy.specification_max_age_seconds):
        reasons.append("broker_specification_stale_or_future")
    if quote is None:
        return tuple((*reasons, "fresh_broker_quote_unavailable")), details, None, None
    tick = quote.tick
    if account is not None and (
        account.identity.account_ref != tick.identity.account_ref
        or account.identity.server_ref != tick.identity.server_ref
        or (current is not None and account.currency != current.costs.account_currency)
    ):
        reasons.append("broker_account_identity_or_currency_mismatch")
    if (
        not fresh(tick.time, policy.quote_max_age_seconds)
        or not fresh(tick.received_at, policy.quote_max_age_seconds)
        or tick.received_at < tick.time
    ):
        reasons.append("broker_quote_stale_or_future")
    if tick.time < candidate.signal_at:
        reasons.append("quote_precedes_entry_confirmation")
    if tick.symbol != candidate.symbol or quote.session.symbol != candidate.symbol:
        reasons.append("quote_symbol_mismatch")
    if not fresh(quote.session.observed_at, policy.health_max_age_seconds):
        reasons.append("quote_session_stale_or_future")
    if tick.bid <= 0 or tick.ask < tick.bid:
        return tuple((*reasons, "invalid_bid_ask")), details, None, None
    spread = tick.ask - tick.bid
    if quote.calculated_spread != spread or quote.spread_bps != spread / tick.bid * Decimal(10000):
        reasons.append("quote_spread_fields_inconsistent")
    if quote.session.availability != Availability.OPEN:
        reasons.append("broker_session_not_open")
    if schedule is None or schedule.availability(now) != Availability.OPEN:
        reasons.append("verified_broker_schedule_not_open")
    elif (
        schedule.broker_symbol != tick.broker_symbol
        or schedule.server_ref != tick.identity.server_ref
        or quote.session.schedule_reference != schedule.reference
    ):
        reasons.append("broker_schedule_binding_mismatch")
    details["broker_session"] = quote.session.availability.value
    entry = entry_side(candidate, float(tick.bid), float(tick.ask))
    details["entry"] = entry
    if not candidate.entry_low <= entry <= candidate.entry_high:
        reasons.append("entry_outside_permitted_range")
    sign = 1 if candidate.direction == Direction.BULLISH else -1
    risk = sign * (entry - candidate.stop_loss)
    rewards = [sign * (target - entry) for target in candidate.targets]
    rr = min(rewards) / risk if risk > 0 else None
    details["reward_risk"] = rr
    if risk <= 0 or min(rewards) <= 0:
        reasons.append("invalid_stop_or_target_at_current_price")
    elif rr is None or rr < policy.min_reward_risk:
        reasons.append("insufficient_current_reward_risk")
    if spec is not None:
        if (
            spec.mapping.symbol != candidate.symbol
            or spec.mapping.broker_symbol != tick.broker_symbol
            or spec.identity.account_ref != tick.identity.account_ref
            or spec.identity.server_ref != tick.identity.server_ref
            or spec.identity.account_ref != policy.expected_account_ref
            or spec.identity.server_ref != policy.expected_server_ref
        ):
            reasons.append("broker_identity_or_mapping_mismatch")
        points = float(spread / spec.point)
        details["spread_points"] = points
        maximum = policy.max_spread_points.get(candidate.symbol)
        if maximum is None:
            reasons.append("spread_limit_not_configured")
        elif points > maximum or max(quote.broker_spread_points, spec.spread_points) > maximum:
            reasons.append("excessive_broker_spread")
        if (
            spec.trade_mode not in {1, 2, 4}
            or (spec.trade_mode == 1 and sign == -1)
            or (spec.trade_mode == 2 and sign == 1)
        ):
            reasons.append("broker_direction_or_trading_disabled")
        if "MARKET" not in spec.supported_order_types or not {"STOP_LOSS", "TAKE_PROFIT"} <= set(
            spec.supported_order_types
        ):
            reasons.append("required_market_and_protection_types_unavailable")
        minimum = max(spec.stops_level_points, spec.freeze_level_points) * spec.point
        reference = tick.bid if sign == 1 else tick.ask
        if sign * (reference - Decimal(str(candidate.stop_loss))) < minimum or any(
            sign * (Decimal(str(target)) - reference) < minimum for target in candidate.targets
        ):
            reasons.append("broker_stop_distance_restriction")
        if any(
            abs((units := Decimal(str(price)) / spec.tick_size) - units.to_integral_value())
            > Decimal("0.0000001")
            for price in (candidate.stop_loss, *candidate.targets)
        ):
            reasons.append("protective_price_off_broker_tick_grid")
    if (
        current is None
        or not current.observed_at <= now < current.valid_until
        or not current.costs.verified
        or (now - current.observed_at).total_seconds() >= policy.cost_max_age_hours * 3600
    ):
        reasons.append("current_cost_assumptions_unavailable")
    elif spec is not None:
        costs = current.costs
        if (
            current.account_ref != tick.identity.account_ref
            or current.server_ref != tick.identity.server_ref
            or current.broker_symbol != tick.broker_symbol
            or costs.quote_currency != spec.mapping.profit_currency
            or any(
                Decimal(str(getattr(costs, name))) != getattr(spec, name)
                for name in (
                    "contract_size",
                    "tick_size",
                    "point",
                    "volume_step",
                    "volume_min",
                    "volume_max",
                )
            )
        ):
            reasons.append("current_cost_specification_binding_mismatch")
    return tuple(dict.fromkeys(reasons)), details, entry, float(spread)
