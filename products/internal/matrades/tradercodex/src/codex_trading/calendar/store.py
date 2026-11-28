"""SQLite immutable calendar observations, request audit and restart-safe pacing."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import Field

from codex_trading.calendar.models import CalendarSnapshot, calendar_zone, digest, week_start
from codex_trading.models import Model, Text, UtcTime, as_utc


class SourceHealth(Model):
    scope: Literal["CURRENT", "HISTORY"]
    checked_at: UtcTime
    status: Literal["IN_PROGRESS", "OK", "FAILED"]
    failures: int = Field(default=0, ge=0)
    reason: Text
    snapshot_id: str | None = None


def required_weeks(start: datetime, end: datetime, timezone: str) -> tuple[date, ...]:
    start, end = as_utc(start), as_utc(end)
    if start >= end or end - start > timedelta(weeks=104):
        raise ValueError("bounded increasing calendar interval required")
    zone = calendar_zone(timezone)
    first = week_start(start.astimezone(zone).date() - timedelta(days=1))
    last = week_start((end - timedelta(microseconds=1)).astimezone(zone).date() + timedelta(days=1))
    return tuple(first + timedelta(weeks=i) for i in range((last - first).days // 7 + 1))


class CalendarStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("unsafe calendar storage path")
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            tables = {
                row[0]
                for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            expected = {"calendar_snapshots", "calendar_audit", "calendar_rate"}
            if tables and tables != expected:
                raise ValueError("not a supported calendar database")
            if db.execute("PRAGMA user_version").fetchone()[0] not in {0, 1}:
                raise ValueError("unsupported calendar database version")
            db.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA user_version=1;
                CREATE TABLE IF NOT EXISTS calendar_snapshots(
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, raw BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS calendar_audit(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS calendar_rate(
                    id INTEGER PRIMARY KEY CHECK(id=1), next_request TEXT NOT NULL);
                CREATE TRIGGER IF NOT EXISTS snapshot_no_update BEFORE UPDATE ON calendar_snapshots
                    BEGIN SELECT RAISE(ABORT,'immutable calendar snapshot'); END;
                CREATE TRIGGER IF NOT EXISTS snapshot_no_delete BEFORE DELETE ON calendar_snapshots
                    BEGIN SELECT RAISE(ABORT,'immutable calendar snapshot'); END;
                CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON calendar_audit
                    BEGIN SELECT RAISE(ABORT,'immutable calendar audit'); END;
                CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON calendar_audit
                    BEGIN SELECT RAISE(ABORT,'immutable calendar audit'); END;
            """)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db

    def save(self, snapshot: CalendarSnapshot, raw: bytes) -> str:
        snapshot = CalendarSnapshot.model_validate(snapshot.model_dump())
        if digest(raw) != snapshot.raw_sha256:
            raise ValueError("calendar raw payload hash mismatch")
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO calendar_snapshots VALUES(?,?,?)",
                (
                    snapshot.snapshot_id,
                    snapshot.model_dump_json(),
                    raw,
                ),
            )
        return snapshot.snapshot_id

    def observations(self, as_of: datetime) -> tuple[CalendarSnapshot, ...]:
        as_of = as_utc(as_of)
        with self.connect() as db:
            rows = db.execute(
                "SELECT id,payload,raw FROM calendar_snapshots ORDER BY rowid"
            ).fetchall()
        result = []
        for identifier, payload, raw in rows:
            snapshot = CalendarSnapshot.model_validate_json(payload)
            if snapshot.snapshot_id != identifier or digest(raw) != snapshot.raw_sha256:
                raise ValueError("calendar archive integrity failure")
            if snapshot.collected_at <= as_of:
                result.append(snapshot)
        return tuple(sorted(result, key=lambda s: s.collected_at))

    def latest_by_week(self, as_of: datetime) -> dict[date, CalendarSnapshot]:
        return {snapshot.week: snapshot for snapshot in self.observations(as_of)}

    def health(self, scope: str, as_of: datetime) -> SourceHealth | None:
        cutoff = as_utc(as_of)
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM calendar_audit ORDER BY seq").fetchall()
        matching = [SourceHealth.model_validate_json(row[0]) for row in rows]
        matching = [item for item in matching if item.scope == scope and item.checked_at <= cutoff]
        return sorted(matching, key=lambda item: item.checked_at)[-1] if matching else None

    def next_request(self) -> datetime | None:
        with self.connect() as db:
            row = db.execute("SELECT next_request FROM calendar_rate WHERE id=1").fetchone()
        return as_utc(datetime.fromisoformat(row[0])) if row else None

    def reserve_request(
        self, now: datetime, interval: int, scope: Literal["CURRENT", "HISTORY"]
    ) -> bool:
        now = as_utc(now)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT next_request FROM calendar_rate WHERE id=1").fetchone()
            if row and as_utc(datetime.fromisoformat(row[0])) > now:
                return False
            db.execute(
                "INSERT OR REPLACE INTO calendar_rate VALUES(1,?)",
                ((now + timedelta(seconds=interval)).isoformat(),),
            )
            previous = self.health(scope, now)
            health = SourceHealth(
                scope=scope,
                checked_at=now,
                status="IN_PROGRESS",
                reason="REQUEST_RESERVED",
                failures=previous.failures if previous else 0,
            )
            db.execute("INSERT INTO calendar_audit(payload) VALUES(?)", (health.model_dump_json(),))
        return True

    def finish_request(
        self,
        now: datetime,
        scope: Literal["CURRENT", "HISTORY"],
        *,
        success: bool,
        reason: str,
        snapshot_id: str | None = None,
        cooldown: int = 0,
    ) -> None:
        now = as_utc(now)
        previous = self.health(scope, now)
        health = SourceHealth(
            scope=scope,
            checked_at=now,
            status="OK" if success else "FAILED",
            reason=reason,
            failures=0 if success else (previous.failures if previous else 0) + 1,
            snapshot_id=snapshot_id,
        )
        with self.connect() as db:
            db.execute("INSERT INTO calendar_audit(payload) VALUES(?)", (health.model_dump_json(),))
            if cooldown:
                row = db.execute("SELECT next_request FROM calendar_rate WHERE id=1").fetchone()
                until = now + timedelta(seconds=max(0, min(cooldown, 604800)))
                if row:
                    until = max(until, as_utc(datetime.fromisoformat(row[0])))
                db.execute("INSERT OR REPLACE INTO calendar_rate VALUES(1,?)", (until.isoformat(),))

    def status(self, as_of: datetime) -> dict[str, object]:
        snapshots = self.observations(as_of)
        next_request = self.next_request()
        return {
            "snapshots": len(snapshots),
            "verified_weeks": sorted(
                str(w) for w, s in self.latest_by_week(as_of).items() if s.coverage_verified
            ),
            "next_request": next_request.isoformat() if next_request else None,
            "current": h.model_dump(mode="json") if (h := self.health("CURRENT", as_of)) else None,
            "trading_enabled": False,
        }


def import_legacy_archive(
    raw: bytes,
    *,
    collected_at: datetime,
    timezone: str,
    verified: bool = False,
    covered_currencies: tuple[Literal["USD", "EUR", "ALL"], ...] = (),
) -> CalendarSnapshot:
    """Import an exported full-week archive as retrospective data, never as a vintage."""
    from codex_trading.calendar.models import ObservationKind, public_url
    from codex_trading.calendar.parser import aware, parse_json

    payload = json.loads(raw)
    week = date.fromisoformat(payload["period_start"])
    parsed = parse_json(raw, week, timezone)
    if "event_count" in payload and payload["event_count"] != len(parsed.events):
        raise ValueError("legacy archive row count mismatch")
    return CalendarSnapshot(
        week=week,
        calendar_timezone=timezone,
        collected_at=collected_at,
        original_collected_at=aware(payload["scraped_at"]),
        source_url=public_url(payload["feed_url"]),
        raw_sha256=digest(raw),
        kind=ObservationKind.IMPORTED,
        events=parsed.events,
        coverage_verified=verified,
        covered_currencies=covered_currencies if verified else (),
    )
