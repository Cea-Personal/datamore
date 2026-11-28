from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from codex_trading.calendar.models import (
    CalendarConfig,
    CalendarEvent,
    CalendarSnapshot,
    ObservationKind,
    Precision,
    public_url,
)


def event(**changes):
    return CalendarEvent.model_validate(
        {
            "name": "SYNTHETIC_TEST_ONLY",
            "currency": "USD",
            "impact": "HIGH",
            "scheduled_at": "2026-10-07T12:30:00Z",
            "source_calendar_date": "2026-10-07",
            **changes,
        }
    )


def snapshot(**changes):
    return CalendarSnapshot.model_validate(
        {
            "week": "2026-10-04",
            "calendar_timezone": "America/New_York",
            "collected_at": "2026-10-05T12:00:00Z",
            "source_url": "https://www.forexfactory.com/calendar",
            "raw_sha256": "a" * 64,
            "kind": ObservationKind.CURRENT,
            "events": [event().model_dump(mode="json")],
            **changes,
        }
    )


def test_utc_and_stable_identity_preserve_release_values():
    first = event(forecast="SYNTHETIC_FORECAST", actual="SYNTHETIC_ACTUAL")
    later = event(scheduled_at="2026-10-07T15:00:00+02:00")
    assert first.event_id == later.event_id
    assert later.scheduled_at.tzinfo is UTC
    assert first.forecast == "SYNTHETIC_FORECAST" and first.actual == "SYNTHETIC_ACTUAL"
    assert event(source_id="id").event_id == event(source_id="id", name="changed").event_id


@pytest.mark.parametrize(
    "change",
    [
        {"scheduled_at": "2026-10-07T12:30:00"},
        {"time_precision": Precision.DAY},
        {"time_precision": Precision.UNKNOWN, "scheduled_until": "2026-10-07T12:00:00Z"},
    ],
)
def test_unknown_and_naive_times_fail_closed(change):
    with pytest.raises(ValidationError):
        event(**change)


def test_snapshot_coverage_and_receipt_time_are_distinct():
    snap = snapshot()
    assert snap.start == datetime(2026, 10, 4, 4, tzinfo=UTC)
    assert snap.end == datetime(2026, 10, 11, 4, tzinfo=UTC)
    assert not snap.coverage_verified
    assert snap.collected_at > snap.start
    assert snapshot(week="2026-11-01", events=[], kind=ObservationKind.HISTORICAL).end.hour == 5


@pytest.mark.parametrize(
    "change",
    [
        {"week": date(2026, 10, 5)},
        {"coverage_verified": True},
        {"events": [event().model_dump(mode="json")] * 2},
        {"original_collected_at": "2026-10-06T12:00:00Z"},
    ],
)
def test_inconsistent_snapshot_rejected(change):
    with pytest.raises(ValidationError):
        snapshot(**change)


@pytest.mark.parametrize(
    "url",
    [
        "http://www.forexfactory.com/calendar",
        "https://127.0.0.1/calendar",
        "https://user:secret@www.forexfactory.com/calendar",
        "https://www.forexfactory.com/?token=x",
        "https://www.forexfactory.com/calendar?week=oct4.2026&token=x",
    ],
)
def test_endpoints_cannot_carry_credentials_or_arbitrary_targets(url):
    with pytest.raises(ValueError):
        public_url(url)


def test_collection_and_verified_coverage_disabled_by_default():
    config = CalendarConfig()
    assert not config.enabled and not config.verified_unfiltered_source
    with pytest.raises(ValidationError):
        CalendarConfig(verified_unfiltered_source=True)
