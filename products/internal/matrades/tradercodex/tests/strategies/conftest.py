"""Synthetic patterns and account specifications; never market-performance evidence."""

import hashlib
from datetime import timedelta

import pytest

from codex_trading.intelligence.models import (
    REQUIRED_TIMEFRAMES,
    Direction,
    FrameAnalysis,
    FundamentalContext,
    IntelligencePolicy,
    KeyLevel,
    MarketOutlook,
    Regime,
    StructureEvent,
)
from codex_trading.models import Symbol
from codex_trading.mt5.schemas import Timeframe
from codex_trading.strategies.models import (
    ExecutionCosts,
    Family,
    VerificationPeriod,
    VerificationPlan,
)
from codex_trading.strategies.registry import draft_manifest


@pytest.fixture
def spec_for():
    return lambda family: next(s for s in draft_manifest().strategies if s.family == family)


@pytest.fixture
def context_for(now, source):
    def make(family=Family.TREND_PULLBACK, direction=Direction.BULLISH):
        bull = direction == Direction.BULLISH
        ranging = family == Family.MEAN_REVERSION
        regime = Regime.RANGING if ranging else (Regime.BULLISH if bull else Regime.BEARISH)
        features = dict(
            open=100.0,
            high=102.0 if bull else 102.0,
            low=98.0,
            close=101.0 if bull else 99.0,
            atr=2.0,
            adx=15.0 if ranging else 30.0,
            ema20=100.0,
            ema50=99.0 if bull else 101.0,
            rsi=55.0 if bull else 45.0,
            bullish_rejection=float(bull),
            bearish_rejection=float(not bull),
            bullish_engulfing=0.0,
            bearish_engulfing=0.0,
            breakout_up=float(bull),
            breakout_down=float(not bull),
            displacement_up=float(bull),
            displacement_down=float(not bull),
            relative_volume=2.0,
            bb_lower=100.0,
            bb_upper=100.0,
        )
        if ranging:
            features["rsi"] = 25.0 if bull else 75.0
        level = KeyLevel(
            level_id="1" * 64,
            symbol=Symbol.EURUSD,
            timeframe=Timeframe.H1,
            level_type="SUPPORT" if bull else "RESISTANCE",
            low=100.0 if bull else 99.8,
            high=100.2 if bull else 100.0,
            formed_at=now - timedelta(hours=3),
            confirmed_at=now - timedelta(hours=2),
            expires_at=now + timedelta(hours=1),
            invalidation_rule="Synthetic close invalidation",
            expiration_rule="Synthetic elapsed expiry",
            source_ids=("a" * 64,),
        )
        events = (
            StructureEvent(
                event_id="2" * 64,
                kind="LIQUIDITY_SWEEP",
                bar_low=97.0,
                bar_high=103.0,
                direction=direction,
                level_id=level.level_id,
                price=100.0,
                confirmed_at=now - timedelta(minutes=30),
            ),
            StructureEvent(
                event_id="3" * 64,
                kind="BOS",
                direction=direction,
                level_id=level.level_id,
                price=100.0,
                confirmed_at=now - timedelta(minutes=15),
            ),
            StructureEvent(
                event_id="4" * 64,
                kind="CHoCH",
                direction=direction,
                level_id=level.level_id,
                price=100.0,
                confirmed_at=now,
            ),
        )
        frames = tuple(
            FrameAnalysis(
                symbol=Symbol.EURUSD,
                timeframe=tf,
                as_of=now,
                last_closed_at=now,
                valid_until=now + timedelta(minutes=15),
                ready=True,
                direction=Direction.UNKNOWN if ranging else direction,
                regime=regime,
                volatility="NORMAL",
                features=features,
                swings=(),
                events=events if tf == Timeframe.M15 else (),
                levels=(level,),
                issues=(),
                used_candles_sha256="a" * 64,
                source=source,
            )
            for tf in REQUIRED_TIMEFRAMES
        )
        fundamental = FundamentalContext(
            as_of=now,
            valid_until=now + timedelta(minutes=15),
            symbol=Symbol.EURUSD,
            facts=(),
            interpretations=(),
            missing_categories=(),
            conflicting_fact_ids=(),
            event_risk="NO_PROHIBITED_EVENT_IN_COVERED_WINDOW",
            ready=True,
        )
        return MarketOutlook(
            report_id="b" * 64,
            symbol=Symbol.EURUSD,
            as_of=now,
            valid_until=now + timedelta(minutes=15),
            replay=False,
            policy_sha256=hashlib.sha256(
                IntelligencePolicy().model_dump_json().encode()
            ).hexdigest(),
            frames=frames,
            fundamentals=fundamental,
            regime=regime,
            higher_timeframe_direction=Direction.UNKNOWN if ranging else direction,
            significant_levels=(level,),
            liquidity_zones=(),
            scenarios=(),
            no_trade_reasons=("higher_timeframes_unconfirmed_or_conflicting",) if ranging else (),
            ready=not ranging,
            assumptions=("SYNTHETIC_TEST_ONLY",),
        )

    return make


@pytest.fixture
def costs():
    return ExecutionCosts(
        account_currency="USD",
        quote_currency="USD",
        contract_size=100.0,
        point=0.01,
        tick_size=0.01,
        volume_step=0.01,
        volume_min=0.01,
        volume_max=10.0,
        lots=0.02,
        cash=10000.0,
        margin_fraction=0.1,
        fallback_spread_points=20.0,
        commission_bps_per_side=0.0,
        commission_per_lot_per_side=0.0,
        slippage_bps_per_side=0.0,
        swap_long_per_lot_day=-2.0,
        swap_short_per_lot_day=-1.0,
        triple_swap_weekday=2,
        rollover_timezone="America/New_York",
        rollover_hour=17,
        rollover_weekdays=(0, 1, 2, 3, 4),
        verified=False,
        reference="SYNTHETIC_BROKER_COSTS",
    )


@pytest.fixture
def plan(now):
    return VerificationPlan(
        development=VerificationPeriod(start=now - timedelta(days=2), end=now - timedelta(days=1)),
        out_of_sample=VerificationPeriod(start=now - timedelta(days=1), end=now),
        criteria_reference="SYNTHETIC_PREDECLARED_CRITERIA",
        min_oos_trades=20,
        min_profit_factor=1.2,
        max_drawdown_fraction=0.1,
        declared_at=now - timedelta(days=3),
    )


@pytest.fixture
def candidate(spec_for, context_for, now):
    from codex_trading.strategies.rules import evaluate_setup

    return evaluate_setup(
        spec_for(Family.TREND_PULLBACK), context_for(), now, IntelligencePolicy(), research=True
    )[0]
