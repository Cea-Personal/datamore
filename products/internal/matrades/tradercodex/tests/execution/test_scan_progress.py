import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from codex_trading.execution.worker import FRAMES, TradingWorker, WorkerConfig
from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.models import Symbol
from codex_trading.mt5.timebase import BrokerTimeBasis
from codex_trading.operations.monitoring import OperationsStore


def scanner(case, tmp_path):
    worker = object.__new__(TradingWorker)
    worker.config = WorkerConfig(
        execution=case["executor"].policy, fundamentals=tmp_path / "news.json"
    )
    worker.config.fundamentals.write_text('{"schema_version":1,"facts":[],"feeds":[]}')
    time = [case["now"]]
    worker.clock = lambda: time[0]
    worker.state = case["execution_store"]
    worker.ops = OperationsStore(tmp_path / "operations.sqlite3")
    worker.owner = "unit-worker"
    worker.settings = SimpleNamespace(
        mt5=SimpleNamespace(
            read_only=SimpleNamespace(bar_anchors={tf: case["now"] for tf in FRAMES})
        )
    )
    worker.adapter = SimpleNamespace(
        specification=lambda _: case["specification"],
        identity=SimpleNamespace(account_ref="a" * 64),
        broker_time_basis=BrokerTimeBasis(),
        history_policy_digest=lambda: "a" * 64,
        mapping=lambda *_: None,
        _schedule=lambda *_: None,
    )
    worker.history = None
    worker.calendar_source = None
    worker.analysis = MarketIntelligenceEngine()
    worker.contexts = {}
    worker.report_series = {}
    worker.selector = SimpleNamespace(
        select=lambda *_a, **_kw: SimpleNamespace(candidates=(), model_dump_json=lambda: "{}")
    )
    managed = []
    worker._manage = lambda: managed.append(time[0])
    return worker, time, managed


def test_long_scan_records_real_progress_and_manages_between_timeframes(
    execution_case, tmp_path, monkeypatch
):
    worker, time, managed = scanner(execution_case, tmp_path)
    initial = time[0]
    worker.ops.health("market_data:EURUSD", "OK", "FRESH_BROKER_QUOTE", initial, ttl=10)

    def sync(*_args, **kwargs):
        assert kwargs["retry_incomplete"] is False
        items = {x.component: x for x in worker.ops.observations(time[0])}
        assert items["worker"].status == "DEGRADED"
        assert items["worker"].reason == "ANALYSIS_CYCLE_IN_PROGRESS"
        time[0] += timedelta(seconds=45)

    monkeypatch.setattr(
        "codex_trading.execution.analysis.HistorySynchronizer",
        lambda *_a: SimpleNamespace(sync=sync),
    )
    monkeypatch.setattr("codex_trading.execution.analysis.read_series", lambda *_a, **_kw: None)
    worker.scan(Symbol.EURUSD, initial)
    # Empty history triggers the bounded 300/600/1200/2000-slot search
    # for each frame. Protection runs after every completed attempt.
    assert len(managed) == 4 * len(FRAMES)
    assert managed == [initial + timedelta(seconds=45 * i) for i in range(1, 21)]
    items = {x.component: x for x in worker.ops.observations(time[0])}
    assert items["worker"].observed_at == time[0]
    assert items["scanner"].reason == "ANALYZING"
    assert items["market_data:EURUSD"].status == "UNKNOWN"
    assert items["market_data:EURUSD"].observed_at == initial
    assert not worker.contexts[Symbol.EURUSD].ready
    with worker.state.transaction() as db:
        progress = json.loads(
            db.execute(
                "SELECT payload FROM worker_status WHERE component='scan_progress'"
            ).fetchone()[0]
        )
    assert progress == {"symbol": "EURUSD", "timeframe": None, "phase": "ANALYZING"}


def test_blocked_history_call_never_gets_a_fake_healthy_heartbeat(
    execution_case, tmp_path, monkeypatch
):
    worker, time, managed = scanner(execution_case, tmp_path)
    initial = time[0]

    def sync(*_args, **_kwargs):
        time[0] += timedelta(seconds=180)
        raise TimeoutError("SYNTHETIC_BROKER_TIMEOUT")

    monkeypatch.setattr(
        "codex_trading.execution.analysis.HistorySynchronizer",
        lambda *_a: SimpleNamespace(sync=sync),
    )
    with pytest.raises(TimeoutError):
        worker.scan(Symbol.EURUSD, initial)
    heartbeat = next(x for x in worker.ops.observations(time[0]) if x.component == "worker")
    assert heartbeat.status == "UNKNOWN" and heartbeat.observed_at == initial
    assert not managed
