"""Fixed-parameter chronological verification using backtesting.py, not an optimizer."""

import hashlib
import warnings
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.intelligence.models import (
    REQUIRED_TIMEFRAMES,
    BarSeries,
    Direction,
    FundamentalBundle,
    IntelligencePolicy,
    Regime,
)
from codex_trading.intelligence.technical import feature_history
from codex_trading.models import as_utc
from codex_trading.mt5.schemas import Completeness, Timeframe
from codex_trading.strategies.evidence import (
    evidence_issues,
    implementation_digest,
    performance,
    report_digest,
)
from codex_trading.strategies.geometry import normalize_brackets
from codex_trading.strategies.models import (
    ExecutionCosts,
    StrategySpec,
    StrategyValidation,
    TradeCandidate,
    TradeOutcome,
    ValidationContext,
    VerificationPeriod,
    VerificationPlan,
    VerificationWindow,
)
from codex_trading.strategies.registry import specification_digest
from codex_trading.strategies.rules import evaluate_setup


def prepare_replay(
    spec: StrategySpec,
    frames: tuple[BarSeries, ...],
    fundamentals: FundamentalBundle,
    policy: IntelligencePolicy,
    plan: VerificationPlan,
    *,
    invalidations: dict[datetime, Direction] | None = None,
    tick_size: Decimal | None = None,
    fundamental_source: Callable[[datetime], FundamentalBundle] | None = None,
) -> dict[datetime, TradeCandidate]:
    """Generate signals from closed prefixes. News always retains real receipt times."""
    entry = next(f for f in frames if f.timeframe == Timeframe.M15)
    engine = MarketIntelligenceEngine(policy)
    periods = (plan.development, plan.out_of_sample, *plan.walk_forward)
    tape = {}
    for candle in entry.candles:
        stamp = candle.end_time(Timeframe.M15)
        if not any(p.start <= stamp < p.end for p in periods):
            continue
        bundle = fundamental_source(stamp) if fundamental_source else fundamentals
        context = engine.analyze(entry.symbol, frames, stamp, bundle, replay=True)
        if invalidations is not None:
            by_frame = {f.timeframe: f for f in context.frames}
            ranging = all(
                tf in by_frame and by_frame[tf].regime == Regime.RANGING
                for tf in (Timeframe.D1, Timeframe.H4)
            )
            allowed = {"no_confirmed_scenario_levels"}
            if ranging:
                allowed.add("higher_timeframes_unconfirmed_or_conflicting")
            if any(reason not in allowed for reason in context.no_trade_reasons):
                invalidations[stamp] = Direction.UNKNOWN
            else:
                events = [
                    e
                    for f in context.frames
                    if f.timeframe == Timeframe.M15
                    for e in f.events
                    if e.kind in {"BOS", "CHoCH"} and e.confirmed_at == stamp
                ]
                if events:
                    invalidations[stamp] = events[-1].direction
        candidate, _ = evaluate_setup(
            spec, context, stamp, policy, research=True, tick_size=tick_size
        )
        if candidate is not None:
            tape[stamp] = candidate
    return tape


def swap_pnl(
    entered: datetime, exited: datetime, lots: float, direction: Direction, costs: ExecutionCosts
) -> float:
    """Explicit local rollover, DST and triple day; signed broker rate in account currency."""
    timezone = ZoneInfo(costs.rollover_timezone)
    day = entered.astimezone(timezone).date()
    last = exited.astimezone(timezone).date()
    rate = (
        costs.swap_long_per_lot_day
        if direction == Direction.BULLISH
        else costs.swap_short_per_lot_day
    )
    result = 0.0
    while day <= last:
        stamp = datetime(day.year, day.month, day.day, costs.rollover_hour, tzinfo=timezone)
        # A position closed precisely at rollover is assumed charged, conservatively.
        if day.weekday() in costs.rollover_weekdays and entered < stamp <= exited:
            result += rate * lots * (3 if day.weekday() == costs.triple_swap_weekday else 1)
        day += timedelta(days=1)
    return result


def run_window(
    spec: StrategySpec,
    series: BarSeries,
    tape: Mapping[datetime, TradeCandidate],
    period: VerificationPeriod,
    costs: ExecutionCosts,
    policy: IntelligencePolicy,
    *,
    invalidations: Mapping[datetime, Direction] | None = None,
) -> VerificationWindow:
    """OHLC approximation. The public verifier builds the tape itself from Stage 2."""
    from backtesting import Strategy
    from backtesting.lib import FractionalBacktest

    if series.timeframe != Timeframe.M15:
        raise ValueError("verification entry data must be M15")

    before = [c for c in series.candles if c.time < period.start]
    candles = tuple(
        before[-1:] + [c for c in series.candles if period.start <= c.time < period.end]
    )
    issues: list[str] = []
    tick = Decimal(str(costs.tick_size))
    if any(
        value % tick != 0
        for candle in candles
        for value in (candle.open, candle.high, candle.low, candle.close)
    ):
        issues.append("historical_prices_not_on_verified_tick_grid")
    if len(candles) < 4:
        curve = (costs.cash,)
        return _window(period, (), curve, ("insufficient_window_bars",), costs.cash)
    # Fixed, conservative per-window quote envelope. Recorded point spreads are not tick asks.
    spread = max(costs.fallback_spread_points, *(c.spread_points for c in candles)) * costs.point
    half = spread / 2
    quantum = costs.contract_size * costs.volume_step
    units = int(round(costs.lots / costs.volume_step))
    if spec.parameters.partial_fraction and (
        costs.lots * spec.parameters.partial_fraction < costs.volume_min
        or costs.lots * (1 - spec.parameters.partial_fraction) < costs.volume_min
        or abs(
            units * spec.parameters.partial_fraction
            - round(units * spec.parameters.partial_fraction)
        )
        > 1e-8
    ):
        raise ValueError("partial exit must preserve broker volume increments")
    raw = feature_history(series.candles, policy)
    atr_by_time = dict(zip((c.time for c in series.candles), raw.atr, strict=True))
    data = pd.DataFrame(
        {
            "Open": [float(c.open) + half for c in candles],
            "High": [float(c.high) + half for c in candles],
            "Low": [float(c.low) + half for c in candles],
            "Close": [float(c.close) + half for c in candles],
            "Volume": [c.tick_volume for c in candles],
            "ATR": [atr_by_time[c.time] for c in candles],
        },
        index=pd.DatetimeIndex([c.time for c in candles]),
    )
    submitted: dict[str, TradeCandidate] = {}
    exits: dict[str, str] = {}
    initial_geometry: dict[str, tuple[float, float]] = {}
    protection: dict[tuple[str, int], tuple[float, float]] = {}

    def fee(size: float, price: float) -> float:
        # Library size is in quanta; price already scaled. Fee includes both sides' half spreads.
        return abs(size) * (
            half * quantum
            + costs.commission_per_lot_per_side * costs.volume_step
            + abs(price) * (costs.commission_bps_per_side + costs.slippage_bps_per_side) / 10000
        )

    class ReplayStrategy(Strategy):  # type: ignore[misc]
        def init(self) -> None:
            self.partial_done: set[str] = set()

        def next(self) -> None:
            index = len(self.data) - 1
            close = float(self.data.Close[-1]) / quantum
            stamp = candles[index].end_time(Timeframe.M15)
            for trade in list(self.trades):
                candidate = submitted[str(trade.tag)]
                sign = 1 if trade.is_long else -1
                invalidation = (invalidations or {}).get(stamp)
                if invalidation is not None and invalidation != candidate.direction:
                    trade.close()
                    exits[candidate.signal_id] = "STRUCTURE_OR_CONTEXT_INVALIDATION"
                    continue
                if index >= len(data) - 2 or stamp - candidate.signal_at >= timedelta(
                    minutes=15 * spec.parameters.max_holding_bars
                ):
                    trade.close()
                    exits[candidate.signal_id] = "MAX_HOLD_OR_PARTITION_END"
                    continue
                initial_risk = abs(candidate.entry - candidate.stop_loss)
                if (
                    spec.parameters.partial_fraction
                    and str(trade.tag) not in self.partial_done
                    and sign * (close - trade.entry_price / quantum)
                    >= spec.parameters.partial_at_r * initial_risk
                ):
                    trade.close(portion=spec.parameters.partial_fraction)
                    self.partial_done.add(str(trade.tag))
                atr = float(self.data.ATR[-1])
                if spec.parameters.trailing_atr and np.isfinite(atr) and atr > 0:
                    proposed = close - sign * spec.parameters.trailing_atr * atr
                    broker_stop = (Decimal(str(proposed - sign * half)) / tick).to_integral_value(
                        rounding=ROUND_FLOOR if sign == 1 else ROUND_CEILING
                    ) * tick
                    proposed = float(broker_stop) + sign * half
                    old = trade.sl / quantum if trade.sl is not None else candidate.stop_loss
                    if sign * (proposed - old) > 0 and proposed > 0:
                        trade.sl = proposed * quantum
                protection[(candidate.signal_id, index + 1)] = (
                    float(trade.sl) / quantum,
                    float(trade.tp) / quantum,
                )
            if self.position or self.orders or index >= len(data) - 2:
                return
            next_candidate = tape.get(stamp)
            if next_candidate is None or not period.start <= stamp < period.end:
                return
            candidate = normalize_brackets(next_candidate, tick)
            if (
                candidate.specification_sha256 != specification_digest(spec)
                or candidate.symbol != series.symbol
            ):
                raise ValueError("replay candidate does not match specification/instrument")
            # A missing next candle or expired order cannot silently become a late fill.
            next_time = candles[index + 1].time
            if not stamp <= next_time < candidate.expires_at:
                issues.append("entry_expired_or_data_unavailable")
                return
            sign = 1 if candidate.direction == Direction.BULLISH else -1
            # Round protective broker prices outward; point and tick size are distinct.
            stop_price = float(
                (Decimal(str(candidate.stop_loss)) / tick).to_integral_value(
                    rounding=ROUND_FLOOR if sign == 1 else ROUND_CEILING
                )
                * tick
            )
            target_price = float(
                (Decimal(str(candidate.targets[-1])) / tick).to_integral_value(
                    rounding=ROUND_CEILING if sign == 1 else ROUND_FLOOR
                )
                * tick
            )
            if stop_price <= 0 or target_price <= 0:
                issues.append("rounded_protective_geometry_invalid")
                return
            stop = stop_price + sign * half
            target = target_price + sign * half
            submitted[candidate.signal_id] = candidate
            initial_geometry[candidate.signal_id] = (stop, target)
            if sign == 1:
                self.buy(
                    size=units, sl=stop * quantum, tp=target * quantum, tag=candidate.signal_id
                )
            else:
                self.sell(
                    size=units, sl=stop * quantum, tp=target * quantum, tag=candidate.signal_id
                )

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        test = FractionalBacktest(
            data,
            ReplayStrategy,
            fractional_unit=quantum,
            cash=costs.cash,
            commission=fee,
            margin=costs.margin_fraction,
            trade_on_close=False,
            hedging=False,
            exclusive_orders=True,
            finalize_trades=False,
        )
        try:
            stats = test.run()
        except (ValueError, AssertionError) as error:
            # No removal of inconvenient trades: incomplete runs are unusable evidence.
            return _window(
                period,
                (),
                (costs.cash,),
                ("backtest_incomplete:" + type(error).__name__,),
                costs.cash,
            )
    if caught:
        issues.append("backtesting_library_warning_requires_review")
    trades = stats["_trades"]
    equity = stats["_equity_curve"].Equity.to_numpy(dtype=float).copy()
    required_margin = np.zeros(len(candles), dtype=float)
    outcomes: list[TradeOutcome] = []
    for tag, group in trades.groupby("Tag", sort=False):
        candidate = submitted[str(tag)]
        sign = 1 if candidate.direction == Direction.BULLISH else -1
        original_stop, original_target = initial_geometry[str(tag)]
        total_units = float(group.Size.abs().sum())
        swaps = 0.0
        ambiguous = False
        for row in group.itertuples():
            lots = abs(float(row.Size)) / costs.contract_size
            entered, exited = row.EntryTime.to_pydatetime(), row.ExitTime.to_pydatetime()
            swaps += swap_pnl(entered, exited, lots, candidate.direction, costs)
            for i, candle in enumerate(candles):
                if entered <= candle.time:
                    equity[i] += swap_pnl(
                        entered, min(candle.time, exited), lots, candidate.direction, costs
                    )
                if entered <= candle.time <= exited:
                    # Exit-bar intrabar path is unavailable. Both touched => worst-side assumption.
                    bar_low, bar_high = float(candle.low) + half, float(candle.high) + half
                    stop, target = protection.get((str(tag), i), (original_stop, original_target))
                    if bar_low <= min(stop, target) and bar_high >= max(stop, target):
                        ambiguous = True
                if entered <= candle.time < exited:
                    required_margin[i] += (
                        abs(float(row.Size)) * (float(candle.close) + half) * costs.margin_fraction
                    )
            actual_entry = float(row.EntryPrice) + sign * half
            if not candidate.entry_low <= actual_entry <= candidate.entry_high:
                issues.append("entry_gap_outside_permitted_range")
            if total_units * costs.margin_fraction * float(row.EntryPrice) >= costs.cash:
                issues.append("margin_assumption_insufficient")
        if ambiguous:
            issues.append("intrabar_ambiguity_worst_case_not_tick_verified")
        commission = float(group.Commission.sum())
        gross = float(group.PnL.sum()) + commission
        trading_costs = commission - swaps
        net = gross - trading_costs
        entry_side = float(np.average(group.EntryPrice, weights=group.Size.abs())) + sign * half
        risk = total_units * abs(entry_side - (original_stop - sign * half))
        if risk <= 0:
            return _window(
                period, (), (costs.cash,), ("backtest_incomplete:zero_initial_risk",), costs.cash
            )
        final = group.iloc[-1]
        exit_mid = float(final.ExitPrice)
        outcome = exits.get(str(tag), "STOP_OR_TARGET")
        if abs(exit_mid - original_stop) < costs.point / 10:
            outcome = "STOP"
        elif abs(exit_mid - original_target) < costs.point / 10:
            outcome = "TARGET"
        outcomes.append(
            TradeOutcome(
                signal_id=candidate.signal_id,
                entered_at=group.EntryTime.min().to_pydatetime(),
                exited_at=group.ExitTime.max().to_pydatetime(),
                direction=candidate.direction,
                entry=float(np.average(group.EntryPrice, weights=group.Size.abs())) + sign * half,
                exit=float(np.average(group.ExitPrice, weights=group.Size.abs())) - sign * half,
                lots=total_units / costs.contract_size,
                gross_pnl=gross,
                trading_costs=trading_costs,
                net_pnl=net,
                initial_risk=risk,
                net_r=net / risk,
                outcome=outcome,
                session=candidate.session,
                regime=candidate.regime,
                partial_exits=len(group) - 1,
                ambiguous=ambiguous,
            )
        )
    if set(submitted) != {t.signal_id for t in outcomes}:
        issues.append("submitted_trade_not_fully_closed_or_filled")
    # Swap is applied at actual rollover to the mark-to-market curve, including partials.
    if not np.all(np.isfinite(equity)) or np.min(equity) <= 0:
        issues.append("nonpositive_or_invalid_equity")
    if np.any(required_margin >= equity):
        issues.append("margin_exhausted_in_cost_adjusted_equity")
    return _window(
        period,
        tuple(outcomes),
        tuple(float(v) for v in equity),
        tuple(sorted(set(issues))),
        costs.cash,
    )


def _window(
    period: VerificationPeriod,
    trades: tuple[TradeOutcome, ...],
    equity: tuple[float, ...],
    issues: tuple[str, ...],
    cash: float,
) -> VerificationWindow:
    days = (period.end - period.start).total_seconds() / 86400

    def group_metrics(items: tuple[TradeOutcome, ...]) -> Any:
        # Subgroup drawdown uses realized equity; portfolio drawdown uses mark-to-market above.
        curve = (cash, *(cash + float(v) for v in np.cumsum([t.net_pnl for t in items])))
        return performance(items, curve, days)

    return VerificationWindow(
        period=period,
        outcomes=trades,
        metrics=performance(trades, (cash, *equity), days),
        by_session={
            s: group_metrics(tuple(t for t in trades if t.session == s))
            for s in sorted({t.session for t in trades})
        },
        by_regime={
            r: group_metrics(tuple(t for t in trades if t.regime == r))
            for r in sorted({t.regime for t in trades})
        },
        issues=issues,
        equity=(cash, *equity),
    )


def verify_strategy(
    spec: StrategySpec,
    frames: tuple[BarSeries, ...],
    fundamentals: FundamentalBundle,
    costs: ExecutionCosts,
    plan: VerificationPlan,
    created_at: datetime,
    expires_at: datetime,
    policy: IntelligencePolicy | None = None,
    *,
    fundamental_source: Callable[[datetime], FundamentalBundle] | None = None,
    fundamental_history_sha256: str | None = None,
) -> StrategyValidation:
    spec = StrategySpec.model_validate(spec.model_dump())
    costs = ExecutionCosts.model_validate(costs.model_dump())
    plan = VerificationPlan.model_validate(plan.model_dump())
    if as_utc(created_at) < plan.declared_at:
        raise ValueError("report cannot predate honest protocol registration")
    if fundamental_source is not None and fundamental_history_sha256 is None:
        raise ValueError("historical source needs immutable evidence digest")
    fundamentals = FundamentalBundle.model_validate(fundamentals.model_dump())
    frames = tuple(BarSeries.model_validate(f.model_dump()) for f in frames)
    if not frames or len({f.symbol for f in frames}) != 1 or frames[0].symbol not in spec.symbols:
        raise ValueError("verify exactly one supported instrument at a time")
    if len({f.timeframe for f in frames}) != len(frames) or Timeframe.M15 not in {
        f.timeframe for f in frames
    }:
        raise ValueError("unique frames including M15 required")
    policy = policy or IntelligencePolicy()
    series = next(f for f in frames if f.timeframe == Timeframe.M15)
    invalidations: dict[datetime, Direction] = {}
    tape = prepare_replay(
        spec,
        frames,
        fundamentals,
        policy,
        plan,
        invalidations=invalidations,
        tick_size=Decimal(str(costs.tick_size)),
        fundamental_source=fundamental_source,
    )
    windows = [
        run_window(spec, series, tape, p, costs, policy, invalidations=invalidations)
        for p in (plan.development, plan.out_of_sample, *plan.walk_forward)
    ]
    bounds: dict[str, tuple[float, float]] = {}
    development = [
        c for stamp, c in tape.items() if plan.development.start <= stamp < plan.development.end
    ]
    for key in ("atr_fraction", "adx", "relative_volume"):
        values = [
            float(value)
            for c in development
            if isinstance(value := c.conditions.get(key), (float, int))
        ]
        if values:
            bounds[key] = (min(values), max(values))
    issues = []
    if not set(REQUIRED_TIMEFRAMES) <= {f.timeframe for f in frames}:
        issues.append("required_timeframe_missing")
    if any(
        f.completeness != Completeness.COMPLETE
        for f in frames
        if f.timeframe in REQUIRED_TIMEFRAMES
    ):
        issues.append("history_completeness_not_established")
    if not bounds or len(bounds) != 3:
        issues.append("development_condition_envelope_unavailable")
    if (
        not series.candles
        or series.candles[0].time > plan.development.start
        or series.candles[-1].end_time(series.timeframe)
        < (plan.walk_forward[-1].end if plan.walk_forward else plan.out_of_sample.end)
    ):
        issues.append("history_does_not_cover_plan")
    if any(f.source.received_at > as_utc(created_at) for f in frames):
        issues.append("history_received_after_report")
    if any(c.end_time(f.timeframe) > as_utc(created_at) for f in frames for c in f.candles):
        issues.append("history_contains_unclosed_or_future_candles")
    raw = (
        "".join(f.model_dump_json() for f in frames)
        + fundamentals.model_dump_json()
        + policy.model_dump_json()
        + (fundamental_history_sha256 or "")
    )
    report = StrategyValidation(
        report_sha256="0" * 64,
        strategy_id=spec.strategy_id,
        strategy_version=spec.version,
        specification_sha256=specification_digest(spec),
        symbol=series.symbol,
        created_at=created_at,
        expires_at=expires_at,
        data_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        data_provider=";".join(sorted({f.source.provider for f in frames})),
        code_sha256=implementation_digest(),
        costs=costs,
        plan=plan,
        development=windows[0],
        out_of_sample=windows[1],
        walk_forward=tuple(windows[2:]),
        condition_bounds=bounds,
        validation_context=ValidationContext(
            max_spread_points=max(
                [
                    costs.fallback_spread_points,
                    *(
                        c.spread_points
                        for c in series.candles
                        if plan.development.start <= c.time < plan.development.end
                    ),
                ]
            ),
            level_distance_atr_bounds=(min(distances), max(distances))
            if (
                distances := [
                    float(value)
                    for c in development
                    if isinstance(value := c.conditions.get("level_distance_atr"), (float, int))
                ]
            )
            else None,
            event_guard_minutes=policy.event_window_minutes,
        ),
        data_quality_issues=tuple(issues),
        reliable=False,
        passed=False,
        limitations=(
            "Research only. No state or activation changes; observed win rate is not a forecast.",
            "Bid OHLC plus worst per-window recorded/fallback spread; no tick execution replay.",
            "Per-fill spread/commission/slippage; slippage is a fee, not bracket-path modeling.",
            "Both stop/target touched uses stop-first assumption and disqualifies evidence.",
            "Fixed lots, one position per pair, next-open fills; no optimization/reinvestment.",
            "Holding limits count M15 bars; close all positions before each partition ends.",
            "Subgroup drawdown is realized; overall drawdown includes mark-to-market and swaps.",
            "Bar availability defaults to close; economic sources retain actual receipt times.",
        ),
    )
    failures = evidence_issues(report, check_digest=False)
    report = report.model_copy(update={"reliable": not failures, "passed": not failures})
    return report.model_copy(update={"report_sha256": report_digest(report)})
