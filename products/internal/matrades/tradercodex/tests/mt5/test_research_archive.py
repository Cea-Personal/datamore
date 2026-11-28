import hashlib
import json
import zipfile
from datetime import timedelta

import pytest

from codex_trading.intelligence.models import IntelligencePolicy
from codex_trading.models import Symbol
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.schemas import Timeframe
from codex_trading.operations.research_data import export_archive, import_archive, inspect_archive
from codex_trading.strategies.registry import draft_manifest
from codex_trading.strategies.research import register, run
from tests.mt5.fake import rates


@pytest.fixture
def dataset(scheduled_adapter, fake, now, tmp_path):
    start = now - timedelta(minutes=30)
    scheduled_adapter._policy.bar_anchors[Timeframe.M15] = now
    fake.rate_rows = rates(start, 2, timedelta(minutes=15))
    batch = scheduled_adapter.history(Symbol.EURUSD, Timeframe.M15, start, now)
    store = HistoryStore(tmp_path / "broker-cache")
    store.save(batch, scheduled_adapter.history_policy_digest())
    path = export_archive(
        store,
        batch.identity.account_ref,
        batch.identity.server_ref,
        start - timedelta(days=730),
        now,
        now,
        tmp_path / "history.zip",
    )
    return path, batch


@pytest.fixture
def research_inputs(tmp_path):
    # Never read the operator's Windows registry, approvals or configuration.
    directory = tmp_path / "input-config"
    directory.mkdir()
    registry, policy = directory / "registry.json", directory / "policy.json"
    registry.write_text(draft_manifest().model_dump_json())
    policy.write_text(IntelligencePolicy().model_dump_json())
    return registry, policy


def test_archive_roundtrip_preserves_evidence_and_excludes_environment(dataset, tmp_path):
    path, batch = dataset
    manifest = inspect_archive(path)
    assert manifest.account_ref == batch.identity.account_ref
    assert manifest.credentials_included is False and manifest.incomplete_inputs
    with zipfile.ZipFile(path) as archive:
        assert not any(".env" in name or "config" in name for name in archive.namelist())
    imported = import_archive(path, tmp_path / "research")
    stored = HistoryStore(imported / "history").manifests(
        batch.identity.account_ref, Symbol.EURUSD, Timeframe.M15
    )
    assert len(stored) == 1 and stored[0].collected_at == batch.collected_at
    with pytest.raises(ValueError, match="already imported"):
        import_archive(path, tmp_path / "research")


@pytest.mark.parametrize(
    "member", ["../.env.windows", "/etc/passwd", "C:/secret", "config/worker.json", "x\\secret"]
)
def test_unsafe_archive_members_rejected_before_install(dataset, tmp_path, member):
    path, _ = dataset
    malicious = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(malicious, "w") as dest:
        for item in source.infolist():
            dest.writestr(item, source.read(item.filename))
        dest.writestr(member, "DENIED")
    with pytest.raises(ValueError):
        import_archive(malicious, tmp_path / "research")
    assert not (tmp_path / "research/intake").exists()


def test_changed_archive_content_rejected(dataset, tmp_path):
    path, _ = dataset
    modified = tmp_path / "changed.zip"
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(modified, "w") as dest:
        for item in source.infolist():
            dest.writestr(
                item, b"{}" if item.filename == "observations.json" else source.read(item.filename)
            )
    # Original observations are {}, so change a different listed document.
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(modified, "w") as dest:
        for item in source.infolist():
            dest.writestr(
                item, b"[1]" if item.filename == "fundamentals.json" else source.read(item.filename)
            )
    with pytest.raises(ValueError, match="integrity"):
        inspect_archive(modified)


def test_registered_18_case_run_records_missing_inputs_without_activation(
    dataset, tmp_path, now, research_inputs
):
    path, _ = dataset
    imported = import_archive(path, tmp_path / "research")
    registry, policy = research_inputs
    before = registry.read_bytes()
    experiment = register(
        imported,
        registry,
        policy,
        tmp_path / "research/experiments",
        now,
    )
    result = run(experiment, now)
    assert result["case_count"] == 18 and result["activation_allowed"] is False
    assert {c["symbol"] for c in result["cases"]} == {s.value for s in Symbol}
    assert all(c["status"] == "BLOCKED_MISSING_INPUTS" for c in result["cases"])
    assert registry.read_bytes() == before
    assert (experiment / "results.md").exists()
    with pytest.raises(ValueError, match="already attempted"):
        run(experiment, now)
    assert hashlib.sha256(before).hexdigest()  # No strategy record is promoted.


def test_changed_registered_plan_refuses_holdout_run(dataset, tmp_path, now, research_inputs):
    path, _ = dataset
    imported = import_archive(path, tmp_path / "research")
    registry, policy = research_inputs
    experiment = register(
        imported,
        registry,
        policy,
        tmp_path / "research/experiments",
        now,
    )
    payload = json.loads((experiment / "plan.json").read_text())
    payload["min_oos_trades"] = 20
    (experiment / "plan.json").write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="frozen protocol"):
        run(experiment, now)
    assert not (experiment / "run-started.json").exists()


@pytest.mark.parametrize("bad_first_frame", [False, True])
def test_windows_collection_reuses_history_and_exports_no_credentials(
    scheduled_adapter, fake, now, tmp_path, monkeypatch, mt5_settings, bad_first_frame
):
    from datetime import datetime
    from types import SimpleNamespace

    from codex_trading.execution.models import ExecutionPolicy
    from codex_trading.execution.worker import WorkerConfig
    from codex_trading.mt5.errors import ErrorKind, MT5Error
    from codex_trading.operations import research_data

    time = [now]

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return time[0]

    monkeypatch.setattr(research_data, "datetime", Clock)
    monkeypatch.setattr(research_data, "MT5ReadOnlyAdapter", lambda _: scheduled_adapter)
    monkeypatch.setattr(research_data, "export_fundamentals", lambda *_: ())
    mt5_settings.read_only.bar_anchors[Timeframe.D1] = now.replace(hour=0)
    config = WorkerConfig(
        execution=ExecutionPolicy(
            account_ref=scheduled_adapter.identity.account_ref,
            server_ref=scheduled_adapter.identity.server_ref,
        ),
        state_root=tmp_path / "state",
    )
    settings = SimpleNamespace(mt5=mt5_settings)
    if bad_first_frame:
        original = research_data.HistorySynchronizer.sync

        def broken_first(self, symbol, tf, *args, **kwargs):
            if tf == Timeframe.D1:
                raise MT5Error(ErrorKind.DATA_QUALITY)
            return original(self, symbol, tf, *args, **kwargs)

        monkeypatch.setattr(research_data.HistorySynchronizer, "sync", broken_first)
    first = research_data.collect_history(config, settings, 730, 2 if bad_first_frame else 1)
    time[0] += timedelta(seconds=1)
    second = research_data.collect_history(config, settings, 730, 2 if bad_first_frame else 1)
    requests = [args for op, args, _ in fake.calls if op == "copy_rates_range"]
    assert len(requests) == 2
    if bad_first_frame:
        assert requests[0][2] != requests[1][2]
        assert "EURUSD:D1:DATA_QUALITY" in first["incomplete_inputs"]
        assert first["downloaded_chunks"] == 1 and first["request_budget_used"] == 2
    else:
        assert requests[0][1] != requests[1][1]
    for result in (first, second):
        path = __import__("pathlib").Path(result["archive"])
        assert inspect_archive(path).credentials_included is False
        with zipfile.ZipFile(path) as archive:
            payload = "".join(
                archive.read(n).decode() for n in archive.namelist() if n.endswith(".json")
            )
        assert "SYNTHETIC_SERVER" not in payload and "password" not in payload


def test_long_research_intake_roundtrip_preserves_hashes(dataset, tmp_path):
    path, batch = dataset
    # Real Windows failures crossed MAX_PATH after adding the immutable digest
    # and account directories. Keep that case covered on every host.
    long_root = tmp_path.joinpath(*("research-" + "x" * 48 for _ in range(2)))
    imported = import_archive(path, long_root)
    assert len(str(imported)) > 260
    store = HistoryStore(imported / "history")
    manifests = store.manifests(batch.identity.account_ref, Symbol.EURUSD, Timeframe.M15)
    assert len(manifests) == 1
    assert store.read(manifests[0]) == batch.candles
    with pytest.raises(ValueError, match="already imported"):
        import_archive(path, long_root)
