import json
import socket
import ssl
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from codex_trading.calendar.models import CalendarFailure
from codex_trading.execution.store import ExecutionStore
from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.models import Symbol
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.schemas import (
    BrokerIdentity,
    Candle,
    CandleBatch,
    Completeness,
    SymbolMapping,
    Timeframe,
)
from codex_trading.operations import diagnostics
from codex_trading.operations.monitoring import OperationsStore
from tests.operations.test_paper_setup import NOW, run
from tests.operations.test_paper_setup import project as project


def test_report_reads_only_and_omits_account_and_environment_secrets(project):
    setup = run(project)
    state = project / "var"
    store = ExecutionStore(state / "execution.sqlite3")
    store.status("portfolio", NOW, '{"credential":"SYNTHETIC_SECRET"}')
    context = MarketIntelligenceEngine().analyze(Symbol.EURUSD, (), NOW)
    store.status("context:EURUSD", NOW, context.model_dump_json())
    store.status(
        "scan_progress", NOW, '{"phase":"HISTORY_REQUEST","symbol":"EURUSD","timeframe":"D1"}'
    )
    ops = OperationsStore(state / "operations.sqlite3")
    ops.health("worker", "DEGRADED", "ANALYSIS_CYCLE_IN_PROGRESS", NOW)
    before = {p: p.read_bytes() for p in (project / ".env.windows", Path(setup["worker_config"]))}
    report = diagnostics.local_report(project, now=NOW + timedelta(seconds=50))
    assert report["worker_health"][0]["fresh"] is False
    assert "missing_timeframe_D1" in report["analysis"]["EURUSD"]["no_trade_reasons"]
    assert report["scan_progress"]["phase"] == "HISTORY_REQUEST"
    assert "SYNTHETIC_SECRET" not in json.dumps(report)
    assert report["broker_contacted"] is False and not report["public_network_used"]
    assert all(p.read_bytes() == body for p, body in before.items())


def test_missing_databases_are_not_created_by_read_diagnostics(project):
    run(project)
    assert not list((project / "var").glob("*.sqlite3"))
    report = diagnostics.local_report(project, now=NOW)
    assert not report["worker_health"] and not report["analysis"]
    assert not list((project / "var").glob("*.sqlite3"))


def test_history_diagnostic_reports_missing_grid_without_reclassifying_candles(project):
    setup = run(project)
    worker = json.loads(Path(setup["worker_config"]).read_text())
    account = worker["execution"]["account_ref"]
    store = HistoryStore(project / "var/market")
    batch = CandleBatch(
        identity=BrokerIdentity(broker="SYNTHETIC", account_ref=account, server_ref="b" * 64),
        mapping=SymbolMapping(
            symbol=Symbol.EURUSD,
            broker_symbol="EURUSD",
            base_currency="EUR",
            profit_currency="USD",
        ),
        timeframe=Timeframe.H1,
        requested_start=NOW - timedelta(hours=2),
        requested_end=NOW,
        collected_at=NOW,
        candles=(
            Candle(
                time=NOW - timedelta(hours=1),
                open="1.1",
                high="1.2",
                low="1.0",
                close="1.15",
                tick_volume=10,
                real_volume=None,
                spread_points=5,
            ),
        ),
        completeness=Completeness.INCOMPLETE,
        missing_opens=(NOW - timedelta(hours=2),),
        issues=("session_or_grid_unverified", "potential_missing_candles"),
        raw_sha256="a" * 64,
    )
    stored = store.save(batch, "a" * 64)
    report = diagnostics.local_report(project, now=NOW)
    quality = report["history_quality"]["EURUSD"]["H1"]
    assert quality["completeness_counts"]["INCOMPLETE"] == 1
    assert quality["missing_opens"] == 1
    assert quality["counts_include_overlapping_chunks"] is True
    assert "session_or_grid_unverified" in quality["issues"]
    assert "valid_from" in report["historical_session_evidence"]["EURUSD"]
    assert account not in json.dumps(report)
    assert store.manifests(account, Symbol.EURUSD, Timeframe.H1) == (stored,)


def test_current_history_window_diagnostic_is_separate_from_catalog_and_read_only(project):
    run(project)
    store = ExecutionStore(project / "var/execution.sqlite3")
    payload = {
        "window_start": (NOW - timedelta(hours=2)).isoformat(),
        "window_end": NOW.isoformat(),
        "candles": 1,
        "completeness": "INCOMPLETE",
        "issues": ["missing_candles"],
        "missing_opens": 1,
        "missing_open_examples": [(NOW - timedelta(hours=2)).isoformat()],
        "credential": "SYNTHETIC_SECRET",
    }
    store.status("history_input:EURUSD:H1", NOW, json.dumps(payload))
    path = project / "var/execution.sqlite3"
    before = path.read_bytes()
    report = diagnostics.local_report(project, now=NOW)
    current = report["current_history_inputs"]["EURUSD"]["H1"]
    assert current["candles"] == 1 and current["issues"] == ["missing_candles"]
    assert current["missing_opens"] == 1
    assert "credential" not in current and "SECRET" not in json.dumps(report)
    assert path.read_bytes() == before


def test_history_diagnostic_respects_explicit_storage_location_without_creating_it(project):
    run(project)
    custom = project / "other-history"
    result = diagnostics.local_report(project, now=NOW, history_root=custom)
    assert result["history_location"] == "EXPLICIT"
    assert not custom.exists()
    assert not result["history_quality"]["BTCUSD"]["M5"]["catalog_present"]


@pytest.mark.parametrize(
    "error,expected",
    [
        (ssl.SSLCertVerificationError(1, "SYNTHETIC_SECRET"), "TLS_CERTIFICATE_VERIFY_FAILED"),
        (socket.gaierror(-1, "SYNTHETIC_SECRET"), "DNS_LOOKUP_FAILED"),
        (TimeoutError("SYNTHETIC_SECRET"), "NETWORK_TIMEOUT"),
    ],
)
def test_tls_probe_classifies_without_secret_text(monkeypatch, error, expected):
    def fail(*_a, **_kw):
        raise error

    monkeypatch.setattr(diagnostics.socket, "create_connection", fail)
    result = diagnostics.tls_probe("www.federalreserve.gov")
    assert result["status"] == expected and "SECRET" not in json.dumps(result)


def test_tls_probe_cannot_access_private_or_arbitrary_hosts():
    with pytest.raises(ValueError):
        diagnostics.tls_probe("127.0.0.1")


def test_network_probe_reuses_collectors_and_preserves_failure_limit(project, monkeypatch):
    run(project)
    report = diagnostics.local_report(project, now=NOW)
    monkeypatch.setattr(diagnostics, "tls_probe", lambda *_a: {"status": "OK"})
    monkeypatch.setattr(
        diagnostics,
        "NewsCollector",
        lambda *_a: SimpleNamespace(collect=lambda: {"fed": "DNS_LOOKUP_FAILED"}),
    )

    def blocked():
        raise CalendarFailure("FAILURE_LIMIT")

    monkeypatch.setattr(
        diagnostics, "CalendarCollector", lambda *_a: SimpleNamespace(collect=blocked)
    )
    diagnostics.check_sources(project, report)
    assert report["public_collection"]["forex_factory"] == "FAILURE_LIMIT"
    assert report["public_collection"]["fed"] == "DNS_LOOKUP_FAILED"
    assert report["public_network_used"]
