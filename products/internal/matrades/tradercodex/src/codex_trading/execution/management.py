"""Deterministic management of owned positions; no AI-supplied rule changes."""

from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from codex_trading.execution.engine import ExecutionEngine
from codex_trading.execution.models import (
    BrokerResult,
    ManagementObservation,
    OrderRecord,
    OrderRequest,
    OrderState,
)
from codex_trading.intelligence.models import Direction
from codex_trading.models import ExecutionMode
from codex_trading.mt5.schemas import (
    AccountTradeMode,
    Availability,
    BrokerQuote,
    TradingSpecification,
)


def management_action(
    rec: OrderRecord,
    quote: BrokerQuote,
    specification: TradingSpecification,
    now: datetime,
    observation: ManagementObservation | None = None,
) -> OrderRequest | None:
    if (
        rec.state not in {OrderState.FILLED, OrderState.PARTIALLY_FILLED}
        or rec.blocked
        or not rec.position_ticket
    ):
        return None
    if (
        quote.tick.identity.account_ref != rec.account_ref
        or quote.tick.broker_symbol != rec.request.broker_symbol
        or not 0 <= (now - quote.tick.time).total_seconds() <= 3
        or not 0 <= (now - quote.tick.received_at).total_seconds() <= 3
        or quote.session.availability != Availability.OPEN
    ):
        return None
    side = rec.request.side
    price = quote.tick.bid if side == 0 else quote.tick.ask
    initial = rec.entry_price or rec.request.price
    stop = rec.current_stop or rec.request.stop
    action = rec.request.model_copy(
        update={
            "action": "CLOSE",
            "side": 1 - side,
            "ticket": rec.position_ticket,
            "price": price,
            "volume": rec.remaining_volume,
        }
    )
    protective = (
        price <= stop or price >= rec.request.target
        if side == 0
        else price >= stop or price <= rec.request.target
    )
    # PAPER simulates broker brackets. DEMO relies on broker brackets and reconciles them.
    if protective and rec.risk.mode == ExecutionMode.PAPER:
        return action
    if now >= rec.created_at + timedelta(minutes=15 * rec.strategy.parameters.max_holding_bars):
        return action
    valid_observation = (
        observation is not None
        and rec.created_at < observation.closed_at <= observation.observed_at <= now
        and (now - observation.observed_at).total_seconds() <= 30
        and (rec.last_management_bar is None or observation.closed_at > rec.last_management_bar)
    )
    if valid_observation and observation is not None and observation.invalidated:
        return action
    params = rec.strategy.parameters
    if (
        params.partial_fraction
        and not rec.partial_taken
        and valid_observation
        and observation is not None
        and (observation.close - initial) * (1 if side == 0 else -1)
        >= abs(initial - rec.request.stop) * Decimal(str(params.partial_at_r))
    ):
        v = (
            rec.remaining_volume * Decimal(str(params.partial_fraction)) / specification.volume_step
        ).to_integral_value(rounding=ROUND_FLOOR) * specification.volume_step
        if v >= specification.volume_min and rec.remaining_volume - v >= specification.volume_min:
            return action.model_copy(update={"volume": v})
    if valid_observation and observation is not None and params.trailing_atr is not None:
        distance = observation.atr * Decimal(str(params.trailing_atr))
        proposed = observation.close - distance if side == 0 else observation.close + distance
        # Round toward the less aggressive protective tick, never beyond current executable price.
        proposed = (proposed / specification.tick_size).to_integral_value(
            rounding=ROUND_FLOOR if side == 0 else ROUND_CEILING
        ) * specification.tick_size
        minimum = (
            max(specification.stops_level_points, specification.freeze_level_points)
            * specification.point
        )
        if (side == 0 and stop < proposed < price - minimum) or (
            side == 1 and stop > proposed > price + minimum
        ):
            return rec.request.model_copy(
                update={
                    "action": "STOP",
                    "ticket": rec.position_ticket,
                    "stop": proposed,
                    "price": price,
                }
            )
    return None


class PositionManager:
    def __init__(self, engine: ExecutionEngine) -> None:
        self.engine = engine
        with engine.store.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS management_attempts "
                "(id TEXT PRIMARY KEY, signal TEXT NOT NULL, "
                "payload TEXT NOT NULL, status TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS paper_exits (id TEXT PRIMARY KEY, "
                "signal TEXT NOT NULL, at TEXT NOT NULL, volume TEXT NOT NULL, pnl TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS management_evidence (id TEXT PRIMARY KEY, "
                "created TEXT NOT NULL, baseline TEXT NOT NULL, result TEXT)"
            )

    def reconcile(self) -> None:
        """Resolve committed intents using positive broker evidence; never resubmit."""
        e = self.engine
        e.fence()
        with e.store.transaction() as db:
            attempts = db.execute(
                "SELECT a.id,a.signal,a.payload,x.created,x.baseline,x.result "
                "FROM management_attempts a LEFT JOIN management_evidence x ON x.id=a.id "
                "WHERE a.status IN ('SUBMITTING','UNKNOWN')"
            ).fetchall()
        if not attempts:
            return
        if e.policy.mode == ExecutionMode.PAPER:
            for identifier, signal, payload, created, baseline, result_json in attempts:
                if not baseline or not created or not result_json:
                    continue
                original = OrderRecord.model_validate_json(baseline)
                rec = e.store.get(signal)
                action = OrderRequest.model_validate_json(payload)
                paper_result = BrokerResult.model_validate_json(result_json)
                if (
                    rec is None
                    or original.account_ref != e.policy.account_ref
                    or original.risk.mode != ExecutionMode.PAPER
                    or paper_result.status != "FILLED"
                    or paper_result.volume != action.volume
                    or paper_result.price != action.price
                    or rec.request != original.request
                    or rec.risk != original.risk
                    or rec.remaining_volume != original.remaining_volume
                    or rec.realized_pnl != original.realized_pnl
                    or rec.state not in {OrderState.FILLED, OrderState.PARTIALLY_FILLED}
                ):
                    continue
                # Replay a positively recorded simulated result into one atomic
                # journal transaction. No broker submission or current-price claim.
                self._settle_paper(identifier, original, action, datetime.fromisoformat(created))
            return
        account = e.adapter.account()
        if (
            account.identity.account_ref != e.policy.account_ref
            or account.identity.server_ref != e.policy.server_ref
            or account.trade_mode != AccountTradeMode.DEMO
        ):
            raise PermissionError("management account changed")
        positions = e.adapter.positions()
        for identifier, signal, payload, created, baseline, result_json in attempts:
            if not baseline or not created:
                continue  # Legacy intents need operator investigation, not absence-based inference.
            original = OrderRecord.model_validate_json(baseline)
            rec = e.store.get(signal)
            if rec is None or original.position_identifier is None:
                continue
            action = OrderRequest.model_validate_json(payload)
            now = e.clock()
            at = datetime.fromisoformat(created)
            matches = [p for p in positions if p.identifier == original.position_identifier]
            if (
                any(
                    p.identity != account.identity
                    or p.magic != e.policy.magic
                    or p.broker_symbol != action.broker_symbol
                    or p.side != original.request.side
                    for p in matches
                )
                or len(matches) > 1
            ):
                continue
            position = matches[0] if matches else None
            changes: dict[str, object] = {}
            if action.action == "STOP":
                if not (
                    position
                    and position.observed_at >= at
                    and position.stop_loss == action.stop
                    and position.take_profit == action.target
                ):
                    continue
                changes = {"current_stop": action.stop, "blocked": False}
                status = "FILLED"
            elif action.action == "CLOSE":
                result = BrokerResult.model_validate_json(result_json) if result_json else None
                deals = e.adapter.historical_deals(original.created_at, now)
                owned = [d for d in deals if d.position_id == original.position_identifier]
                if any(
                    d.magic != e.policy.magic
                    or d.identity != account.identity
                    or d.broker_symbol != action.broker_symbol
                    for d in owned
                ):
                    continue
                fills = [
                    d
                    for d in owned
                    if d.entry in (1, 3)
                    and d.deal_type == action.side
                    and at <= d.time <= now
                    and (
                        (action.intent_token and d.comment == action.intent_token)
                        or (
                            result and result.order_ticket and d.order_ticket == result.order_ticket
                        )
                    )
                ]
                volume = sum((d.volume for d in fills), Decimal(0))
                if not 0 < volume <= min(action.volume, original.remaining_volume):
                    continue
                remaining = original.remaining_volume - volume
                if (position is None and remaining != 0) or (
                    position
                    and (
                        position.volume != remaining
                        or not position.stop_loss
                        or position.take_profit != original.request.target
                        or (
                            position.stop_loss < (original.current_stop or original.request.stop)
                            if original.request.side == 0
                            else position.stop_loss
                            > (original.current_stop or original.request.stop)
                        )
                    )
                ):
                    continue
                changes = {
                    "remaining_volume": remaining,
                    "state": OrderState.CLOSED if remaining == 0 else rec.state,
                    "partial_taken": remaining > 0 or rec.partial_taken,
                    "realized_pnl": sum(
                        (d.profit + d.commission + d.swap + d.fee for d in owned), Decimal(0)
                    ),
                    "blocked": False,
                }
                status = "FILLED" if volume == action.volume else "PARTIALLY_FILLED"
            else:
                continue
            updated = OrderRecord.model_validate({**rec.model_dump(), **changes, "updated_at": now})
            with e.store.transaction() as db:
                row = db.execute(
                    "SELECT status FROM management_attempts WHERE id=?", (identifier,)
                ).fetchone()
                if row and row[0] in {"SUBMITTING", "UNKNOWN"}:
                    e.store.save_in_transaction(db, updated)
                    db.execute(
                        "UPDATE management_attempts SET status=? WHERE id=?", (status, identifier)
                    )

    def _settle_paper(
        self,
        attempt: str,
        rec: OrderRecord,
        action: OrderRequest,
        now: datetime,
        observation: ManagementObservation | None = None,
    ) -> None:
        e = self.engine
        if action.action == "STOP":
            rec = rec.model_copy(update={"current_stop": action.stop})
        else:
            realized = e.adapter.calculate_profit(
                rec.request.side,
                action.broker_symbol,
                action.volume,
                rec.entry_price or rec.request.price,
                action.price,
            )
            envelope = e.assurance.get(rec.risk.assurance_id)
            current = envelope.request.execution.costs if envelope else None
            if current is None:
                raise ValueError("approved paper cost model unavailable")
            costs = current.costs
            from codex_trading.strategies.verification import swap_pnl

            # Bid/ask spread is already paid through actual simulated quote sides.
            commission = Decimal(str(costs.commission_per_lot_per_side)) * 2 * action.volume
            notional = (rec.entry_price or rec.request.price) + action.price
            variable = (
                notional
                * Decimal(str(costs.contract_size))
                * action.volume
                * Decimal(str(costs.commission_bps_per_side + costs.slippage_bps_per_side))
                / 10000
            )
            realized += Decimal(
                str(
                    swap_pnl(
                        rec.created_at,
                        now,
                        float(action.volume),
                        Direction(rec.risk.direction),
                        costs,
                    )
                )
            )
            realized -= commission + variable
            remaining = rec.remaining_volume - action.volume
            rec = rec.model_copy(
                update={
                    "remaining_volume": remaining,
                    "state": OrderState.CLOSED if remaining == 0 else rec.state,
                    "partial_taken": remaining > 0,
                    "realized_pnl": rec.realized_pnl + realized,
                }
            )
        rec = rec.model_copy(
            update={
                "updated_at": e.clock(),
                "last_management_bar": observation.closed_at
                if observation
                else rec.last_management_bar,
            }
        )
        with e.store.transaction() as db:
            e.store.save_in_transaction(db, rec)
            if action.action == "CLOSE":
                db.execute(
                    "INSERT INTO paper_exits VALUES(?,?,?,?,?)",
                    (
                        attempt,
                        rec.signal_id,
                        now.isoformat(),
                        str(action.volume),
                        str(realized),
                    ),
                )
            db.execute("UPDATE management_attempts SET status='FILLED' WHERE id=?", (attempt,))

    def manage(self, rec: OrderRecord, observation: ManagementObservation | None = None) -> None:
        from codex_trading.portfolio.store import digest

        e, now = self.engine, self.engine.clock()
        e.fence()
        quote = e.adapter.current_quote(rec.risk.symbol)
        spec = e.adapter.specification(rec.risk.symbol)
        action = management_action(rec, quote, spec, now, observation)
        if not action:
            return
        attempt = digest(rec.signal_id + action.model_dump_json())
        action = action.model_copy(update={"intent_token": "ct" + attempt[:20]})
        with e.store.transaction() as db:
            unknown = db.execute(
                "SELECT 1 FROM management_attempts WHERE signal=? "
                "AND status IN ('SUBMITTING','UNKNOWN')",
                (rec.signal_id,),
            ).fetchone()
            if (
                unknown
                or db.execute("SELECT 1 FROM management_attempts WHERE id=?", (attempt,)).fetchone()
            ):
                return
            db.execute(
                "INSERT INTO management_attempts VALUES(?,?,?,?)",
                (attempt, rec.signal_id, action.model_dump_json(), "SUBMITTING"),
            )
            db.execute(
                "INSERT INTO management_evidence VALUES(?,?,?,NULL)",
                (attempt, now.isoformat(), rec.model_dump_json()),
            )
        result = BrokerResult(status="UNKNOWN")
        try:
            if e.policy.mode == ExecutionMode.PAPER:
                result = BrokerResult(status="FILLED", volume=action.volume, price=action.price)
            elif e.transport:
                result = (
                    e.transport.send(action)
                    if e.transport.check(action)
                    else BrokerResult(status="REJECTED")
                )
            with e.store.transaction() as db:
                db.execute(
                    "UPDATE management_evidence SET result=? WHERE id=?",
                    (result.model_dump_json(), attempt),
                )
            if result.status == "FILLED" and e.policy.mode == ExecutionMode.PAPER:
                self._settle_paper(attempt, rec, action, now, observation)
                return
        except Exception:
            result = BrokerResult(status="UNKNOWN")
        # Even a nominal DONE response needs position/deal confirmation. Full result
        # remains durable, including contradictory volume/price, for reconciliation.
        status = "REJECTED" if result.status == "REJECTED" else "UNKNOWN"
        with e.store.transaction() as db:
            db.execute("UPDATE management_attempts SET status=? WHERE id=?", (status, attempt))
        if status != "FILLED":
            # Never blind-repeat partial/ambiguous closes or failed protection changes.
            e.risk.disable(rec.account_ref, "MANAGEMENT_RESULT_REQUIRES_RECONCILIATION")
            durable = e.store.get(rec.signal_id) or rec
            e.store.save(durable.model_copy(update={"blocked": True, "updated_at": now}))
