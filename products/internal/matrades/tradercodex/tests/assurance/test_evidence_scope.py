from datetime import timedelta
from decimal import Decimal

from codex_trading.assurance.models import AssuranceRequest
from codex_trading.intelligence.fundamental import FOCUS
from codex_trading.intelligence.models import Direction, IntelligencePolicy
from codex_trading.models import Symbol
from codex_trading.strategies.evidence import performance
from codex_trading.strategies.models import Family
from codex_trading.strategies.rules import evaluate_setup
from tests.assurance.conftest import reseal


def test_high_win_rate_negative_expectancy_rejected(assurance_case):
    c = assurance_case

    def change(window):
        outcomes = tuple(
            t.model_copy(update={"net_pnl": net, "net_r": net, "gross_pnl": net + 0.1})
            for i, t in enumerate(window.outcomes)
            for net in ([0.1 if i % 10 < 9 else -2.0])
        )
        curve = [c["record"].costs.cash]
        for trade in outcomes:
            curve.append(curve[-1] + trade.net_pnl)
        return window.model_copy(
            update={
                "outcomes": outcomes,
                "equity": tuple(curve),
                "metrics": performance(outcomes, tuple(curve), 1.0),
            }
        )

    record = c["record"].model_copy(
        update={
            "development": change(c["record"].development),
            "out_of_sample": change(c["record"].out_of_sample),
            "walk_forward": tuple(change(w) for w in c["record"].walk_forward),
        }
    )
    spec, record, approval = reseal(c["spec"], record, c["authorization"])
    candidate = c["request"].candidate.model_copy(
        update={"historical_evidence": spec.validation_references}
    )
    report = c["engine"](specification=spec, evidence=record, approval=approval).evaluate(
        c["request"].model_copy(update={"candidate": candidate}), c["now"]
    )
    assert report.evidence.historical_win_rate == 0.9
    assert report.expected_value.expected_net_return < 0
    assert report.decision == "REJECT"


def test_independent_period_minimum_and_uncertainty_cannot_be_omitted(assurance_case):
    c = assurance_case
    policy = c["policy"].model_copy(update={"min_holdout_periods": 3})
    assert c["engine"](settings=policy).evaluate(c["request"], c["now"]).decision == "PAPER_ONLY"
    policy = c["policy"].model_copy(update={"minimum_bootstrap_blocks": 100})
    report = c["engine"](settings=policy).evaluate(c["request"], c["now"])
    assert report.expected_value.uncertainty_interval is None
    assert report.decision == "PAPER_ONLY"


def test_direction_cannot_borrow_same_regime_results(assurance_case):
    c = assurance_case
    record = c["record"]

    def change(window):
        return window.model_copy(
            update={
                "outcomes": tuple(
                    t.model_copy(update={"direction": Direction.BEARISH}) for t in window.outcomes
                )
            }
        )

    record = record.model_copy(
        update={
            "development": change(record.development),
            "out_of_sample": change(record.out_of_sample),
            "walk_forward": tuple(change(w) for w in record.walk_forward),
        }
    )
    spec, record, approval = reseal(c["spec"], record, c["authorization"])
    candidate = c["request"].candidate.model_copy(
        update={"historical_evidence": spec.validation_references}
    )
    report = c["engine"](specification=spec, evidence=record, approval=approval).evaluate(
        c["request"].model_copy(update={"candidate": candidate}), c["now"]
    )
    assert report.evidence.conditional_trades == 0
    assert report.decision == "PAPER_ONLY"


def test_expiring_authorization_bounds_assurance_lifetime(assurance_case):
    c = assurance_case
    approval = c["authorization"].model_copy(update={"expires_at": c["now"] + timedelta(seconds=1)})
    report = c["engine"](approval=approval).evaluate(c["request"], c["now"])
    assert report.decision == "APPROVE_FOR_RISK_REVIEW"
    assert report.valid_until == approval.expires_at


def test_broker_secrets_are_excluded_from_audit(assurance_case):
    from pydantic import SecretStr

    c = assurance_case
    execution = c["request"].execution
    identity = execution.quote.tick.identity.model_copy(
        update={
            "login": SecretStr("PRIVATE_LOGIN_TEST"),
            "server": SecretStr("PRIVATE_SERVER_TEST"),
        }
    )
    tick = execution.quote.tick.model_copy(update={"identity": identity})
    request = c["request"].model_copy(
        update={
            "execution": execution.model_copy(
                update={"quote": execution.quote.model_copy(update={"tick": tick})}
            )
        }
    )
    report = c["engine"]().evaluate(request, c["now"])
    payload = c["journal"].get(report.report_id).model_dump_json()
    assert "PRIVATE_LOGIN" not in payload and "PRIVATE_SERVER" not in payload


def test_distinct_broker_symbols_and_contracts(assurance_case, context_for):
    c = assurance_case
    for symbol, broker, base, contract in (
        (Symbol.EURUSD, "EURUSD.a", "EUR", 100000.0),
        (Symbol.XAUUSD, "GOLD.m", "XAU", 100.0),
        (Symbol.BTCUSD, "XBTUSD.test", "BTC", 1.0),
    ):
        context = context_for(Family.TREND_PULLBACK)
        context = context.model_copy(
            update={
                "symbol": symbol,
                "frames": tuple(
                    f.model_copy(
                        update={
                            "symbol": symbol,
                            "levels": tuple(
                                level.model_copy(update={"symbol": symbol}) for level in f.levels
                            ),
                        }
                    )
                    for f in context.frames
                ),
                "significant_levels": tuple(
                    level.model_copy(update={"symbol": symbol})
                    for level in context.significant_levels
                ),
                "fundamentals": context.fundamentals.model_copy(update={"symbol": symbol}),
            }
        )
        record = c["record"].model_copy(
            update={
                "symbol": symbol,
                "costs": c["record"].costs.model_copy(update={"contract_size": contract}),
            }
        )
        spec, record, approval = reseal(
            c["spec"], record, c["authorization"].model_copy(update={"symbol": symbol})
        )
        candidate, _ = evaluate_setup(spec, context, c["now"], IntelligencePolicy(), research=False)
        execution = c["request"].execution
        tick = execution.quote.tick.model_copy(update={"symbol": symbol, "broker_symbol": broker})
        quote = execution.quote.model_copy(
            update={
                "tick": tick,
                "session": execution.quote.session.model_copy(update={"symbol": symbol}),
            }
        )
        mapping = execution.specification.mapping.model_copy(
            update={"symbol": symbol, "broker_symbol": broker, "base_currency": base}
        )
        specification = execution.specification.model_copy(
            update={"mapping": mapping, "contract_size": Decimal(str(contract))}
        )
        execution = execution.model_copy(
            update={
                "quote": quote,
                "specification": specification,
                "schedule": execution.schedule.model_copy(update={"broker_symbol": broker}),
                "costs": execution.costs.model_copy(
                    update={
                        "broker_symbol": broker,
                        "costs": execution.costs.costs.model_copy(
                            update={"contract_size": contract}
                        ),
                    }
                ),
            }
        )
        feed = (
            c["request"]
            .fundamentals.feeds[0]
            .model_copy(update={"symbols": (symbol,), "categories": FOCUS[symbol]})
        )
        fundamentals = c["request"].fundamentals.model_copy(update={"feeds": (feed,)})
        policy = c["policy"].model_copy(update={"max_spread_points": {symbol: 20.0}})
        request = AssuranceRequest(
            candidate=candidate, context=context, fundamentals=fundamentals, execution=execution
        )
        report = c["engine"](
            specification=spec, evidence=record, approval=approval, settings=policy
        ).evaluate(request, c["now"])
        assert report.decision == "APPROVE_FOR_RISK_REVIEW", report.reasons


def test_a_rating_obeys_approved_policy_and_never_implies_probability(assurance_case):
    from codex_trading.intelligence.structure import identifier

    c = assurance_case
    record = c["record"]
    prior = record.walk_forward[-1]
    period = prior.period.model_copy(
        update={
            "start": prior.period.start + timedelta(days=1),
            "end": prior.period.end + timedelta(days=1),
        }
    )
    outcomes = tuple(
        t.model_copy(
            update={
                "signal_id": identifier("MOCK_THIRD_WINDOW", t.signal_id),
                "entered_at": t.entered_at + timedelta(days=1),
                "exited_at": t.exited_at + timedelta(days=1),
            }
        )
        for t in prior.outcomes
    )
    third = prior.model_copy(update={"period": period, "outcomes": outcomes})
    plan = record.plan.model_copy(update={"walk_forward": (*record.plan.walk_forward, period)})
    record = record.model_copy(
        update={"plan": plan, "walk_forward": (*record.walk_forward, third), "created_at": c["now"]}
    )
    spec, record, approval = reseal(
        c["spec"], record, c["authorization"].model_copy(update={"approved_at": c["now"]})
    )
    request = c["request"].model_copy(
        update={
            "candidate": c["request"].candidate.model_copy(
                update={"historical_evidence": spec.validation_references}
            )
        }
    )
    policy = c["policy"].model_copy(update={"a_min_conditional_trades": 100})
    normal = c["engine"](
        specification=spec, evidence=record, approval=approval, settings=policy
    ).evaluate(request, c["now"])
    assert normal.confidence_rating == "B"
    empirical_only_policy = policy.model_copy(update={"a_requires_probability": False})
    empirical = c["engine"](
        specification=spec, evidence=record, approval=approval, settings=empirical_only_policy
    ).evaluate(request, c["now"])
    assert empirical.confidence_rating == "A" and empirical.decision == "APPROVE_FOR_RISK_REVIEW"
    assert empirical.probability.conditional_probability is None


def test_entry_delay_and_account_currency_are_mandatory(assurance_case):
    c = assurance_case
    execution = c["request"].execution
    now = c["now"]
    account = execution.account.model_copy(update={"currency": "EUR"})
    request = c["request"].model_copy(
        update={"execution": execution.model_copy(update={"account": account})}
    )
    result = c["engine"]().evaluate(request, now)
    assert result.decision == "MONITOR"
    assert "broker_account_identity_or_currency_mismatch" in result.reasons
    assert result.expected_value.expected_net_return is None
    delayed = c["engine"]().evaluate(c["request"], now + timedelta(seconds=6))
    assert "next_open_entry_confirmation_too_old" in delayed.reasons
    assert delayed.decision == "MONITOR"


def test_demo_risk_review_requires_independent_demo_account(assurance_case):
    from codex_trading.models import ExecutionMode
    from codex_trading.mt5.schemas import AccountTradeMode
    from codex_trading.strategies.models import StrategyState

    c = assurance_case
    spec = c["spec"].model_copy(update={"state": StrategyState.DEMO})
    approval = c["authorization"].model_copy(update={"mode": ExecutionMode.DEMO})
    candidate, _ = evaluate_setup(
        spec, c["request"].context, c["now"], IntelligencePolicy(), research=False
    )
    execution = c["request"].execution
    execution = execution.model_copy(
        update={
            "account": execution.account.model_copy(update={"trade_mode": AccountTradeMode.REAL})
        }
    )
    request = c["request"].model_copy(update={"candidate": candidate, "execution": execution})
    result = c["engine"](specification=spec, approval=approval).evaluate(
        request, c["now"], mode=ExecutionMode.DEMO
    )
    assert result.decision == "MONITOR"
    assert "demo_account_not_independently_confirmed" in result.reasons
