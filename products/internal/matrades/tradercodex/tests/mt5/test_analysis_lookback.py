"""Actual closed candles, not elapsed slots, satisfy bounded analysis lookback."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from codex_trading.execution.analysis import collect_history_window
from codex_trading.models import Symbol
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.schemas import Availability, Completeness, Timeframe
from codex_trading.mt5.sessions import SessionWindow

from .fake import rates
from .test_history_storage import range_responses


def host(adapter, now, tmp_path, tf, target=300):
    adapter._policy.bar_anchors[tf] = now
    return SimpleNamespace(
        settings=SimpleNamespace(mt5=SimpleNamespace(read_only=adapter._policy)),
        adapter=adapter,
        config=SimpleNamespace(history_bars=target),
        history=HistoryStore(tmp_path),
        clock=lambda: now,
        scan_progress=lambda *_: None,
    )


def test_weekends_and_daily_closure_extend_window_without_fake_candles(
    scheduled_adapter, fake, now, tmp_path
):
    tf = Timeframe.H1
    item = host(scheduled_adapter, now, tmp_path, tf)
    schedule = scheduled_adapter._schedule(scheduled_adapter.mapping(Symbol.EURUSD))
    hours = tuple(SessionWindow(weekday=d, start_second=3600, end_second=86400) for d in range(5))
    schedule = schedule.model_copy(update={"windows": hours, "quote_windows": hours})
    scheduled_adapter._schedules.schedules[Symbol.EURUSD] = schedule
    start = now - 600 * tf.duration
    rows = [
        r
        for r in rates(start, 600, tf.duration)
        if schedule.quote_interval_availability(
            datetime.fromtimestamp(r["time"], UTC),
            datetime.fromtimestamp(r["time"], UTC) + tf.duration,
        )
        == Availability.OPEN
    ]
    range_responses(fake, rows)
    callbacks = []
    data, left, right, slots = collect_history_window(
        item, Symbol.EURUSD, tf, now, lambda: callbacks.append(True)
    )
    assert slots == 600 and left == start and right == now
    assert len(data.candles) >= 300
    assert data.completeness == Completeness.COMPLETE
    assert not data.missing_opens and not data.quality_issues
    assert {int(c.time.timestamp()) for c in data.candles} == {r["time"] for r in rows}
    assert len(callbacks) == 2
    requests = [a for op, a, _ in fake.calls if op == "copy_rates_range"]
    assert len(requests) == 2
    # The second sync fetches older history only, not the already acquired tail.
    assert requests[1][2] == start and requests[1][3] < requests[0][2]
    fake.calls.clear()
    collect_history_window(item, Symbol.EURUSD, tf, now)
    assert not [a for op, a, _ in fake.calls if op == "copy_rates_range"]


def test_enough_candles_does_not_expand_or_mask_an_open_session_gap(
    scheduled_adapter, fake, now, tmp_path
):
    tf = Timeframe.M1
    item = host(scheduled_adapter, now, tmp_path, tf, target=220)
    # An open-session gap requires expansion to obtain 220 actual candles. It
    # remains a gap after the larger window contains enough bars.
    rows = rates(now - 440 * tf.duration, 440, tf.duration)
    del rows[-30]
    range_responses(fake, rows)
    data, _, _, slots = collect_history_window(item, Symbol.EURUSD, tf, now)
    assert slots == 440 and len(data.candles) == 439
    assert data.completeness == Completeness.INCOMPLETE
    assert "missing_candles" in data.quality_issues
    assert len(data.missing_opens) == 1


def test_unknown_quote_schedule_is_not_certified_by_successful_warmup(
    scheduled_adapter, fake, now, tmp_path
):
    tf = Timeframe.M1
    item = host(scheduled_adapter, now, tmp_path, tf)
    schedule = scheduled_adapter._schedule(scheduled_adapter.mapping(Symbol.EURUSD))
    scheduled_adapter._schedules.schedules[Symbol.EURUSD] = schedule.model_copy(
        update={"quote_windows": None}
    )
    range_responses(fake, rates(now - 300 * tf.duration, 300, tf.duration))
    data, _, _, slots = collect_history_window(item, Symbol.EURUSD, tf, now)
    assert slots == 300 and len(data.candles) == 300
    assert data.completeness == Completeness.UNKNOWN
    assert "session_or_grid_unverified" in data.quality_issues


@pytest.mark.parametrize("available", [0, 5])
def test_empty_or_short_broker_history_stops_at_finite_cap(
    scheduled_adapter, fake, now, tmp_path, available
):
    tf = Timeframe.M1
    item = host(scheduled_adapter, now, tmp_path, tf, target=220)
    range_responses(fake, rates(now - available * tf.duration, available, tf.duration))
    callbacks = []
    data, left, right, slots = collect_history_window(
        item, Symbol.EURUSD, tf, now, lambda: callbacks.append(True)
    )
    assert slots == 2000 and right - left == 2000 * tf.duration
    assert len(callbacks) == 5  # 220, 440, 880, 1760, 2000
    assert len(data.candles) == available if data else available == 0
