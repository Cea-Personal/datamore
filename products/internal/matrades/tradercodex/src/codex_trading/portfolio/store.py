"""One local SQLite transaction serializes risk budgets across concurrent signals."""

import hashlib
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from codex_trading.mt5.retcodes import DEFINITE_REJECTION_CODES
from codex_trading.portfolio.models import RiskDecision, RiskStatus


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class RiskStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS risk_accounts (
                    account TEXT PRIMARY KEY, policy TEXT NOT NULL, peak TEXT NOT NULL,
                    lockout TEXT, last_seen TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS risk_cashflows (
                    account TEXT NOT NULL, ticket INTEGER NOT NULL, amount TEXT NOT NULL,
                    PRIMARY KEY(account,ticket));
                CREATE TABLE IF NOT EXISTS risk_decisions (
                    id TEXT PRIMARY KEY, signal TEXT NOT NULL, account TEXT NOT NULL,
                    payload TEXT NOT NULL, sha256 TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS risk_reservations (
                    signal TEXT PRIMARY KEY, account TEXT NOT NULL, payload TEXT NOT NULL,
                    broker_ticket INTEGER, dispatched INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS risk_snapshots (
                    id INTEGER PRIMARY KEY, account TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS risk_events (
                    id INTEGER PRIMARY KEY, account TEXT NOT NULL, kind TEXT NOT NULL,
                    payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS risk_equity_points (
                    account TEXT NOT NULL, at TEXT NOT NULL, equity TEXT NOT NULL,
                    balance TEXT NOT NULL, peak TEXT NOT NULL,
                    PRIMARY KEY(account,at));
                CREATE TABLE IF NOT EXISTS risk_balance_tracking (
                    account TEXT PRIMARY KEY, initial_at TEXT NOT NULL, balance TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS risk_balance_deals (
                    account TEXT NOT NULL, ticket INTEGER NOT NULL, amount TEXT NOT NULL,
                    PRIMARY KEY(account,ticket));
                CREATE TRIGGER IF NOT EXISTS risk_audit_no_update
                    BEFORE UPDATE ON risk_decisions BEGIN SELECT RAISE(ABORT,'append only'); END;
                CREATE TRIGGER IF NOT EXISTS risk_audit_no_delete
                    BEFORE DELETE ON risk_decisions BEGIN SELECT RAISE(ABORT,'append only'); END;
            """)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            application = db.execute("PRAGMA application_id").fetchone()[0]
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if application not in (0, 1129595189) or (application == 0 and tables):
                raise ValueError("not a portfolio database")
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                raise ValueError("unsupported portfolio schema")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA application_id=1129595189")
            db.execute("PRAGMA user_version=1")
            db.execute("BEGIN IMMEDIATE")
            yield db
            if db.in_transaction:
                db.commit()
        except BaseException:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def get(self, decision_id: str) -> RiskDecision | None:
        with self.transaction() as db:
            row = db.execute(
                "SELECT payload,sha256 FROM risk_decisions WHERE id=?", (decision_id,)
            ).fetchone()
            if not row:
                return None
            if digest(row[0]) != row[1]:
                raise ValueError("risk audit integrity failure")
            return RiskDecision.model_validate_json(row[0])

    def last_observed(self, account: str) -> str | None:
        with self.transaction() as db:
            row = db.execute(
                "SELECT last_seen FROM risk_accounts WHERE account=?", (account,)
            ).fetchone()
            return str(row[0]) if row else None

    def equity_history(self, account: str, limit: int = 500) -> list[dict[str, str]]:
        if not 1 <= limit <= 500:
            raise ValueError("invalid history limit")
        with self.transaction() as db:
            rows = db.execute(
                "SELECT at,equity,balance,peak FROM risk_equity_points "
                "WHERE account=? ORDER BY at DESC LIMIT ?",
                (account, limit),
            ).fetchall()
        from decimal import Decimal

        return [
            {
                "at": row[0],
                "equity": row[1],
                "balance": row[2],
                "adjusted_peak": row[3],
                "drawdown": str(
                    max(Decimal(0), (Decimal(row[3]) - Decimal(row[1])) / Decimal(row[3]))
                ),
            }
            for row in reversed(rows)
        ]

    def disable(self, account: str, reason: str = "OPERATOR_EMERGENCY_DISABLE") -> None:
        with self.transaction() as db:
            db.execute("UPDATE risk_accounts SET lockout=? WHERE account=?", (reason, account))
            db.execute(
                "INSERT INTO risk_events(account,kind,payload) VALUES(?,?,?)",
                (account, "EMERGENCY_DISABLE", reason),
            )

    def status(self, account: str) -> RiskStatus | None:
        with self.transaction() as db:
            row = db.execute(
                "SELECT peak,lockout FROM risk_accounts WHERE account=?", (account,)
            ).fetchone()
            if not row:
                event = db.execute(
                    "SELECT payload FROM risk_events WHERE account=? AND kind='EMERGENCY_DISABLE' "
                    "ORDER BY id DESC LIMIT 1",
                    (account,),
                ).fetchone()
                if not event:
                    return None
                row = ("0", event[0])
            return RiskStatus(
                account_ref=account,
                peak_equity=row[0],
                lockout=row[1],
                emergency_disabled=bool(row[1]),
                reservation_count=db.execute(
                    "SELECT count(*) FROM risk_reservations WHERE account=?", (account,)
                ).fetchone()[0],
            )

    def release(self, signal: str, *, proven_not_submitted: bool = False) -> None:
        if not proven_not_submitted:
            raise ValueError("unknown submissions must retain their risk reservation")
        with self.transaction() as db:
            if db.execute(
                "SELECT dispatched FROM risk_reservations WHERE signal=?", (signal,)
            ).fetchone() not in (None, (0,)):
                raise ValueError("dispatched reservation requires broker reconciliation")
            db.execute("DELETE FROM risk_reservations WHERE signal=?", (signal,))

    def release_broker_rejection(self, signal: str, code: int, evidence: str) -> None:
        import re

        if code not in DEFINITE_REJECTION_CODES or not re.fullmatch(r"[a-f0-9]{64}", evidence):
            raise ValueError("definitive broker no-fill proof required")
        with self.transaction() as db:
            row = db.execute(
                "SELECT account FROM risk_reservations WHERE signal=?", (signal,)
            ).fetchone()
            if not row:
                raise ValueError("missing reservation")
            db.execute(
                "INSERT INTO risk_events(account,kind,payload) VALUES(?,?,?)",
                (row[0], "BROKER_REJECTION_CONFIRMED", str(code) + ":" + evidence),
            )
            db.execute("DELETE FROM risk_reservations WHERE signal=?", (signal,))

    def dispatched(self, signal: str, ticket: int | None = None) -> None:
        with self.transaction() as db:
            if (
                db.execute(
                    "UPDATE risk_reservations SET dispatched=1,broker_ticket=? WHERE signal=?",
                    (ticket, signal),
                ).rowcount
                != 1
            ):
                raise ValueError("missing risk reservation")
