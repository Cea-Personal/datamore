"""Explicitly opened, transactional SQLite audit journal; no persistence on import."""

import sqlite3
from pathlib import Path
from types import TracebackType
from uuid import UUID

from codex_trading.config import (
    ProductionConfig,
    Settings,
    configuration_digest,
    configuration_payload,
)
from codex_trading.models import Digest, TradeDecision

SCHEMA_VERSION = 1


class SQLiteJournal:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._connection: sqlite3.Connection | None = None

    def open(self) -> None:
        if self._connection is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        try:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise ValueError("unsupported journal schema version")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA foreign_keys=ON")
            if version == 0:
                connection.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS configurations (
                        sha256 TEXT PRIMARY KEY,
                        payload TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS decisions (
                        decision_id TEXT PRIMARY KEY,
                        signal_id TEXT UNIQUE,
                        input_sha256 TEXT NOT NULL,
                        config_sha256 TEXT NOT NULL REFERENCES configurations(sha256),
                        mode TEXT NOT NULL CHECK (mode IN ('PAPER', 'DEMO', 'LIVE')),
                        status TEXT NOT NULL CHECK (status IN ('NO_TRADE', 'PAPER_ACCEPTED')),
                        assessed_at TEXT NOT NULL,
                        payload TEXT NOT NULL
                    );
                    CREATE TRIGGER IF NOT EXISTS decisions_no_update
                    BEFORE UPDATE ON decisions BEGIN
                        SELECT RAISE(ABORT, 'audit decisions are append-only');
                    END;
                    CREATE TRIGGER IF NOT EXISTS decisions_no_delete
                    BEFORE DELETE ON decisions BEGIN
                        SELECT RAISE(ABORT, 'audit decisions are append-only');
                    END;
                    CREATE TRIGGER IF NOT EXISTS configurations_no_update
                    BEFORE UPDATE ON configurations BEGIN
                        SELECT RAISE(ABORT, 'audit configurations are append-only');
                    END;
                    CREATE TRIGGER IF NOT EXISTS configurations_no_delete
                    BEFORE DELETE ON configurations BEGIN
                        SELECT RAISE(ABORT, 'audit configurations are append-only');
                    END;
                    PRAGMA user_version=1;
                    COMMIT;
                """)
            self._connection = connection
        except Exception:
            connection.close()
            raise

    def _db(self) -> sqlite3.Connection:
        if self._connection is None:
            raise RuntimeError("journal must be explicitly opened")
        return self._connection

    def append(self, decision: TradeDecision) -> TradeDecision:
        # Revalidate even if a caller used Pydantic's unchecked model_copy/model_construct.
        decision = TradeDecision.model_validate_json(decision.model_dump_json())
        connection = self._db()
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            if decision.signal_id is not None:
                existing = self.find_signal(decision.signal_id)
                if existing is not None:
                    if (
                        existing.input_sha256 != decision.input_sha256
                        or existing.config_sha256 != decision.config_sha256
                        or existing.mode != decision.mode
                    ):
                        raise ValueError(
                            "signal identity reused with different inputs or configuration"
                        )
                    return existing
            connection.execute(
                "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(decision.decision_id),
                    str(decision.signal_id) if decision.signal_id else None,
                    decision.input_sha256,
                    decision.config_sha256,
                    decision.mode.value,
                    decision.status.value,
                    decision.assessed_at.isoformat(),
                    decision.model_dump_json(),
                ),
            )
        return decision

    def register_configuration(self, settings: Settings, production: ProductionConfig) -> Digest:
        digest = configuration_digest(settings, production)
        payload = configuration_payload(settings, production)
        with self._db() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO configurations (sha256, payload) VALUES (?, ?)",
                (digest, payload),
            )
        return digest

    def configuration(self, digest: Digest) -> str | None:
        row = (
            self._db()
            .execute(
                "SELECT payload FROM configurations WHERE sha256 = ?",
                (digest,),
            )
            .fetchone()
        )
        return str(row[0]) if row else None

    def find_signal(self, signal_id: UUID) -> TradeDecision | None:
        row = (
            self._db()
            .execute(
                "SELECT payload FROM decisions WHERE signal_id = ?",
                (str(signal_id),),
            )
            .fetchone()
        )
        return TradeDecision.model_validate_json(row[0]) if row else None

    def count(self) -> int:
        return int(self._db().execute("SELECT COUNT(*) FROM decisions").fetchone()[0])

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> "SQLiteJournal":
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
