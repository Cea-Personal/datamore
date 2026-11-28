"""Persistent virtual positions over broker data; never sends an MT5 request."""

from decimal import Decimal

from codex_trading.execution.models import OrderState
from codex_trading.execution.store import ExecutionStore
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.schemas import Position
from codex_trading.portfolio.models import BrokerBook


def shadow_book(book: BrokerBook, store: ExecutionStore, adapter: MT5ReadOnlyAdapter) -> BrokerBook:
    positions = list(book.positions)
    pnl = realized = margin = Decimal(0)
    for rec in store.records():
        if rec.account_ref != book.account.identity.account_ref:
            raise ValueError("paper ledger account mismatch")
        realized += rec.realized_pnl
        if (
            rec.state not in {OrderState.FILLED, OrderState.PARTIALLY_FILLED}
            or not rec.remaining_volume
        ):
            continue
        quote = adapter.current_quote(rec.risk.symbol)
        price = quote.tick.bid if rec.request.side == 0 else quote.tick.ask
        profit = adapter.calculate_profit(
            rec.request.side,
            rec.request.broker_symbol,
            rec.remaining_volume,
            rec.entry_price or rec.request.price,
            price,
        )
        pnl += profit
        margin += rec.risk.margin * rec.remaining_volume / rec.request.volume
        positions.append(
            Position(
                identity=book.account.identity,
                observed_at=book.observed_at,
                ticket=rec.position_ticket or 1,
                identifier=rec.position_ticket or 1,
                broker_symbol=rec.request.broker_symbol,
                symbol=rec.risk.symbol,
                side=rec.request.side,
                opened_at=rec.created_at,
                updated_at=rec.updated_at,
                volume=rec.remaining_volume,
                price_open=rec.entry_price or rec.request.price,
                price_current=price,
                stop_loss=rec.current_stop or rec.request.stop,
                take_profit=rec.request.target,
                profit=profit,
                swap=0,
                magic=0,
                comment="SIMULATION",
            )
        )
    account = book.account.model_copy(
        update={
            "balance": book.account.balance + realized,
            "equity": book.account.equity + realized + pnl,
            "free_margin": book.account.free_margin + realized + pnl - margin,
            "used_margin": book.account.used_margin + margin,
            "margin_level": (
                (book.account.equity + realized + pnl) / (book.account.used_margin + margin) * 100
                if book.account.used_margin + margin > 0
                else None
            ),
        }
    )
    # Each virtual partial exit is an immutable dated deal, never a revised cumulative deal.
    from datetime import datetime

    from codex_trading.mt5.schemas import Deal

    with store.transaction() as db:
        has_exits = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='paper_exits'"
        ).fetchone()
        exits = (
            db.execute("SELECT id,signal,at,volume,pnl FROM paper_exits").fetchall()
            if has_exits
            else []
        )
    records = {r.signal_id: r for r in store.records()}
    synthetic = tuple(
        Deal(
            identity=book.account.identity,
            observed_at=book.observed_at,
            ticket=int(identifier[:12], 16) + 1,
            order_ticket=0,
            position_id=0,
            broker_symbol=records[signal].request.broker_symbol,
            symbol=records[signal].risk.symbol,
            deal_type=0,
            entry=1,
            time=datetime.fromisoformat(stamp),
            volume=Decimal(volume),
            price=0,
            profit=Decimal(pnl_value),
            commission=0,
            swap=0,
            fee=0,
            magic=0,
            comment="PAPER_SIMULATION",
        )
        for identifier, signal, stamp, volume, pnl_value in exits
        if book.history_start <= datetime.fromisoformat(stamp) <= book.observed_at
    )
    return book.model_copy(
        update={
            "account": account,
            "positions": tuple(positions),
            "deals": (*book.deals, *synthetic),
        }
    )
