"""Synthetic assurance correctness cases; no actual broker data or profitability evidence."""

from datetime import timedelta

import pytest

from codex_trading.assurance.engine import TradeAssuranceEngine
from codex_trading.assurance.models import (
    AssurancePolicy,
    AssuranceRequest,
    CurrentCosts,
    ExecutionInputs,
)
from codex_trading.assurance.store import SQLiteAssuranceJournal
from codex_trading.intelligence.fundamental import FOCUS
from codex_trading.intelligence.models import (
    Direction,
    FeedStatus,
    FundamentalBundle,
    IntelligencePolicy,
    Regime,
)
from codex_trading.intelligence.structure import identifier
from codex_trading.models import ExecutionMode, Symbol
from codex_trading.mt5.schemas import (
    AccountSnapshot,
    AccountTradeMode,
    Availability,
    BrokerIdentity,
    BrokerQuote,
    BrokerTick,
    ConnectionHealth,
    SessionStatus,
    SymbolMapping,
    TradingSpecification,
)
from codex_trading.mt5.sessions import SessionWindow, VerifiedSchedule
from codex_trading.strategies.evidence import implementation_digest, performance, report_digest
from codex_trading.strategies.models import (
    Authorization,
    Family,
    StrategyManifest,
    StrategyState,
    StrategyValidation,
    TradeOutcome,
    ValidationContext,
    VerificationPeriod,
    VerificationPlan,
    VerificationWindow,
)
from codex_trading.strategies.registry import StrategyCatalog, specification_digest
from codex_trading.strategies.rules import evaluate_setup
from tests.strategies.conftest import context_for as context_for
from tests.strategies.conftest import costs as costs
from tests.strategies.conftest import spec_for as spec_for


def reseal(spec, record, authorization):
    record = StrategyValidation.model_validate(record.model_dump())
    record = record.model_copy(update={"report_sha256": report_digest(record)})
    spec = spec.model_copy(update={"validation_references": (record.report_sha256,)})
    authorization = authorization.model_copy(update={"validation_sha256": record.report_sha256})
    return spec, record, authorization


@pytest.fixture
def assurance_case(now, source, spec_for, context_for, costs, tmp_path):
    def period(days):
        return VerificationPeriod(
            start=now - timedelta(days=days), end=now - timedelta(days=days - 1)
        )

    plan = VerificationPlan(
        development=period(4),
        out_of_sample=period(3),
        walk_forward=(period(2),),
        declared_at=now - timedelta(days=5),
        criteria_reference="MOCK_PREREGISTRATION_ONLY",
        min_oos_trades=20,
        min_profit_factor=1.2,
        max_drawdown_fraction=0.1,
    )

    def window(interval):
        trades = tuple(
            TradeOutcome(
                signal_id=identifier("MOCK", interval.start, i),
                entered_at=interval.start + timedelta(minutes=i * 20),
                exited_at=interval.start + timedelta(minutes=i * 20 + 10),
                direction=Direction.BULLISH,
                entry=100.0,
                exit=102.0 if i % 5 < 3 else 99.0,
                lots=costs.lots,
                gross_pnl=2.1 if i % 5 < 3 else -0.9,
                trading_costs=0.1,
                net_pnl=2.0 if i % 5 < 3 else -1.0,
                initial_risk=1.0,
                net_r=2.0 if i % 5 < 3 else -1.0,
                outcome="TARGET" if i % 5 < 3 else "STOP",
                session="LONDON",
                regime=Regime.BULLISH,
                partial_exits=0,
                ambiguous=False,
            )
            for i in range(50)
        )
        equity = [costs.cash]
        for trade in trades:
            equity.append(equity[-1] + trade.net_pnl)
        metrics = performance(trades, tuple(equity), 1.0)
        return VerificationWindow(
            period=interval,
            outcomes=trades,
            metrics=metrics,
            by_session={"LONDON": metrics},
            by_regime={Regime.BULLISH: metrics},
            issues=(),
            equity=tuple(equity),
        )

    spec = spec_for(Family.TREND_PULLBACK)
    record = StrategyValidation(
        report_sha256="0" * 64,
        strategy_id=spec.strategy_id,
        strategy_version=spec.version,
        specification_sha256=specification_digest(spec),
        symbol=Symbol.EURUSD,
        created_at=now - timedelta(hours=12),
        expires_at=now + timedelta(days=30),
        data_sha256="c" * 64,
        data_provider="MOCK_VERIFICATION_FOR_UNIT_TEST_ONLY",
        code_sha256=implementation_digest(),
        costs=costs.model_copy(update={"verified": True}),
        plan=plan,
        development=window(plan.development),
        out_of_sample=window(plan.out_of_sample),
        walk_forward=(window(plan.walk_forward[0]),),
        condition_bounds={
            "atr_fraction": (0.001, 0.1),
            "adx": (20.0, 50.0),
            "relative_volume": (1.0, 3.0),
        },
        validation_context=ValidationContext(
            max_spread_points=20, level_distance_atr_bounds=(0.0, 2.0), event_guard_minutes=30
        ),
        data_quality_issues=(),
        reliable=True,
        passed=True,
        limitations=("FABRICATED_TEST_ONLY_NO_FINANCIAL_INFERENCE",),
    )
    record = record.model_copy(update={"report_sha256": report_digest(record)})
    spec = spec.model_copy(
        update={"state": StrategyState.PAPER, "validation_references": (record.report_sha256,)}
    )
    authorization = Authorization(
        strategy_id=spec.strategy_id,
        version=spec.version,
        symbol=Symbol.EURUSD,
        specification_sha256=specification_digest(spec),
        mode=ExecutionMode.PAPER,
        approved_at=now - timedelta(hours=1),
        expires_at=now + timedelta(hours=2),
        operator_reference="MOCK_TEST_APPROVAL",
        validation_sha256=record.report_sha256,
    )
    context = context_for()
    candidate, _ = evaluate_setup(spec, context, now, IntelligencePolicy(), research=False)
    identity = BrokerIdentity(
        broker="SYNTHETIC_TEST_BROKER", account_ref="a" * 64, server_ref="b" * 64
    )
    schedule = VerifiedSchedule(
        broker_symbol="EURUSD.test",
        server_ref=identity.server_ref,
        timezone="UTC",
        reference="MOCK_VERIFIED_SCHEDULE",
        valid_from=now - timedelta(days=1),
        valid_until=now + timedelta(days=1),
        windows=tuple(SessionWindow(weekday=i, start_second=0, end_second=86400) for i in range(5)),
    )
    tick = BrokerTick(
        identity=identity,
        symbol=Symbol.EURUSD,
        broker_symbol="EURUSD.test",
        time=now,
        received_at=now,
        bid="101",
        ask="101.1",
        last="101",
        volume=1,
        volume_real=None,
        flags=0,
    )
    spread = tick.ask - tick.bid
    quote = BrokerQuote(
        tick=tick,
        broker_spread_points=10,
        calculated_spread=spread,
        spread_bps=spread / tick.bid * 10000,
        session=SessionStatus(
            symbol=Symbol.EURUSD,
            observed_at=now,
            availability=Availability.OPEN,
            schedule_reference=schedule.reference,
            reason="MOCK_ONLY",
        ),
    )
    specification = TradingSpecification(
        identity=identity,
        mapping=SymbolMapping(
            symbol=Symbol.EURUSD,
            broker_symbol="EURUSD.test",
            base_currency="EUR",
            profit_currency="USD",
        ),
        observed_at=now,
        digits=2,
        point=".01",
        contract_size="100",
        tick_size=".01",
        tick_value=1,
        tick_value_profit=1,
        tick_value_loss=1,
        volume_min=".01",
        volume_max="10",
        volume_step=".01",
        stops_level_points=2,
        freeze_level_points=0,
        spread_points=10,
        spread_floating=True,
        trade_mode=4,
        order_mode_flags=49,
        supported_order_types=("MARKET", "STOP_LOSS", "TAKE_PROFIT"),
        filling_mode_flags=1,
        expiration_mode_flags=1,
    )
    execution = ExecutionInputs(
        account=AccountSnapshot(
            identity=identity,
            observed_at=now,
            trade_mode=AccountTradeMode.DEMO,
            currency="USD",
            balance=10000,
            equity=10000,
            free_margin=10000,
            used_margin=0,
            margin_level=None,
            leverage=100,
            trade_allowed=True,
            expert_trading_allowed=True,
        ),
        quote=quote,
        specification=specification,
        schedule=schedule,
        health=ConnectionHealth(
            checked_at=now, terminal_connected=True, broker_connected=True, identity_verified=True
        ),
        costs=CurrentCosts(
            account_ref=identity.account_ref,
            server_ref=identity.server_ref,
            broker_symbol=tick.broker_symbol,
            observed_at=now,
            valid_until=now + timedelta(hours=1),
            costs=costs.model_copy(update={"verified": True}),
        ),
    )
    fundamentals = FundamentalBundle(
        feeds=(
            FeedStatus(
                provider="SYNTHETIC_CALENDAR_COVERAGE_ONLY",
                categories=FOCUS[Symbol.EURUSD],
                symbols=(Symbol.EURUSD,),
                checked_at=now - timedelta(minutes=1),
                valid_until=now + timedelta(hours=1),
                coverage_start=now - timedelta(days=1),
                coverage_end=now + timedelta(days=2),
                available=True,
                reference="MOCK_COVERAGE",
            ),
        )
    )
    policy = AssurancePolicy(
        expected_account_ref=identity.account_ref,
        expected_server_ref=identity.server_ref,
        max_spread_points={Symbol.EURUSD: 20},
    )
    journal = SQLiteAssuranceJournal(tmp_path / "assurance.sqlite")
    request = AssuranceRequest(
        candidate=candidate, context=context, fundamentals=fundamentals, execution=execution
    )

    def engine(
        specification=spec, evidence=record, approval=authorization, settings=policy, store=journal
    ):
        manifest = StrategyManifest(
            strategies=(specification,), authorizations=(approval,) if approval else ()
        )
        return TradeAssuranceEngine(
            StrategyCatalog(manifest), (evidence,) if evidence else (), settings, store
        )

    return {
        "spec": spec,
        "record": record,
        "authorization": authorization,
        "request": request,
        "policy": policy,
        "journal": journal,
        "engine": engine,
        "now": now,
    }
