import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import pytest

from codex_trading.calendar.models import digest
from codex_trading.calendar.store import CalendarStore, import_legacy_archive, required_weeks
from tests.calendar.test_models import snapshot

RAW = b"SYNTHETIC_TEST_ONLY"
NOW = datetime(2026, 10, 5, 12, tzinfo=UTC)


def test_immutable_generations_and_point_in_time_reads(tmp_path):
    store = CalendarStore(tmp_path / "calendar.sqlite3")
    first = snapshot(raw_sha256=digest(RAW))
    store.save(first, RAW)
    assert not store.observations(NOW - timedelta(seconds=1))
    second = snapshot(raw_sha256=digest(RAW), collected_at=NOW + timedelta(hours=1))
    store.save(second, RAW)
    assert store.latest_by_week(NOW)[first.week] == first
    assert store.latest_by_week(NOW + timedelta(hours=1))[first.week] == second
    with store.connect() as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM calendar_snapshots")


def test_raw_and_manifest_corruption_rejected(tmp_path):
    store = CalendarStore(tmp_path / "calendar.sqlite3")
    with pytest.raises(ValueError, match="hash"):
        store.save(snapshot(raw_sha256=digest(RAW)), b"wrong")
    store.save(snapshot(raw_sha256=digest(RAW)), RAW)
    with store.connect() as db:
        db.execute("DROP TRIGGER snapshot_no_update")
        db.execute("UPDATE calendar_snapshots SET raw=?", (b"corrupt",))
    with pytest.raises(ValueError, match="integrity"):
        store.observations(NOW)


def test_concurrent_writers_and_reservations_are_persistent(tmp_path):
    store = CalendarStore(tmp_path / "calendar.sqlite3")
    snap = snapshot(raw_sha256=digest(RAW))
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(set(pool.map(lambda _: store.save(snap, RAW), range(12)))) == 1
        reservations = list(
            pool.map(lambda _: store.reserve_request(NOW, 300, "CURRENT"), range(8))
        )
    assert sum(reservations) == 1
    restarted = CalendarStore(store.path)
    assert not restarted.reserve_request(NOW + timedelta(seconds=299), 300, "HISTORY")
    assert restarted.health("CURRENT", NOW).status == "IN_PROGRESS"


def test_failures_cooldowns_and_as_of_health_do_not_resurrect_success(tmp_path):
    store = CalendarStore(tmp_path / "calendar.sqlite3")
    store.reserve_request(NOW, 300, "CURRENT")
    store.finish_request(NOW + timedelta(seconds=1), "CURRENT", success=True, reason="COLLECTED")
    store.finish_request(
        NOW + timedelta(seconds=2), "CURRENT", success=False, reason="HTTP_429", cooldown=1000
    )
    assert store.health("CURRENT", NOW + timedelta(seconds=1)).status == "OK"
    assert store.health("CURRENT", NOW + timedelta(seconds=2)).failures == 1
    assert not store.reserve_request(NOW + timedelta(seconds=999), 300, "CURRENT")


def test_missing_week_planning_uses_local_dates_and_boundary_buffer():
    weeks = required_weeks(
        datetime(2026, 9, 28, tzinfo=UTC), datetime(2026, 10, 7, tzinfo=UTC), "America/New_York"
    )
    assert weeks == (date(2026, 9, 20), date(2026, 9, 27), date(2026, 10, 4))
    with pytest.raises(ValueError):
        required_weeks(NOW, NOW, "UTC")


def test_legacy_import_never_backdates_discovery(tmp_path):
    raw = json.dumps(
        {
            "period_start": "2026-09-27",
            "period_end": "2026-10-03",
            "events": [],
            "scraped_at": "2026-09-29T12:00:00Z",
            "feed_url": "https://www.forexfactory.com/calendar?week=sep27.2026",
        }
    ).encode()
    snap = import_legacy_archive(raw, collected_at=NOW, timezone="America/New_York")
    store = CalendarStore(tmp_path / "calendar.sqlite3")
    store.save(snap, raw)
    assert snap.kind == "IMPORTED_RETROSPECTIVE_NOT_VINTAGE" and not snap.coverage_verified
    assert not store.observations(NOW - timedelta(seconds=1))
