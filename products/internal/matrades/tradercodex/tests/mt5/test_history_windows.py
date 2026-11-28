"""Revalidate bounded cached windows without certifying gaps or unknown sessions."""

from datetime import timedelta

import pytest

from codex_trading.intelligence.data import HistoryQuality, read_series
from codex_trading.models import Symbol
from codex_trading.mt5.history import HistoryStore, HistorySynchronizer
from codex_trading.mt5.schemas import Completeness, Timeframe

from .fake import rates
from .test_history_storage import range_responses


def load(store, adapter, now, start, *, quality=None, end=None):
    return read_series(
        store,
        adapter.identity.account_ref,
        Symbol.EURUSD,
        Timeframe.M1,
        now,
        window=(start, end or now),
        quality=quality
        or HistoryQuality(
            adapter.history_policy_digest(),
            adapter._schedule(adapter.mapping(Symbol.EURUSD)),
            adapter._policy.bar_anchors[Timeframe.M1],
            adapter.broker_time_basis,
        ),
    )


def test_old_chunk_label_cannot_poison_a_verified_recent_window(
    scheduled_adapter, fake, now, tmp_path
):
    start = now - timedelta(minutes=6)
    schedule = scheduled_adapter._schedule(scheduled_adapter.mapping(Symbol.EURUSD))
    scheduled_adapter._schedules.schedules[Symbol.EURUSD] = schedule.model_copy(
        update={"valid_from": now - timedelta(minutes=2)}
    )
    fake.rate_rows = rates(start, 6)
    store = HistoryStore(tmp_path)
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    assert batch.completeness == Completeness.UNKNOWN
    manifest = store.save(batch, scheduled_adapter.history_policy_digest())
    original = read_series(store, manifest.account_ref, Symbol.EURUSD, Timeframe.M1, now)
    assert original.completeness == Completeness.UNKNOWN
    recent = load(store, scheduled_adapter, now, now - timedelta(minutes=2))
    assert recent.completeness == Completeness.COMPLETE
    assert len(recent.candles) == 2 and not recent.quality_issues
    assert recent.source.record_id.startswith("validated-window:")
    still_unknown = load(store, scheduled_adapter, now, start)
    assert still_unknown.completeness == Completeness.UNKNOWN
    assert "session_or_grid_unverified" in still_unknown.quality_issues
    assert store.manifests(manifest.account_ref, Symbol.EURUSD, Timeframe.M1) == (manifest,)


def test_acquired_gaps_are_preserved_while_continuous_sync_only_appends(
    scheduled_adapter, fake, now, tmp_path
):
    start = now - timedelta(minutes=5)
    all_rows = rates(start, 5)
    range_responses(fake, [row for i, row in enumerate(all_rows) if i != 1])
    store = HistoryStore(tmp_path)
    sync = HistorySynchronizer(scheduled_adapter, store)
    initial = sync.sync(
        Symbol.EURUSD, Timeframe.M1, start, now - timedelta(minutes=1), retry_incomplete=False
    )
    assert initial.downloaded_chunks == 1
    assert initial.manifests[0].completeness == Completeness.INCOMPLETE
    fake.calls.clear()
    appended = sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, retry_incomplete=False)
    requests = [args for op, args, _ in fake.calls if op == "copy_rates_range"]
    assert appended.downloaded_chunks == 1 and appended.written_rows == 1
    assert len(requests) == 1 and requests[0][2] == now - timedelta(minutes=1)
    assert (
        sync.sync(Symbol.EURUSD, Timeframe.M1, start, now, retry_incomplete=False).downloaded_chunks
        == 0
    )
    selected = load(store, scheduled_adapter, now, start)
    assert selected.completeness == Completeness.INCOMPLETE
    assert selected.missing_opens == (start + timedelta(minutes=1),)
    assert "missing_candles" in selected.quality_issues
    assert (
        load(store, scheduled_adapter, now, start + timedelta(minutes=2)).completeness
        == Completeness.COMPLETE
    )
    # Explicit operator repair retains the original retry behavior.
    range_responses(fake, all_rows)
    assert sync.sync(Symbol.EURUSD, Timeframe.M1, start, now).downloaded_chunks == 1
    assert load(store, scheduled_adapter, now, start).completeness == Completeness.COMPLETE


def test_revalidation_cannot_fill_an_unrequested_interval(scheduled_adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=4)
    store = HistoryStore(tmp_path)
    fake.rate_rows = rates(start, 2)
    store.save(
        scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, start + timedelta(minutes=2)),
        scheduled_adapter.history_policy_digest(),
    )
    selected = load(store, scheduled_adapter, now, start)
    assert selected.completeness == Completeness.UNKNOWN
    assert "history_request_coverage_missing" in selected.quality_issues
    assert len(selected.missing_opens) == 2


@pytest.mark.parametrize("evidence", ["no_schedule", "no_anchor"])
def test_absent_evidence_never_establishes_completeness(
    scheduled_adapter, fake, now, tmp_path, evidence
):
    start = now - timedelta(minutes=2)
    store = HistoryStore(tmp_path)
    fake.rate_rows = rates(start, 2)
    store.save(
        scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now),
        scheduled_adapter.history_policy_digest(),
    )
    quality = HistoryQuality(
        scheduled_adapter.history_policy_digest(),
        None
        if evidence == "no_schedule"
        else scheduled_adapter._schedule(scheduled_adapter.mapping(Symbol.EURUSD)),
        None if evidence == "no_anchor" else now,
        scheduled_adapter.broker_time_basis,
    )
    selected = load(store, scheduled_adapter, now, start, quality=quality)
    assert selected.completeness == Completeness.UNKNOWN
    assert selected.quality_issues == ("session_or_grid_unverified",)


def test_revalidation_filters_policy_generations_and_future_receipts(
    scheduled_adapter, fake, now, tmp_path
):
    start = now - timedelta(minutes=3)
    fake.rate_rows = rates(start, 3)
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now)
    store = HistoryStore(tmp_path)
    store.save(batch, "b" * 64)
    assert load(store, scheduled_adapter, now, start) is None
    current = scheduled_adapter.history_policy_digest()
    # A newer policy only acquired the final two bars. Do not fill from the old policy.
    new_batch = batch.model_copy(
        update={"requested_start": start + timedelta(minutes=1), "candles": batch.candles[1:]}
    )
    store.save(new_batch, current)
    selected = load(store, scheduled_adapter, now, start)
    assert len(selected.candles) == 2
    assert selected.completeness == Completeness.UNKNOWN
    assert "history_request_coverage_missing" in selected.quality_issues
    later = batch.model_copy(update={"collected_at": now + timedelta(minutes=1)})
    store.save(later, current)
    before = load(store, scheduled_adapter, now, start)
    assert len(before.candles) == 2 and before.completeness == Completeness.UNKNOWN
    after = load(store, scheduled_adapter, now + timedelta(minutes=1), start, end=now)
    assert len(after.candles) == 3 and after.completeness == Completeness.COMPLETE


@pytest.mark.parametrize("field,value", [("broker_symbol", "WRONG"), ("server_ref", "f" * 64)])
def test_wrong_schedule_identity_cannot_certify_cached_history(
    scheduled_adapter, fake, now, tmp_path, field, value
):
    start = now - timedelta(minutes=2)
    fake.rate_rows = rates(start, 2)
    store = HistoryStore(tmp_path)
    store.save(
        scheduled_adapter.history(Symbol.EURUSD, Timeframe.M1, start, now),
        scheduled_adapter.history_policy_digest(),
    )
    quality = HistoryQuality(
        scheduled_adapter.history_policy_digest(),
        scheduled_adapter._schedule(scheduled_adapter.mapping(Symbol.EURUSD)).model_copy(
            update={field: value}
        ),
        now,
        scheduled_adapter.broker_time_basis,
    )
    with pytest.raises(ValueError, match="identity"):
        load(store, scheduled_adapter, now, start, quality=quality)


def test_revalidation_requires_bounded_past_window(scheduled_adapter, now, tmp_path):
    store = HistoryStore(tmp_path)
    quality = HistoryQuality("a" * 64, None, now, scheduled_adapter.broker_time_basis)
    with pytest.raises(ValueError, match="explicit analysis window"):
        read_series(
            store,
            scheduled_adapter.identity.account_ref,
            Symbol.EURUSD,
            Timeframe.M1,
            now,
            quality=quality,
        )
    with pytest.raises(ValueError, match="cutoff"):
        load(store, scheduled_adapter, now, now, end=now + timedelta(minutes=1))
