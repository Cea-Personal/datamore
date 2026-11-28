"""Calendar observations distinguish schedule time, collection time and coverage."""

import hashlib
import json
import re
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from codex_trading.models import Digest, Model, Text, UtcTime

CURRENT_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
PUBLIC_URL = "https://www.forexfactory.com/calendar"
ALLOWED_HOSTS = {"nfs.faireconomy.media", "www.forexfactory.com"}


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def week_start(day: date) -> date:
    return day - timedelta(days=(day.weekday() + 1) % 7)


def calendar_zone(value: str) -> ZoneInfo:
    try:
        return ZoneInfo(value)
    except ZoneInfoNotFoundError:
        raise ValueError("calendar timezone is unavailable") from None


def public_url(value: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or url.hostname not in ALLOWED_HOSTS
        or url.username
        or url.password
        or url.fragment
        or url.port not in {None, 443}
        or (
            value != CURRENT_URL
            and not (
                url.hostname == "www.forexfactory.com"
                and url.path == "/calendar"
                and (not url.query or re.fullmatch(r"week=[a-z]{3}\d{1,2}\.\d{4}", url.query))
            )
        )
    ):
        raise ValueError("only public Forex Factory calendar endpoints are permitted")
    return value


class Precision(StrEnum):
    EXACT = "EXACT"
    DAY = "DAY"
    UNKNOWN = "UNKNOWN"


class ObservationKind(StrEnum):
    CURRENT = "CURRENT"
    HISTORICAL = "RETROSPECTIVE_SCHEDULE_NOT_VINTAGE"
    IMPORTED = "IMPORTED_RETROSPECTIVE_NOT_VINTAGE"


class CalendarEvent(Model):
    name: Text
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    impact: Literal["HIGH", "MEDIUM", "LOW", "NON_ECONOMIC", "HOLIDAY", "UNKNOWN"]
    scheduled_at: UtcTime
    time_precision: Precision = Precision.EXACT
    scheduled_until: UtcTime | None = None
    source_id: Text | None = None
    source_time_label: Text | None = None
    source_calendar_date: date
    actual: Text | None = None
    forecast: Text | None = None
    previous: Text | None = None
    revised_previous: Text | None = None
    original_previous: Text | None = None

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if self.time_precision != Precision.EXACT and self.scheduled_until is None:
            raise ValueError("uncertain events require a bounded interval")
        if self.scheduled_until is not None and self.scheduled_until <= self.scheduled_at:
            raise ValueError("invalid event interval")
        return self

    @property
    def event_id(self) -> str:
        # Provider IDs survive reschedules. Without one, matching across calendar dates
        # cannot be established; each full-week observation replaces that week's view.
        key = self.source_id or json.dumps(
            [self.currency, self.name.casefold(), self.source_calendar_date.isoformat()]
        )
        return digest(("FOREX_FACTORY:" + key).encode())


class CalendarSnapshot(Model):
    schema_version: Literal[1] = 1
    provider: Literal["FOREX_FACTORY"] = "FOREX_FACTORY"
    week: date
    calendar_timezone: Text
    collected_at: UtcTime
    original_collected_at: UtcTime | None = None
    source_url: str
    raw_sha256: Digest
    kind: ObservationKind
    coverage_verified: bool = False
    covered_currencies: tuple[Literal["USD", "EUR", "ALL"], ...] = ()
    events: tuple[CalendarEvent, ...]

    @field_validator("source_url")
    @classmethod
    def endpoint(cls, value: str) -> str:
        return public_url(value)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        calendar_zone(self.calendar_timezone)
        if self.week != week_start(self.week):
            raise ValueError("calendar coverage starts on Sunday")
        if self.kind == ObservationKind.CURRENT and not self.events:
            raise ValueError("an empty current feed cannot establish coverage")
        if self.original_collected_at and self.original_collected_at > self.collected_at:
            raise ValueError("import availability cannot precede original collection")
        if len({e.event_id for e in self.events}) != len(self.events):
            raise ValueError("duplicate or ambiguous event identities")
        if any(
            not self.start <= event.scheduled_at < self.end
            or (event.scheduled_until is not None and event.scheduled_until > self.end)
            for event in self.events
        ):
            raise ValueError("event lies outside declared local week")
        if self.coverage_verified and not self.covered_currencies:
            raise ValueError("verified coverage requires explicit currency scope")
        return self

    @property
    def start(self) -> datetime:
        return datetime.combine(self.week, time(), ZoneInfo(self.calendar_timezone)).astimezone(UTC)

    @property
    def end(self) -> datetime:
        return datetime.combine(
            self.week + timedelta(days=7), time(), ZoneInfo(self.calendar_timezone)
        ).astimezone(UTC)

    @property
    def snapshot_id(self) -> str:
        return digest(self.model_dump_json().encode())


class CalendarConfig(Model):
    enabled: bool = False
    database: Path = Path("var/calendar.sqlite3")
    calendar_timezone: Text | None = None
    # Operator verifies that the endpoint/page represents the unfiltered week.
    verified_unfiltered_source: bool = False
    accept_declared_history_timezone: bool = False
    covered_currencies: tuple[Literal["USD", "EUR", "ALL"], ...] = ()
    refresh_seconds: int = Field(default=3600, ge=300, le=86400)
    max_age_seconds: int = Field(default=7200, ge=300, le=86400)
    request_interval_seconds: int = Field(default=300, ge=60, le=86400)
    timeout_seconds: int = Field(default=15, ge=1, le=30)
    max_response_bytes: int = Field(default=2_000_000, ge=1024, le=5_000_000)
    max_weeks: int = Field(default=54, ge=1, le=104)
    history_days: int = Field(default=0, ge=0, le=365)
    batch_budget_seconds: int = Field(default=60, ge=1, le=60)
    max_consecutive_failures: int = Field(default=3, ge=1, le=5)

    @model_validator(mode="after")
    def policy(self) -> Self:
        if self.calendar_timezone:
            calendar_zone(self.calendar_timezone)
        if self.max_age_seconds < self.refresh_seconds:
            raise ValueError("freshness cannot be shorter than collection interval")
        if self.request_interval_seconds > self.refresh_seconds:
            raise ValueError("refresh interval must respect request pacing")
        if self.verified_unfiltered_source and (
            not self.calendar_timezone or not self.covered_currencies
        ):
            raise ValueError("verified coverage needs timezone and currency evidence")
        if self.history_days and not self.verified_unfiltered_source:
            raise ValueError("automatic backfills require reviewed unfiltered coverage")
        if "research" in self.database.resolve().parts:
            raise ValueError("runtime calendar storage cannot use research output")
        return self


class BackfillFailure(Model):
    week: date
    reason: Text


class CalendarFailure(Exception):
    """Only fixed error codes cross collection boundaries; never raw URLs or responses."""

    def __init__(self, code: str, cooldown: int = 0) -> None:
        super().__init__(code)
        self.code, self.cooldown = code, cooldown


class BackfillResult(Model):
    requested_weeks: tuple[date, ...]
    downloaded_weeks: tuple[date, ...] = ()
    reused_weeks: tuple[date, ...] = ()
    missing_weeks: tuple[date, ...] = ()
    failures: tuple[BackfillFailure, ...] = ()
    complete: bool = False
