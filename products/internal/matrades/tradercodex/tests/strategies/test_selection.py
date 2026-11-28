from datetime import timedelta

import pytest
from pydantic import ValidationError

from codex_trading.intelligence.models import Direction, IntelligencePolicy, Regime
from codex_trading.models import ExecutionMode, Symbol
from codex_trading.mt5.schemas import Timeframe
from codex_trading.strategies.models import (
    Authorization,
    Family,
    StrategyManifest,
    StrategySpec,
    StrategyState,
)
from codex_trading.strategies.registry import StrategyCatalog, draft_manifest, specification_digest
from codex_trading.strategies.rules import evaluate_setup, session_at
from codex_trading.strategies.selection import StrategySelector


@pytest.mark.parametrize("family", list(Family))
@pytest.mark.parametrize("direction", [Direction.BULLISH, Direction.BEARISH])
def test_all_six_deterministic_patterns(family, direction, spec_for, context_for, now):
    spec, context = spec_for(family), context_for(family, direction)
    candidate, reasons = evaluate_setup(spec, context, now, IntelligencePolicy(), research=True)
    assert not reasons
    assert candidate.direction == direction
    assert candidate.reward_risk == spec.parameters.target_r_multiple
    assert candidate.signal_at == now
    assert not candidate.executable and candidate.research_only
    assert candidate == evaluate_setup(spec, context, now, IntelligencePolicy(), research=True)[0]


def test_default_manifest_has_no_approvals_or_candidates(context_for, now):
    manifest = draft_manifest()
    assert len(manifest.strategies) == 6 and not manifest.authorizations
    result = StrategySelector(StrategyCatalog(manifest)).select(context_for(), now)
    assert not result.candidates
    assert all("exact_version_not_operator_authorized" in r for r in result.rejections.values())


@pytest.mark.parametrize(
    "mutation,reason",
    [
        ({"regime": Regime.UNKNOWN}, "unsupported_instrument_or_regime"),
        ({"as_of": None}, "expired_future_or_replayed_context"),
        ({"replay": True}, "expired_future_or_replayed_context"),
    ],
)
def test_bad_context(mutation, reason, spec_for, context_for, now):
    context = context_for()
    if "as_of" in mutation:
        later = now + timedelta(minutes=15)
    else:
        context = context.model_copy(update=mutation)
        later = now
    _, reasons = evaluate_setup(
        spec_for(Family.TREND_PULLBACK), context, later, IntelligencePolicy()
    )
    assert reason in reasons


@pytest.mark.parametrize(
    "key,value",
    [("atr", None), ("atr", 0.0), ("ema20", None), ("bullish_rejection", 0.0), ("rsi", 90.0)],
)
def test_missing_or_nonmatching_features(key, value, spec_for, context_for, now):
    context = context_for()
    frames = tuple(
        f.model_copy(update={"features": {**f.features, key: value}})
        if f.timeframe == Timeframe.M15
        else f
        for f in context.frames
    )
    candidate, _ = evaluate_setup(
        spec_for(Family.TREND_PULLBACK),
        context.model_copy(update={"frames": frames}),
        now,
        IntelligencePolicy(),
        research=True,
    )
    assert candidate is None


def test_no_calendar_means_no_setup(spec_for, context_for, now):
    context = context_for()
    fundamental = context.fundamentals.model_copy(update={"ready": False, "event_risk": "UNKNOWN"})
    context = context.model_copy(update={"fundamentals": fundamental, "ready": False})
    _, reasons = evaluate_setup(
        spec_for(Family.TREND_PULLBACK), context, now, IntelligencePolicy(), research=True
    )
    assert "fundamental_or_event_risk_unavailable" in reasons


def test_sweep_requires_subsequent_confirmation(spec_for, context_for, now):
    context = context_for(Family.SWEEP_SHIFT)
    frames = tuple(
        f.model_copy(update={"events": tuple(e for e in f.events if e.kind != "LIQUIDITY_SWEEP")})
        for f in context.frames
    )
    assert (
        evaluate_setup(
            spec_for(Family.SWEEP_SHIFT),
            context.model_copy(update={"frames": frames}),
            now,
            IntelligencePolicy(),
            research=True,
        )[0]
        is None
    )


def test_duplicate_versions_and_conflicts_are_not_ranked(spec_for, context_for, now):
    spec = spec_for(Family.TREND_PULLBACK)
    second = spec.model_copy(update={"version": "1.1.0"})
    selector = StrategySelector(StrategyCatalog(StrategyManifest(strategies=(spec, second))))
    result = selector.select(context_for(), now, research=True)
    assert not result.candidates and len(result.rejections) == 2
    assert all(
        "duplicate_exposure_requires_portfolio_approval" in reasons
        for reasons in result.rejections.values()
    )


def test_version_and_parameter_binding(spec_for):
    spec = spec_for(Family.TREND_PULLBACK)
    assert specification_digest(spec) != specification_digest(
        spec.model_copy(update={"version": "2"})
    )
    assert specification_digest(spec) != specification_digest(
        spec.model_copy(
            update={"parameters": spec.parameters.model_copy(update={"target_r_multiple": 3.0})}
        )
    )
    assert specification_digest(spec) == specification_digest(
        spec.model_copy(update={"state": StrategyState.PAPER, "validation_references": ("a" * 64,)})
    )
    catalog = StrategyCatalog(StrategyManifest(strategies=(spec,)))
    assert catalog.get(spec.strategy_id, "wrong") is None
    assert catalog.get(spec.strategy_id, spec.version) == spec


def test_invalid_manifest_states(spec_for):
    spec = spec_for(Family.TREND_PULLBACK)
    with pytest.raises(ValidationError):
        StrategyManifest(strategies=(spec, spec))
    with pytest.raises(ValidationError):
        StrategySpec.model_validate({**spec.model_dump(), "state": "PAPER"})


def test_research_path_never_runtime_manifest(tmp_path):
    path = tmp_path / "research" / "strategies.json"
    path.parent.mkdir()
    path.write_text(draft_manifest().model_dump_json())
    with pytest.raises(ValueError, match="operator-owned"):
        StrategyCatalog.load(path)


def test_live_and_suspended_always_denied(spec_for, context_for, now):
    spec = spec_for(Family.TREND_PULLBACK).model_copy(update={"state": StrategyState.SUSPENDED})
    selector = StrategySelector(StrategyCatalog(StrategyManifest(strategies=(spec,))))
    assert not selector.select(context_for(), now, research=True).candidates
    assert not selector.select(
        context_for(), now, research=True, mode=ExecutionMode.LIVE
    ).candidates
    with pytest.raises(ValidationError, match="LIVE"):
        Authorization(
            strategy_id=spec.strategy_id,
            version=spec.version,
            specification_sha256=specification_digest(spec),
            symbol=Symbol.EURUSD,
            mode=ExecutionMode.LIVE,
            approved_at=now,
            expires_at=now + timedelta(hours=1),
            operator_reference="SYNTHETIC",
            validation_sha256="a" * 64,
        )


def test_dst_and_session_restrictions(now):
    policy = IntelligencePolicy()
    assert session_at(now.replace(month=1, hour=8), ("LONDON",), policy) == "LONDON"
    assert session_at(now.replace(month=7, hour=7), ("LONDON",), policy) == "LONDON"
    assert session_at(now.replace(hour=1), ("LONDON", "NEW_YORK"), policy) is None


def test_signal_identity_stable_during_same_closed_bar(spec_for, context_for, now):
    spec, context = spec_for(Family.TREND_PULLBACK), context_for()
    a, _ = evaluate_setup(spec, context, now, IntelligencePolicy(), research=True)
    b, _ = evaluate_setup(
        spec, context, now + timedelta(seconds=30), IntelligencePolicy(), research=True
    )
    assert a.signal_id == b.signal_id


def test_opposing_candidates_are_all_rejected(monkeypatch, spec_for, context_for, now):
    from codex_trading.strategies import selection

    specs = (spec_for(Family.TREND_PULLBACK), spec_for(Family.BOS_RETEST))

    def evaluate(spec, *args, **kwargs):
        direction = Direction.BULLISH if spec.family == Family.TREND_PULLBACK else Direction.BEARISH
        return evaluate_setup(
            spec, context_for(spec.family, direction), now, IntelligencePolicy(), research=True
        )

    monkeypatch.setattr(selection, "evaluate_setup", evaluate)
    result = StrategySelector(StrategyCatalog(StrategyManifest(strategies=specs))).select(
        context_for(), now, research=True
    )
    assert not result.candidates
    assert all(reasons == ("conflicting_signals",) for reasons in result.rejections.values())


def test_missing_timeframe_policy_mismatch_and_opposite_structure(spec_for, context_for, now):
    spec, context = spec_for(Family.TREND_PULLBACK), context_for()
    assert evaluate_setup(
        spec,
        context.model_copy(update={"frames": context.frames[:-1]}),
        now,
        IntelligencePolicy(),
        research=True,
    )[1] == ("missing_or_duplicate_timeframe",)
    assert (
        "intelligence_policy_mismatch"
        in evaluate_setup(
            spec, context, now, IntelligencePolicy(event_window_minutes=31), research=True
        )[1]
    )
    frames = tuple(
        f.model_copy(
            update={
                "events": tuple(
                    e.model_copy(update={"direction": Direction.BEARISH}) for e in f.events
                )
            }
        )
        if f.timeframe == Timeframe.M15
        else f
        for f in context.frames
    )
    assert (
        evaluate_setup(
            spec,
            context.model_copy(update={"frames": frames}),
            now,
            IntelligencePolicy(),
            research=True,
        )[0]
        is None
    )


@pytest.mark.parametrize("symbol", list(Symbol))
def test_supported_instruments_are_explicit(spec_for, context_for, now, symbol):
    context = context_for()
    context = context.model_copy(
        update={
            "symbol": symbol,
            "frames": tuple(f.model_copy(update={"symbol": symbol}) for f in context.frames),
            "fundamentals": context.fundamentals.model_copy(update={"symbol": symbol}),
        }
    )
    result, _ = evaluate_setup(
        spec_for(Family.TREND_PULLBACK), context, now, IntelligencePolicy(), research=True
    )
    assert result.symbol == symbol
