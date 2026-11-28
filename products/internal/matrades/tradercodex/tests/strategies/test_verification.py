from datetime import timedelta

import pytest
from pydantic import ValidationError

from codex_trading.intelligence.models import (
    BarSeries,
    Direction,
    FundamentalBundle,
    IntelligencePolicy,
)
from codex_trading.models import Symbol
from codex_trading.mt5.schemas import Candle, Completeness, Timeframe
from codex_trading.strategies.evidence import evidence_issues, performance, report_digest
from codex_trading.strategies.models import Family, VerificationPeriod, VerificationPlan
from codex_trading.strategies.rules import evaluate_setup
from codex_trading.strategies.verification import (
    prepare_replay,
    run_window,
    swap_pnl,
    verify_strategy,
)


def history(now, source, *, direction=Direction.BULLISH, ambiguous=False, timeout=False):
    bull = direction == Direction.BULLISH
    candles = []
    for i in range(-80, 12):
        price = 101.0 if bull else 99.0
        high, low = price + 0.25, price - 0.25
        if i == 1 and not timeout:
            high, low = (110.0, 90.0) if ambiguous else ((110.0, 100.0) if bull else (100.0, 90.0))
        candles.append(
            Candle(
                time=now + Timeframe.M15.duration * i,
                open=str(price),
                high=str(high),
                low=str(low),
                close=str(price),
                tick_volume=100,
                real_volume=None,
                spread_points=20,
            )
        )
    return BarSeries(
        symbol=Symbol.EURUSD,
        timeframe=Timeframe.M15,
        candles=tuple(candles),
        source=source,
        completeness=Completeness.COMPLETE,
    )


@pytest.mark.parametrize("direction", [Direction.BULLISH, Direction.BEARISH])
def test_bid_ask_and_fees(direction, spec_for, context_for, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    candidate, _ = evaluate_setup(
        spec, context_for(direction=direction), now, IntelligencePolicy(), research=True
    )
    period = VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3))
    window = run_window(
        spec,
        history(now, source, direction=direction),
        {now: candidate},
        period,
        costs,
        IntelligencePolicy(),
    )
    assert len(window.outcomes) == 1
    trade = window.outcomes[0]
    sign = 1 if direction == Direction.BULLISH else -1
    assert trade.outcome == "TARGET"
    assert trade.net_pnl == pytest.approx(
        sign * (trade.exit - trade.entry) * costs.contract_size * costs.lots
    )
    assert trade.trading_costs == pytest.approx(0.4)
    assert window.equity[-1] - costs.cash == pytest.approx(trade.net_pnl)
    assert window.metrics.net_expectancy == trade.net_pnl
    expensive = costs.model_copy(
        update={"commission_bps_per_side": 10.0, "slippage_bps_per_side": 5.0}
    )
    second = run_window(
        spec,
        history(now, source, direction=direction),
        {now: candidate},
        period,
        expensive,
        IntelligencePolicy(),
    )
    assert second.outcomes[0].net_pnl < trade.net_pnl
    assert second.outcomes[0].trading_costs > trade.trading_costs


def test_intrabar_ambiguity_uses_loss_and_flags(spec_for, candidate, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    window = run_window(
        spec,
        history(now, source, ambiguous=True),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs,
        IntelligencePolicy(),
    )
    assert window.outcomes[0].outcome == "STOP"
    assert window.outcomes[0].net_pnl < 0
    assert window.outcomes[0].ambiguous
    assert "intrabar_ambiguity_worst_case_not_tick_verified" in window.issues


def test_max_holding_exit_not_binary_target_stop(spec_for, context_for, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    spec = spec.model_copy(
        update={"parameters": spec.parameters.model_copy(update={"max_holding_bars": 3})}
    )
    candidate, _ = evaluate_setup(spec, context_for(), now, IntelligencePolicy(), research=True)
    window = run_window(
        spec,
        history(now, source, timeout=True),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs,
        IntelligencePolicy(),
    )
    trade = window.outcomes[0]
    assert trade.outcome == "MAX_HOLD_OR_PARTITION_END"
    assert trade.exited_at == now + timedelta(minutes=45)
    assert trade.net_pnl < 0  # Flat price still loses the spread.


def test_partial_exit_counted_once(spec_for, context_for, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    spec = spec.model_copy(
        update={
            "parameters": spec.parameters.model_copy(
                update={"partial_fraction": 0.5, "partial_at_r": 0.1, "max_holding_bars": 5}
            )
        }
    )
    candidate, _ = evaluate_setup(spec, context_for(), now, IntelligencePolicy(), research=True)
    data = history(now, source, timeout=True)
    candles = tuple(
        c.model_copy(update={"close": c.close + 1, "high": c.high + 1})
        if c.time == now + timedelta(minutes=15)
        else c
        for c in data.candles
    )
    window = run_window(
        spec,
        data.model_copy(update={"candles": candles}),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs,
        IntelligencePolicy(),
    )
    assert len(window.outcomes) == window.metrics.trades == 1
    assert window.outcomes[0].partial_exits == 1
    assert window.outcomes[0].lots == pytest.approx(costs.lots)
    assert window.equity[-1] - costs.cash == pytest.approx(window.outcomes[0].net_pnl)


def test_invalid_partial_volume_rejected(spec_for, candidate, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    spec = spec.model_copy(
        update={"parameters": spec.parameters.model_copy(update={"partial_fraction": 0.3})}
    )
    with pytest.raises(ValueError, match="volume increments"):
        run_window(
            spec,
            history(now, source),
            {},
            VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
            costs,
            IntelligencePolicy(),
        )


def test_swap_rollover_triple_day_and_dst(now, costs):
    # Wednesday Jan 7, 17:00 New York = 22:00 UTC; July = 21:00 UTC.
    entered = now.replace(day=7, hour=21)
    exited = entered + timedelta(hours=2)
    assert swap_pnl(entered, exited, 1, Direction.BULLISH, costs) == -6
    summer = entered.replace(month=7, day=8, hour=20)
    assert swap_pnl(summer, summer + timedelta(hours=2), 1, Direction.BULLISH, costs) == -6
    assert swap_pnl(entered, entered, 1, Direction.BULLISH, costs) == 0


def test_predeclared_nonoverlapping_windows(now, plan):
    # Honest registration can follow the historical market interval.
    assert (
        VerificationPlan.model_validate({**plan.model_dump(), "declared_at": now}).declared_at
        == now
    )
    with pytest.raises(ValidationError):
        VerificationPlan.model_validate(
            {**plan.model_dump(), "walk_forward": (plan.out_of_sample,)}
        )
    valid = VerificationPlan.model_validate(
        {
            **plan.model_dump(),
            "walk_forward": (VerificationPeriod(start=now, end=now + timedelta(days=1)),),
        }
    )
    assert len(valid.walk_forward) == 1


def test_synthetic_history_cannot_establish_validation(spec_for, now, source, costs, plan):
    data = history(now, source)
    report = verify_strategy(
        spec_for(Family.TREND_PULLBACK),
        (data,),
        FundamentalBundle(),
        costs,
        plan,
        now,
        now + timedelta(days=30),
    )
    assert not report.passed and not report.reliable
    issues = evidence_issues(report)
    assert "synthetic_history_is_not_validation" in issues
    assert "oos:insufficient_sample" in issues
    assert report.report_sha256 == report_digest(report)
    assert report.development.metrics.trades == 0


def test_replay_does_not_use_future_bars(spec_for, now, source, plan):
    data = history(now, source)
    # Compare identical prefixes despite an extreme future tail; unavailable frames stay blocked.
    first = prepare_replay(
        spec_for(Family.TREND_PULLBACK), (data,), FundamentalBundle(), IntelligencePolicy(), plan
    )
    changed = data.model_copy(
        update={
            "candles": tuple(
                c if c.time < now else c.model_copy(update={"high": c.high * 10})
                for c in data.candles
            )
        }
    )
    second = prepare_replay(
        spec_for(Family.TREND_PULLBACK), (changed,), FundamentalBundle(), IntelligencePolicy(), plan
    )
    assert first == second == {}


def test_empty_metrics_do_not_invent_win_rate():
    metrics = performance((), (100.0, 100.0), 1.0)
    assert metrics.win_rate is metrics.net_expectancy is metrics.profit_factor is None


def test_gap_fill_is_retained_and_disqualifies_evidence(spec_for, candidate, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    data = history(now, source)
    candles = tuple(
        c.model_copy(
            update={"open": c.open + 2, "high": c.high + 2, "low": c.low + 2, "close": c.close + 2}
        )
        if c.time == now
        else c
        for c in data.candles
    )
    window = run_window(
        spec,
        data.model_copy(update={"candles": candles}),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs,
        IntelligencePolicy(),
    )
    assert window.metrics.trades == 1
    assert "entry_gap_outside_permitted_range" in window.issues


def test_expired_entry_and_margin_failure(spec_for, candidate, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    data = history(now, source)
    period = VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3))
    # No bar at the next open; available bar arrives after the confirmation has expired.
    candles = tuple(
        c for c in data.candles if c.time < now or c.time >= now + timedelta(minutes=30)
    )
    window = run_window(
        spec,
        data.model_copy(update={"candles": candles}),
        {now: candidate},
        period,
        costs,
        IntelligencePolicy(),
    )
    assert window.metrics.trades == 0 and "entry_expired_or_data_unavailable" in window.issues
    shortage = run_window(
        spec,
        data,
        {now: candidate},
        period,
        costs.model_copy(update={"cash": 1.0}),
        IntelligencePolicy(),
    )
    assert not shortage.outcomes
    assert "submitted_trade_not_fully_closed_or_filled" in shortage.issues


def test_structure_invalidation_closes_at_next_open(spec_for, candidate, now, source, costs):
    result = run_window(
        spec_for(Family.TREND_PULLBACK),
        history(now, source, timeout=True),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs,
        IntelligencePolicy(),
        invalidations={now + timedelta(minutes=30): Direction.BEARISH},
    )
    assert result.outcomes[0].outcome == "STRUCTURE_OR_CONTEXT_INVALIDATION"
    assert result.outcomes[0].exited_at == now + timedelta(minutes=30)


def test_trailing_stop_tightens_and_does_not_widen(spec_for, context_for, now, source, costs):
    spec = spec_for(Family.TREND_PULLBACK)
    spec = spec.model_copy(
        update={"parameters": spec.parameters.model_copy(update={"trailing_atr": 0.5})}
    )
    candidate, _ = evaluate_setup(spec, context_for(), now, IntelligencePolicy(), research=True)
    data = history(now, source, timeout=True)
    candles = tuple(
        c.model_copy(update={"close": c.close + 1, "high": c.high + 1}) if c.time == now else c
        for c in data.candles
    )
    window = run_window(
        spec,
        data.model_copy(update={"candles": candles}),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs,
        IntelligencePolicy(),
    )
    assert len(window.outcomes) == 1
    assert window.outcomes[0].exit > candidate.stop_loss
    assert window.outcomes[0].exited_at == now + timedelta(minutes=15)


def test_weekend_rollover_is_broker_specific(now, costs):
    friday = now.replace(day=9, hour=23)
    sunday = friday + timedelta(days=2)
    assert swap_pnl(friday, sunday, 1, Direction.BULLISH, costs) == 0
    crypto = costs.model_copy(update={"rollover_weekdays": tuple(range(7))})
    assert swap_pnl(friday, sunday, 1, Direction.BULLISH, crypto) == -4


@pytest.mark.parametrize(
    "bad",
    [{"account_currency": "EUR"}, {"lots": 0.025}, {"lots": 20.0}, {"rollover_weekdays": (7,)}],
)
def test_invalid_broker_cost_configuration(costs, bad):
    from codex_trading.strategies.models import ExecutionCosts

    with pytest.raises(ValidationError):
        ExecutionCosts.model_validate({**costs.model_dump(), **bad})


def test_future_changes_do_not_change_entry(spec_for, candidate, now, source, costs):
    data = history(now, source, timeout=True)
    spec = spec_for(Family.TREND_PULLBACK)
    period = VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3))
    a = run_window(spec, data, {now: candidate}, period, costs, IntelligencePolicy())
    altered = data.model_copy(
        update={
            "candles": tuple(
                c if c.time <= now else c.model_copy(update={"high": c.high * 2})
                for c in data.candles
            )
        }
    )
    b = run_window(spec, altered, {now: candidate}, period, costs, IntelligencePolicy())
    assert (a.outcomes[0].entered_at, a.outcomes[0].entry) == (
        b.outcomes[0].entered_at,
        b.outcomes[0].entry,
    )


def test_tick_size_distinct_from_point_rounds_brackets(spec_for, candidate, now, source, costs):
    result = run_window(
        spec_for(Family.TREND_PULLBACK),
        history(now, source),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs.model_copy(update={"tick_size": 0.25}),
        IntelligencePolicy(),
    )
    assert result.outcomes[0].exit == pytest.approx(108.0)
    assert result.outcomes[0].initial_risk == pytest.approx((101.2 - 97.5) * 2)
    assert "historical_prices_not_on_verified_tick_grid" not in result.issues


def test_off_grid_history_is_unreliable(spec_for, candidate, now, source, costs):
    result = run_window(
        spec_for(Family.TREND_PULLBACK),
        history(now, source),
        {now: candidate},
        VerificationPeriod(start=now - timedelta(minutes=30), end=now + timedelta(hours=3)),
        costs.model_copy(update={"tick_size": 0.3}),
        IntelligencePolicy(),
    )
    assert "historical_prices_not_on_verified_tick_grid" in result.issues
