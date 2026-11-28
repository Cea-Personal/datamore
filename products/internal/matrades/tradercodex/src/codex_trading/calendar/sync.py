"""Missing-week planner/resume loop adapted from the exported backfill service."""

import time
from collections.abc import Callable
from datetime import date, datetime

from codex_trading.calendar.models import (
    BackfillFailure,
    BackfillResult,
    CalendarConfig,
    CalendarFailure,
    CalendarSnapshot,
)
from codex_trading.calendar.store import CalendarStore, required_weeks


def backfill(
    store: CalendarStore,
    config: CalendarConfig,
    start: datetime,
    end: datetime,
    fetch: Callable[[date], CalendarSnapshot],
    clock: Callable[[], datetime],
    monotonic: Callable[[], float] = time.monotonic,
) -> BackfillResult:
    if not config.calendar_timezone:
        raise ValueError("verified calendar timezone required")
    weeks = required_weeks(start, end, config.calendar_timezone)

    def missing() -> tuple[date, ...]:
        latest = store.latest_by_week(clock())
        return tuple(w for w in weeks if w not in latest or not latest[w].coverage_verified)

    initial = missing()
    reused = tuple(w for w in weeks if w not in initial)
    failures: list[BackfillFailure] = []
    downloaded = []
    if len(initial) > config.max_weeks:
        return BackfillResult(
            requested_weeks=weeks,
            reused_weeks=reused,
            missing_weeks=initial,
            failures=(BackfillFailure(week=initial[-1], reason="RANGE_TOO_LARGE"),),
        )
    deadline = monotonic() + config.batch_budget_seconds
    for week in reversed(initial):
        if week not in missing():
            reused += (week,)
            continue
        if monotonic() >= deadline:
            failures.append(BackfillFailure(week=week, reason="BATCH_TIME_BUDGET"))
            break
        try:
            snapshot = fetch(week)
            if snapshot.week != week:
                raise ValueError("backfill returned another week")
            downloaded.append(week)
        except (CalendarFailure, ValueError, OSError) as error:
            code = error.code if isinstance(error, CalendarFailure) else "DATA_OR_STORAGE_INVALID"
            failures.append(BackfillFailure(week=week, reason=code))
            if code in {"HTTP_401", "HTTP_403", "HTTP_429", "COOLDOWN", "FAILURE_LIMIT"}:
                break
    remaining = missing()
    return BackfillResult(
        requested_weeks=weeks,
        downloaded_weeks=tuple(downloaded),
        reused_weeks=reused,
        missing_weeks=remaining,
        failures=tuple(failures),
        complete=not remaining,
    )
