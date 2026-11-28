from datetime import UTC, date, datetime

from codex_trading.calendar.models import CalendarConfig, CalendarFailure, digest
from codex_trading.calendar.store import CalendarStore
from codex_trading.calendar.sync import backfill
from tests.calendar.test_models import snapshot

NOW = datetime(2026, 10, 17, 12, tzinfo=UTC)
START, END = datetime(2026, 9, 28, tzinfo=UTC), datetime(2026, 10, 7, tzinfo=UTC)


def setup(tmp_path):
    return CalendarStore(tmp_path / "calendar.sqlite3"), CalendarConfig(calendar_timezone="UTC")


def save(store, week):
    snap = snapshot(
        week=week,
        events=[],
        coverage_verified=True,
        kind="RETROSPECTIVE_SCHEDULE_NOT_VINTAGE",
        covered_currencies=["USD", "EUR", "ALL"],
        collected_at=NOW,
        raw_sha256=digest(b"test"),
    )
    store.save(snap, b"test")
    return snap


def test_resume_fetches_only_missing_week_and_retains_successful_work(tmp_path):
    store, config = setup(tmp_path)
    calls = []

    def fetch(week):
        calls.append(week)
        if week == date(2026, 9, 27) and len(calls) == 2:
            raise CalendarFailure("PARSE_FAILED")
        return save(store, week)

    first = backfill(store, config, START, END, fetch, lambda: NOW)
    assert not first.complete and first.downloaded_weeks == (date(2026, 10, 4),)
    again = backfill(CalendarStore(store.path), config, START, END, fetch, lambda: NOW)
    assert again.complete and again.downloaded_weeks == (date(2026, 9, 27),)
    assert calls == [date(2026, 10, 4), date(2026, 9, 27), date(2026, 9, 27)]
    complete = backfill(
        store, config, START, END, lambda _: (_ for _ in ()).throw(AssertionError()), lambda: NOW
    )
    assert complete.complete and not complete.downloaded_weeks


def test_rejection_stops_batch_without_claiming_coverage(tmp_path):
    store, config = setup(tmp_path)

    def fetch(week):
        raise CalendarFailure("HTTP_403")

    result = backfill(store, config, START, END, fetch, lambda: NOW)
    assert not result.complete and len(result.failures) == 1 and len(result.missing_weeks) == 2


def test_batch_and_range_limits(tmp_path):
    store, config = setup(tmp_path)
    result = backfill(
        store,
        config.model_copy(update={"max_weeks": 1}),
        START,
        END,
        lambda _: (_ for _ in ()).throw(AssertionError()),
        lambda: NOW,
    )
    assert result.failures[0].reason == "RANGE_TOO_LARGE"
    times = iter([0, 100])
    result = backfill(
        store,
        config,
        START,
        END,
        lambda _: (_ for _ in ()).throw(AssertionError()),
        lambda: NOW,
        monotonic=lambda: next(times),
    )
    assert result.failures[0].reason == "BATCH_TIME_BUDGET"


def test_concurrent_completion_rechecked_before_fetch(tmp_path):
    store, config = setup(tmp_path)
    calls = []

    def fetch(week):
        calls.append(week)
        save(store, date(2026, 9, 27))
        return save(store, week)

    result = backfill(store, config, START, END, fetch, lambda: NOW)
    assert result.complete and calls == [date(2026, 10, 4)]
