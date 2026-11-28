from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from codex_trading.mt5.quality import candle_quality
from codex_trading.mt5.schemas import Availability, Completeness, Timeframe
from codex_trading.mt5.sessions import VerifiedSchedule
from tests.mt5.fake import rates


def sessions(**changes):
    return VerifiedSchedule.model_validate(
        {
            "broker_symbol": "EURUSD",
            "server_ref": "a" * 64,
            "timezone": "Europe/Helsinki",
            "reference": "SYNTHETIC_SEPARATE_QUOTE_TRADE_WINDOWS",
            "valid_from": "2026-10-19T00:00:00Z",
            "valid_until": "2026-11-03T00:00:00Z",
            "windows": [
                {"weekday": day, "start_second": 300, "end_second": 86400} for day in range(5)
            ],
            "quote_windows": [
                {"weekday": day, "start_second": 0, "end_second": 86400} for day in range(5)
            ],
            **changes,
        }
    )


def test_valid_quote_candles_during_prohibited_entry_minutes():
    schedule = sessions()
    start = datetime(2026, 10, 19, 21, tzinfo=UTC)  # Tuesday midnight broker time.
    end = start + timedelta(minutes=5)
    assert schedule.availability(start) == Availability.CLOSED
    assert schedule.availability(end - timedelta(microseconds=1)) == Availability.CLOSED
    assert schedule.availability(end) == Availability.OPEN
    result = candle_quality(rates(start, 5), Timeframe.M1, start, end, end, schedule, start, 10)
    assert result[1] == Completeness.COMPLETE
    assert len(result[0]) == 5


def test_trade_schedule_cannot_certify_unverified_quote_coverage():
    schedule = sessions(quote_windows=None)
    start = datetime(2026, 10, 20, 12, tzinfo=UTC)
    assert schedule.availability(start) == Availability.OPEN
    assert (
        schedule.quote_interval_availability(start, start + timedelta(minutes=1))
        == Availability.UNKNOWN
    )
    result = candle_quality(
        rates(start, 1),
        Timeframe.M1,
        start,
        start + timedelta(minutes=1),
        start + timedelta(minutes=1),
        schedule,
        start,
        10,
    )
    assert result[1] == Completeness.UNKNOWN


def test_explicit_closure_and_unknown_are_distinct():
    schedule = sessions(quote_overrides={"2026-10-20": None}, overrides={"2026-10-20": []})
    at = datetime(2026, 10, 20, 12, tzinfo=UTC)
    assert schedule.availability(at) == Availability.CLOSED
    assert (
        schedule.quote_interval_availability(at, at + timedelta(minutes=1)) == Availability.UNKNOWN
    )
    assert schedule.quote_interval_availability(at - timedelta(days=1), at) == Availability.UNKNOWN


@pytest.mark.parametrize(
    "windows",
    [
        [
            {"weekday": 1, "start_second": 0, "end_second": 400},
            {"weekday": 1, "start_second": 300, "end_second": 500},
        ],
        [
            {"weekday": 1, "start_second": 0, "end_second": 400},
            {"weekday": 1, "start_second": 0, "end_second": 400},
        ],
    ],
)
def test_overlapping_windows_rejected(windows):
    with pytest.raises(ValidationError):
        sessions(windows=windows)


def test_override_weekday_must_match_date():
    with pytest.raises(ValidationError):
        sessions(overrides={"2026-10-20": [{"weekday": 0, "start_second": 0, "end_second": 86400}]})


def test_expired_schedule_and_unknown_date_fail_closed():
    schedule = sessions(overrides={"2026-10-25": None})
    assert schedule.availability(datetime(2026, 10, 25, 12, tzinfo=UTC)) == Availability.UNKNOWN
    assert schedule.availability(schedule.valid_until) == Availability.UNKNOWN


def test_model_uses_distinct_calendar_for_btc_maintenance():
    schedule = sessions(
        windows=[
            {"weekday": 5, "start_second": 7200, "end_second": 86400},
            {"weekday": 6, "start_second": 300, "end_second": 12600},
            {"weekday": 6, "start_second": 14400, "end_second": 86400},
        ],
        quote_windows=[
            {"weekday": 6, "start_second": 0, "end_second": 12600},
            {"weekday": 6, "start_second": 14400, "end_second": 86400},
        ],
    )
    for hour, minute, expected in [(1, 59, False), (2, 0, True)]:
        stamp = datetime(2026, 10, 24, hour, minute, tzinfo=schedule_zone(schedule)).astimezone(UTC)
        assert (schedule.availability(stamp) == Availability.OPEN) == expected
    for hour, minute, expected in [(3, 29, True), (3, 30, False), (3, 59, False), (4, 0, True)]:
        stamp = datetime(2026, 11, 1, hour, minute, tzinfo=schedule_zone(schedule)).astimezone(UTC)
        assert (schedule.availability(stamp) == Availability.OPEN) == expected


def schedule_zone(schedule):
    from zoneinfo import ZoneInfo

    return ZoneInfo(schedule.timezone)
