import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from codex_trading.execution.models import OrderRecord, OrderState

TRANSITIONS: dict[OrderState, set[OrderState]] = {
    OrderState.CREATED: {OrderState.VALIDATED, OrderState.REJECTED},
    OrderState.VALIDATED: {OrderState.SUBMITTING, OrderState.REJECTED},
    OrderState.SUBMITTING: {
        OrderState.ACCEPTED,
        OrderState.FILLED,
        OrderState.PARTIALLY_FILLED,
        OrderState.REJECTED,
        OrderState.UNKNOWN,
    },
    OrderState.ACCEPTED: {
        OrderState.FILLED,
        OrderState.PARTIALLY_FILLED,
        OrderState.CANCELLED,
        OrderState.UNKNOWN,
        OrderState.CLOSED,
    },
    OrderState.PARTIALLY_FILLED: {OrderState.FILLED, OrderState.CLOSED, OrderState.UNKNOWN},
    OrderState.FILLED: {OrderState.CLOSED, OrderState.UNKNOWN},
    OrderState.UNKNOWN: {
        OrderState.FILLED,
        OrderState.PARTIALLY_FILLED,
        OrderState.ACCEPTED,
        OrderState.CANCELLED,
        OrderState.CLOSED,
        OrderState.REJECTED,
    },
    OrderState.REJECTED: set(),
    OrderState.CANCELLED: set(),
    OrderState.CLOSED: set(),
}


class ExecutionStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS execution_orders (
                    signal TEXT PRIMARY KEY, account TEXT NOT NULL, token TEXT UNIQUE NOT NULL,
                    payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS execution_events (
                    id INTEGER PRIMARY KEY, signal TEXT NOT NULL, at TEXT NOT NULL,
                    state TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS worker_leases (
                    account TEXT PRIMARY KEY, owner TEXT NOT NULL, expires TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS worker_status (
                    component TEXT PRIMARY KEY, observed TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS operator_manifest (
                    id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL);
            """)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            application = db.execute("PRAGMA application_id").fetchone()[0]
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if application not in (0, 1129595190) or (not application and tables):
                raise ValueError("not an execution database")
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                raise ValueError("unsupported execution schema")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA application_id=1129595190")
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

    def lease(self, account: str, owner: str, now: datetime, seconds: int) -> None:
        with self.transaction() as db:
            row = db.execute(
                "SELECT owner,expires FROM worker_leases WHERE account=?", (account,)
            ).fetchone()
            if row and row[0] != owner and datetime.fromisoformat(row[1]) > now:
                raise RuntimeError("another worker owns this account")
            db.execute(
                "INSERT OR REPLACE INTO worker_leases VALUES(?,?,?)",
                (account, owner, (now + timedelta(seconds=seconds)).isoformat()),
            )

    def assert_owner(self, account: str, owner: str, now: datetime) -> None:
        with self.transaction() as db:
            row = db.execute(
                "SELECT owner,expires FROM worker_leases WHERE account=?", (account,)
            ).fetchone()
            if not row or row[0] != owner or datetime.fromisoformat(row[1]) <= now:
                raise RuntimeError("worker lease expired or superseded")

    def release(self, account: str, owner: str) -> None:
        with self.transaction() as db:
            db.execute("DELETE FROM worker_leases WHERE account=? AND owner=?", (account, owner))

    def get(self, signal: str) -> OrderRecord | None:
        with self.transaction() as db:
            row = db.execute(
                "SELECT payload FROM execution_orders WHERE signal=?", (signal,)
            ).fetchone()
            return OrderRecord.model_validate_json(row[0]) if row else None

    def records(self) -> tuple[OrderRecord, ...]:
        with self.transaction() as db:
            return tuple(
                OrderRecord.model_validate_json(row[0])
                for row in db.execute(
                    "SELECT payload FROM execution_orders ORDER BY signal"
                ).fetchall()
            )

    def save(self, record: OrderRecord, *, create_only: bool = False) -> bool:
        with self.transaction() as db:
            return self.save_in_transaction(db, record, create_only=create_only)

    @staticmethod
    def save_in_transaction(
        db: sqlite3.Connection, record: OrderRecord, *, create_only: bool = False
    ) -> bool:
        row = db.execute(
            "SELECT payload FROM execution_orders WHERE signal=?", (record.signal_id,)
        ).fetchone()
        if row:
            if create_only:
                return False
            old = OrderRecord.model_validate_json(row[0])
            if old.state != record.state and record.state not in TRANSITIONS[old.state]:
                raise ValueError("invalid order-state transition")
            if (
                old.risk != record.risk
                or old.strategy != record.strategy
                or old.request != record.request
            ):
                raise ValueError("immutable order approval changed")
            db.execute(
                "UPDATE execution_orders SET payload=? WHERE signal=?",
                (record.model_dump_json(), record.signal_id),
            )
        else:
            if record.state != OrderState.CREATED:
                raise ValueError("order must start CREATED")
            db.execute(
                "INSERT INTO execution_orders VALUES(?,?,?,?)",
                (
                    record.signal_id,
                    record.account_ref,
                    record.request.token,
                    record.model_dump_json(),
                ),
            )
        db.execute(
            "INSERT INTO execution_events(signal,at,state,payload) VALUES(?,?,?,?)",
            (
                record.signal_id,
                record.updated_at.isoformat(),
                record.state.value,
                record.model_dump_json(),
            ),
        )
        return True

    def status(self, component: str, now: datetime, payload: str) -> None:
        with self.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO worker_status VALUES(?,?,?)",
                (component, now.isoformat(), payload),
            )
