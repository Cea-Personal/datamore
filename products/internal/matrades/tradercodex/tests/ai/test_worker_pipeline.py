"""Actual Stage 3–6 gates with synthetic approved context and mocked broker I/O."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from codex_trading.config import Settings
from codex_trading.execution.models import ExecutionPolicy, OrderState
from codex_trading.execution.worker import TradingWorker, WorkerConfig
from codex_trading.intelligence.models import BarSeries, IntelligencePolicy
from codex_trading.models import ExecutionMode, Symbol
from codex_trading.mt5.schemas import Timeframe
from codex_trading.mt5.timebase import BrokerTimeBasis
from tests.execution.conftest import DataAdapter


def worker_case(c, tmp_path, monkeypatch):
    data = c["risk_case"]

    class Broker(DataAdapter):
        identity = data["book"].account.identity
        broker_time_basis = BrokerTimeBasis()

        def account(self):
            return data["book"].account

        def positions(self):
            return ()

        def pending_orders(self):
            return ()

        def historical_deals(self, *_):
            return ()

        def historical_orders(self, *_):
            return ()

        def health(self):
            return data["book"].health

        def mapping(self, _):
            return data["specification"].mapping

        def _schedule(self, _):
            return data["request"].execution.schedule

        def history_policy_digest(self):
            return "a" * 64

        def calculate_margin(self, side, broker_symbol, volume, entry):
            return volume * entry

        def connect(self):
            self.connected = True

        def disconnect(self):
            self.connected = False

    def save(name, model):
        path = tmp_path / name
        path.write_text(model.model_dump_json())
        return path

    config = WorkerConfig(
        execution=ExecutionPolicy(
            account_ref=data["book"].account.identity.account_ref,
            server_ref=data["book"].account.identity.server_ref,
        ),
        state_root=tmp_path / "worker-state",
        registry=save("registry.json", data["engine"]().catalog.manifest),
        assurance_policy=save("assurance.json", data["policy"]),
        risk_policy=save("risk.json", data["risk_policy"]),
        intelligence_policy=save("analysis.json", IntelligencePolicy()),
        fundamentals=save("fundamentals.json", data["request"].fundamentals),
        evidence_files=(save("evidence.json", data["record"]),),
        costs={Symbol.EURUSD: save("costs.json", data["request"].execution.costs)},
        emergency_disable=tmp_path / "emergency",
    )
    from codex_trading.mt5.policy import ReadOnlyPolicy

    settings = Settings(
        storage={"parquet_root": tmp_path / "history"},
        mt5={
            "read_only": ReadOnlyPolicy(
                bar_anchors={d.timeframe: c["now"] for d in c["snapshot"].datasets if d.timeframe}
            )
        },
    )
    adapter = Broker(data)
    worker = TradingWorker(config, settings, clock=lambda: c["now"], adapter=adapter)
    bars = {
        d.timeframe: BarSeries.model_validate(d.data)
        for d in c["snapshot"].datasets
        if d.tool == "get_market_data" and d.symbol == Symbol.EURUSD and d.timeframe
    }
    monkeypatch.setattr(
        "codex_trading.execution.analysis.HistorySynchronizer.sync", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(
        "codex_trading.execution.analysis.read_series",
        lambda _store, _account, _symbol, tf, _now, **_kwargs: bars[tf],
    )
    return worker, adapter, data


def test_approved_context_crosses_every_real_gate_once(bridge_case, tmp_path, monkeypatch):
    worker, _, data = worker_case(bridge_case, tmp_path, monkeypatch)
    # Stage 2 structure cases are tested independently; this test fixes that confirmed output.
    worker.analysis = SimpleNamespace(analyze=lambda *_: data["request"].context)
    worker.state.lease(worker.config.execution.account_ref, worker.owner, bridge_case["now"], 30)
    worker.scan(Symbol.EURUSD, bridge_case["now"])
    records = worker.state.records()
    assert len(records) == 1 and records[0].state == OrderState.FILLED
    assert (
        worker.assurance_store.get(records[0].risk.assurance_id).report.decision
        == "APPROVE_FOR_RISK_REVIEW"
    )
    assert worker.risk_store.get(records[0].risk.decision_id).decision == "RESERVED"
    worker.scan(Symbol.EURUSD, bridge_case["now"])
    assert len(worker.state.records()) == 1
    assert len(worker.risk_store.equity_history(worker.config.execution.account_ref)) == 1


def test_actual_analysis_does_not_force_a_setup(bridge_case, tmp_path, monkeypatch):
    worker, _, _ = worker_case(bridge_case, tmp_path, monkeypatch)
    worker.scan(Symbol.EURUSD, bridge_case["now"])
    assert worker.state.records() == ()
    assert Symbol.EURUSD in worker.contexts


def test_scan_queries_the_correct_broker_day_after_dst(bridge_case, tmp_path, monkeypatch):
    worker, broker, _ = worker_case(bridge_case, tmp_path, monkeypatch)
    broker.broker_time_basis = BrokerTimeBasis("Europe/Helsinki")
    worker.settings.mt5.read_only.bar_anchors[Timeframe.D1] = datetime(2026, 10, 19, 21, tzinfo=UTC)
    seen = []

    class StopAtHistory(RuntimeError):
        pass

    def inspect_sync(_sync, _symbol, frame, _start, end, *, retry_incomplete):
        assert retry_incomplete is False
        seen.append((frame, end))
        raise StopAtHistory

    monkeypatch.setattr("codex_trading.execution.analysis.HistorySynchronizer.sync", inspect_sync)
    with pytest.raises(StopAtHistory):
        worker.scan(Symbol.EURUSD, datetime(2026, 10, 26, 22, 30, tzinfo=UTC))
    assert seen == [(Timeframe.D1, datetime(2026, 10, 26, 22, tzinfo=UTC))]


def test_worker_shutdown_and_failure_cleanup(bridge_case, tmp_path, monkeypatch):
    worker, adapter, _ = worker_case(bridge_case, tmp_path, monkeypatch)

    def failed_step():
        worker.stopping.set()
        raise OSError("SYNTHETIC_INPUT_FAILURE")

    worker.step = failed_step
    worker.run()
    assert adapter.connected is False
    observation = next(
        r for r in worker.ops.observations(bridge_case["now"]) if r.component == "worker"
    )
    assert observation.status == "STOPPED"


def test_runtime_manifest_change_rejects_configuration(bridge_case, tmp_path, monkeypatch):
    worker, _, _ = worker_case(bridge_case, tmp_path, monkeypatch)
    assert worker.configuration_unchanged()
    worker.config.registry.write_text("{}")
    assert not worker.configuration_unchanged()
    worker.config.registry.unlink()
    assert not worker.configuration_unchanged()


def test_paper_and_demo_journals_cannot_be_mixed(bridge_case, tmp_path, monkeypatch):
    worker, adapter, data = worker_case(bridge_case, tmp_path, monkeypatch)
    worker.analysis = SimpleNamespace(analyze=lambda *_: data["request"].context)
    worker.scan(Symbol.EURUSD, bridge_case["now"])
    demo_policy = worker.config.execution.model_copy(
        update={"mode": ExecutionMode.DEMO, "demo_enabled": True}
    )
    with pytest.raises(ValueError, match="state account/mode scope"):
        TradingWorker(
            worker.config.model_copy(update={"execution": demo_policy}),
            worker.settings.model_copy(update={"mode": ExecutionMode.DEMO}),
            clock=worker.clock,
            adapter=adapter,
        )


def test_broker_close_detected_during_reconciliation_emits_exit_alert(
    bridge_case, tmp_path, monkeypatch
):
    worker, _, data = worker_case(bridge_case, tmp_path, monkeypatch)
    worker.analysis = SimpleNamespace(analyze=lambda *_: data["request"].context)
    worker.scan(Symbol.EURUSD, bridge_case["now"])
    rec = worker.state.records()[0]
    worker.executor.reconcile = lambda: worker.state.save(
        rec.model_copy(update={"state": OrderState.CLOSED})
    )
    worker._manage()
    worker._manage()
    from codex_trading.operations.monitoring import AlertKind

    with worker.ops.connect() as db:
        assert (
            db.execute(
                "SELECT count(*) FROM alerts WHERE kind=?", (AlertKind.PROTECTIVE.value,)
            ).fetchone()[0]
            == 1
        )
