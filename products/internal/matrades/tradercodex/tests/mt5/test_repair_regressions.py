"""Regression evidence for the 24 October audit; only synthetic broker data."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from codex_trading.intelligence.data import read_series
from codex_trading.models import Symbol
from codex_trading.mt5.history import HistoryStore, HistorySynchronizer
from codex_trading.mt5.quality import candle_quality
from codex_trading.mt5.schemas import Completeness, Timeframe
from codex_trading.mt5.sessions import SessionWindow, VerifiedSchedule
from codex_trading.mt5.timebase import BrokerTimeBasis
from tests.mt5.fake import rates
from tests.mt5.test_history_storage import range_responses


@pytest.mark.parametrize("tf", [Timeframe.H1, Timeframe.M15, Timeframe.M5])
@pytest.mark.parametrize(
    "start,end",
    [
        (datetime(2026, 3, 28, 22, tzinfo=UTC), datetime(2026, 3, 29, 21, tzinfo=UTC)),
        (datetime(2026, 10, 24, 21, tzinfo=UTC), datetime(2026, 10, 25, 22, tzinfo=UTC)),
    ],
)
def test_verified_closed_dst_grid_is_complete_without_inventing_bars(start, end, tf):
    windows = tuple(SessionWindow(weekday=d, start_second=0, end_second=86400) for d in range(5))
    schedule = VerifiedSchedule(
        broker_symbol="SYNTHETIC",
        server_ref="a" * 64,
        timezone="Europe/Helsinki",
        reference="SYNTHETIC_CLOSED_SUNDAY",
        valid_from=start,
        valid_until=end,
        windows=windows,
        quote_windows=windows,
    )
    candles, status, missing, excluded, issues = candle_quality(
        [], tf, start, end, end, schedule, start, 400, time_basis=BrokerTimeBasis("Europe/Helsinki")
    )
    assert (candles, status, missing, excluded, issues) == ((), Completeness.COMPLETE, (), 0, ())


def test_refresh_preserves_prior_receipt_generation(scheduled_adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=2)
    fake.rate_rows = rates(start, 2)
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    store = HistoryStore(tmp_path)
    first = store.save(batch, scheduled_adapter.history_policy_digest())
    before = read_series(store, first.account_ref, Symbol.EURUSD, Timeframe.M1, now)
    second = store.save(
        batch.model_copy(update={"collected_at": now + timedelta(seconds=1)}), first.policy_sha256
    )
    assert read_series(store, first.account_ref, Symbol.EURUSD, Timeframe.M1, now) == before
    generations = store.manifests(
        first.account_ref, Symbol.EURUSD, Timeframe.M1, all_generations=True
    )
    assert generations == (first, second)


def test_recent_window_never_reads_unrelated_parquet(
    scheduled_adapter, fake, now, tmp_path, monkeypatch
):
    start = now - timedelta(minutes=6)
    range_responses(fake, rates(start, 6))
    store = HistoryStore(tmp_path)
    sync = HistorySynchronizer(scheduled_adapter, store)
    sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=2)
    calls, original = [], store.read

    def read(manifest):
        calls.append(manifest.parquet_file)
        return original(manifest)

    monkeypatch.setattr(store, "read", read)
    sync.sync(Symbol.EURUSD, Timeframe.M1, now - timedelta(minutes=2), now)
    data = read_series(
        store,
        scheduled_adapter.identity.account_ref,
        Symbol.EURUSD,
        Timeframe.M1,
        now,
        window=(now - timedelta(minutes=2), now),
    )
    assert len(data.candles) == 2
    assert len(calls) == 2 and len(set(calls)) == 1


def test_v1_catalog_migrates_preserving_payload_and_receipt(scheduled_adapter, fake, now, tmp_path):
    fake.rate_rows = rates(now - timedelta(minutes=2), 2)
    store = HistoryStore(tmp_path)
    manifest = store.save(
        scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, now - timedelta(minutes=2), now),
        scheduled_adapter.history_policy_digest(),
    )
    directory = tmp_path / manifest.account_ref / "EURUSD" / "M1"
    with sqlite3.connect(directory / "catalog.sqlite3") as db:
        db.execute("DROP TABLE chunks")
        db.execute(
            "CREATE TABLE chunks(interval_start TEXT, interval_end TEXT, payload TEXT, "
            "PRIMARY KEY(interval_start,interval_end))"
        )
        db.execute(
            "INSERT INTO chunks VALUES(?,?,?)",
            (
                manifest.interval_start.isoformat(),
                manifest.interval_end.isoformat(),
                manifest.model_dump_json(),
            ),
        )
        db.execute("PRAGMA user_version=1")
    assert store.manifests(manifest.account_ref, Symbol.EURUSD, Timeframe.M1) == (manifest,)


def test_download_request_budget_resumes_without_repeating(scheduled_adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=6)
    range_responses(fake, rates(start, 6))
    sync = HistorySynchronizer(scheduled_adapter, HistoryStore(tmp_path))
    first = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=2, max_chunks=1)
    second = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=2, max_chunks=2)
    assert first.downloaded_chunks == 1 and second.downloaded_chunks == 2
    assert sync.sync(Symbol.EURUSD, Timeframe.M1, start, now).downloaded_chunks == 0
