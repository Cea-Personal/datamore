from collections.abc import Callable
from datetime import datetime
from decimal import Decimal

from codex_trading.assurance.store import SQLiteAssuranceJournal
from codex_trading.execution.models import (
    BrokerResult,
    ExecutionPolicy,
    OrderRecord,
    OrderRequest,
    OrderState,
)
from codex_trading.execution.native import DemoTransport
from codex_trading.execution.store import ExecutionStore
from codex_trading.models import ExecutionMode
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.retcodes import DEFINITE_REJECTION_CODES
from codex_trading.mt5.schemas import AccountTradeMode, Availability
from codex_trading.portfolio.broker import collect_book
from codex_trading.portfolio.models import BrokerBook, RiskDecision, book_fingerprint
from codex_trading.portfolio.store import RiskStore, digest
from codex_trading.strategies.evidence import implementation_digest
from codex_trading.strategies.registry import StrategyCatalog, specification_digest


class ExecutionEngine:
    def __init__(
        self,
        policy: ExecutionPolicy,
        store: ExecutionStore,
        risk: RiskStore,
        assurance: SQLiteAssuranceJournal,
        catalog: StrategyCatalog,
        adapter: MT5ReadOnlyAdapter,
        owner: str,
        clock: Callable[[], datetime],
        transport: DemoTransport | None = None,
        emergency_file: Callable[[], bool] = lambda: True,
        book_supplier: Callable[[], BrokerBook] | None = None,
        configuration_valid: Callable[[], bool] = lambda: False,
    ) -> None:
        self.policy = ExecutionPolicy.model_validate_json(policy.model_dump_json())
        self.store, self.risk, self.assurance, self.catalog = store, risk, assurance, catalog
        self.adapter, self.owner, self.clock, self.transport = adapter, owner, clock, transport
        self.emergency_file = emergency_file
        self.book_supplier = book_supplier
        self.configuration_valid = configuration_valid

    def fence(self) -> None:
        if not self.policy.account_ref:
            raise PermissionError("account scope missing")
        self.store.assert_owner(self.policy.account_ref, self.owner, self.clock())

    def submit(self, decision: RiskDecision) -> OrderRecord:
        self.fence()
        old = self.store.get(decision.signal_id)
        if old:
            return old  # Any previous attempt is final for this signal, including UNKNOWN.
        now = self.clock()
        saved = self.risk.get(decision.decision_id)
        envelope = self.assurance.get(decision.assurance_id)
        if (
            saved != decision
            or not envelope
            or decision.decision != "RESERVED"
            or decision.mode != self.policy.mode
            or decision.account_ref != self.policy.account_ref
            or decision.volume <= 0
            or not decision.assessed_at <= now < decision.valid_until
        ):
            raise PermissionError("persisted current risk approval required")
        report, candidate = envelope.report, envelope.request.candidate
        if (
            report.decision != "APPROVE_FOR_RISK_REVIEW"
            or report.mode != decision.mode
            or not report.assessed_at <= now < report.valid_until
            or report.implementation_sha256 != implementation_digest()
        ):
            raise PermissionError("assurance approval expired or changed")
        spec = self.catalog.get(report.strategy_id, report.strategy_version)
        if (
            not spec
            or specification_digest(spec) != candidate.specification_sha256
            or digest(self.catalog.manifest.model_dump_json()) != report.manifest_sha256
        ):
            raise PermissionError("strategy activation changed")
        if candidate.order_type != "MARKET_NEXT_OPEN":
            raise PermissionError("strategy has no approved pending-entry rule")
        specification = self.adapter.specification(decision.symbol)
        filling = (
            "FOK"
            if specification.filling_mode_flags & 1
            else "IOC"
            if specification.filling_mode_flags & 2
            else None
        )
        if filling is None:
            raise PermissionError("no supported market filling mode")
        request = OrderRequest(
            broker_symbol=specification.mapping.broker_symbol,
            side=0 if decision.direction == "BULLISH" else 1,
            volume=decision.volume,
            price=decision.entry,
            stop=decision.stop,
            target=decision.target,
            expires_at=min(candidate.expires_at, decision.valid_until),
            token="ct" + decision.signal_id[:20],
            deviation_points=self.policy.deviation_points,
            filling=filling,
        )
        record = OrderRecord(
            signal_id=decision.signal_id,
            account_ref=decision.account_ref,
            state=OrderState.CREATED,
            created_at=now,
            updated_at=now,
            risk=decision,
            strategy=spec,
            request=request,
        )
        if not self.store.save(record, create_only=True):
            current = self.store.get(record.signal_id)
            if current is None:
                raise RuntimeError("order claim disappeared")
            return current
        try:
            self._entry_guard(record)
            if self.policy.mode == ExecutionMode.DEMO and (
                not self.transport or not self.transport.check(request)
            ):
                raise PermissionError("broker pre-trade check failed")
            record = record.model_copy(update={"state": OrderState.VALIDATED})
            self.store.save(record)
            self._entry_guard(record)
            # Commit ambiguous intent BEFORE calling the broker. A restart must reconcile it.
            record = record.model_copy(update={"state": OrderState.SUBMITTING})
            self.store.save(record)
            self.risk.dispatched(decision.signal_id)
        except Exception:
            record = record.model_copy(
                update={"state": OrderState.REJECTED, "updated_at": self.clock()}
            )
            self.store.save(record)
            self.risk.release(decision.signal_id, proven_not_submitted=True)
            return record
        try:
            if self.policy.mode == ExecutionMode.PAPER:
                result = BrokerResult(
                    status="FILLED",
                    order_ticket=int(decision.signal_id[:12], 16) + 1,
                    volume=decision.volume,
                    price=decision.entry,
                )
            elif self.transport:
                result = self.transport.send(request)
            else:
                raise PermissionError("demo transport unavailable")
            if result.status in {"FILLED", "PARTIALLY_FILLED"} and (
                not result.order_ticket
                or not 0 < result.volume <= request.volume
                or (result.status == "FILLED" and result.volume != request.volume)
                or result.price <= 0
                or not candidate.entry_low <= float(result.price) <= candidate.entry_high
            ):
                result = result.model_copy(update={"status": "UNKNOWN"})
        except Exception:
            result = BrokerResult(status="UNKNOWN")
        record = record.model_copy(
            update={
                "state": OrderState(result.status),
                "broker_result": result,
                "updated_at": self.clock(),
                "entry_price": result.price or None,
                "filled_volume": result.volume,
                "remaining_volume": result.volume,
                "current_stop": request.stop,
                "position_ticket": result.order_ticket
                if self.policy.mode == ExecutionMode.PAPER
                else None,
            }
        )
        self.store.save(record)
        if (
            result.status == "REJECTED"
            and result.code is not None
            and result.code in DEFINITE_REJECTION_CODES
        ):
            self.risk.release_broker_rejection(
                decision.signal_id,
                result.code,
                digest(result.model_dump_json() + decision.signal_id),
            )
        if result.order_ticket:
            self.risk.dispatched(decision.signal_id, result.order_ticket)
        return record

    def _entry_guard(self, record: OrderRecord) -> None:
        self.fence()
        now = self.clock()
        status = self.risk.status(record.account_ref)
        if not self.configuration_valid():
            raise PermissionError("operator configuration changed or unavailable")
        if (
            self.emergency_file()
            or not status
            or status.lockout
            or now >= record.request.expires_at
        ):
            raise PermissionError("entry disabled or expired")
        book = self.book_supplier() if self.book_supplier else collect_book(self.adapter, now)
        if not book.complete or book_fingerprint(book) != record.risk.book_sha256:
            raise PermissionError("broker account/exposure changed since risk review")
        account = book.account
        if (
            account.identity.account_ref != self.policy.account_ref
            or account.identity.server_ref != self.policy.server_ref
        ):
            raise PermissionError("account changed")
        if self.policy.mode == ExecutionMode.DEMO and account.trade_mode != AccountTradeMode.DEMO:
            raise PermissionError("real/contest/unknown account forbidden")
        quote = self.adapter.current_quote(record.risk.symbol)
        price = quote.tick.ask if record.request.side == 0 else quote.tick.bid
        if (
            quote.session.availability != Availability.OPEN
            or price != record.request.price
            or not 0 <= (now - quote.tick.time).total_seconds() <= self.policy.max_quote_age_seconds
            or not 0
            <= (now - quote.tick.received_at).total_seconds()
            <= self.policy.max_quote_age_seconds
        ):
            raise PermissionError("execution quote changed, stale or market closed")

    def reconcile(self) -> None:
        """No absence-based retry. Broker history must prove every terminal transition."""
        self.fence()
        if self.policy.mode == ExecutionMode.PAPER:
            return
        now = self.clock()
        account = self.adapter.account()
        if (
            account.identity.account_ref != self.policy.account_ref
            or account.identity.server_ref != self.policy.server_ref
            or account.trade_mode != AccountTradeMode.DEMO
        ):
            raise PermissionError("reconciliation account changed or is not demo")
        positions, pending = self.adapter.positions(), self.adapter.pending_orders()
        for rec in self.store.records():
            if rec.account_ref != self.policy.account_ref or rec.state in {
                OrderState.CREATED,
                OrderState.VALIDATED,
                OrderState.REJECTED,
                OrderState.CANCELLED,
                OrderState.CLOSED,
            }:
                continue
            if rec.state == OrderState.SUBMITTING:
                rec = rec.model_copy(update={"state": OrderState.UNKNOWN})
                self.store.save(rec)
            deals = self.adapter.historical_deals(rec.created_at, now)
            orders = self.adapter.historical_orders(rec.created_at, now)
            ticket = rec.broker_result.order_ticket if rec.broker_result else None
            if ticket is None:
                matched_orders = {
                    o.ticket
                    for o in (*orders, *pending)
                    if o.comment == rec.request.token
                    and o.magic == self.policy.magic
                    and o.broker_symbol == rec.request.broker_symbol
                }
                matched_orders.update(
                    d.order_ticket
                    for d in deals
                    if d.comment == rec.request.token
                    and d.magic == self.policy.magic
                    and d.broker_symbol == rec.request.broker_symbol
                )
                if len(matched_orders) == 1:
                    ticket = matched_orders.pop()
                    rec = rec.model_copy(
                        update={
                            "broker_result": BrokerResult(status="UNKNOWN", order_ticket=ticket)
                        }
                    )
            own_deals = [
                d
                for d in deals
                if ticket
                and d.order_ticket == ticket
                and d.magic == self.policy.magic
                and d.broker_symbol == rec.request.broker_symbol
            ]
            ids = {d.position_id for d in own_deals}
            position_deals = [d for d in deals if d.position_id in ids]
            entered = sum((d.volume for d in own_deals if d.entry == 0), Decimal(0))
            exited = sum((d.volume for d in position_deals if d.entry in (1, 3)), Decimal(0))
            realized = sum(
                (d.profit + d.commission + d.swap + d.fee for d in position_deals), Decimal(0)
            )
            owned_history = all(
                d.magic == self.policy.magic
                for d in deals
                if d.position_id in ids and d.entry in (0, 2)
            )
            match = [
                p
                for p in positions
                if p.identifier in ids
                and p.magic == self.policy.magic
                and p.broker_symbol == rec.request.broker_symbol
            ]
            if (
                len(match) == 1
                and match[0].volume <= rec.request.volume
                and match[0].side == rec.request.side
            ):
                p = match[0]
                protected = bool(
                    owned_history
                    and p.stop_loss
                    and p.take_profit
                    and p.take_profit == rec.request.target
                    and (
                        p.stop_loss >= (rec.current_stop or rec.request.stop)
                        if p.side == 0
                        else p.stop_loss <= (rec.current_stop or rec.request.stop)
                    )
                )
                rec = rec.model_copy(
                    update={
                        "state": OrderState.FILLED
                        if sum((d.volume for d in own_deals if d.entry == 0), Decimal(0))
                        >= rec.request.volume
                        else OrderState.PARTIALLY_FILLED,
                        "position_ticket": p.ticket,
                        "position_identifier": p.identifier,
                        "entry_price": p.price_open,
                        "remaining_volume": p.volume,
                        "filled_volume": entered,
                        "realized_pnl": realized,
                        "current_stop": p.stop_loss,
                        "blocked": not protected,
                        "updated_at": now,
                    }
                )
                if not protected:
                    self.risk.disable(rec.account_ref, "BROKER_PROTECTION_MISSING_OR_CHANGED")
                self.risk.dispatched(rec.signal_id, p.ticket)
            elif ticket and any(o.ticket == ticket for o in pending):
                rec = rec.model_copy(update={"state": OrderState.ACCEPTED, "updated_at": now})
            elif (
                ids and owned_history and 0 < entered == exited <= rec.request.volume and not match
            ):
                rec = rec.model_copy(
                    update={
                        "state": OrderState.CLOSED,
                        "remaining_volume": Decimal(0),
                        "realized_pnl": realized,
                        "updated_at": now,
                    }
                )
            elif (
                ticket
                and any(o.ticket == ticket and o.state in (2, 5, 6) for o in orders)
                and not own_deals
            ):
                rec = rec.model_copy(update={"state": OrderState.CANCELLED, "updated_at": now})
            elif rec.state != OrderState.UNKNOWN:
                rec = rec.model_copy(update={"state": OrderState.UNKNOWN, "updated_at": now})
            self.store.save(rec)

    def cancel_disabled_entries(self) -> None:
        """Cancel only this worker's pending entries; never touch manual orders."""
        self.fence()
        status = self.risk.status(self.policy.account_ref or "")
        if not (self.emergency_file() or (status and status.lockout)):
            return
        for rec in self.store.records():
            if (
                rec.state != OrderState.ACCEPTED
                or not rec.broker_result
                or not rec.broker_result.order_ticket
            ):
                continue
            request = rec.request.model_copy(
                update={"action": "CANCEL", "ticket": rec.broker_result.order_ticket}
            )
            uncertain = rec.model_copy(
                update={"state": OrderState.UNKNOWN, "updated_at": self.clock()}
            )
            self.store.save(uncertain)
            try:
                if self.policy.mode == ExecutionMode.PAPER:
                    result = BrokerResult(status="FILLED")
                elif self.transport and self.transport.check(request):
                    result = self.transport.send(request)
                else:
                    result = BrokerResult(status="UNKNOWN")
                if result.status == "FILLED":
                    self.store.save(uncertain.model_copy(update={"state": OrderState.CANCELLED}))
            except Exception:
                pass
