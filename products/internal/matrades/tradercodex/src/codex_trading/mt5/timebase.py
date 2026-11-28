"""Explicit broker wall-clock encoding; UTC remains the default native contract."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from codex_trading.models import as_utc
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.quality import epoch


@dataclass(frozen=True)
class BrokerTimeBasis:
    timezone: str = "UTC"

    def decode(self, encoded: datetime) -> datetime:
        encoded = as_utc(encoded)
        if self.timezone == "UTC":
            return encoded
        wall = encoded.replace(tzinfo=None)
        zone = ZoneInfo(self.timezone)
        candidates = {
            local.astimezone(UTC)
            for fold in (0, 1)
            if (local := wall.replace(tzinfo=zone, fold=fold))
            .astimezone(UTC)
            .astimezone(zone)
            .replace(tzinfo=None)
            == wall
        }
        if len(candidates) != 1:
            # Never guess a DST fold or invent a timestamp in a skipped hour.
            raise MT5Error(ErrorKind.DATA_QUALITY)
        return candidates.pop()

    def epoch(self, value: object, milliseconds: bool = False) -> datetime:
        return self.decode(epoch(value, milliseconds))

    def encode(self, utc: datetime) -> datetime:
        utc = as_utc(utc)
        if self.timezone == "UTC":
            return utc
        encoded = utc.astimezone(ZoneInfo(self.timezone)).replace(tzinfo=UTC)
        if self.decode(encoded) != utc:
            raise MT5Error(ErrorKind.DATA_QUALITY)
        return encoded

    def interval(self, start: datetime, end: datetime) -> tuple[datetime, datetime]:
        start, end = as_utc(start), as_utc(end)
        if start >= end:
            raise MT5Error(ErrorKind.CONFIGURATION)
        left, right = self.encode(start), self.encode(end)
        if left >= right:
            raise MT5Error(ErrorKind.CONFIGURATION)
        return left, right

    def advance(
        self, utc: datetime, duration: timedelta, *, grid: timedelta | None = None
    ) -> datetime:
        """Advance on the source candle grid, including 23/25-hour broker days."""
        # Known UTC grid instants need no ambiguous wall-time decoding. Sub-hour
        # and hourly grids traverse both folds and skip the nonexistent hour.
        if timedelta(0) < (grid or abs(duration)) <= timedelta(hours=1):
            return as_utc(utc) + duration
        return self.decode(self.encode(utc) + duration)

    def floor(self, utc: datetime, anchor: datetime, duration: timedelta) -> datetime:
        """Last source-grid boundary at or before utc, across seasonal offsets."""
        if duration <= timedelta(0):
            raise MT5Error(ErrorKind.CONFIGURATION)
        if duration <= timedelta(hours=1):
            zone = ZoneInfo(self.timezone)
            wall = as_utc(utc).astimezone(zone).replace(tzinfo=None)
            origin = as_utc(anchor).astimezone(zone).replace(tzinfo=None)
            return as_utc(utc) - (wall - origin) % duration
        # Both inputs already identify UTC instants. Projection into a wall clock
        # need not reject a fold; only decoding an ambiguous *source row* must.
        zone = ZoneInfo(self.timezone)
        encoded = as_utc(utc).astimezone(zone).replace(tzinfo=UTC)
        origin = as_utc(anchor).astimezone(zone).replace(tzinfo=UTC)
        boundary = self.decode(origin + ((encoded - origin) // duration) * duration)
        if boundary > as_utc(utc):
            raise MT5Error(ErrorKind.DATA_QUALITY)
        return boundary
