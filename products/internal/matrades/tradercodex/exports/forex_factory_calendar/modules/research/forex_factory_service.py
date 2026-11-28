"""Fetch, normalize, and archive Forex Factory data consistently across runtimes."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx

from adapters.news.forex_factory import (
    DEFAULT_FOREX_FACTORY_FEED,
    fetch_forex_factory_events,
    fetch_forex_factory_week,
    historical_week_url,
    week_start,
)
from modules.analysis.models import EconomicEvent
from modules.research.forex_factory_archive import (
    ForexFactoryArchive,
    ForexFactoryArchiveReference,
)
from packages.shared.diagnostics import safe_error_detail


async def scrape_and_archive_forex_factory(
    *,
    owner_id: UUID,
    feed_url: str,
    archive: ForexFactoryArchive,
    scraped_at: datetime | None = None,
) -> ForexFactoryArchiveReference:
    observed_at = (scraped_at or datetime.now(UTC)).astimezone(UTC)
    existing = archive.find_covering_date(owner_id, observed_at.date())
    if existing is not None:
        return existing
    events = await fetch_forex_factory_events(feed_url)
    if feed_url == DEFAULT_FOREX_FACTORY_FEED:
        week = week_start(observed_at.date())
        if any(
            not week - timedelta(days=1) <= e.scheduled_at.date() <= week + timedelta(days=7)
            for e in events
        ):
            raise ValueError("Current-week calendar feed returned dates from a different week")
    return archive.save_period(
        owner_id=owner_id,
        events=events,
        feed_url=feed_url,
        scraped_at=observed_at,
    )


async def cached_forex_factory_events(
    *,
    owner_id: UUID,
    archive: ForexFactoryArchive,
    feed_url: str,
    start: datetime,
    end: datetime,
) -> list[EconomicEvent]:
    """Reuse covered research dates; otherwise obtain the cache-first current feed.

    The current feed is supporting context, not proof of missing historical coverage.
    Historical restrictions still use historical_calendar's complete-range check.
    """
    from modules.strategies.calendar_evidence import historical_calendar

    if start.tzinfo is None or end.tzinfo is None or end < start:
        raise ValueError("Calendar context needs an ordered timezone-aware range")
    events, coverage = historical_calendar(archive, owner_id, start, end)
    if not coverage["complete"]:
        current = await scrape_and_archive_forex_factory(
            owner_id=owner_id, archive=archive, feed_url=feed_url
        )
        events = current.events
    return [EconomicEvent.model_validate(event) for event in events or []]


async def backfill_forex_factory(
    *,
    owner_id: UUID,
    archive: ForexFactoryArchive,
    start: datetime,
    end: datetime,
    url_template: str | None = None,
    max_weeks: int = 54,
) -> dict:
    """Fill only missing requested weeks; a failure never establishes coverage."""
    from modules.strategies.calendar_evidence import historical_calendar

    if start.tzinfo is None or end.tzinfo is None or end < start:
        raise ValueError("Calendar backfill needs an ordered timezone-aware range")
    _, before = historical_calendar(archive, owner_id, start, end)
    result = {
        **before,
        "fetched_weeks": 0,
        "failures": [],
        "requested_start": start.isoformat(),
        "requested_end": end.isoformat(),
        "provenance": "RETROSPECTIVE_SCHEDULE_NOT_VINTAGE",
    }
    missing_weeks = sorted(
        {week_start(datetime.fromisoformat(d).date()) for d in before["missing_dates"]},
        reverse=True,
    )
    if len(missing_weeks) > max_weeks:
        result["failures"] = [{"reason_code": "CALENDAR_RANGE_TOO_LARGE", "max_weeks": max_weeks}]
        return result
    deadline = asyncio.get_running_loop().time() + 60
    for week in missing_weeks:
        # Another research job may have supplied a week since the initial scan.
        _, latest_coverage = historical_calendar(archive, owner_id, start, end)
        if not any(
            week.isoformat() <= day <= (week + timedelta(days=6)).isoformat()
            for day in latest_coverage["missing_dates"]
        ):
            continue
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            result["failures"].append({"reason_code": "BACKFILL_TIME_BUDGET"})
            break
        stage = "FETCH_AND_PARSE"
        try:
            async with asyncio.timeout(min(25, remaining)):
                events = await fetch_forex_factory_week(week, url_template=url_template)
            stage = "ARCHIVE"
            archive.save_period(
                owner_id=owner_id,
                events=events,
                feed_url=url_template or historical_week_url(week),
                scraped_at=datetime.now(UTC),
                covered_period=(week, week + timedelta(days=6)),
                provenance=result["provenance"],
            )
            result["fetched_weeks"] += 1
        except (httpx.HTTPError, OSError, ValueError, TimeoutError) as exc:
            code = (
                f"HTTP_{exc.response.status_code}"
                if isinstance(exc, httpx.HTTPStatusError)
                else type(exc).__name__
            )
            # HTTP exceptions can include authenticated custom-feed URLs or bodies.
            # Preserve validation messages, but use fixed text for transport/storage errors.
            if isinstance(exc, httpx.HTTPStatusError):
                detail = f"Calendar provider returned HTTP {exc.response.status_code}"
            elif isinstance(exc, ValueError):
                detail = safe_error_detail(exc, limit=1000)
            elif isinstance(exc, (TimeoutError, httpx.TimeoutException)):
                detail = "Calendar week request timed out"
            elif isinstance(exc, OSError):
                detail = "Calendar archive could not be accessed"
            else:
                detail = "Calendar provider request failed"
            result["failures"].append(
                {
                    "week": week.isoformat(),
                    "reason_code": code,
                    "stage": stage,
                    "failure_detail": detail,
                }
            )
            # Respect access/rate limits rather than hammering the same provider.
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {
                401,
                403,
                429,
            }:
                break
    _, coverage = historical_calendar(archive, owner_id, start, end)
    return {**result, **coverage}


async def backfill_configured_calendar(*, owner_id, archive, configuration, start, end):
    """Do not silently switch a custom feed to an unrelated historical source."""
    from modules.strategies.calendar_evidence import historical_calendar

    if start.tzinfo is None or end.tzinfo is None or end < start:
        raise ValueError("Calendar backfill needs an ordered timezone-aware range")
    _, coverage = historical_calendar(archive, owner_id, start, end)
    if coverage["complete"]:
        return {**coverage, "fetched_weeks": 0, "failures": []}
    if configuration.get(
        "feed_url", DEFAULT_FOREX_FACTORY_FEED
    ) != DEFAULT_FOREX_FACTORY_FEED and not configuration.get("historical_feed_url"):
        return {
            **coverage,
            "fetched_weeks": 0,
            "failures": [{"reason_code": "CUSTOM_CALENDAR_HISTORY_TEMPLATE_REQUIRED"}],
        }
    return await backfill_forex_factory(
        owner_id=owner_id,
        archive=archive,
        start=start,
        end=end,
        url_template=configuration.get("historical_feed_url"),
    )


async def ensure_strategy_calendar(
    db, owner_id: UUID, account_id: UUID, start: datetime, end: datetime
) -> dict:
    """Use an owned configured calendar, preferring the account's reference binding."""
    from modules.connections.resolution import resolve_connection
    from packages.shared.config import settings
    from packages.shared.store import ResourceStore

    archive = ForexFactoryArchive(settings.research_artifact_root)
    from modules.strategies.calendar_evidence import historical_calendar

    _, coverage = historical_calendar(archive, owner_id, start, end)
    if coverage["complete"]:
        return {**coverage, "fetched_weeks": 0, "failures": []}
    store = ResourceStore(db)
    account = await store.get("account", account_id, owner_id)
    if account is None or account.state != "ACTIVE" or not account.data.get("active", True):
        return {
            **coverage,
            "fetched_weeks": 0,
            "failures": [{"reason_code": "CALENDAR_ACCOUNT_UNAVAILABLE"}],
        }
    connections = {
        str(c.id): c
        for c in await store.list("connection", owner_id)
        if c.state == "ACTIVE"
        and c.data.get("active", True)
        and c.data.get("provider") == "FOREX_FACTORY"
    }
    bound = {
        b.data.get("connection_id")
        for b in await store.list("provider_binding", owner_id)
        if b.state == "ACTIVE"
        and b.data.get("account_id") == str(account_id)
        and b.data.get("authority_purpose") == "REFERENCE"
        and b.data.get("verification_status") == "VERIFIED"
        and b.data.get("connection_id") in connections
    }
    ids = bound or set(connections)
    if len(ids) != 1:
        return {
            **coverage,
            "fetched_weeks": 0,
            "failures": [{"reason_code": "FOREX_FACTORY_CONNECTION_MISSING_OR_AMBIGUOUS"}],
        }
    try:
        connection = await resolve_connection(db, owner_id, UUID(next(iter(ids))))
    except (ValueError, LookupError):
        return {
            **coverage,
            "fetched_weeks": 0,
            "failures": [{"reason_code": "CALENDAR_CONFIGURATION_INVALID"}],
        }
    config = connection.profile.configuration
    now = datetime.now(UTC)
    if start.date() - timedelta(days=1) <= now.date() <= end.date() + timedelta(days=1):
        try:
            await scrape_and_archive_forex_factory(
                owner_id=owner_id,
                archive=archive,
                feed_url=config.get("feed_url", DEFAULT_FOREX_FACTORY_FEED),
            )
        except (httpx.HTTPError, OSError, ValueError):
            pass  # Weekly backfill below retains explicit failures; never assume coverage.
    return await backfill_configured_calendar(
        owner_id=owner_id,
        archive=archive,
        configuration=config,
        start=start,
        end=end,
    )
