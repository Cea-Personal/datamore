import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from codex_trading.models import Digest, Model, Symbol, UtcTime


class AlertKind(StrEnum):
    STARTED = "SYSTEM_STARTED"
    STOPPED = "SYSTEM_STOPPED_UNEXPECTEDLY"
    MT5 = "MT5_DISCONNECTED"
    DATA = "MARKET_DATA_UNAVAILABLE"
    CANDIDATE = "CANDIDATE_DETECTED"
    QUALIFIED = "SETUP_PASSED_ASSURANCE_AND_RISK"
    ASSURANCE = "ASSURANCE_REJECTION"
    EXECUTED = "ORDER_EXECUTION"
    REJECTED = "ORDER_REJECTION"
    PROTECTIVE = "POSITION_EXIT_OR_PROTECTIVE_EVENT"
    DRAWDOWN = "DRAWDOWN_THRESHOLD"
    LOCKOUT = "RISK_LOCKOUT"
    SUSPENDED = "STRATEGY_SUSPENSION"
    CRITICAL = "CRITICAL_EXECUTION_ERROR"


REQUIRED_HEALTH = (
    "supervisor",
    "worker",
    "terminal",
    "broker",
    "account_identity",
    "scanner",
    "risk",
    "execution",
    "trade_management",
    "journal",
    *("market_data:" + s.value for s in Symbol),
    *("analysis:" + s.value for s in Symbol),
)


class HealthObservation(Model):
    component: str = Field(pattern=r"^[A-Za-z0-9:_-]{1,80}$")
    observed_at: UtcTime
    valid_until: UtcTime
    status: str = Field(pattern=r"^(OK|DEGRADED|BLOCKED|STOPPED|UNKNOWN)$")
    reason: str = Field(pattern=r"^[A-Z0-9_]{1,120}$")


class SetupAlert(Model):
    strategy_id: str = Field(pattern=r"^[a-z0-9-]{1,80}$")
    version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    direction: str = Field(pattern=r"^(BULLISH|BEARISH)$")
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: float = Field(gt=0)
    expires_at: UtcTime
    evidence_ref: Digest


class OperationsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS health (
                    component TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS alerts (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, symbol TEXT, created TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, next_attempt TEXT NOT NULL,
                    delivered INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS operations_audit (
                    id INTEGER PRIMARY KEY, at TEXT NOT NULL, kind TEXT NOT NULL,
                    payload TEXT NOT NULL);
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(alerts)")}
            if "details" not in columns:
                db.execute("ALTER TABLE alerts ADD COLUMN details TEXT")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=5)
        application = db.execute("PRAGMA application_id").fetchone()[0]
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        if application not in (0, 1129595191) or (application == 0 and tables):
            db.close()
            raise ValueError("not an operations database")
        if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
            db.close()
            raise ValueError("unsupported operations schema")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA application_id=1129595191")
        db.execute("PRAGMA user_version=1")
        try:
            with db:
                yield db
        finally:
            db.close()

    def health(
        self, component: str, status: str, reason: str, now: datetime, ttl: int = 30
    ) -> None:
        item = HealthObservation(
            component=component,
            status=status,
            reason=reason,
            observed_at=now,
            valid_until=now + timedelta(seconds=ttl),
        )
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO health VALUES(?,?)", (component, item.model_dump_json())
            )

    def observations(self, now: datetime) -> tuple[HealthObservation, ...]:
        with self.connect() as db:
            records = tuple(
                HealthObservation.model_validate_json(row[0])
                for row in db.execute("SELECT payload FROM health ORDER BY component").fetchall()
            )
        present = {r.component for r in records}
        records += tuple(
            HealthObservation(
                component=c,
                observed_at=now,
                valid_until=now,
                status="UNKNOWN",
                reason="HEALTH_NOT_OBSERVED",
            )
            for c in REQUIRED_HEALTH
            if c not in present
        )
        return tuple(
            r
            if r.reason == "HEALTH_NOT_OBSERVED" or r.observed_at <= now < r.valid_until
            else r.model_copy(update={"status": "UNKNOWN", "reason": "STALE_OR_FUTURE_HEALTH"})
            for r in records
        )

    def alert(
        self,
        key: str,
        kind: AlertKind,
        now: datetime,
        symbol: Symbol | None = None,
        *,
        details: SetupAlert | None = None,
    ) -> None:
        from codex_trading.portfolio.store import digest

        identifier = digest(key + kind.value)
        if details is not None:
            details = SetupAlert.model_validate_json(details.model_dump_json())
            if kind != AlertKind.QUALIFIED or symbol is None:
                raise ValueError("setup details require a qualified instrument alert")
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO alerts(id,kind,symbol,created,next_attempt,details) "
                "VALUES(?,?,?,?,?,?)",
                (
                    identifier,
                    kind.value,
                    symbol.value if symbol else None,
                    now.isoformat(),
                    now.isoformat(),
                    details.model_dump_json() if details else None,
                ),
            )
            db.execute(
                "INSERT INTO operations_audit(at,kind,payload) VALUES(?,?,?)",
                (now.isoformat(), "ALERT_QUEUED", json.dumps({"event_id": identifier})),
            )
