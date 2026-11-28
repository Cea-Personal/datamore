"""Explicitly opted-in public calendar acceptance; never imports the MT5 SDK."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from codex_trading.calendar.collector import CalendarCollector
from codex_trading.calendar.fundamental import StoredCalendarSource
from codex_trading.calendar.models import CalendarConfig, CalendarFailure
from codex_trading.calendar.store import CalendarStore
from codex_trading.intelligence.models import FactCategory
from codex_trading.models import Symbol

pytestmark = pytest.mark.calendar_integration


@pytest.fixture(scope="module")
def public_calendar(request, tmp_path_factory):
    filename = request.config.getoption("calendar_config")
    if not filename or not Path(filename).is_file():
        pytest.fail("explicit --calendar-config is required")
    try:
        config = CalendarConfig.model_validate_json(Path(filename).read_text(encoding="utf-8"))
    except Exception:
        pytest.fail("calendar configuration is invalid; inspect it locally")
    if (
        not config.enabled
        or not config.verified_unfiltered_source
        or not config.calendar_timezone
        or set(config.covered_currencies) != {"USD", "EUR", "ALL"}
    ):
        pytest.fail("configure and verify public source timezone/currency scope before acceptance")
    # Preserve the running collector's data/configuration. The shared OS-user rate
    # limiter remains active; a provider cooldown is not bypassed for tests.
    config = config.model_copy(
        update={"database": tmp_path_factory.mktemp("public-calendar") / "calendar.sqlite3"}
    )
    collector = CalendarCollector(config)
    try:
        snapshot = collector.collect()
    except CalendarFailure as error:
        pytest.fail("public calendar acceptance unavailable: " + error.code)
    return collector, snapshot


def test_real_public_current_calendar(public_calendar):
    collector, snapshot = public_calendar
    assert snapshot.coverage_verified and snapshot.events
    assert snapshot.collected_at.tzinfo is UTC
    assert collector.store.health("CURRENT", datetime.now(UTC)).status == "OK"


def test_real_restart_reuses_fresh_observation_without_another_request(public_calendar):
    collector, snapshot = public_calendar

    class NoRequests:
        def get(self, *args, **kwargs):
            raise AssertionError("fresh restart must not repeat provider collection")

    restarted = CalendarCollector(
        collector.config, store=CalendarStore(collector.config.database), transport=NoRequests()
    )
    assert restarted.collect().snapshot_id == snapshot.snapshot_id


def test_real_projection_remains_calendar_only(public_calendar):
    collector, snapshot = public_calendar
    source = StoredCalendarSource(collector.config)
    for symbol in Symbol:
        bundle = source.collect(symbol, datetime.now(UTC))
        assert bundle.feeds[0].categories == (FactCategory.CALENDAR,)
        assert all(f.source.received_at == snapshot.collected_at for f in bundle.facts)
