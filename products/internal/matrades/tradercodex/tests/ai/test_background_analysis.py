from datetime import timedelta
from types import SimpleNamespace

import pytest

from codex_trading.execution.analysis import PreparedAnalysis
from codex_trading.models import Symbol
from codex_trading.portfolio.store import digest
from codex_trading.strategies.evidence import implementation_digest
from tests.ai.test_worker_pipeline import worker_case


def test_prepared_analysis_reaches_gates_without_any_history_work(
    bridge_case, tmp_path, monkeypatch
):
    worker, _, data = worker_case(bridge_case, tmp_path, monkeypatch)
    worker.management_ready = True
    # No historical work is permitted in the production entry path.
    monkeypatch.setattr(
        "codex_trading.execution.worker.collect_analysis",
        lambda *_: pytest.fail("history must remain outside the protective worker"),
    )
    item = PreparedAnalysis(
        account_ref=worker.config.execution.account_ref,
        server_ref=worker.config.execution.server_ref,
        code_sha256=implementation_digest(),
        config_sha256=digest(
            worker.config.model_dump_json() + worker.settings.mt5.read_only.model_dump_json()
        ),
        created_at=bridge_case["now"],
        context=data["request"].context,
        fundamentals=data["request"].fundamentals,
    )
    worker.state.status("prepared:EURUSD", bridge_case["now"], item.model_dump_json())
    worker.state.lease(worker.config.execution.account_ref, worker.owner, bridge_case["now"], 30)
    worker.scan_prepared(Symbol.EURUSD, bridge_case["now"])
    assert len(worker.state.records()) == 1
    worker.scan_prepared(Symbol.EURUSD, bridge_case["now"])
    assert len(worker.state.records()) == 1


@pytest.mark.parametrize("failure", ["stale", "code", "config", "account"])
def test_stale_or_mismatched_background_context_cannot_trade(
    bridge_case, tmp_path, monkeypatch, failure
):
    worker, _, data = worker_case(bridge_case, tmp_path, monkeypatch)
    item = PreparedAnalysis(
        account_ref=worker.config.execution.account_ref,
        server_ref=worker.config.execution.server_ref,
        code_sha256=implementation_digest(),
        config_sha256=digest(
            worker.config.model_dump_json() + worker.settings.mt5.read_only.model_dump_json()
        ),
        created_at=bridge_case["now"],
        context=data["request"].context,
        fundamentals=data["request"].fundamentals,
    )
    if failure == "stale":
        now = item.context.valid_until + timedelta(seconds=1)
    else:
        now = bridge_case["now"]
        field = {"code": "code_sha256", "config": "config_sha256", "account": "account_ref"}[
            failure
        ]
        item = item.model_copy(update={field: "0" * 64})
    worker.state.status("prepared:EURUSD", bridge_case["now"], item.model_dump_json())
    with pytest.raises(ValueError):
        worker.scan_prepared(Symbol.EURUSD, now)
    assert worker.state.records() == ()


def test_reconciliation_failure_keeps_new_entries_blocked_and_visits_other_positions(
    bridge_case, tmp_path, monkeypatch
):
    worker, _, _ = worker_case(bridge_case, tmp_path, monkeypatch)
    records = tuple(
        SimpleNamespace(signal_id=s.value, state="FILLED", risk=SimpleNamespace(symbol=s))
        for s in (Symbol.EURUSD, Symbol.BTCUSD)
    )
    monkeypatch.setattr(worker.state, "records", lambda: records)
    monkeypatch.setattr(worker.state, "get", lambda _: None)
    worker.executor.reconcile = lambda: (_ for _ in ()).throw(ValueError("UNKNOWN_BROKER_STATE"))
    worker.executor.cancel_disabled_entries = lambda: None
    worker.manager.reconcile = lambda: None
    visited = []

    def manage(rec, _obs):
        visited.append(rec.risk.symbol)
        if rec.risk.symbol == Symbol.EURUSD:
            raise ValueError("STALE_EURUSD")

    worker.manager.manage = manage
    worker._manage()
    assert visited == [Symbol.EURUSD, Symbol.BTCUSD]
    assert worker.management_ready is False
    assert worker.risk_store.status(worker.config.execution.account_ref).lockout
    worker.book = lambda: pytest.fail(
        "unknown reconciliation must block entries before risk review"
    )
    worker.step()
