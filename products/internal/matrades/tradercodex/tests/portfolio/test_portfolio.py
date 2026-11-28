from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from codex_trading.mt5.schemas import Deal, Order, Position
from codex_trading.portfolio.models import PortfolioPolicy, RiskTier
from codex_trading.portfolio.store import RiskStore


def evaluate(case, book=None, policy=None, report=None):
    engine = case["risk_engine"](policy or case["risk_policy"])
    return engine.evaluate(
        report or case["report"], book or case["book"], case["specification"], case["now"]
    )


def position(case, **changes):
    b = case["book"]
    return Position(
        identity=b.account.identity,
        observed_at=b.observed_at,
        ticket=1,
        identifier=1,
        broker_symbol="EURUSD.test",
        symbol="EURUSD",
        side=0,
        opened_at=b.observed_at,
        updated_at=b.observed_at,
        volume=".01",
        price_open=101,
        price_current=101,
        stop_loss=100,
        take_profit=103,
        profit=0,
        swap=0,
        magic=0,
    ).model_copy(update=changes)


def test_equity_sizing_and_durable_audit(risk_case):
    result = evaluate(risk_case)
    assert result.decision == "RESERVED", result.reasons
    assert 0 < result.loss_at_stop <= Decimal(25)
    assert result.volume % risk_case["specification"].volume_step == 0
    assert RiskStore(risk_case["store"].path).get(result.decision_id) == result


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"complete": False}, "INCONSISTENT"),
        ({"observed_at": "STALE"}, "STALE"),
        ({"account": "MARGIN"}, "MARGIN"),
        ({"health": "OFFLINE"}, "DISCONNECTED"),
        ({"positions": "MANUAL"}, "DUPLICATE"),
        ({"positions": "NO_STOP"}, "UNAVAILABLE"),
        ({"positions": "UNKNOWN"}, "UNAVAILABLE"),
        ({"orders": "PENDING"}, "DUPLICATE"),
    ],
)
def test_broker_fail_closed(risk_case, change, reason):
    book = risk_case["book"]
    if "observed_at" in change:
        change = {"observed_at": book.observed_at - timedelta(seconds=10)}
    elif change.get("account") == "MARGIN":
        change = {"account": book.account.model_copy(update={"free_margin": Decimal(0)})}
    elif "health" in change:
        change = {"health": book.health.model_copy(update={"broker_connected": False})}
    elif "positions" in change:
        mode = change["positions"]
        change = {
            "positions": (
                position(
                    risk_case,
                    **(
                        {"stop_loss": None}
                        if mode == "NO_STOP"
                        else {"symbol": None}
                        if mode == "UNKNOWN"
                        else {}
                    ),
                ),
            )
        }
    elif "orders" in change:
        change = {
            "orders": (
                Order(
                    identity=book.account.identity,
                    observed_at=book.observed_at,
                    ticket=2,
                    broker_symbol="EURUSD.test",
                    symbol="EURUSD",
                    order_type=2,
                    state=1,
                    setup_at=book.observed_at,
                    done_at=None,
                    expires_at=None,
                    volume_initial=".01",
                    volume_current=".01",
                    price_open=101,
                    price_current=101,
                    stop_loss=100,
                    take_profit=103,
                    position_id=0,
                    magic=0,
                ),
            )
        }
    result = evaluate(risk_case, book.model_copy(update=change))
    assert result.decision == "REJECT"
    assert any(reason in r for r in result.reasons), result.reasons


@pytest.mark.parametrize("equity,maximum", [(9900, 25), (9700, 14.55), (9500, 9.5), (9400, 0)])
def test_drawdown_tiers_and_restart(risk_case, equity, maximum):
    c = risk_case
    evaluate(c)
    c["store"].release(c["report"].signal_id, proven_not_submitted=True)
    # New observation still rejects repeated signal; its sizing must nevertheless tighten.
    b = c["book"].model_copy(
        update={"account": c["book"].account.model_copy(update={"equity": Decimal(equity)})}
    )
    result = evaluate(c, b)
    assert result.loss_at_stop <= Decimal(str(maximum))
    if equity == 9400:
        assert "PERSISTENT_RISK_LOCKOUT" in result.reasons
        assert RiskStore(c["store"].path).status(result.account_ref).lockout


def test_concurrent_same_signal_spends_budget_once(risk_case):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: evaluate(risk_case), range(2)))
    assert sum(r.decision == "RESERVED" for r in results) == 1
    assert any("SIGNAL_ALREADY_RESERVED" in r.reasons for r in results)


@pytest.mark.parametrize("amount", [Decimal(1000), Decimal(-1000)])
def test_cashflow_adjusts_peak_once(risk_case, amount):
    c = risk_case
    evaluate(c)
    b = c["book"]
    deal = Deal(
        identity=b.account.identity,
        observed_at=c["now"],
        ticket=7,
        order_ticket=0,
        position_id=0,
        broker_symbol="",
        symbol=None,
        deal_type=2,
        entry=0,
        time=c["now"],
        volume=0,
        price=0,
        profit=amount,
        commission=0,
        swap=0,
        fee=0,
        magic=0,
    )
    account = b.account.model_copy(
        update={"equity": b.account.equity + amount, "balance": b.account.balance + amount}
    )
    book = b.model_copy(update={"account": account, "deals": (deal,)})
    first, second = evaluate(c, book), evaluate(c, book)
    assert first.adjusted_peak_equity == second.adjusted_peak_equity == Decimal(10000) + amount
    assert first.drawdown == 0


def test_emergency_disable_persists_before_first_snapshot(risk_case):
    c = risk_case
    c["store"].disable(c["book"].account.identity.account_ref)
    assert "PERSISTENT_RISK_LOCKOUT" in evaluate(c).reasons
    book = c["book"].model_copy(update={"orders": ()})
    assert c["risk_engine"]().pending_entry_cancellations(book) == ()


def test_hard_limits_and_untrusted_report(risk_case):
    with pytest.raises(ValidationError):
        PortfolioPolicy(max_trade_risk=Decimal(".5"))
    with pytest.raises(ValidationError):
        PortfolioPolicy(tiers=(RiskTier(drawdown=0, risk=0), RiskTier(drawdown=".02", risk=".001")))
    result = evaluate(
        risk_case, report=risk_case["report"].model_copy(update={"report_id": "c" * 64})
    )
    assert result.decision == "REJECT" and "UNTRUSTED_ASSURANCE" in result.reasons


def test_policy_change_cannot_clear_lockout(risk_case):
    c = risk_case
    evaluate(c)
    result = evaluate(c, policy=c["risk_policy"].model_copy(update={"max_positions": 4}))
    assert "RISK_POLICY_CHANGED_REQUIRES_OFFLINE_OPERATOR_REVIEW" in result.reasons


def test_unknown_submission_retains_reservation(risk_case):
    c = risk_case
    evaluate(c)
    c["store"].dispatched(c["report"].signal_id)
    with pytest.raises(ValueError):
        c["store"].release(c["report"].signal_id, proven_not_submitted=True)
    assert c["store"].status(c["report"].input_sha256) is None
    assert c["store"].status(c["book"].account.identity.account_ref).reservation_count == 1


def test_pending_orders_reserve_future_margin(risk_case):
    c = risk_case
    book = c["book"]
    pending = Order(
        identity=book.account.identity,
        observed_at=book.observed_at,
        ticket=9,
        broker_symbol="GOLD.test",
        symbol="XAUUSD",
        order_type=2,
        state=1,
        setup_at=book.observed_at,
        done_at=None,
        expires_at=None,
        volume_initial=".1",
        volume_current=".1",
        price_open=100,
        price_current=100,
        stop_loss=99,
        take_profit=102,
        position_id=0,
        magic=0,
    )
    constrained = book.model_copy(
        update={
            "orders": (pending,),
            "account": book.account.model_copy(update={"free_margin": Decimal(10)}),
        }
    )
    result = evaluate(c, constrained)
    assert (
        result.decision == "REJECT" and "MINIMUM_VOLUME_OR_MARGIN_EXCEEDS_BUDGET" in result.reasons
    )


@pytest.mark.parametrize(
    "limit,reason",
    [
        ({"max_correlated_risk": Decimal(".001")}, "CORRELATED"),
        ({"max_total_risk": Decimal(".001")}, "TOTAL"),
        ({"max_instrument_risk": Decimal(".001")}, "INSTRUMENT"),
        ({"max_stress_loss": Decimal(".00001")}, "STRESS"),
        ({"kill_switch": True}, "KILL_SWITCH"),
    ],
)
def test_portfolio_limits(risk_case, limit, reason):
    r = evaluate(risk_case, policy=risk_case["risk_policy"].model_copy(update=limit))
    assert r.decision == "REJECT" and any(reason in text for text in r.reasons)
