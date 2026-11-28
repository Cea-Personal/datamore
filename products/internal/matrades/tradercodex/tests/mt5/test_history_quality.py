from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pytest
from pydantic import ValidationError

from codex_trading.models import Symbol
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.schemas import Availability, Completeness, Timeframe
from codex_trading.mt5.sessions import SessionWindow

from .fake import rates


@pytest.mark.parametrize("timeframe", list(Timeframe))
@pytest.mark.parametrize("symbol", list(Symbol))
def test_timeframes_and_sdk_utc_arguments(adapter, fake, now, timeframe, symbol):
    start = now - timeframe.duration * 2
    fake.rate_rows = rates(start, 2, timeframe.duration)
    batch = adapter.history(symbol, timeframe, start, now)
    assert len(batch.candles) == 2
    assert batch.candles[0].time.tzinfo is UTC
    assert batch.candles[0].tick_volume == 20
    assert batch.candles[0].real_volume == 0
    assert batch.completeness == Completeness.UNKNOWN
    args = next(args for op, args, _ in fake.calls if op == "copy_rates_range")
    assert args == (
        batch.mapping.broker_symbol,
        timeframe.sdk_value,
        start,
        now - timedelta(microseconds=1),
    )
    assert batch.mapping.symbol == symbol


def test_verified_complete_history(scheduled_adapter, fake, now):
    start = now - timedelta(minutes=5)
    fake.rate_rows = rates(start, 5)
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    assert batch.completeness == Completeness.COMPLETE
    assert not batch.missing_opens


@pytest.mark.parametrize("removed", [0, 2, 4])
def test_leading_interior_trailing_missing(scheduled_adapter, fake, now, removed):
    start = now - timedelta(minutes=5)
    fake.rate_rows = rates(start, 5)
    del fake.rate_rows[removed]
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    assert batch.completeness == Completeness.INCOMPLETE
    assert batch.missing_opens == (start + timedelta(minutes=removed),)
    assert "missing_candles" in batch.issues


@pytest.mark.parametrize(
    "corruption",
    ["duplicate", "reverse", "ohlc", "nan", "negative_volume", "outside", "grid", "missing_field"],
)
def test_corrupt_candles_rejected(adapter, fake, now, corruption):
    start = now - timedelta(minutes=3)
    fake.rate_rows = rates(start, 3)
    match corruption:
        case "duplicate":
            fake.rate_rows[1] = dict(fake.rate_rows[0])
        case "reverse":
            fake.rate_rows.reverse()
        case "ohlc":
            fake.rate_rows[0]["high"] = 1.0
        case "nan":
            fake.rate_rows[0]["open"] = float("nan")
        case "negative_volume":
            fake.rate_rows[0]["tick_volume"] = -1
        case "outside":
            fake.rate_rows[0]["time"] -= 60
        case "grid":
            fake.rate_rows[0]["time"] += 1
        case "missing_field":
            del fake.rate_rows[0]["time"]
    with pytest.raises(MT5Error) as failure:
        adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    assert failure.value.kind == ErrorKind.DATA_QUALITY


def test_numpy_sdk_rates_supported(adapter, fake, now):
    start = now - timedelta(minutes=1)
    row = rates(start, 1)[0]
    fake.rate_rows = np.array(
        [tuple(row.values())],
        dtype=[
            (key, "i8" if key in {"time", "tick_volume", "real_volume", "spread"} else "f8")
            for key in row
        ],
    )
    assert len(adapter.history(Symbol.EURUSD, Timeframe.M1, start, now).candles) == 1


def test_incomplete_candle_excluded(adapter, fake, now):
    end = now - timedelta(seconds=30)
    start = now - timedelta(minutes=2)
    fake.rate_rows = rates(start, 2)
    batch = adapter.history(Symbol.EURUSD, Timeframe.M1, start, end)
    assert len(batch.candles) == 1
    assert batch.excluded_incomplete == 1
    assert batch.completeness == Completeness.INCOMPLETE
    assert "incomplete_candles_excluded" in batch.issues


def test_weekend_is_not_missing(scheduled_adapter, fake, now):
    start = datetime(2026, 1, 3, tzinfo=UTC)
    end = start + timedelta(hours=1)
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, end)
    assert batch.completeness == Completeness.COMPLETE
    assert batch.candles == ()
    fake.rate_rows = rates(start, 1)
    with pytest.raises(MT5Error):
        scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, end)


def test_empty_response_does_not_claim_open_market_coverage(scheduled_adapter, now):
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, now - timedelta(minutes=2), now)
    assert batch.completeness == Completeness.INCOMPLETE
    assert len(batch.missing_opens) == 2


def test_failed_history_is_not_empty_history(adapter, fake, now):
    fake.failures["copy_rates_range"].append(-4)
    with pytest.raises(MT5Error) as failure:
        adapter.history(Symbol.EURUSD, Timeframe.M1, now - timedelta(minutes=1), now)
    assert failure.value.kind == ErrorKind.NO_HISTORY


def test_aware_inputs_normalize_and_naive_inputs_rejected(adapter, fake, now):
    start = now - timedelta(minutes=1)
    fake.rate_rows = rates(start, 1)
    local = timezone(timedelta(hours=2))
    assert (
        adapter.history(
            Symbol.EURUSD, Timeframe.M1, start.astimezone(local), now.astimezone(local)
        ).requested_start
        == start
    )
    with pytest.raises(ValueError):
        adapter.history(Symbol.EURUSD, Timeframe.M1, start.replace(tzinfo=None), now)


def test_future_and_excessive_history_rejected_before_download(adapter, fake, now):
    for end in (now + timedelta(seconds=1), now):
        start = now if end > now else now - timedelta(days=100)
        with pytest.raises(MT5Error) as failure:
            adapter.history(Symbol.EURUSD, Timeframe.M1, start, end)
        assert failure.value.kind == ErrorKind.CONFIGURATION
    assert not any(op == "copy_rates_range" for op, _, _ in fake.calls)


def test_tick_data_and_sdk_all_constant(adapter, fake, now):
    fake.tick_rows = [
        dict(
            fake.tick,
            time=int((now - timedelta(seconds=1)).timestamp()),
            time_msc=int(now.timestamp() * 1000) - 750,
            volume_real=None,
        )
    ]
    result = adapter.ticks(Symbol.EURUSD, now - timedelta(seconds=2), now)
    assert result[0].time == now - timedelta(milliseconds=750)
    assert result[0].volume_real is None
    assert next(args[-1] for op, args, _ in fake.calls if op == "copy_ticks_range") == -1


@pytest.mark.parametrize("corruption", ["outside", "future", "reverse", "crossed", "clock"])
def test_invalid_ticks_rejected(adapter, fake, now, corruption):
    tick = dict(
        fake.tick, time=int(now.timestamp()) - 1, time_msc=int(now.timestamp() * 1000) - 1000
    )
    fake.tick_rows = [tick]
    match corruption:
        case "outside":
            tick.update(time=int(now.timestamp()) - 5, time_msc=int(now.timestamp() * 1000) - 5000)
        case "future":
            tick.update(time=int(now.timestamp()) + 1, time_msc=int(now.timestamp() * 1000) + 1000)
        case "reverse":
            fake.tick_rows.append(
                dict(tick, time=tick["time"] - 1, time_msc=tick["time_msc"] - 1000)
            )
        case "crossed":
            tick["ask"] = 1.0
        case "clock":
            tick["time_msc"] += 2000
    with pytest.raises(MT5Error) as failure:
        adapter.ticks(Symbol.EURUSD, now - timedelta(seconds=3), now)
    assert failure.value.kind == ErrorKind.DATA_QUALITY


def test_tick_request_bounds(adapter, fake, now, mt5_settings):
    with pytest.raises(MT5Error):
        adapter.ticks(Symbol.EURUSD, now - timedelta(days=2), now)
    with pytest.raises(MT5Error):
        adapter.ticks(Symbol.EURUSD, now - timedelta(seconds=2, microseconds=1), now)
    object.__setattr__(adapter._policy, "max_ticks_per_request", 1)
    fake.tick_rows = [fake.tick, fake.tick]
    with pytest.raises(MT5Error):
        adapter.ticks(Symbol.EURUSD, now - timedelta(seconds=1), now)


def test_schedule_timezone_holiday_expiration_and_binding(schedule, scheduled_adapter, now):
    # Synthetic local market opens at 14:00 Kigali = 12:00 UTC.
    local = schedule.model_copy(
        update={
            "timezone": "Africa/Kigali",
            "windows": (SessionWindow(weekday=0, start_second=14 * 3600, end_second=15 * 3600),),
        }
    )
    assert local.availability(now) == Availability.OPEN
    assert local.availability(now - timedelta(seconds=1)) == Availability.CLOSED
    assert (
        local.model_copy(update={"overrides": {"2026-01-05": ()}}).availability(now)
        == Availability.CLOSED
    )
    assert schedule.availability(schedule.valid_until) == Availability.UNKNOWN
    scheduled_adapter._schedules.schedules[Symbol.EURUSD] = schedule.model_copy(
        update={"broker_symbol": "WRONG"}
    )
    with pytest.raises(MT5Error) as failure:
        scheduled_adapter.session(Symbol.EURUSD)
    assert failure.value.kind == ErrorKind.CONFIGURATION


def test_dst_schedule_and_daily_interval_overlap(schedule):
    local = schedule.model_copy(
        update={
            "timezone": "America/New_York",
            "valid_from": datetime(2026, 3, 1, tzinfo=UTC),
            "valid_until": datetime(2026, 4, 1, tzinfo=UTC),
            "windows": (SessionWindow(weekday=0, start_second=9 * 3600, end_second=10 * 3600),),
        }
    )
    assert local.availability(datetime(2026, 3, 2, 14, tzinfo=UTC)) == Availability.OPEN
    assert local.availability(datetime(2026, 3, 9, 13, tzinfo=UTC)) == Availability.OPEN
    assert (
        local.interval_availability(
            datetime(2026, 3, 9, tzinfo=UTC), datetime(2026, 3, 10, tzinfo=UTC)
        )
        == Availability.OPEN
    )
    with pytest.raises(ValidationError):
        SessionWindow(weekday=0, start_second=23 * 3600, end_second=3600)
