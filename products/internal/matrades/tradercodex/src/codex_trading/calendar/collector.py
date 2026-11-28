"""Bounded public HTTP reads; no credentials, broker SDK or Matrades dependency."""

import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Literal, Protocol

from codex_trading.calendar.models import (
    CURRENT_URL,
    BackfillResult,
    CalendarConfig,
    CalendarFailure,
    CalendarSnapshot,
    ObservationKind,
    calendar_zone,
    digest,
    public_url,
    week_start,
)
from codex_trading.calendar.parser import historical_week_url, parse_html, parse_json
from codex_trading.calendar.store import CalendarStore
from codex_trading.calendar.sync import backfill
from codex_trading.models import as_utc
from codex_trading.operations.lock import ProcessLock
from codex_trading.public_http import failure_code, public_ssl_context


def utc_now() -> datetime:
    return datetime.now(UTC)


def retry_seconds(value: str | None, now: datetime) -> int:
    try:
        seconds = int(value or "300")
    except ValueError:
        try:
            seconds = int(
                (as_utc(parsedate_to_datetime(value or "")) - as_utc(now)).total_seconds()
            )
        except (ValueError, TypeError, OverflowError):
            seconds = 300
    return max(0, min(seconds, 604800))


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes
    content_type: str = "application/json"
    retry_after: int = 0


class Transport(Protocol):
    def get(self, url: str, *, timeout: float, max_bytes: int) -> Response: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        raise CalendarFailure("REDIRECT_DENIED")


def decode_body(body: bytes, encoding: str, max_bytes: int) -> bytes:
    if encoding in {"gzip", "deflate"}:
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS if encoding == "gzip" else zlib.MAX_WBITS)
        try:
            decoded = decoder.decompress(body, max_bytes + 1)
        except zlib.error:
            raise CalendarFailure("INVALID_COMPRESSION") from None
        if len(decoded) > max_bytes or decoder.unconsumed_tail or not decoder.eof:
            raise CalendarFailure("RESPONSE_TOO_LARGE_OR_TRUNCATED")
        return decoded
    if encoding not in {"", "identity"}:
        raise CalendarFailure("UNSUPPORTED_COMPRESSION")
    return body


class UrllibTransport:
    def get(self, url: str, *, timeout: float, max_bytes: int) -> Response:
        public_url(url)
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "CodexTrading/0.1 (read-only economic calendar)",
                "Accept": "application/json,text/html;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Accept-Encoding": "identity",
            },
        )
        # No redirects, cookies, authentication or proxy credentials from the process environment.
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirect(),
            urllib.request.HTTPSHandler(context=public_ssl_context()),
        )
        deadline = time.monotonic() + timeout
        try:
            with opener.open(request, timeout=timeout) as response:
                if response.geturl() != url:
                    raise CalendarFailure("REDIRECT_DENIED")
                body = response.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise CalendarFailure("RESPONSE_TOO_LARGE")
                if time.monotonic() > deadline:
                    raise CalendarFailure("REQUEST_TIMEOUT")
                body = decode_body(body, response.headers.get("Content-Encoding", ""), max_bytes)
                return Response(response.status, body, response.headers.get("Content-Type", ""))
        except urllib.error.HTTPError as error:
            return Response(
                error.code,
                b"",
                retry_after=retry_seconds(error.headers.get("Retry-After"), utc_now()),
            )
        except (urllib.error.URLError, OSError, TimeoutError) as error:
            raise CalendarFailure(failure_code(error, "TRANSPORT_FAILED")) from None


class CalendarCollector:
    def __init__(
        self,
        config: CalendarConfig,
        *,
        store: CalendarStore | None = None,
        transport: Transport | None = None,
        clock: Callable[[], datetime] = utc_now,
        rate_store: CalendarStore | None = None,
    ) -> None:
        self.config = CalendarConfig.model_validate(config.model_dump())
        self.store = store or CalendarStore(config.database)
        self.transport = transport or UrllibTransport()
        self.clock = clock
        self.rate_store = rate_store

    def collect(
        self, week: date | None = None, *, timeout: float | None = None
    ) -> CalendarSnapshot:
        config = self.config
        if not config.enabled or not config.calendar_timezone:
            raise CalendarFailure("COLLECTION_DISABLED_OR_TIMEZONE_UNVERIFIED")
        now = as_utc(self.clock())
        current_week = week_start(now.astimezone(calendar_zone(config.calendar_timezone)).date())
        kind = ObservationKind.CURRENT if week is None else ObservationKind.HISTORICAL
        week = week_start(week) if week else current_week
        scope: Literal["CURRENT", "HISTORY"] = (
            "CURRENT" if kind == ObservationKind.CURRENT else "HISTORY"
        )
        if week > current_week:
            raise CalendarFailure("FUTURE_HISTORY_REQUEST")
        if kind == ObservationKind.CURRENT:
            latest = self.store.latest_by_week(now).get(week)
            health = self.store.health("CURRENT", now)
            if (
                latest
                and latest.kind == kind
                and health
                and health.status == "OK"
                and health.snapshot_id == latest.snapshot_id
                and 0 <= (now - latest.collected_at).total_seconds() < config.refresh_seconds
            ):
                return latest
        lock = ProcessLock("calendar-forex-factory")
        with lock:
            # The limiter is shared across checkouts for the current OS user. Tests
            # inject their own store. Collection never touches a trading account lock.
            rate = self.rate_store or CalendarStore(lock.path.parent / "forex-factory-rate.sqlite3")
            previous = rate.health(scope, now)
            if previous and previous.failures >= config.max_consecutive_failures:
                raise CalendarFailure("FAILURE_LIMIT")
            if not rate.reserve_request(now, config.request_interval_seconds, scope):
                raise CalendarFailure("COOLDOWN")
            if not self.store.reserve_request(now, config.request_interval_seconds, scope):
                raise CalendarFailure("COOLDOWN")
            url = CURRENT_URL if kind == ObservationKind.CURRENT else historical_week_url(week)
            try:
                response = self.transport.get(
                    url,
                    timeout=timeout or config.timeout_seconds,
                    max_bytes=config.max_response_bytes,
                )
                if response.status != 200:
                    code = (
                        f"HTTP_{response.status}"
                        if 100 <= response.status <= 599
                        else "HTTP_FAILED"
                    )
                    raise CalendarFailure(code, max(300, response.retry_after))
                if len(response.body) > config.max_response_bytes:
                    raise CalendarFailure("RESPONSE_TOO_LARGE")
                is_json = "json" in response.content_type.lower()
                if kind == ObservationKind.CURRENT and not is_json:
                    raise CalendarFailure("UNEXPECTED_CONTENT_TYPE")
                parsed = (
                    parse_json(response.body, week, config.calendar_timezone)
                    if is_json
                    else parse_html(response.body.decode("utf-8"), week)
                )
                if parsed.calendar_timezone != config.calendar_timezone and not (
                    kind == ObservationKind.HISTORICAL
                    and config.accept_declared_history_timezone
                    and parsed.declared_interval
                    and parsed.unfiltered
                ):
                    raise CalendarFailure("CALENDAR_TIMEZONE_MISMATCH")
                if kind == ObservationKind.CURRENT and not parsed.events:
                    raise CalendarFailure("EMPTY_CURRENT_FEED")
                verified = config.verified_unfiltered_source and (
                    kind == ObservationKind.CURRENT
                    or (parsed.declared_interval and (is_json or parsed.unfiltered))
                )
                received = as_utc(self.clock())
                if received < now:
                    raise CalendarFailure("CLOCK_INCONSISTENT")
                snapshot = CalendarSnapshot(
                    week=week,
                    calendar_timezone=parsed.calendar_timezone,
                    collected_at=received,
                    source_url=url,
                    raw_sha256=digest(response.body),
                    kind=kind,
                    events=parsed.events,
                    coverage_verified=verified,
                    covered_currencies=config.covered_currencies if verified else (),
                )
                identifier = self.store.save(snapshot, response.body)
            except (CalendarFailure, ValueError, OSError) as error:
                code = (
                    error.code if isinstance(error, CalendarFailure) else "PARSE_OR_STORAGE_FAILED"
                )
                cooldown = error.cooldown if isinstance(error, CalendarFailure) else 0
                for target in (self.store, rate):
                    target.finish_request(
                        self.clock(), scope, success=False, reason=code, cooldown=cooldown
                    )
                raise CalendarFailure(code, cooldown) from None
            for target in (self.store, rate):
                target.finish_request(
                    self.clock(), scope, success=True, reason="COLLECTED", snapshot_id=identifier
                )
            return snapshot

    def backfill(self, start: datetime, end: datetime) -> BackfillResult:
        deadline = time.monotonic() + self.config.batch_budget_seconds
        return backfill(
            self.store,
            self.config,
            start,
            end,
            lambda week: self.collect(
                week,
                timeout=max(0.01, min(self.config.timeout_seconds, deadline - time.monotonic())),
            ),
            self.clock,
        )

    def reset_failures(self) -> None:
        lock = ProcessLock("calendar-forex-factory")
        with lock:
            rate = self.rate_store or CalendarStore(lock.path.parent / "forex-factory-rate.sqlite3")
            for target in (self.store, rate):
                for scope in ("CURRENT", "HISTORY"):
                    target.finish_request(
                        self.clock(), scope, success=True, reason="OPERATOR_RESET"
                    )
