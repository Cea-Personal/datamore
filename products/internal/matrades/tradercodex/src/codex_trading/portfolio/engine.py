"""Final capital veto; only committed, short-lived reservations can reach execution."""

import sqlite3
from datetime import datetime, timedelta
from decimal import ROUND_FLOOR, Decimal

from codex_trading.assurance.models import AssuranceReport
from codex_trading.assurance.store import SQLiteAssuranceJournal
from codex_trading.models import ExecutionMode, Symbol
from codex_trading.mt5.schemas import Deal, Order, Position, TradingSpecification
from codex_trading.portfolio.broker import BrokerCalculator
from codex_trading.portfolio.models import (
    BrokerBook,
    PortfolioPolicy,
    RiskDecision,
    book_fingerprint,
)
from codex_trading.portfolio.store import RiskStore, digest
from codex_trading.strategies.evidence import implementation_digest

ZERO = Decimal(0)


def reconcile_balance(db: sqlite3.Connection, book: BrokerBook) -> datetime:
    account = book.account.identity.account_ref
    row = db.execute(
        "SELECT initial_at,balance FROM risk_balance_tracking WHERE account=?", (account,)
    ).fetchone()
    changes: list[tuple[int, Decimal]] = []
    for deal in book.deals:
        amount = deal.profit + deal.commission + deal.swap + deal.fee
        old = db.execute(
            "SELECT amount FROM risk_balance_deals WHERE account=? AND ticket=?",
            (account, deal.ticket),
        ).fetchone()
        if old and Decimal(old[0]) != amount:
            raise ValueError("broker deal revised")
        if not old:
            changes.append((deal.ticket, amount))
    if row and abs(
        Decimal(row[1]) + sum((amount for _, amount in changes), ZERO) - book.account.balance
    ) > Decimal(".01"):
        raise ValueError("broker balance movement lacks complete deal history")
    initial = datetime.fromisoformat(row[0]) if row else book.observed_at
    db.execute(
        "INSERT OR REPLACE INTO risk_balance_tracking VALUES(?,?,?)",
        (account, initial.isoformat(), str(book.account.balance)),
    )
    for ticket, amount in changes:
        db.execute("INSERT INTO risk_balance_deals VALUES(?,?,?)", (account, ticket, str(amount)))
    return initial


class PortfolioRiskEngine:
    def __init__(
        self,
        policy: PortfolioPolicy,
        store: RiskStore,
        assurance: SQLiteAssuranceJournal,
        calculator: BrokerCalculator,
    ) -> None:
        self.policy, self.store, self.assurance, self.calculator = (
            policy,
            store,
            assurance,
            calculator,
        )

    def evaluate(
        self, report: AssuranceReport, book: BrokerBook, spec: TradingSpecification, now: datetime
    ) -> RiskDecision:
        policy = self.policy
        account = book.account
        exposures: tuple[Position | Order, ...] = (*book.positions, *book.orders)
        records: tuple[Position | Order | Deal, ...] = (*exposures, *book.deals)
        reasons: list[str] = []
        policy_hash = digest(policy.model_dump_json())
        envelope = self.assurance.get(report.report_id)
        if not envelope or envelope.report != report:
            reasons.append("UNTRUSTED_ASSURANCE")
        elif (
            report.implementation_sha256 != implementation_digest()
            or not envelope.request.execution.account
            or envelope.request.execution.account.identity.account_ref
            != account.identity.account_ref
            or envelope.request.execution.account.identity.server_ref != account.identity.server_ref
            or envelope.request.execution.specification is None
            or envelope.request.execution.specification.model_dump(exclude={"observed_at"})
            != spec.model_dump(exclude={"observed_at"})
        ):
            reasons.append("ASSURANCE_BINDING_CHANGED")
        if report.decision != "APPROVE_FOR_RISK_REVIEW" or report.mode == ExecutionMode.LIVE:
            reasons.append("ASSURANCE_NOT_APPROVED_OR_LIVE_DISABLED")
        if not report.assessed_at <= now < report.valid_until:
            reasons.append("ASSURANCE_EXPIRED")
        if policy.kill_switch:
            reasons.append("KILL_SWITCH")
        if (
            policy.account_ref != account.identity.account_ref
            or policy.server_ref != account.identity.server_ref
            or policy.currency != account.currency
        ):
            reasons.append("ACCOUNT_SCOPE_MISMATCH")
        stamps = [book.observed_at, account.observed_at, book.health.checked_at, spec.observed_at]
        stamps += [p.observed_at for p in exposures]
        if any(not 0 <= (now - t).total_seconds() <= policy.max_age_seconds for t in stamps):
            reasons.append("STALE_OR_FUTURE_BROKER_STATE")
        week = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
            days=now.weekday()
        )
        if (
            not book.complete
            or book.history_start > week
            or not all(
                (
                    book.health.terminal_connected,
                    book.health.broker_connected,
                    book.health.identity_verified,
                    account.trade_allowed,
                    account.expert_trading_allowed,
                )
            )
            or any(p.identity != account.identity for p in records)
            or len({p.ticket for p in book.positions}) != len(book.positions)
            or len({p.ticket for p in book.orders}) != len(book.orders)
            or len({p.ticket for p in book.deals}) != len(book.deals)
            or any(d.time > now or d.time < book.history_start for d in book.deals)
            or spec.identity != account.identity
            or spec.mapping.symbol != report.instrument
        ):
            reasons.append("INCONSISTENT_OR_DISCONNECTED_BROKER_STATE")
        if account.equity <= 0 or account.free_margin < 0:
            reasons.append("INSOLVENT_ACCOUNT")
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        unrealized = sum((p.profit + p.swap for p in book.positions), ZERO)
        # Deal type 0/1 are trades; 2 is deposit/withdrawal. Credits/corrections fail closed.
        if any(d.deal_type not in (0, 1, 2) for d in book.deals):
            reasons.append("UNCLASSIFIED_ACCOUNT_CASHFLOW")

        def realized(start: datetime) -> Decimal:
            return sum(
                (
                    d.profit + d.commission + d.swap + d.fee
                    for d in book.deals
                    if d.deal_type in (0, 1) and d.time >= start
                ),
                ZERO,
            )

        daily, weekly = realized(day) + unrealized, realized(week) + unrealized
        entry = Decimal(str(report.current_entry or sum(report.entry_zone) / 2))
        stop, target = Decimal(str(report.stop_loss)), Decimal(str(report.targets[0]))
        side = 0 if report.direction.value == "BULLISH" else 1
        volume = loss = margin = open_risk = pending_risk = stress = ZERO
        pending_margin = ZERO
        by_symbol: dict[Symbol, Decimal] = {}
        occupied: list[Symbol | None] = [p.symbol for p in exposures]
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT policy,peak,lockout,last_seen FROM risk_accounts WHERE account=?",
                (account.identity.account_ref,),
            ).fetchone()
            peak = Decimal(row[1]) if row else account.equity
            state_trusted = not any("BROKER_STATE" in r or "ACCOUNT_SCOPE" in r for r in reasons)
            if row and (
                row[0] != policy_hash
                or datetime.fromisoformat(row[3]) > book.observed_at
                or book.history_start > datetime.fromisoformat(row[3])
            ):
                state_trusted = False
            cashflow_cutoff = book.observed_at
            if state_trusted:
                try:
                    cashflow_cutoff = reconcile_balance(db, book)
                except ValueError:
                    state_trusted = False
                    reasons.append("BROKER_BALANCE_UNRECONCILED")
            lockout = row[2] if row else None
            if db.execute(
                "SELECT 1 FROM risk_events WHERE account=? AND kind='EMERGENCY_DISABLE'",
                (account.identity.account_ref,),
            ).fetchone():
                lockout = "OPERATOR_EMERGENCY_DISABLE"
            if row and row[0] != policy_hash:
                reasons.append("RISK_POLICY_CHANGED_REQUIRES_OFFLINE_OPERATOR_REVIEW")
            if row and datetime.fromisoformat(row[3]) > book.observed_at:
                reasons.append("BROKER_SNAPSHOT_REGRESSION")
            if row and book.history_start > datetime.fromisoformat(row[3]):
                reasons.append("RESTART_HISTORY_GAP")
            if not row and state_trusted:
                db.execute(
                    "INSERT INTO risk_accounts VALUES(?,?,?,?,?)",
                    (
                        account.identity.account_ref,
                        policy_hash,
                        str(peak),
                        None,
                        book.observed_at.isoformat(),
                    ),
                )
            # Cashflows before initial observation are already reflected in initial equity.
            for deal in book.deals if state_trusted else ():
                if deal.deal_type == 2:
                    existing = db.execute(
                        "SELECT amount FROM risk_cashflows WHERE account=? AND ticket=?",
                        (account.identity.account_ref, deal.ticket),
                    ).fetchone()
                    if existing and Decimal(existing[0]) != deal.profit:
                        reasons.append("CASHFLOW_REVISED")
                    elif not existing:
                        db.execute(
                            "INSERT INTO risk_cashflows VALUES(?,?,?)",
                            (account.identity.account_ref, deal.ticket, str(deal.profit)),
                        )
                        if row and deal.time >= cashflow_cutoff:
                            peak += deal.profit
            peak = max(peak, account.equity if state_trusted else ZERO, Decimal(".01"))
            dd = max(ZERO, (peak - account.equity) / peak)
            if (
                dd >= policy.max_drawdown
                or daily <= -account.equity * policy.max_daily_loss
                or weekly <= -account.equity * policy.max_weekly_loss
            ):
                lockout = "CAPITAL_CIRCUIT_BREAKER"
            if lockout:
                reasons.append("PERSISTENT_RISK_LOCKOUT")
            if state_trusted:
                db.execute(
                    "UPDATE risk_accounts SET peak=?,lockout=?,last_seen=? WHERE account=?",
                    (
                        str(peak),
                        lockout,
                        book.observed_at.isoformat(),
                        account.identity.account_ref,
                    ),
                )
            db.execute(
                "INSERT INTO risk_snapshots(account,payload) VALUES(?,?)",
                (account.identity.account_ref, book.model_dump_json()),
            )
            # Retain unknown reservations indefinitely. Release only when exposure is visible.
            tickets = {p.ticket for p in exposures}
            tickets.update(p.identifier for p in book.positions)
            reservations: list[RiskDecision] = []
            for signal, payload, ticket in db.execute(
                "SELECT signal,payload,broker_ticket FROM risk_reservations WHERE account=?",
                (account.identity.account_ref,),
            ).fetchall():
                if ticket is not None and ticket in tickets:
                    db.execute("DELETE FROM risk_reservations WHERE signal=?", (signal,))
                else:
                    reservations.append(RiskDecision.model_validate_json(payload))
            if (
                any(r.signal_id == report.signal_id for r in reservations)
                or db.execute(
                    "SELECT 1 FROM risk_decisions WHERE signal=? AND account=? "
                    "AND payload LIKE '%\"RESERVED\"%'",
                    (report.signal_id, account.identity.account_ref),
                ).fetchone()
            ):
                reasons.append("SIGNAL_ALREADY_RESERVED")
            try:
                for item in exposures:
                    if (
                        item.symbol is None
                        or item.symbol not in policy.cost_per_lot
                        or not item.stop_loss
                    ):
                        raise ValueError("unknown symbol/cost/stop")
                    position = isinstance(item, Position)
                    size = item.volume if isinstance(item, Position) else item.volume_current
                    item_side = item.side if isinstance(item, Position) else item.order_type % 2
                    if item_side not in (0, 1) or (
                        isinstance(item, Order) and item.order_type not in (2, 3, 4, 5)
                    ):
                        raise ValueError("unsupported exposure type")
                    price = item.price_current if position else item.price_open
                    at_stop = self.calculator.calculate_profit(
                        item_side, item.broker_symbol, size, price, item.stop_loss
                    )
                    risk = max(ZERO, -at_stop) + size * policy.cost_per_lot[item.symbol]
                    if position:
                        open_risk += risk
                    else:
                        pending_risk += risk
                        pending_margin += self.calculator.calculate_margin(
                            item_side, item.broker_symbol, size, item.price_open
                        )
                    by_symbol[item.symbol] = by_symbol.get(item.symbol, ZERO) + risk
                    shock = policy.stress_moves[item.symbol]
                    stress_price = price * (1 - shock if item_side == 0 else 1 + shock)
                    stress += (
                        max(
                            ZERO,
                            -self.calculator.calculate_profit(
                                item_side, item.broker_symbol, size, price, stress_price
                            ),
                        )
                        + size * policy.cost_per_lot[item.symbol]
                    )
                for r in reservations:
                    pending_risk += r.loss_at_stop
                    by_symbol[r.symbol] = by_symbol.get(r.symbol, ZERO) + r.loss_at_stop
                    occupied.append(r.symbol)
                if (
                    report.instrument not in policy.cost_per_lot
                    or report.instrument not in policy.correlation_groups
                ):
                    raise ValueError("unconfigured instrument")
                budget = (
                    min(
                        policy.max_trade_risk,
                        next(t.risk for t in reversed(policy.tiers) if dd >= t.drawdown),
                    )
                    * account.equity
                )
                cost = policy.cost_per_lot[report.instrument]
                step = spec.volume_step
                # Monotonic broker loss/margin sizing; verify final size again, never round up.
                lo, hi = (
                    0,
                    min(
                        1000000,
                        int((spec.volume_max / step).to_integral_value(rounding=ROUND_FLOOR)),
                    ),
                )
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    v = mid * step
                    candidate_loss = (
                        -self.calculator.calculate_profit(
                            side, spec.mapping.broker_symbol, v, entry, stop
                        )
                        + cost * v
                    )
                    m = self.calculator.calculate_margin(side, spec.mapping.broker_symbol, v, entry)
                    reserved_margin = pending_margin + sum((r.margin for r in reservations), ZERO)
                    if (
                        candidate_loss > 0
                        and candidate_loss <= budget
                        and m >= 0
                        and m + reserved_margin
                        <= min(
                            account.free_margin,
                            account.equity * policy.max_margin_fraction - account.used_margin,
                        )
                    ):
                        lo = mid
                    else:
                        hi = mid - 1
                volume = lo * step
                if volume < spec.volume_min or budget <= 0:
                    reasons.append("MINIMUM_VOLUME_OR_MARGIN_EXCEEDS_BUDGET")
                    volume = ZERO
                if volume:
                    loss = (
                        -self.calculator.calculate_profit(
                            side, spec.mapping.broker_symbol, volume, entry, stop
                        )
                        + cost * volume
                    )
                    margin = self.calculator.calculate_margin(
                        side, spec.mapping.broker_symbol, volume, entry
                    )
                    if (
                        not loss.is_finite()
                        or not margin.is_finite()
                        or loss <= 0
                        or loss > budget
                        or margin < 0
                    ):
                        raise ValueError("invalid broker calculation")
                    shock = policy.stress_moves[report.instrument]
                    stress += (
                        max(
                            ZERO,
                            -self.calculator.calculate_profit(
                                side,
                                spec.mapping.broker_symbol,
                                volume,
                                entry,
                                entry * (1 - shock if side == 0 else 1 + shock),
                            ),
                        )
                        + volume * cost
                    )
                group = policy.correlation_groups[report.instrument]
                correlated = sum(
                    (v for s, v in by_symbol.items() if policy.correlation_groups.get(s) == group),
                    ZERO,
                )
                if open_risk + pending_risk + loss > account.equity * policy.max_total_risk:
                    reasons.append("TOTAL_RISK_LIMIT")
                if (
                    by_symbol.get(report.instrument, ZERO) + loss
                    > account.equity * policy.max_instrument_risk
                ):
                    reasons.append("INSTRUMENT_RISK_LIMIT")
                if correlated + loss > account.equity * policy.max_correlated_risk:
                    reasons.append("CORRELATED_RISK_LIMIT")
                if stress > account.equity * policy.max_stress_loss:
                    reasons.append("STRESS_LOSS_LIMIT")
                if (
                    min(daily - loss, ZERO) <= -account.equity * policy.max_daily_loss
                    or min(weekly - loss, ZERO) <= -account.equity * policy.max_weekly_loss
                ):
                    reasons.append("PROJECTED_LOSS_LIMIT")
                if len(occupied) >= policy.max_positions:
                    reasons.append("POSITION_COUNT_LIMIT")
                if report.instrument in occupied and not policy.allow_duplicate_instrument:
                    reasons.append("DUPLICATE_INSTRUMENT_EXPOSURE")
            except Exception:
                reasons.append("EXPOSURE_OR_BROKER_CALCULATION_UNAVAILABLE")
                volume = loss = margin = ZERO
            result = RiskDecision(
                decision_id="0" * 64,
                signal_id=report.signal_id,
                assurance_id=report.report_id,
                account_ref=account.identity.account_ref,
                policy_sha256=policy_hash,
                book_sha256=book_fingerprint(book),
                mode=report.mode,
                assessed_at=now,
                valid_until=min(
                    report.valid_until, now + timedelta(seconds=policy.max_age_seconds)
                ),
                decision="REJECT" if reasons else "RESERVED",
                reasons=tuple(reasons or ["ALL_RISK_GATES_PASSED"]),
                symbol=report.instrument,
                direction=report.direction.value,
                volume=volume,
                entry=entry,
                stop=stop,
                target=target,
                loss_at_stop=loss,
                margin=margin,
                cost_per_lot=policy.cost_per_lot.get(report.instrument, ZERO),
                equity=account.equity,
                adjusted_peak_equity=peak,
                drawdown=dd,
                daily_pnl=daily,
                weekly_pnl=weekly,
                open_risk=open_risk,
                pending_risk=pending_risk,
                stress_loss=stress,
            )
            result = result.model_copy(
                update={"decision_id": digest(result.model_dump_json(exclude={"decision_id"}))}
            )
            self._persist(db, result)
            if state_trusted:
                db.execute(
                    "INSERT OR REPLACE INTO risk_equity_points VALUES(?,?,?,?,?)",
                    (
                        account.identity.account_ref,
                        now.isoformat(),
                        str(account.equity),
                        str(account.balance),
                        str(peak),
                    ),
                )
            return result

    @staticmethod
    def _persist(db: sqlite3.Connection, result: RiskDecision) -> None:
        payload = result.model_dump_json()
        db.execute(
            "INSERT OR IGNORE INTO risk_decisions VALUES(?,?,?,?,?)",
            (result.decision_id, result.signal_id, result.account_ref, payload, digest(payload)),
        )
        if result.decision == "RESERVED":
            db.execute(
                "INSERT INTO risk_reservations(signal,account,payload) VALUES(?,?,?)",
                (result.signal_id, result.account_ref, payload),
            )
        db.execute(
            "INSERT INTO risk_events(account,kind,payload) VALUES(?,?,?)",
            (result.account_ref, result.decision, result.decision_id),
        )

    def pending_entry_cancellations(self, book: BrokerBook) -> tuple[int, ...]:
        """Intent only: an authorized executor must independently verify ownership/mode."""
        status = self.store.status(book.account.identity.account_ref)
        return (
            tuple(o.ticket for o in book.orders)
            if self.policy.kill_switch or (status and status.lockout)
            else ()
        )

    def observe(self, book: BrokerBook, now: datetime) -> None:
        """Track equity/lockouts even when no strategy candidate exists."""
        account, policy = book.account, self.policy
        if (
            not book.complete
            or account.identity.account_ref != policy.account_ref
            or account.identity.server_ref != policy.server_ref
            or account.currency != policy.currency
            or not book.health.identity_verified
            or not book.health.broker_connected
            or not 0 <= (now - book.observed_at).total_seconds() <= policy.max_age_seconds
        ):
            raise ValueError("broker state unavailable for risk monitoring")
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT policy,peak,lockout,last_seen FROM risk_accounts WHERE account=?",
                (account.identity.account_ref,),
            ).fetchone()
            peak, lockout = (Decimal(row[1]), row[2]) if row else (account.equity, None)
            if row and row[0] != digest(policy.model_dump_json()):
                raise ValueError("portfolio policy changed")
            if row and book.history_start > datetime.fromisoformat(row[3]):
                raise ValueError("restart broker history incomplete")
            cashflow_cutoff = reconcile_balance(db, book)
            for deal in book.deals:
                if deal.identity.account_ref != account.identity.account_ref or deal.time > now:
                    raise ValueError("invalid broker history")
                if deal.deal_type not in (0, 1, 2):
                    lockout = "UNCLASSIFIED_CASHFLOW"
                if deal.deal_type == 2:
                    old = db.execute(
                        "SELECT amount FROM risk_cashflows WHERE account=? AND ticket=?",
                        (account.identity.account_ref, deal.ticket),
                    ).fetchone()
                    if old and Decimal(old[0]) != deal.profit:
                        lockout = "CASHFLOW_REVISED"
                    elif not old:
                        db.execute(
                            "INSERT INTO risk_cashflows VALUES(?,?,?)",
                            (account.identity.account_ref, deal.ticket, str(deal.profit)),
                        )
                        if row and deal.time >= cashflow_cutoff:
                            peak += deal.profit
            peak = max(peak, account.equity, Decimal(".01"))
            floating = sum((p.profit + p.swap for p in book.positions), ZERO)
            week = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
                days=now.weekday()
            )
            daily = now.replace(hour=0, minute=0, second=0, microsecond=0)
            for start, limit in ((daily, policy.max_daily_loss), (week, policy.max_weekly_loss)):
                pnl = floating + sum(
                    (
                        d.profit + d.commission + d.swap + d.fee
                        for d in book.deals
                        if d.deal_type in (0, 1) and d.time >= start
                    ),
                    ZERO,
                )
                if pnl <= -account.equity * limit:
                    lockout = "CAPITAL_CIRCUIT_BREAKER"
            if (peak - account.equity) / peak >= policy.max_drawdown:
                lockout = "CAPITAL_CIRCUIT_BREAKER"
            db.execute(
                "INSERT OR REPLACE INTO risk_accounts VALUES(?,?,?,?,?)",
                (
                    account.identity.account_ref,
                    digest(policy.model_dump_json()),
                    str(peak),
                    lockout,
                    book.observed_at.isoformat(),
                ),
            )
            db.execute(
                "INSERT INTO risk_snapshots(account,payload) VALUES(?,?)",
                (account.identity.account_ref, book.model_dump_json()),
            )
            db.execute(
                "INSERT OR REPLACE INTO risk_equity_points VALUES(?,?,?,?,?)",
                (
                    account.identity.account_ref,
                    now.isoformat(),
                    str(account.equity),
                    str(account.balance),
                    str(peak),
                ),
            )
