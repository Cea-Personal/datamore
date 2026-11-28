"""Durable append-only assurance inputs/results; no success before commit."""

import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Protocol

from codex_trading.assurance.models import (
    AssurancePolicy,
    AssuranceReport,
    AssuranceRequest,
    AuditEnvelope,
)
from codex_trading.intelligence.models import IntelligencePolicy
from codex_trading.models import ExecutionMode
from codex_trading.strategies.models import StrategyManifest, StrategyValidation

APPLICATION_ID = 0x43544134


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def report_digest(report: AssuranceReport) -> str:
    return digest(report.model_dump_json(exclude={"report_id"}))


def input_digest(
    request: AssuranceRequest,
    now: datetime,
    mode: ExecutionMode,
    policy: AssurancePolicy,
    analysis: IntelligencePolicy,
    manifest: StrategyManifest,
    records: tuple[StrategyValidation, ...],
) -> str:
    return digest(
        request.model_dump_json()
        + now.isoformat()
        + mode.value
        + digest(policy.model_dump_json() + analysis.model_dump_json())
        + digest(manifest.model_dump_json())
        + "".join(r.model_dump_json() for r in records)
    )


def validate_envelope(envelope: AuditEnvelope) -> None:
    report = envelope.report
    if (
        report.input_sha256
        != input_digest(
            envelope.request,
            report.assessed_at,
            report.mode,
            envelope.policy,
            envelope.intelligence_policy,
            envelope.manifest,
            envelope.evidence_records,
        )
        or report.policy_sha256
        != digest(
            envelope.policy.model_dump_json() + envelope.intelligence_policy.model_dump_json()
        )
        or report.manifest_sha256 != digest(envelope.manifest.model_dump_json())
        or report.signal_id != envelope.request.candidate.signal_id
        or report_digest(report) != report.report_id
    ):
        raise ValueError("assurance inputs/report integrity mismatch")


class AssuranceJournal(Protocol):
    def append(self, envelope: AuditEnvelope) -> AssuranceReport: ...


class SQLiteAssuranceJournal:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5)
        try:
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                raise ValueError("unsupported assurance journal version")
            application = db.execute("PRAGMA application_id").fetchone()[0]
            tables = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            if application not in (0, APPLICATION_ID) or (application == 0 and tables):
                raise ValueError("not an assurance database")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS assurance_reports (
                    report_id TEXT PRIMARY KEY, signal_id TEXT NOT NULL,
                    assessed_at TEXT NOT NULL, envelope_sha256 TEXT NOT NULL,
                    payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS assurance_by_signal
                    ON assurance_reports(signal_id,assessed_at);
                CREATE TRIGGER IF NOT EXISTS assurance_no_update
                    BEFORE UPDATE ON assurance_reports BEGIN
                    SELECT RAISE(ABORT, 'assurance is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS assurance_no_delete
                    BEFORE DELETE ON assurance_reports BEGIN
                    SELECT RAISE(ABORT, 'assurance is append-only'); END;
                PRAGMA user_version=1;
                PRAGMA application_id=1129595188;
                COMMIT;
            """)
            return db
        except Exception:
            db.close()
            raise

    def append(self, envelope: AuditEnvelope) -> AssuranceReport:
        envelope = AuditEnvelope.model_validate_json(envelope.model_dump_json())
        validate_envelope(envelope)
        report = envelope.report
        payload = envelope.model_dump_json()
        checksum = digest(payload)
        db = self._connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    "SELECT envelope_sha256 FROM assurance_reports WHERE report_id=?",
                    (report.report_id,),
                ).fetchone()
                if row is not None and row[0] != checksum:
                    raise ValueError("assurance identity reused with different audit inputs")
                db.execute(
                    "INSERT OR IGNORE INTO assurance_reports VALUES (?,?,?,?,?)",
                    (
                        report.report_id,
                        report.signal_id,
                        report.assessed_at.isoformat(),
                        checksum,
                        payload,
                    ),
                )
        finally:
            db.close()
        return report

    def get(self, report_id: str) -> AuditEnvelope | None:
        db = self._connect()
        try:
            row = db.execute(
                "SELECT envelope_sha256,payload FROM assurance_reports WHERE report_id=?",
                (report_id,),
            ).fetchone()
        finally:
            db.close()
        if row is None:
            return None
        if digest(row[1]) != row[0]:
            raise ValueError("assurance envelope integrity mismatch")
        envelope = AuditEnvelope.model_validate_json(row[1])
        validate_envelope(envelope)
        if report_digest(envelope.report) != report_id:
            raise ValueError("assurance report identity mismatch")
        return envelope
