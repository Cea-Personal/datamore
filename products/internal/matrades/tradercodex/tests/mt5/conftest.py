from datetime import timedelta

import pytest

from codex_trading.config import MT5Settings
from codex_trading.models import Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.policy import ReadOnlyPolicy
from codex_trading.mt5.schemas import Timeframe
from codex_trading.mt5.sessions import ScheduleFile, SessionWindow, VerifiedSchedule

from .fake import FakeMT5


@pytest.fixture
def fake(now):
    return FakeMT5(now)


@pytest.fixture
def mt5_settings(tmp_path, now):
    return MT5Settings(
        login="101",
        server="SYNTHETIC_SERVER",
        terminal_path=tmp_path / "terminal64.exe",
        read_only=ReadOnlyPolicy(
            retry_delay_seconds=0,
            max_spread_bps={Symbol.EURUSD: "5"},
            bar_anchors={Timeframe.M1: now},
        ),
    )


@pytest.fixture
def adapter(fake, mt5_settings, now):
    value = MT5ReadOnlyAdapter(mt5_settings, fake, clock=lambda: now, sleep=lambda _: None)
    value.connect()
    yield value
    value.disconnect()


@pytest.fixture
def schedule(adapter, now):
    return VerifiedSchedule(
        broker_symbol="EURUSD.a",
        server_ref=adapter.identity.server_ref,
        timezone="UTC",
        reference="SYNTHETIC_TEST_SCHEDULE_ONLY",
        valid_from=now - timedelta(days=30),
        valid_until=now + timedelta(days=30),
        windows=tuple(
            SessionWindow(weekday=day, start_second=0, end_second=86400) for day in range(5)
        ),
        quote_windows=tuple(
            SessionWindow(weekday=day, start_second=0, end_second=86400) for day in range(5)
        ),
    )


@pytest.fixture
def scheduled_adapter(fake, mt5_settings, now, schedule):
    value = MT5ReadOnlyAdapter(
        mt5_settings,
        fake,
        clock=lambda: now,
        sleep=lambda _: None,
        schedules=ScheduleFile(schedules={Symbol.EURUSD: schedule}),
    )
    value.connect()
    yield value
    value.disconnect()
