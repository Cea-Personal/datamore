from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from codex_trading.execution.management import PositionManager
from codex_trading.execution.models import BrokerResult, OrderState
from codex_trading.mt5.schemas import Deal
from tests.execution.test_execution import demo_approval
from tests.portfolio.test_portfolio import position


def managed_demo(c):
    e = c["executor"]
    decision = demo_approval(c, e)
    e.transport = SimpleNamespace(
        check=lambda _: True,
        send=lambda r: BrokerResult(
            status="FILLED", order_ticket=25, volume=r.volume, price=r.price
        ),
    )
    rec = e.submit(decision).model_copy(update={"position_ticket": 25, "position_identifier": 25})
    e.store.save(rec)
    now = c["now"] + timedelta(days=1)
    e.clock = lambda: now
    e.store.lease(rec.account_ref, "unit-worker", now, 30)
    quote = c["request"].execution.quote
    e.adapter.current_quote = lambda _: quote.model_copy(
        update={"tick": quote.tick.model_copy(update={"time": now, "received_at": now})}
    )
    return e, rec, now


@pytest.mark.parametrize("reported", ["FILLED", "PARTIALLY_FILLED", "UNKNOWN"])
def test_close_waits_for_real_volume_price_and_fee_evidence(execution_case, reported):
    c = execution_case
    e, rec, now = managed_demo(c)
    sent = []
    result = BrokerResult(
        status=reported,
        order_ticket=50,
        deal_ticket=60,
        volume=rec.remaining_volume / 2,
        price=rec.request.price + 5,
    )
    e.transport = SimpleNamespace(check=lambda _: True, send=lambda r: sent.append(r) or result)
    manager = PositionManager(e)
    manager.manage(rec)
    assert e.store.get(rec.signal_id).state != OrderState.CLOSED
    assert e.store.get(rec.signal_id).remaining_volume == rec.remaining_volume
    assert e.store.get(rec.signal_id).blocked
    p = position(
        c,
        ticket=25,
        identifier=25,
        observed_at=now,
        volume=rec.remaining_volume / 2,
        stop_loss=rec.request.stop,
        take_profit=rec.request.target,
        magic=e.policy.magic,
    )
    deal = Deal(
        identity=c["book"].account.identity,
        observed_at=now,
        ticket=60,
        order_ticket=50,
        position_id=25,
        broker_symbol=rec.request.broker_symbol,
        symbol=rec.risk.symbol,
        deal_type=1,
        entry=1,
        time=now,
        volume=rec.remaining_volume / 2,
        price=result.price,
        profit=Decimal("2.5"),
        commission=Decimal("-.2"),
        swap=Decimal("-.1"),
        fee=Decimal("-.05"),
        magic=e.policy.magic,
        comment=sent[0].intent_token,
    )
    e.adapter.positions = lambda: (p,)
    e.adapter.historical_deals = lambda *_: (deal,)
    # Recreate manager as on restart: durable intent/result/baseline drives recovery.
    PositionManager(e).reconcile()
    saved = e.store.get(rec.signal_id)
    assert saved.remaining_volume == rec.remaining_volume / 2
    assert saved.realized_pnl == Decimal("2.15") and not saved.blocked
    with e.store.transaction() as db:
        assert (
            db.execute("SELECT status FROM management_attempts").fetchone()[0] == "PARTIALLY_FILLED"
        )
        assert (
            '"price":"106.1"' in db.execute("SELECT result FROM management_evidence").fetchone()[0]
        )
    PositionManager(e).reconcile()
    assert e.store.get(rec.signal_id).realized_pnl == Decimal("2.15")
    assert len(sent) == 1
    assert e.risk.status(rec.account_ref).lockout  # Resolution never clears a persistent risk lock.


def test_unknown_close_without_positive_evidence_is_never_repeated(execution_case):
    e, rec, _ = managed_demo(execution_case)
    sent = []
    e.transport = SimpleNamespace(
        check=lambda _: True, send=lambda r: sent.append(r) or BrokerResult(status="UNKNOWN")
    )
    manager = PositionManager(e)
    manager.manage(rec)
    e.adapter.positions = lambda: ()
    e.adapter.historical_deals = lambda *_: ()
    manager.reconcile()
    manager.manage(e.store.get(rec.signal_id))
    assert len(sent) == 1
    assert e.store.get(rec.signal_id).blocked


def test_paper_exit_outcome_and_attempt_commit_atomically(execution_case, monkeypatch):
    c, e = execution_case, execution_case["executor"]
    rec = e.submit(c["decision"])
    quote = c["request"].execution.quote
    e.adapter.current_quote = lambda _: quote.model_copy(
        update={
            "tick": quote.tick.model_copy(
                update={"bid": rec.request.stop - 1, "ask": rec.request.stop}
            )
        }
    )
    manager = PositionManager(e)
    original = e.store.save_in_transaction

    def crash(db, updated, **kwargs):
        original(db, updated, **kwargs)
        if updated.state == OrderState.CLOSED:
            raise OSError("SYNTHETIC_CRASH_BEFORE_COMMIT")

    monkeypatch.setattr(e.store, "save_in_transaction", crash)
    manager.manage(rec)
    assert e.store.get(rec.signal_id).state == OrderState.FILLED
    with e.store.transaction() as db:
        assert db.execute("SELECT count(*) FROM paper_exits").fetchone()[0] == 0
        assert db.execute("SELECT status FROM management_attempts").fetchone()[0] == "UNKNOWN"
    monkeypatch.setattr(e.store, "save_in_transaction", original)
    PositionManager(e).reconcile()
    assert e.store.get(rec.signal_id).state == OrderState.CLOSED
    assert e.risk.status(rec.account_ref).lockout
    PositionManager(e).reconcile()
    with e.store.transaction() as db:
        assert db.execute("SELECT count(*) FROM paper_exits").fetchone()[0] == 1
        assert db.execute("SELECT status FROM management_attempts").fetchone()[0] == "FILLED"
