import hashlib
import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pandas as pd
from pydantic import ValidationError

from codex_trading.models import as_utc
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.schemas import (
    Availability,
    Candle,
    Completeness,
    Timeframe,
    require_interval,
)
from codex_trading.mt5.sessions import VerifiedSchedule

if TYPE_CHECKING:
    from codex_trading.mt5.timebase import BrokerTimeBasis


def epoch(value: Any, milliseconds: bool = False) -> datetime:
    try:
        numeric = int(value)
        if numeric <= 0 or float(value) != numeric:
            raise ValueError("invalid epoch")
        return datetime.fromtimestamp(numeric / (1000 if milliseconds else 1), UTC)
    except (ValueError, TypeError, OverflowError, OSError):
        raise MT5Error(ErrorKind.DATA_QUALITY) from None


def record(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if hasattr(value, "_asdict"):
        return dict(value._asdict())
    raise MT5Error(ErrorKind.DATA_QUALITY)


def records(value: Any) -> list[dict[str, Any]]:
    try:
        if hasattr(value, "dtype"):
            return [
                {str(key): field for key, field in row.items()}
                for row in pd.DataFrame(value).to_dict("records")
            ]
        return [record(item) for item in value]
    except (TypeError, ValueError):
        raise MT5Error(ErrorKind.DATA_QUALITY) from None


def raw_digest(rows: list[dict[str, Any]]) -> str:
    # Canonical SDK field/value representation, recorded in the history catalog.
    return hashlib.sha256(
        json.dumps(
            rows,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def candle_quality(
    rows: list[dict[str, Any]],
    timeframe: Timeframe,
    start: datetime,
    end: datetime,
    now: datetime,
    schedule: VerifiedSchedule | None,
    anchor: datetime | None,
    max_bars: int,
    time_basis: "BrokerTimeBasis | None" = None,
) -> tuple[tuple[Candle, ...], Completeness, tuple[datetime, ...], int, tuple[str, ...]]:
    if time_basis is None:
        from codex_trading.mt5.timebase import BrokerTimeBasis

        time_basis = BrokerTimeBasis()
    start, end, now = as_utc(start), as_utc(end), as_utc(now)
    require_interval(start, end)
    if len(rows) > max_bars or end - start > timeframe.duration * max_bars:
        raise MT5Error(ErrorKind.CONFIGURATION)
    candles: list[Candle] = []
    seen: set[datetime] = set()
    excluded = 0
    previous: datetime | None = None
    for row in rows:
        stamp = epoch(row["time"])
        if stamp in seen or (previous is not None and stamp < previous):
            raise MT5Error(ErrorKind.DATA_QUALITY)
        seen.add(stamp)
        previous = stamp
        if not start <= stamp < end or stamp > now:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        if stamp.second or stamp.microsecond:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        if (
            anchor is not None
            and (time_basis.encode(stamp) - time_basis.encode(anchor)) % timeframe.duration
        ):
            raise MT5Error(ErrorKind.DATA_QUALITY)
        try:
            candle = Candle(
                time=stamp,
                open=row["open"],
                high=row["high"],
                low=row["low"],
                close=row["close"],
                tick_volume=row["tick_volume"],
                real_volume=row.get("real_volume"),
                spread_points=row["spread"],
                closed_at=time_basis.advance(stamp, timeframe.duration)
                if time_basis.timezone != "UTC"
                else None,
            )
        except (ValidationError, KeyError):
            raise MT5Error(ErrorKind.DATA_QUALITY) from None
        close_at = time_basis.advance(stamp, timeframe.duration)
        if close_at > now or close_at > end:
            excluded += 1
        else:
            candles.append(candle)
    duration = timeframe.duration
    # Without a verified anchor, infer only interior gaps, never claim complete edges.
    grid_anchor = anchor or (candles[0].time if candles else start)
    cursor = time_basis.floor(start, grid_anchor, duration)
    if cursor < start:
        cursor = time_basis.advance(cursor, duration)
    actual = {item.time for item in candles}
    missing: list[datetime] = []
    unknown = anchor is None or schedule is None
    while (next_cursor := time_basis.advance(cursor, duration)) <= min(end, now):
        available = (
            schedule.quote_interval_availability(cursor, next_cursor)
            if schedule
            else (Availability.UNKNOWN)
        )
        if available == Availability.UNKNOWN:
            unknown = True
        if available != Availability.CLOSED and cursor not in actual:
            missing.append(cursor)
        if available == Availability.CLOSED and cursor in actual:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        cursor = next_cursor
    # Unknown schedule gaps are potential gaps, not asserted missing market candles.
    issues = ["session_or_grid_unverified"] if unknown else []
    if missing:
        issues.append("potential_missing_candles" if unknown else "missing_candles")
    if excluded:
        issues.append("incomplete_candles_excluded")
    completeness = (
        Completeness.INCOMPLETE
        if missing or excluded
        else (Completeness.UNKNOWN if unknown else Completeness.COMPLETE)
    )
    return tuple(candles), completeness, tuple(missing), excluded, tuple(issues)
