from datetime import timedelta
from decimal import Decimal

import pytest

from codex_trading.components.assurance import TradeAssuranceEngine
from codex_trading.components.strategies import StrategyRegistry
from codex_trading.config import ProductionConfig, RiskSettings
from codex_trading.models import Reason, StrategyStatus, Symbol


def engine(production, policy):
    return TradeAssuranceEngine(StrategyRegistry(production), policy)


def test_complete_synthetic_inputs_pass_foundation_checks(production, policy, signal, market, now):
    assert engine(production, policy).assess(signal, market, now).allowed


def test_empty_registry_denies(policy, signal, market, now):
    result = engine(ProductionConfig(), policy).assess(signal, market, now)
    assert not result.allowed
    assert Reason.UNKNOWN_STRATEGY in result.reasons


@pytest.mark.parametrize(
    "status",
    [
        StrategyStatus.EXPERIMENTAL,
        StrategyStatus.VALIDATED,
        StrategyStatus.RETIRED,
    ],
)
def test_only_approved_strategies_allowed(status, strategy, policy, signal, market, now):
    production = ProductionConfig(strategies=(strategy.model_copy(update={"status": status}),))
    assert (
        Reason.UNAPPROVED_STRATEGY
        in engine(production, policy)
        .assess(
            signal,
            market,
            now,
        )
        .reasons
    )


@pytest.mark.parametrize("field", ["quote", "fundamental", "technical", "structure", "regime"])
def test_missing_market_input_denies(field, production, policy, signal, market, now):
    result = engine(production, policy).assess(
        signal,
        market.model_copy(update={field: None}),
        now,
    )
    assert not result.allowed
    expected = Reason.MISSING_QUOTE if field == "quote" else Reason.MISSING_ANALYSIS
    assert expected in result.reasons


def test_missing_signal_denies(production, policy, market, now):
    assert engine(production, policy).assess(None, market, now).reasons == (Reason.MISSING_SIGNAL,)


def test_expired_signal_denies(production, policy, signal, market, now):
    assert (
        Reason.EXPIRED_SIGNAL
        in engine(production, policy)
        .assess(
            signal,
            market,
            now + timedelta(seconds=30),
        )
        .reasons
    )


@pytest.mark.parametrize("seconds,expected", [(-6, Reason.STALE_INPUT), (1, Reason.FUTURE_INPUT)])
def test_stale_or_future_quote_denies(seconds, expected, production, policy, signal, market, now):
    stamp = now + timedelta(seconds=seconds)
    source = market.quote.source.model_copy(update={"observed_at": stamp, "received_at": stamp})
    quote = market.quote.model_copy(update={"source": source})
    result = engine(production, policy).assess(
        signal, market.model_copy(update={"quote": quote}), now
    )
    assert expected in result.reasons


def test_quote_age_boundary_is_inclusive(production, policy, signal, market, now):
    stamp = now - timedelta(seconds=5)
    source = market.quote.source.model_copy(update={"observed_at": stamp, "received_at": stamp})
    quote = market.quote.model_copy(update={"source": source})
    assert (
        engine(production, policy)
        .assess(
            signal,
            market.model_copy(update={"quote": quote}),
            now,
        )
        .allowed
    )


def test_spread_missing_policy_and_excessive(production, policy, signal, market, now):
    assert (
        Reason.MISSING_SPREAD_POLICY
        in engine(production, RiskSettings())
        .assess(
            signal,
            market,
            now,
        )
        .reasons
    )
    quote = market.quote.model_copy(update={"ask": Decimal("1.11")})
    assert (
        Reason.EXCESSIVE_SPREAD
        in engine(production, policy)
        .assess(
            signal,
            market.model_copy(update={"quote": quote}),
            now,
        )
        .reasons
    )


def test_wrong_symbol_and_strategy_version(production, policy, signal, market, now):
    quote = market.quote.model_copy(update={"symbol": Symbol.XAUUSD})
    assert (
        Reason.SYMBOL_MISMATCH
        in engine(production, policy)
        .assess(
            signal,
            market.model_copy(update={"quote": quote}),
            now,
        )
        .reasons
    )
    changed = signal.model_copy(update={"strategy_version": "absent"})
    assert not engine(production, policy).assess(changed, market, now).allowed


@pytest.mark.parametrize("field", ["fundamental", "technical", "structure", "regime"])
def test_unready_analysis_denies(field, production, policy, signal, market, now):
    changed = getattr(market, field).model_copy(update={"ready": False})
    result = engine(production, policy).assess(
        signal, market.model_copy(update={field: changed}), now
    )
    assert Reason.ANALYSIS_UNAVAILABLE in result.reasons


def test_old_signal_evidence_cannot_be_laundered(production, policy, signal, market, now):
    stamp = now - timedelta(seconds=301)
    source = signal.evidence[0].model_copy(update={"observed_at": stamp, "received_at": stamp})
    result = engine(production, policy).assess(
        signal.model_copy(update={"evidence": (source,)}), market, now
    )
    assert Reason.STALE_INPUT in result.reasons
