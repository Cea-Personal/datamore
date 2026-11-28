"""Explicit time-basis normalization on synthetic broker responses only."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from codex_trading.config import Settings
from codex_trading.intelligence.data import HistoryQuality, read_series
from codex_trading.intelligence.engine import closed_candles
from codex_trading.intelligence.models import BarSeries
from codex_trading.models import Provenance, Symbol
from codex_trading.mt5.adapter import MT5ReadOnlyAdapter
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.policy import ReadOnlyPolicy
from codex_trading.mt5.quality import raw_digest
from codex_trading.mt5.schemas import Candle, Completeness, Timeframe
from codex_trading.mt5.timebase import BrokerTimeBasis

from .fake import rates
from .test_records_diagnostics import deal, order, position


@pytest.mark.parametrize("month,offset", [(1, 2), (7, 3), (10, 3), (12, 2)])
def test_eet_eest_round_trip_keeps_milliseconds_and_seasonal_offsets(month, offset):
    basis = BrokerTimeBasis("Europe/Helsinki")
    stamp = datetime(2026, month, 18, 12, 0, 0, 335000, UTC)
    encoded = stamp + timedelta(hours=offset)
    assert basis.decode(encoded) == stamp
    assert basis.encode(stamp) == encoded
    assert basis.epoch(int(encoded.timestamp() * 1000), True) == stamp


@pytest.mark.parametrize(
    "stamp", [datetime(2026, 3, 29, 3, 30, tzinfo=UTC), datetime(2026, 10, 25, 3, 30, tzinfo=UTC)]
)
def test_nonexistent_or_ambiguous_broker_wall_time_is_rejected(stamp):
    with pytest.raises(MT5Error) as failure:
        BrokerTimeBasis("Europe/Helsinki").decode(stamp)
    assert failure.value.kind == ErrorKind.DATA_QUALITY


def test_known_utc_cannot_encode_an_ambiguous_broker_range():
    with pytest.raises(MT5Error):
        BrokerTimeBasis("Europe/Helsinki").encode(datetime(2026, 10, 25, 0, 30, tzinfo=UTC))


@pytest.mark.parametrize(
    "start,end",
    [
        (datetime(2026, 3, 28, tzinfo=UTC), datetime(2026, 3, 30, tzinfo=UTC)),
        (datetime(2026, 10, 24, tzinfo=UTC), datetime(2026, 10, 26, tzinfo=UTC)),
        (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC)),
    ],
)
def test_range_endpoints_use_their_own_seasonal_offset(start, end):
    basis = BrokerTimeBasis("Europe/Helsinki")
    left, right = basis.interval(start, end)
    assert basis.decode(left) == start and basis.decode(right) == end
    assert left < right


def test_utc_default_does_not_shift_or_restrict_existing_ranges(now):
    basis = BrokerTimeBasis()
    assert basis.decode(now) == basis.encode(now) == now
    assert basis.interval(now - timedelta(days=1000), now) == (now - timedelta(days=1000), now)


@pytest.mark.parametrize(
    "anchor,now,expected",
    [
        (
            datetime(2026, 10, 19, 21, tzinfo=UTC),
            datetime(2026, 10, 26, 22, 30, tzinfo=UTC),
            datetime(2026, 10, 26, 22, tzinfo=UTC),
        ),
        (
            datetime(2026, 3, 20, 22, tzinfo=UTC),
            datetime(2026, 3, 30, 21, 30, tzinfo=UTC),
            datetime(2026, 3, 30, 21, tzinfo=UTC),
        ),
    ],
)
def test_daily_worker_boundary_follows_broker_midnight_after_dst(anchor, now, expected):
    basis = BrokerTimeBasis("Europe/Helsinki")
    boundary = basis.floor(now, anchor, Timeframe.D1.duration)
    assert boundary == expected and boundary <= now
    assert basis.encode(boundary).hour == 0
    assert basis.advance(boundary, Timeframe.D1.duration) > now


def test_utc_worker_boundary_is_unchanged(now):
    anchor = now - timedelta(days=30)
    assert BrokerTimeBasis().floor(now + timedelta(minutes=17), anchor, timedelta(hours=1)) == now


def test_zero_candle_duration_is_rejected(now):
    with pytest.raises(MT5Error) as error:
        BrokerTimeBasis().floor(now, now, timedelta(0))
    assert error.value.kind == ErrorKind.CONFIGURATION


def test_unreferenced_or_unknown_timezone_cannot_be_enabled():
    with pytest.raises(ValidationError):
        ReadOnlyPolicy(broker_time_zone="Europe/Helsinki")
    with pytest.raises(ValidationError):
        ReadOnlyPolicy(broker_time_zone="NOT_A_ZONE", broker_time_reference="SYNTHETIC")


@pytest.fixture
def broker_local(fake, mt5_settings, now):
    settings = mt5_settings.model_copy(
        update={
            "read_only": ReadOnlyPolicy(
                retry_delay_seconds=0,
                broker_time_zone="Europe/Helsinki",
                broker_time_reference="SYNTHETIC_TEST_ONLY",
            )
        }
    )
    fake.tick["time"] += 7200
    fake.tick["time_msc"] += 7200000
    with MT5ReadOnlyAdapter(settings, fake, clock=lambda: now) as adapter:
        yield adapter


def test_current_quote_and_clock_report_normalize_without_relaxing_bounds(broker_local, now):
    quote = broker_local.current_quote(Symbol.EURUSD)
    assert quote.tick.time == now
    observation = broker_local.clock_diagnostic(Symbol.EURUSD)
    assert observation["tick_minus_windows_seconds"] == 7200
    assert observation["normalized_tick_minus_windows_seconds"] == 0
    assert observation["status"] == "WITHIN_CLOCK_BOUNDS"
    assert not observation["executable"]
    assert observation["clock_tolerance_seconds"] == 1
    assert observation["quote_max_age_seconds"] == 5


@pytest.mark.parametrize(
    "seconds,kind", [(10, ErrorKind.DATA_QUALITY), (-20, ErrorKind.STALE_PRICE)]
)
def test_bad_age_is_still_rejected_after_normalization(broker_local, fake, seconds, kind):
    fake.tick["time"] += seconds
    fake.tick["time_msc"] += seconds * 1000
    with pytest.raises(MT5Error) as failure:
        broker_local.current_quote(Symbol.EURUSD)
    assert failure.value.kind == kind
    assert broker_local.quote(Symbol.EURUSD) is None


def test_history_normalizes_rows_queries_and_incomplete_bars(broker_local, fake, now, adapter):
    start, end = now - timedelta(minutes=3), now - timedelta(seconds=30)
    fake.rate_rows = rates(start + timedelta(hours=2), 3)
    batch = broker_local.history(Symbol.EURUSD, Timeframe.M1, start, end)
    assert [candle.time for candle in batch.candles] == [start, start + timedelta(minutes=1)]
    assert batch.excluded_incomplete == 1
    assert batch.raw_sha256 == raw_digest(fake.rate_rows)
    args = next(args for op, args, _ in fake.calls if op == "copy_rates_range")
    assert args[2] == start + timedelta(hours=2)
    assert args[3] == end + timedelta(hours=2) - timedelta(microseconds=1)
    assert broker_local.history_policy_digest() != adapter.history_policy_digest()


def test_tick_range_uses_encoded_query_and_returns_utc(broker_local, fake, now):
    fake.tick_rows = [
        dict(fake.tick, time=fake.tick["time"] - 1, time_msc=fake.tick["time_msc"] - 750)
    ]
    tick = broker_local.ticks(Symbol.EURUSD, now - timedelta(seconds=1), now)[0]
    assert tick.time == now - timedelta(milliseconds=750)
    args = next(args for op, args, _ in fake.calls if op == "copy_ticks_range")
    assert args[1] == now + timedelta(hours=2) - timedelta(seconds=1)
    assert args[2] == now + timedelta(hours=2) - timedelta(microseconds=1)


def test_account_history_positions_orders_and_deals_share_utc_basis(broker_local, fake, now):
    for attribute, row in (
        ("position_rows", position(now)),
        ("order_rows", order(now)),
        ("deal_rows", deal(now)),
    ):
        for key in row:
            if key.endswith("msc") and row[key]:
                row[key] += 7200000
        setattr(fake, attribute, [row])
    assert broker_local.positions()[0].updated_at == now
    assert broker_local.pending_orders()[0].setup_at == now - timedelta(seconds=1)
    assert broker_local.historical_orders(now - timedelta(days=1), now)[0].done_at is None
    assert broker_local.historical_deals(now - timedelta(days=1), now)[0].time == now - timedelta(
        milliseconds=500
    )
    for operation in ("history_orders_get", "history_deals_get"):
        args = next(args for op, args, _ in fake.calls if op == operation)
        assert args == (
            now - timedelta(days=1) + timedelta(hours=2),
            now + timedelta(hours=2) - timedelta(microseconds=1),
        )


def test_explicit_timezone_settings_load_from_dotenv(tmp_path):
    path = tmp_path / "local.env"
    path.write_text(
        "CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_ZONE=Europe/Helsinki\n"
        "CODEX_TRADING_MT5__READ_ONLY__BROKER_TIME_REFERENCE=SYNTHETIC\n"
    )
    assert Settings(_env_file=path).mt5.read_only.broker_time_zone == "Europe/Helsinki"


@pytest.mark.parametrize(
    "month,day,start,end,hours",
    [
        (3, 28, datetime(2026, 3, 27, 22, tzinfo=UTC), datetime(2026, 3, 30, 21, tzinfo=UTC), 23),
        (
            10,
            24,
            datetime(2026, 10, 23, 21, tzinfo=UTC),
            datetime(2026, 10, 26, 22, tzinfo=UTC),
            25,
        ),
    ],
)
def test_daily_history_grid_and_close_boundaries_follow_dst(
    fake, mt5_settings, tmp_path, month, day, start, end, hours
):
    settings = mt5_settings.model_copy(
        update={
            "read_only": ReadOnlyPolicy(
                broker_time_zone="Europe/Helsinki",
                broker_time_reference="SYNTHETIC_TEST_ONLY",
            )
        }
    )
    fake.rate_rows = rates(datetime(2026, month, day, tzinfo=UTC), 3, timedelta(days=1))
    with MT5ReadOnlyAdapter(settings, fake, clock=lambda: end) as adapter:
        batch = adapter.history(Symbol.EURUSD, Timeframe.D1, start, end)
        store = HistoryStore(tmp_path / "history")
        manifest = store.save(batch, adapter.history_policy_digest())
    assert len(batch.candles) == 3 and not batch.missing_opens
    assert batch.candles[2].time - batch.candles[1].time == timedelta(hours=hours)
    assert store.read(manifest) == batch.candles
    series = read_series(store, batch.identity.account_ref, Symbol.EURUSD, Timeframe.D1, end)
    assert series is not None and series.candles == batch.candles
    revalidated = read_series(
        store,
        batch.identity.account_ref,
        Symbol.EURUSD,
        Timeframe.D1,
        end,
        window=(start, end),
        quality=HistoryQuality(
            manifest.policy_sha256, None, start, BrokerTimeBasis("Europe/Helsinki")
        ),
    )
    assert revalidated.candles == batch.candles
    assert revalidated.completeness == Completeness.UNKNOWN  # No verified quote schedule.


@pytest.mark.parametrize(
    "month,start,now,closed",
    [
        (3, datetime(2026, 3, 28, 22, tzinfo=UTC), datetime(2026, 3, 29, 21, 30, tzinfo=UTC), True),
        (
            10,
            datetime(2026, 10, 24, 21, tzinfo=UTC),
            datetime(2026, 10, 25, 21, 30, tzinfo=UTC),
            False,
        ),
    ],
)
def test_23_hour_day_closes_but_25_hour_day_stays_incomplete(
    fake, mt5_settings, month, start, now, closed
):
    settings = mt5_settings.model_copy(
        update={
            "read_only": ReadOnlyPolicy(
                broker_time_zone="Europe/Helsinki",
                broker_time_reference="SYNTHETIC_TEST_ONLY",
            )
        }
    )
    raw_start = BrokerTimeBasis("Europe/Helsinki").encode(start)
    fake.rate_rows = rates(raw_start, 1, timedelta(days=1))
    with MT5ReadOnlyAdapter(settings, fake, clock=lambda: now) as adapter:
        batch = adapter.history(Symbol.EURUSD, Timeframe.D1, start, now)
    assert bool(batch.candles) is closed
    assert batch.excluded_incomplete == int(not closed)


def test_replay_cannot_see_a_25_hour_candle_after_only_24_hours():
    opening = datetime(2026, 10, 24, 21, tzinfo=UTC)
    closing = datetime(2026, 10, 25, 22, tzinfo=UTC)
    candle = Candle(
        time=opening,
        closed_at=closing,
        open=1,
        high=2,
        low=1,
        close=2,
        tick_volume=1,
        real_volume=0,
        spread_points=1,
    )
    series = BarSeries(
        symbol=Symbol.EURUSD,
        timeframe=Timeframe.D1,
        candles=(candle,),
        completeness=Completeness.COMPLETE,
        source=Provenance(
            provider="SYNTHETIC",
            dataset_id="fixture",
            record_id="dst",
            observed_at=closing,
            received_at=closing,
            sha256="a" * 64,
        ),
    )
    assert closed_candles(series, opening + timedelta(hours=24, minutes=30), replay=True) == ()
    assert closed_candles(series, closing, replay=True) == (candle,)
    with pytest.raises(ValidationError):
        BarSeries.model_validate(
            series.model_copy(
                update={"available_at": (opening + timedelta(hours=24),)}
            ).model_dump()
        )
