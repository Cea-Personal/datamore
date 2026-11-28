from datetime import timedelta

import pandas as pd
import pytest

from codex_trading.models import Symbol
from codex_trading.mt5.errors import ErrorKind, MT5Error
from codex_trading.mt5.history import HistoryStore, HistorySynchronizer, uncovered_intervals
from codex_trading.mt5.schemas import Completeness, Timeframe

from .fake import rates


def range_responses(fake, all_rows):
    def hook(operation):
        if operation == "copy_rates_range":
            _, args, _ = fake.calls[-1]
            fake.rate_rows = [
                row for row in all_rows if args[2].timestamp() <= row["time"] <= args[3].timestamp()
            ]

    fake.hook = hook


def test_parquet_round_trip_metadata_and_nullable_real_volume(
    scheduled_adapter, fake, now, tmp_path
):
    start = now - timedelta(minutes=3)
    fake.rate_rows = rates(start, 3)
    del fake.rate_rows[1]["real_volume"]
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    store = HistoryStore(tmp_path)
    manifest = store.save(batch, scheduled_adapter.history_policy_digest())
    assert store.read(manifest) == batch.candles
    assert manifest.completeness == Completeness.COMPLETE
    assert manifest.broker == "SYNTHETIC_BROKER"
    assert manifest.mapping.broker_symbol == "EURUSD.a"
    assert manifest.interval_start == start and manifest.interval_end == now
    assert "SYNTHETIC_SERVER" not in manifest.model_dump_json()
    assert "login" not in manifest.model_dump_json()
    assert store.manifests(batch.identity.account_ref, Symbol.EURUSD, Timeframe.M1) == (manifest,)
    frame = pd.read_parquet(next(tmp_path.rglob("*.parquet")))
    assert frame["open"].iloc[0] == "1.1"


def test_incremental_sync_does_not_repeat_coverage(scheduled_adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=8)
    range_responses(fake, rates(start, 8))
    sync = HistorySynchronizer(scheduled_adapter, HistoryStore(tmp_path))
    first = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now - timedelta(minutes=2), chunk_bars=2)
    assert (first.downloaded_chunks, first.written_rows) == (3, 6)
    second = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=3)
    assert (second.downloaded_chunks, second.written_rows) == (1, 2)
    assert sync.sync(Symbol.EURUSD, Timeframe.M1, start, now).downloaded_chunks == 0
    assert sum(op == "copy_rates_range" for op, _, _ in fake.calls) == 4


def test_resume_after_interruption(scheduled_adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=6)
    all_rows = rates(start, 6)
    range_responses(fake, all_rows)
    fake.failures["copy_rates_range"].extend([None, -4])
    store = HistoryStore(tmp_path)
    sync = HistorySynchronizer(scheduled_adapter, store)
    with pytest.raises(MT5Error):
        sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=2)
    assert (
        len(store.manifests(scheduled_adapter.identity.account_ref, Symbol.EURUSD, Timeframe.M1))
        == 1
    )
    fake.calls.clear()
    result = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=2)
    assert (result.downloaded_chunks, result.written_rows) == (2, 4)
    first_download = next(args[2] for op, args, _ in fake.calls if op == "copy_rates_range")
    assert first_download == start + timedelta(minutes=2)


def test_only_incomplete_chunk_retried(scheduled_adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=4)
    all_rows = rates(start, 4)
    range_responses(fake, [row for index, row in enumerate(all_rows) if index != 1])
    sync = HistorySynchronizer(scheduled_adapter, HistoryStore(tmp_path))
    first = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=2)
    assert first.manifests[0].completeness == Completeness.INCOMPLETE
    range_responses(fake, all_rows)
    result = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, chunk_bars=2)
    assert result.downloaded_chunks == 1
    assert all(item.completeness == Completeness.COMPLETE for item in result.manifests)


def test_unknown_completeness_stays_explicit_and_resumes(adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=2)
    range_responses(fake, rates(start, 2))
    sync = HistorySynchronizer(adapter, HistoryStore(tmp_path))
    first = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now)
    assert first.manifests[0].completeness == Completeness.UNKNOWN
    assert sync.sync(Symbol.EURUSD, Timeframe.M1, start, now).downloaded_chunks == 0


def test_changed_validation_policy_refetches(adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=2)
    range_responses(fake, rates(start, 2))
    sync = HistorySynchronizer(adapter, HistoryStore(tmp_path))
    sync.sync(Symbol.EURUSD, Timeframe.M1, start, now)
    adapter._policy.bar_anchors[Timeframe.M5] = now
    assert sync.sync(Symbol.EURUSD, Timeframe.M1, start, now).downloaded_chunks == 1


def test_operational_policy_change_does_not_repeat_history(adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=2)
    range_responses(fake, rates(start, 2))
    store = HistoryStore(tmp_path)
    sync = HistorySynchronizer(adapter, store)
    sync.sync(Symbol.EURUSD, Timeframe.M1, start, now)
    adapter._policy = adapter._policy.model_copy(
        update={"retry_attempts": 2, "quote_max_age_seconds": 4}
    )
    assert sync.sync(Symbol.EURUSD, Timeframe.M1, start, now).downloaded_chunks == 0


@pytest.mark.parametrize("damage", ["corrupt", "missing"])
def test_storage_integrity_failure_is_not_skipped(adapter, fake, now, tmp_path, damage):
    start = now - timedelta(minutes=1)
    fake.rate_rows = rates(start, 1)
    sync = HistorySynchronizer(adapter, HistoryStore(tmp_path))
    sync.sync(Symbol.EURUSD, Timeframe.M1, start, now)
    path = next(tmp_path.rglob("*.parquet"))
    if damage == "corrupt":
        path.write_bytes(b"corrupted")
    else:
        path.unlink()
    fake.calls.clear()
    with pytest.raises(MT5Error) as failure:
        sync.sync(Symbol.EURUSD, Timeframe.M1, start, now)
    assert failure.value.kind == ErrorKind.STORAGE
    assert not any(op == "copy_rates_range" for op, _, _ in fake.calls)


def test_failed_write_never_advances_checkpoint(adapter, fake, now, tmp_path, monkeypatch):
    start = now - timedelta(minutes=1)
    fake.rate_rows = rates(start, 1)
    store = HistoryStore(tmp_path)
    batch = adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)

    def disk_full(*args, **kwargs):
        raise OSError("synthetic disk full")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", disk_full)
    with pytest.raises(MT5Error) as failure:
        store.save(batch, adapter.history_policy_digest())
    assert failure.value.kind == ErrorKind.STORAGE
    assert store.manifests(adapter.identity.account_ref, Symbol.EURUSD, Timeframe.M1) == ()
    assert not list(tmp_path.rglob("*.partial"))
    assert not list(tmp_path.rglob("*.parquet"))


def test_orphan_file_is_not_coverage(adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=1)
    fake.rate_rows = rates(start, 1)
    (tmp_path / "orphan.parquet").write_bytes(b"not a checkpoint")
    result = HistorySynchronizer(adapter, HistoryStore(tmp_path)).sync(
        Symbol.EURUSD, Timeframe.M1, start, now
    )
    assert result.downloaded_chunks == 1


def test_symbol_change_refuses_history_merge(adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=1)
    fake.rate_rows = rates(start, 1)
    sync = HistorySynchronizer(adapter, HistoryStore(tmp_path))
    sync.sync(Symbol.EURUSD, Timeframe.M1, start, now)
    fake.symbols[0]["name"] = "EURUSD.changed"
    with pytest.raises(MT5Error) as failure:
        sync.sync(Symbol.EURUSD, Timeframe.M1, start, now)
    assert failure.value.kind == ErrorKind.SYMBOL_MAPPING


def test_overlapping_coverage_subtraction(now):
    def point(minute):
        return now + timedelta(minutes=minute)

    assert uncovered_intervals(
        point(0),
        point(10),
        [(point(-5), point(2)), (point(1), point(4)), (point(6), point(8)), (point(12), point(20))],
    ) == [(point(4), point(6)), (point(8), point(10))]
