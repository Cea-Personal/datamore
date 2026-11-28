from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from modules.analysis.models import EconomicEvent
from modules.research import forex_factory_service as service
from modules.research.forex_factory_archive import ForexFactoryArchive
from modules.strategies.calendar_evidence import historical_calendar
from tests.integration.test_research_data_stack import database as database_fixture

database = database_fixture


def save_week(archive, owner, week):
    archive.save_period(
        owner_id=owner,
        events=[],
        feed_url=service.historical_week_url(week),
        scraped_at=datetime.combine(week, datetime.min.time(), UTC),
        covered_period=(week, week + timedelta(days=6)),
    )


async def test_complete_archive_needs_no_provider_calls_or_history_configuration(
    tmp_path, monkeypatch
):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    save_week(archive, owner, date(2026, 9, 27))
    # Simulate a new process opening the same persistent archive.
    archive = ForexFactoryArchive(tmp_path)
    current = AsyncMock(side_effect=AssertionError("Cached dates must not fetch current data"))
    history = AsyncMock(side_effect=AssertionError("Cached dates must not fetch historical data"))
    monkeypatch.setattr(service, "fetch_forex_factory_events", current)
    monkeypatch.setattr(service, "fetch_forex_factory_week", history)
    start, end = datetime(2026, 9, 28, tzinfo=UTC), datetime(2026, 9, 29, tzinfo=UTC)
    direct = await service.backfill_forex_factory(
        owner_id=owner, archive=archive, start=start, end=end
    )
    configured = await service.backfill_configured_calendar(
        owner_id=owner,
        archive=archive,
        configuration={"feed_url": "https://custom-calendar.test/current.json"},
        start=start,
        end=end,
    )
    monkeypatch.setattr("packages.shared.config.settings.research_artifact_root", tmp_path)
    strategy = await service.ensure_strategy_calendar(None, owner, uuid4(), start, end)
    for result in (direct, configured, strategy):
        assert result["complete"] and result["fetched_weeks"] == 0
        assert result["failures"] == []
    current.assert_not_called()
    history.assert_not_called()


async def test_cached_current_week_scrape_skips_provider(tmp_path, monkeypatch):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    save_week(archive, owner, date(2026, 10, 4))
    fetch = AsyncMock(side_effect=AssertionError("Cached week must not fetch"))
    monkeypatch.setattr(service, "fetch_forex_factory_events", fetch)
    result = await service.scrape_and_archive_forex_factory(
        owner_id=owner,
        archive=archive,
        feed_url=service.DEFAULT_FOREX_FACTORY_FEED,
        scraped_at=datetime(2026, 10, 7, tzinfo=UTC),
    )
    assert result.skipped
    fetch.assert_not_called()


async def test_year_inclusive_historical_pages_fill_missing_weeks_and_are_reused(
    tmp_path, monkeypatch
):
    from adapters.news.forex_factory import fetch_forex_factory_week

    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    weeks = [date(2026, 8, 23) + timedelta(weeks=index) for index in range(5)]
    urls = {service.historical_week_url(week): week for week in weeks}
    calls = []

    def respond(request):
        week = urls[str(request.url)]
        calls.append(week)
        last, event_day = week + timedelta(days=6), week + timedelta(days=1)
        heading = (
            f"{months[week.month - 1]} {week.day}, {week.year} - "
            f"{months[last.month - 1]} {last.day}, {last.year}"
        )
        html = f"""<h2>{heading}</h2><table><tr class="calendar__row">
        <td class="calendar__date">Mon {months[event_day.month - 1]} {event_day.day}</td>
        <td class="calendar__time">8:30am</td><td class="calendar__currency">USD</td>
        <td class="calendar__impact"><span title="High Impact Expected"></span></td>
        <td class="calendar__event">Fixture event</td></tr></table>
        <footer>Calendar Time Zone: America/New_York (GMT -4)</footer>"""
        return httpx.Response(200, text=html)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:

        async def fetch(week, **kwargs):
            return await fetch_forex_factory_week(week, client=client, **kwargs)

        monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
        start, end = datetime(2026, 8, 27, tzinfo=UTC), datetime(2026, 9, 25, tzinfo=UTC)
        result = await service.backfill_forex_factory(
            owner_id=owner, archive=archive, start=start, end=end
        )
        assert result["complete"] and result["missing_dates"] == []
        assert result["failures"] == [] and result["fetched_weeks"] == 5
        assert calls == list(reversed(weeks))

        events, coverage = historical_calendar(archive, owner, start, end)
        assert coverage["complete"]
        assert len(events) == 5
        assert all(event["impact"] == "HIGH" for event in events)

        # Reopening the archive simulates another worker; successful weeks are
        # persistent and must not trigger another HTTP fetch.
        again = await service.backfill_forex_factory(
            owner_id=owner, archive=ForexFactoryArchive(tmp_path), start=start, end=end
        )
        assert again["complete"] and again["fetched_weeks"] == 0
        assert len(calls) == 5


async def test_numbered_days_and_date_markers_fill_both_remaining_weeks_and_cache(
    tmp_path, monkeypatch
):
    from adapters.news.forex_factory import fetch_forex_factory_week
    from tests.contract.test_forex_factory_history import page

    archive, owner, calls = ForexFactoryArchive(tmp_path), uuid4(), []
    cases = {
        service.historical_week_url(date(2026, 8, 30)): page(
            week_date="Sep 1",
            event_time="Day 4",
            impact="Low",
            heading="Aug 30, 2026 - Sep 5, 2026",
        )
        .replace("Inflation release", "G20 Meetings")
        .replace('calendar__currency">USD', 'calendar__currency">All'),
        service.historical_week_url(date(2026, 9, 6)): page(
            week_date="Sep 9",
            event_time="Aug 15th",
            impact="Low",
            heading="Sep 6, 2026 - Sep 12, 2026",
        ).replace("Inflation release", "ADP Weekly Employment Change"),
    }

    def respond(request):
        calls.append(str(request.url))
        return httpx.Response(200, text=cases[str(request.url)])

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:

        async def fetch(week, **kwargs):
            return await fetch_forex_factory_week(week, client=client, **kwargs)

        monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
        start, end = datetime(2026, 8, 31, tzinfo=UTC), datetime(2026, 9, 11, tzinfo=UTC)
        result = await service.backfill_forex_factory(
            owner_id=owner, archive=archive, start=start, end=end
        )
        assert result["complete"] and result["fetched_weeks"] == 2
        assert not result["failures"] and not result["missing_dates"]
        events, coverage = historical_calendar(archive, owner, start, end)
        assert coverage["complete"] and len(events) == 2
        assert {event["time_precision"] for event in events} == {"DAY", "UNKNOWN"}
        marker = next(event for event in events if event["time_precision"] == "UNKNOWN")
        assert marker["source_time_label"] == "Aug 15th"
        assert marker["source_calendar_date"] == "2026-09-09"
        again = await service.backfill_forex_factory(
            owner_id=owner, archive=ForexFactoryArchive(tmp_path), start=start, end=end
        )
        assert again["complete"] and again["fetched_weeks"] == 0
        assert len(calls) == 2


async def test_context_current_feed_fallback_is_cached_across_archive_instances(
    tmp_path, monkeypatch
):
    owner = uuid4()
    event = EconomicEvent(
        name="Rate decision",
        currency="USD",
        impact="HIGH",
        scheduled_at=datetime.now(UTC),
        source="FOREX_FACTORY",
    )
    fetch = AsyncMock(return_value=[event])
    monkeypatch.setattr(service, "fetch_forex_factory_events", fetch)
    for _ in range(2):
        events = await service.cached_forex_factory_events(
            owner_id=owner,
            archive=ForexFactoryArchive(tmp_path),
            feed_url=service.DEFAULT_FOREX_FACTORY_FEED,
            start=datetime(2026, 1, 1, tzinfo=UTC),
            end=datetime(2026, 1, 2, tzinfo=UTC),
        )
        assert events == [event]
    fetch.assert_awaited_once_with(service.DEFAULT_FOREX_FACTORY_FEED)


async def test_research_context_reuses_covered_historical_events(database, tmp_path, monkeypatch):
    import json

    from modules.market_data.research_context import collect_context
    from modules.market_data.research_store import ResearchDataStore
    from packages.shared.store import ResourceStore

    owner, account = uuid4(), uuid4()
    archive = ForexFactoryArchive(tmp_path)
    archived_event = EconomicEvent(
        name="Stored rate decision",
        currency="USD",
        impact="HIGH",
        scheduled_at=datetime(2026, 9, 28, 12, tzinfo=UTC),
        source="FOREX_FACTORY",
    )
    archive.save_period(
        owner_id=owner,
        events=[archived_event],
        feed_url=service.historical_week_url(date(2026, 9, 27)),
        scraped_at=datetime(2026, 10, 7, tzinfo=UTC),
        covered_period=(date(2026, 9, 27), date(2026, 10, 3)),
    )
    monkeypatch.setattr("packages.shared.config.settings.research_artifact_root", tmp_path)
    monkeypatch.setattr("packages.shared.config.settings.research_data_root", tmp_path / "context")
    fetch = AsyncMock(side_effect=AssertionError("Research must reuse the existing calendar"))
    monkeypatch.setattr(service, "fetch_forex_factory_events", fetch)
    monkeypatch.setattr("modules.market_data.research_context.fetch_forex_factory_events", fetch)
    async with database() as db:
        store = ResourceStore(db)
        connection = await store.create(
            "connection",
            owner,
            {"name": "Calendar", "provider": "FOREX_FACTORY", "configuration": {}, "active": True},
        )
        await store.create(
            "provider_binding",
            owner,
            {
                "account_id": str(account),
                "connection_id": str(connection.id),
                "authority_purpose": "REFERENCE",
                "verification_status": "VERIFIED",
            },
        )
        for instrument in ("EUR/USD", "XAU/USD", "BTC/USD"):
            context, _ = await collect_context(
                db,
                owner,
                account,
                instrument,
                datetime(2026, 9, 28, tzinfo=UTC),
                datetime(2026, 9, 29, tzinfo=UTC),
            )
            source = next(s for s in context["sources"] if s["provider"] == "FOREX_FACTORY")
            assert source["status"] == "WITHHELD_AFTER_DISCOVERY_CUT"
            saved = ResearchDataStore(tmp_path / "context", owner).get(source["archive"])
            assert json.loads(saved)["events"] == [archived_event.model_dump(mode="json")]
    fetch.assert_not_called()


async def test_partial_archive_fetches_only_the_missing_week(tmp_path, monkeypatch):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    save_week(archive, owner, date(2026, 9, 27))
    fetch = AsyncMock(return_value=[])
    monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
    result = await service.backfill_forex_factory(
        owner_id=owner,
        archive=archive,
        start=datetime(2026, 9, 28, tzinfo=UTC),
        end=datetime(2026, 10, 7, tzinfo=UTC),
    )
    assert result["complete"] and result["fetched_weeks"] == 1
    fetch.assert_awaited_once_with(date(2026, 10, 4), url_template=None)


async def test_week_supplied_by_another_job_is_rechecked_before_fetch(tmp_path, monkeypatch):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    calls = []

    async def fetch(week, **kwargs):
        calls.append(week)
        if week == date(2026, 10, 4):
            save_week(archive, owner, date(2026, 9, 27))
        return []

    monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
    result = await service.backfill_forex_factory(
        owner_id=owner,
        archive=archive,
        start=datetime(2026, 9, 28, tzinfo=UTC),
        end=datetime(2026, 10, 7, tzinfo=UTC),
    )
    assert result["complete"] and result["fetched_weeks"] == 1
    assert calls == [date(2026, 10, 4)]


async def test_stale_current_week_feed_cannot_be_archived_as_current_coverage(
    tmp_path, monkeypatch
):
    import pytest

    from adapters.news.forex_factory import DEFAULT_FOREX_FACTORY_FEED

    async def stale(*args):
        return [
            EconomicEvent(
                name="Old event",
                currency="USD",
                impact="HIGH",
                scheduled_at=datetime(2025, 1, 1, tzinfo=UTC),
                source="FOREX_FACTORY",
            )
        ]

    monkeypatch.setattr(service, "fetch_forex_factory_events", stale)
    owner, archive = uuid4(), ForexFactoryArchive(tmp_path)
    with pytest.raises(ValueError, match="different week"):
        await service.scrape_and_archive_forex_factory(
            owner_id=owner,
            archive=archive,
            feed_url=DEFAULT_FOREX_FACTORY_FEED,
            scraped_at=datetime(2026, 10, 7, tzinfo=UTC),
        )
    assert not archive.list_periods(owner)


async def test_backfill_fetches_only_missing_weeks_and_separates_owners(tmp_path, monkeypatch):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    calls = []

    async def fetch(week, **kwargs):
        calls.append(week)
        return [
            EconomicEvent(
                name="Rate decision",
                currency="USD",
                impact="HIGH",
                scheduled_at=datetime.combine(week, datetime.min.time(), UTC),
                source="FOREX_FACTORY",
            )
        ]

    monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
    start, end = datetime(2026, 9, 28, tzinfo=UTC), datetime(2026, 10, 7, tzinfo=UTC)
    result = await service.backfill_forex_factory(
        owner_id=owner, archive=archive, start=start, end=end
    )
    assert result["complete"] and result["fetched_weeks"] == 2
    assert len(calls) == 2
    assert historical_calendar(archive, owner, start, end)[1]["complete"]
    again = await service.backfill_forex_factory(
        owner_id=owner, archive=archive, start=start, end=end
    )
    assert again["fetched_weeks"] == 0 and len(calls) == 2
    assert not historical_calendar(archive, uuid4(), start, end)[1]["complete"]


async def test_a_failed_week_remains_missing_but_other_weeks_are_retained(tmp_path, monkeypatch):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()

    async def fetch(week, **kwargs):
        if week.day == 27:
            request = httpx.Request("GET", "https://forexfactory.test/calendar")
            response = httpx.Response(403, request=request)
            raise httpx.HTTPStatusError("secret must not leak", request=request, response=response)
        return []

    monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
    result = await service.backfill_forex_factory(
        owner_id=owner,
        archive=archive,
        start=datetime(2026, 9, 28, tzinfo=UTC),
        end=datetime(2026, 10, 7, tzinfo=UTC),
    )
    assert not result["complete"] and result["fetched_weeks"] == 1
    assert result["failures"][0]["reason_code"] == "HTTP_403"
    assert "secret" not in str(result)
    assert "2026-09-28" in result["missing_dates"]


@pytest.mark.parametrize(
    "message,expected",
    [
        ("Historical calendar timezone is unavailable", "timezone is unavailable"),
        ("Historical calendar does not declare the requested full week", "requested full week"),
        (
            "Invalid calendar at https://user:credential@calendar.test/?token=private "
            "api_key=private-key Bearer private-bearer",
            "Invalid calendar at [REDACTED URL]",
        ),
        ("x" * 2000, "x" * 1000),
    ],
)
async def test_backfill_retains_bounded_redacted_validation_detail(
    tmp_path, monkeypatch, message, expected
):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    monkeypatch.setattr(
        service, "fetch_forex_factory_week", AsyncMock(side_effect=ValueError(message))
    )
    start, end = datetime(2026, 9, 28, tzinfo=UTC), datetime(2026, 9, 29, tzinfo=UTC)
    result = await service.backfill_forex_factory(
        owner_id=owner, archive=archive, start=start, end=end
    )
    failure = result["failures"][0]
    assert failure["week"] == "2026-09-27"
    assert failure["reason_code"] == "ValueError"
    assert failure["stage"] == "FETCH_AND_PARSE"
    assert expected in failure["failure_detail"]
    assert len(failure["failure_detail"]) <= 1000
    assert "credential" not in str(result) and "private" not in str(result)
    assert result["fetched_weeks"] == 0 and not result["complete"]
    assert historical_calendar(archive, owner, start, end)[0] is None


async def test_backfill_identifies_archive_validation_failures(tmp_path, monkeypatch):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    monkeypatch.setattr(service, "fetch_forex_factory_week", AsyncMock(return_value=[]))

    def reject_archive(**kwargs):
        raise ValueError("invalid covered calendar period")

    monkeypatch.setattr(archive, "save_period", reject_archive)
    result = await service.backfill_forex_factory(
        owner_id=owner,
        archive=archive,
        start=datetime(2026, 9, 28, tzinfo=UTC),
        end=datetime(2026, 9, 29, tzinfo=UTC),
    )
    assert result["failures"][0]["stage"] == "ARCHIVE"
    assert result["failures"][0]["failure_detail"] == "invalid covered calendar period"
    assert result["fetched_weeks"] == 0 and not result["complete"]


async def test_retry_after_validation_failure_reuses_successful_weeks(tmp_path, monkeypatch):
    archive, owner = ForexFactoryArchive(tmp_path), uuid4()
    calls = []

    async def fetch(week, **kwargs):
        calls.append(week)
        if week == date(2026, 9, 27) and len(calls) == 2:
            raise ValueError("Historical calendar timezone is unavailable")
        return []

    monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
    arguments = dict(
        owner_id=owner,
        archive=archive,
        start=datetime(2026, 9, 28, tzinfo=UTC),
        end=datetime(2026, 10, 7, tzinfo=UTC),
    )
    first = await service.backfill_forex_factory(**arguments)
    assert not first["complete"] and first["fetched_weeks"] == 1
    cached = archive.find_covering_date(owner, date(2026, 10, 7))
    second = await service.backfill_forex_factory(**arguments)
    assert second["complete"] and second["fetched_weeks"] == 1 and second["failures"] == []
    assert calls == [date(2026, 10, 4), date(2026, 9, 27), date(2026, 9, 27)]
    assert archive.find_covering_date(owner, date(2026, 10, 7)) == cached


async def test_strategy_backfill_uses_only_the_owned_configured_connection(
    database, tmp_path, monkeypatch
):

    from modules.connections.models import ConnectionProfile
    from modules.connections.resolution import ResolvedConnection
    from packages.shared.store import ResourceStore

    owner, foreign = uuid4(), uuid4()
    monkeypatch.setattr("packages.shared.config.settings.research_artifact_root", tmp_path)
    calls = []
    async with database() as db:
        store = ResourceStore(db)
        account = await store.create("account", owner, {})
        unrelated = await store.create("account", foreign, {})
        await store.create("connection", foreign, {"provider": "FOREX_FACTORY", "active": True})
        connection = await store.create(
            "connection", owner, {"provider": "FOREX_FACTORY", "active": True}
        )
        await store.create(
            "provider_binding",
            owner,
            {
                "account_id": str(account.id),
                "connection_id": str(connection.id),
                "verification_status": "VERIFIED",
                "authority_purpose": "REFERENCE",
            },
        )

        async def resolve(db, selected_owner, selected_id):
            assert selected_owner == owner and selected_id == connection.id
            return ResolvedConnection(
                connection.id,
                ConnectionProfile(name="Calendar", provider="FOREX_FACTORY", configuration={}),
                None,
            )

        async def fetch(week, **kwargs):
            calls.append(week)
            return []

        monkeypatch.setattr("modules.connections.resolution.resolve_connection", resolve)
        monkeypatch.setattr(service, "fetch_forex_factory_week", fetch)
        start, end = datetime(2026, 8, 10, tzinfo=UTC), datetime(2026, 8, 12, tzinfo=UTC)
        foreign_result = await service.ensure_strategy_calendar(db, owner, unrelated.id, start, end)
        assert foreign_result["failures"][0]["reason_code"] == "CALENDAR_ACCOUNT_UNAVAILABLE"
        assert not calls
        result = await service.ensure_strategy_calendar(db, owner, account.id, start, end)
        assert result["complete"] and len(calls) == 1


async def test_manual_scrape_backfills_the_configured_research_range(
    database, tmp_path, monkeypatch
):
    from apps.api.app.routes import configuration
    from modules.identity.authorization import Actor, Role
    from packages.shared.store import ResourceStore

    owner = uuid4()
    calls = []
    monkeypatch.setattr(configuration.get_settings(), "research_artifact_root", tmp_path)
    monkeypatch.setattr(configuration.get_settings(), "strategy_research_history_days", 30)

    async def current(*args, **kwargs):
        return []

    async def old(week, **kwargs):
        calls.append(week)
        return []

    monkeypatch.setattr(service, "fetch_forex_factory_events", current)
    monkeypatch.setattr(service, "fetch_forex_factory_week", old)
    async with database() as db:
        connection = await ResourceStore(db).create(
            "connection",
            owner,
            {
                "provider": "FOREX_FACTORY",
                "configuration": {},
                "active": True,
            },
        )
        result = await configuration.scrape_forex_factory(
            connection.id, Actor(uuid4(), owner, Role.OWNER), db
        )
    assert result["historical_backfill"]["complete"]
    assert 4 <= len(calls) <= 6
    assert "coverage complete" in result["message"]
