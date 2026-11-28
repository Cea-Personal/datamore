from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from codex_trading.execution.management import PositionManager, management_action
from codex_trading.execution.models import (
    BrokerResult,
    ExecutionPolicy,
    ManagementObservation,
    OrderState,
)
from codex_trading.execution.native import OfficialDemoTransport
from codex_trading.execution.store import ExecutionStore
from codex_trading.models import ExecutionMode


def demo_approval(c, e):
    from codex_trading.portfolio.engine import PortfolioRiskEngine
    from codex_trading.portfolio.store import RiskStore
    from codex_trading.strategies.models import StrategyState
    from codex_trading.strategies.rules import evaluate_setup
    from tests.portfolio.conftest import Calculator

    spec = c["spec"].model_copy(update={"state": StrategyState.DEMO})
    authorization = c["authorization"].model_copy(update={"mode": ExecutionMode.DEMO})
    assurance = c["engine"](specification=spec, approval=authorization)
    candidate, reasons = evaluate_setup(
        spec, c["request"].context, c["now"], assurance.intelligence_policy, research=False
    )
    assert not reasons
    report = assurance.evaluate(
        c["request"].model_copy(update={"candidate": candidate}),
        now=c["now"],
        mode=ExecutionMode.DEMO,
    )
    assert report.decision == "APPROVE_FOR_RISK_REVIEW", report.reasons
    store = RiskStore(c["store"].path.parent / "demo-risk.sqlite3")
    decision = PortfolioRiskEngine(c["risk_policy"], store, c["journal"], Calculator()).evaluate(
        report, c["book"], c["specification"], c["now"]
    )
    assert decision.decision == "RESERVED"
    e.risk = store
    e.catalog = assurance.catalog
    e.policy = ExecutionPolicy(
        mode="DEMO",
        demo_enabled=True,
        account_ref=e.policy.account_ref,
        server_ref=e.policy.server_ref,
    )
    return decision


def test_paper_submission_is_persistent_and_unique(execution_case):
    c = execution_case
    e = c["executor"]
    rec = e.submit(c["decision"])
    assert rec.state == OrderState.FILLED
    assert rec.request.stop > 0 and rec.request.target > 0
    assert e.submit(c["decision"]) == rec
    assert ExecutionStore(e.store.path).get(rec.signal_id) == rec


def test_concurrent_same_approval_submits_once(execution_case):
    from concurrent.futures import ThreadPoolExecutor

    c, e = execution_case, execution_case["executor"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: e.submit(c["decision"]), range(2)))
    assert all(r.signal_id == c["decision"].signal_id for r in results)
    with e.store.transaction() as db:
        assert (
            db.execute("SELECT count(*) FROM execution_events WHERE state='SUBMITTING'").fetchone()[
                0
            ]
            == 1
        )


@pytest.mark.parametrize("mode", ["LIVE", "DEMO"])
def test_modes_fail_closed(mode):
    with pytest.raises(ValidationError):
        ExecutionPolicy(mode=mode)


def test_lease_fencing_and_recovery(execution_case):
    c = execution_case
    store = c["execution_store"]
    account = c["decision"].account_ref
    with pytest.raises(RuntimeError):
        store.lease(account, "second", c["now"], 30)
    store.lease(account, "second", c["now"] + timedelta(seconds=31), 30)
    with pytest.raises(RuntimeError):
        c["executor"].submit(c["decision"])


@pytest.mark.parametrize(
    "failure", ["kill", "expired", "account", "stale_quote", "changed_price", "journal"]
)
def test_final_submission_guards(execution_case, failure):
    c, e = execution_case, execution_case["executor"]
    if failure == "kill":
        e.emergency_file = lambda: True
    elif failure == "expired":
        c["now"] += timedelta(seconds=6)
        e.clock = lambda: c["now"]
    elif failure == "account":
        c["book"] = c["book"].model_copy(update={"complete": False})
        e.book_supplier = lambda: c["book"]
    elif failure in {"stale_quote", "changed_price"}:
        q = c["request"].execution.quote
        tick = q.tick.model_copy(
            update={"time": c["now"] - timedelta(seconds=8)}
            if failure == "stale_quote"
            else {"ask": q.tick.ask + 1}
        )
        e.adapter.current_quote = lambda _: q.model_copy(update={"tick": tick})
    else:
        with pytest.raises(PermissionError):
            e.submit(c["decision"].model_copy(update={"volume": Decimal(10)}))
        return
    if failure == "expired":
        with pytest.raises(PermissionError):
            e.submit(c["decision"])
    else:
        assert e.submit(c["decision"]).state == OrderState.REJECTED


def test_live_account_rejected_independently(execution_case):
    c, e = execution_case, execution_case["executor"]
    # Exercise the same final guard with DEMO policy while a broker reports REAL.
    e.policy = ExecutionPolicy(
        mode="DEMO",
        demo_enabled=True,
        account_ref=e.policy.account_ref,
        server_ref=e.policy.server_ref,
    )
    c["book"] = c["book"].model_copy(
        update={"account": c["book"].account.model_copy(update={"trade_mode": "REAL"})}
    )
    e.book_supplier = lambda: c["book"]
    with pytest.raises(PermissionError):
        rec = e.submit(c["decision"])
        e._entry_guard(rec)


def test_unknown_send_never_repeated(execution_case):
    c, e = execution_case, execution_case["executor"]
    calls = []

    class TimeoutTransport:
        def check(self, request):
            return True

        def send(self, request):
            calls.append(request)
            raise TimeoutError

    decision = demo_approval(c, e)
    e.transport = TimeoutTransport()
    rec = e.submit(decision)
    assert rec.state == OrderState.UNKNOWN
    assert e.submit(decision).state == OrderState.UNKNOWN and len(calls) == 1
    assert e.risk.status(decision.account_ref).reservation_count == 1


def test_no_backwards_state_transition(execution_case):
    e = execution_case["executor"]
    rec = e.submit(execution_case["decision"])
    with pytest.raises(ValueError):
        e.store.save(rec.model_copy(update={"state": OrderState.CREATED}))


def test_changed_operator_configuration_prevents_entry(execution_case):
    c = execution_case
    c["executor"].configuration_valid = lambda: False
    assert c["executor"].submit(c["decision"]).state == OrderState.REJECTED
    assert c["executor"].risk.status(c["decision"].account_ref).reservation_count == 0


def test_definitive_broker_rejection_releases_budget_without_retry(execution_case):
    c, e = execution_case, execution_case["executor"]
    decision = demo_approval(c, e)

    class Rejected:
        def check(self, _):
            return True

        def send(self, _):
            return BrokerResult(status="REJECTED", code=10019)

    e.transport = Rejected()
    result = e.submit(decision)
    assert result.state == OrderState.REJECTED
    assert e.risk.status(decision.account_ref).reservation_count == 0
    assert e.submit(decision) == result
    with pytest.raises(ValueError):
        e.risk.release_broker_rejection(decision.signal_id, 10012, "a" * 64)


def test_paper_stop_and_holding_exit(execution_case):
    c, e = execution_case, execution_case["executor"]
    rec = e.submit(c["decision"])
    q = c["request"].execution.quote
    low = rec.request.stop - 1
    q = q.model_copy(
        update={"tick": q.tick.model_copy(update={"bid": low, "ask": low + Decimal(".1")})}
    )
    e.adapter.current_quote = lambda _: q
    PositionManager(e).manage(rec)
    closed = e.store.get(rec.signal_id)
    assert closed.state == OrderState.CLOSED and closed.realized_pnl < 0
    from codex_trading.execution.paper import shadow_book

    first = shadow_book(c["book"], e.store, e.adapter)
    second = shadow_book(
        c["book"].model_copy(update={"observed_at": c["now"] + timedelta(seconds=1)}),
        e.store,
        e.adapter,
    )
    assert len(first.deals) == 1
    assert (
        first.deals[0].time == second.deals[0].time
        and first.deals[0].profit == second.deals[0].profit
    )
    assert first.account.balance == c["book"].account.balance + closed.realized_pnl


def test_no_stop_widening_or_future_observation(execution_case):
    c, e = execution_case, execution_case["executor"]
    rec = e.submit(c["decision"])
    rec = rec.model_copy(
        update={
            "strategy": rec.strategy.model_copy(
                update={
                    "parameters": rec.strategy.parameters.model_copy(update={"trailing_atr": 1})
                }
            )
        }
    )
    obs = ManagementObservation(
        observed_at=c["now"], closed_at=c["now"], close=90, atr=2, invalidated=False
    )
    assert (
        management_action(rec, c["request"].execution.quote, c["specification"], c["now"], obs)
        is None
    )
    future = obs.model_copy(update={"closed_at": c["now"] + timedelta(minutes=15)})
    assert (
        management_action(rec, c["request"].execution.quote, c["specification"], c["now"], future)
        is None
    )


def test_native_transport_never_initializes_on_paper(execution_case):
    with pytest.raises(ValueError):
        OfficialDemoTransport(
            execution_case["executor"].policy, lambda: None, lambda: execution_case["now"]
        )


def test_reconciliation_recovers_lost_ack(execution_case):
    c, e = execution_case, execution_case["executor"]
    rec = e.submit(c["decision"])
    e.store.save(
        rec.model_copy(
            update={"state": OrderState.UNKNOWN, "broker_result": None, "position_ticket": None}
        )
    )
    from codex_trading.mt5.schemas import Deal
    from tests.portfolio.test_portfolio import position

    p = position(
        c,
        ticket=25,
        identifier=25,
        volume=rec.request.volume,
        stop_loss=rec.request.stop,
        take_profit=rec.request.target,
        magic=e.policy.magic,
        comment=rec.request.token,
    )
    deal = Deal(
        identity=c["book"].account.identity,
        observed_at=c["now"],
        ticket=30,
        order_ticket=25,
        position_id=25,
        broker_symbol=rec.request.broker_symbol,
        symbol=rec.risk.symbol,
        deal_type=0,
        entry=0,
        time=c["now"],
        volume=rec.request.volume,
        price=rec.request.price,
        profit=0,
        commission=0,
        swap=0,
        fee=0,
        magic=e.policy.magic,
        comment=rec.request.token,
    )
    e.policy = e.policy.model_copy(update={"mode": ExecutionMode.DEMO})
    e.adapter.positions = lambda: (p,)
    e.adapter.pending_orders = lambda: ()
    e.adapter.historical_deals = lambda *_: (deal,)
    e.adapter.historical_orders = lambda *_: ()
    e.reconcile()
    assert e.store.get(rec.signal_id).state == OrderState.FILLED
    assert e.store.get(rec.signal_id).position_ticket == 25
