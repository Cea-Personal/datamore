"""Broker-verified schedules only. Python MT5 has no SymbolInfoSessionTrade binding."""

from datetime import date, datetime, time, timedelta
from typing import Self
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator

from codex_trading.models import Digest, Model, Symbol, Text, UtcTime, as_utc
from codex_trading.mt5.schemas import Availability, SessionStatus


class SessionWindow(Model):
    weekday: int = Field(ge=0, le=6)
    start_second: int = Field(ge=0, lt=86400)
    end_second: int = Field(gt=0, le=86400)

    @model_validator(mode="after")
    def increasing(self) -> Self:
        if self.start_second >= self.end_second:
            raise ValueError("split overnight sessions into separate weekday windows")
        return self


class VerifiedSchedule(Model):
    broker_symbol: Text
    server_ref: Digest
    timezone: Text
    reference: Text
    valid_from: UtcTime
    valid_until: UtcTime
    windows: tuple[SessionWindow, ...]
    # ISO local dates: explicit closure or replacement windows for that day.
    overrides: dict[str, tuple[SessionWindow, ...] | None] = Field(default_factory=dict)
    # None means unverified, an empty tuple means confirmed closed. Never substitute
    # trading hours for quoting hours: candles may exist when orders are prohibited.
    quote_windows: tuple[SessionWindow, ...] | None = None
    quote_overrides: dict[str, tuple[SessionWindow, ...] | None] = Field(default_factory=dict)

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @model_validator(mode="after")
    def valid_period_and_overrides(self) -> Self:
        if self.valid_until <= self.valid_from:
            raise ValueError("increasing schedule validity required")
        for windows in (self.windows, self.quote_windows):
            self._validate_windows(windows)
        for overrides in (self.overrides, self.quote_overrides):
            for day, windows in overrides.items():
                parsed = date.fromisoformat(day)
                if day != parsed.isoformat():
                    raise ValueError("ISO session override date required")
                self._validate_windows(windows)
                if windows and any(window.weekday != parsed.weekday() for window in windows):
                    raise ValueError("override weekday must match its date")
        return self

    @staticmethod
    def _validate_windows(windows: tuple[SessionWindow, ...] | None) -> None:
        for day in range(7):
            ordered = sorted(
                (window for window in windows or () if window.weekday == day),
                key=lambda window: window.start_second,
            )
            if any(
                a.end_second > b.start_second for a, b in zip(ordered, ordered[1:], strict=False)
            ):
                raise ValueError("overlapping session windows")

    def _windows(self, day: date, quoting: bool) -> tuple[SessionWindow, ...] | None:
        overrides = self.quote_overrides if quoting else self.overrides
        return overrides.get(day.isoformat(), self.quote_windows if quoting else self.windows)

    def availability(self, stamp: datetime) -> Availability:
        stamp = as_utc(stamp)
        if not self.valid_from <= stamp < self.valid_until:
            return Availability.UNKNOWN
        local = stamp.astimezone(ZoneInfo(self.timezone))
        windows = self._windows(local.date(), False)
        if windows is None:
            return Availability.UNKNOWN
        seconds = local.hour * 3600 + local.minute * 60 + local.second
        return (
            Availability.OPEN
            if any(
                window.weekday == local.weekday()
                and window.start_second <= seconds < window.end_second
                for window in windows
            )
            else Availability.CLOSED
        )

    def interval_availability(self, start: datetime, end: datetime) -> Availability:
        return self._interval_availability(start, end, quoting=False)

    def quote_interval_availability(self, start: datetime, end: datetime) -> Availability:
        return self._interval_availability(start, end, quoting=True)

    def _interval_availability(
        self, start: datetime, end: datetime, *, quoting: bool
    ) -> Availability:
        start, end = as_utc(start), as_utc(end)
        if not self.valid_from <= start < end <= self.valid_until:
            return Availability.UNKNOWN
        zone = ZoneInfo(self.timezone)
        day = start.astimezone(zone).date()
        last = end.astimezone(zone).date()
        opened = False
        while day <= last:
            midnight = datetime.combine(day, time(), tzinfo=zone)
            next_midnight = datetime.combine(day + timedelta(days=1), time(), tzinfo=zone)
            if (
                midnight.astimezone(start.tzinfo) >= end
                or next_midnight.astimezone(start.tzinfo) <= start
            ):
                day += timedelta(days=1)
                continue
            windows = self._windows(day, quoting)
            if windows is None:
                return Availability.UNKNOWN
            for window in windows:
                if window.weekday != day.weekday():
                    continue
                opening = (midnight + timedelta(seconds=window.start_second)).astimezone(
                    start.tzinfo
                )
                closing = (midnight + timedelta(seconds=window.end_second)).astimezone(start.tzinfo)
                if opening < end and closing > start:
                    opened = True
            day += timedelta(days=1)
        return Availability.OPEN if opened else Availability.CLOSED


class ScheduleFile(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    schedules: dict[Symbol, VerifiedSchedule] = Field(default_factory=dict)


def session_status(
    symbol: Symbol,
    now: datetime,
    schedule: VerifiedSchedule | None,
    trade_mode: int,
) -> SessionStatus:
    availability = schedule.availability(now) if schedule else Availability.UNKNOWN
    reason = "verified_schedule" if schedule else "schedule_unavailable"
    if trade_mode == 0:
        availability, reason = Availability.CLOSED, "symbol_trading_disabled"
    return SessionStatus(
        symbol=symbol,
        observed_at=now,
        availability=availability,
        schedule_reference=schedule.reference if schedule else None,
        reason=reason,
    )
