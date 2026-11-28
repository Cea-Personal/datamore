import io
import json
import socket
import sqlite3
import threading
import urllib.error
from datetime import timedelta
from email.message import Message
from types import SimpleNamespace

import pytest

from codex_trading.calendar.cli import main, run_collector
from codex_trading.calendar.collector import Response, UrllibTransport
from codex_trading.calendar.fundamental import StoredCalendarSource
from codex_trading.calendar.models import CalendarConfig, CalendarFailure
from codex_trading.calendar.store import CalendarStore
from codex_trading.execution.worker import FRAMES, TradingWorker
from codex_trading.intelligence.engine import MarketIntelligenceEngine
from codex_trading.intelligence.models import FactCategory
from codex_trading.models import Symbol
from codex_trading.mt5.timebase import BrokerTimeBasis
from codex_trading.operations.backup import backup, restore
from codex_trading.operations.lock import ProcessLock
from tests.calendar.test_collector import NOW, body, make
from tests.calendar.test_exported_parser_cases import page
from tests.calendar.test_fundamental import policy


def test_collector_loop_graceful_stop_and_multiple_instance_prevention(
    tmp_path, monkeypatch, capsys
):
    collector, transport, _ = make(tmp_path, [Response(200, body())])
    stop = threading.Event()
    monkeypatch.setattr(stop, "wait", lambda _: stop.set())
    assert run_collector(collector, stop) == 0 and len(transport.calls) == 1
    assert "CALENDAR_STOPPED" in capsys.readouterr().out
    with ProcessLock("calendar-collector"), pytest.raises(RuntimeError):
        run_collector(collector, threading.Event())


def test_loop_stops_after_bounded_failures(tmp_path, monkeypatch, capsys):
    collector, _, now = make(tmp_path, [Response(403, b"")] * 3)
    stop = threading.Event()
    monkeypatch.setattr(stop, "wait", lambda _: now.__setitem__(0, now[0] + timedelta(hours=1)))
    assert run_collector(collector, stop) == 2
    assert capsys.readouterr().out.count('"event": "CALENDAR_UNAVAILABLE"') == 3
    assert collector.store.health("CURRENT", now[0]).failures == 3


def test_rolling_backfill_resumes_in_later_rate_slot(tmp_path, monkeypatch, capsys):
    history = page(week_date="Sep 21", heading="Sep 20, 2026 - Sep 26, 2026") + "Filters Off"
    collector, transport, now = make(
        tmp_path,
        [Response(200, body()), Response(200, history.encode(), "text/html")],
        history_days=7,
    )
    stop = threading.Event()
    waits = []

    def next_slot(seconds):
        waits.append(seconds)
        if len(waits) == 1:
            now[0] += timedelta(seconds=300)
        else:
            stop.set()

    monkeypatch.setattr(stop, "wait", next_slot)
    assert run_collector(collector, stop) == 0
    assert len(transport.calls) == 2 and len(collector.store.latest_by_week(now[0])) == 2
    assert '"complete": true' in capsys.readouterr().out


def test_database_backup_restore_does_not_refresh_evidence(tmp_path):
    collector, _, _ = make(tmp_path / "state", [Response(200, body())])
    collector.collect()
    saved = backup(tmp_path / "state", tmp_path / "backups", NOW)
    restore(saved, tmp_path / "restored")
    config = collector.config.model_copy(
        update={"database": tmp_path / "restored" / "calendar.sqlite3"}
    )
    source = StoredCalendarSource(config)
    assert source.collect(Symbol.EURUSD, NOW).feeds[0].checked_at == NOW
    assert not source.collect(Symbol.EURUSD, NOW + timedelta(hours=3)).feeds[0].available
    assert (tmp_path / "restored" / "EMERGENCY_DISABLE").exists()


def test_wrong_database_and_corrupt_archive_fail_closed(tmp_path):
    wrong = tmp_path / "account.sqlite3"
    with sqlite3.connect(wrong) as db:
        db.execute("CREATE TABLE broker_account(value TEXT)")
    with pytest.raises(ValueError, match="not a supported"):
        CalendarStore(wrong)
    with sqlite3.connect(wrong) as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == [
            ("broker_account",)
        ]
    collector, _, _ = make(tmp_path / "valid", [Response(200, body())])
    collector.collect()
    with collector.store.connect() as db:
        db.execute("DROP TRIGGER snapshot_no_update")
        db.execute("UPDATE calendar_snapshots SET raw=?", (b"corrupt",))
    assert not StoredCalendarSource(collector.config).collect(Symbol.EURUSD, NOW).feeds


def test_http_transport_bounds_response_and_redacts_rejections(monkeypatch):
    from codex_trading.calendar.models import CURRENT_URL

    class Reply(io.BytesIO):
        status = 200
        headers = Message()

        def geturl(self):
            return CURRENT_URL

    Reply.headers["Content-Type"] = "application/json"
    observed = []

    def opener(*handlers):
        def open_request(request, timeout):
            observed.append(request)
            return Reply(body())

        return SimpleNamespace(open=open_request)

    monkeypatch.setattr("urllib.request.build_opener", opener)
    assert UrllibTransport().get(CURRENT_URL, timeout=1, max_bytes=2000).body == body()
    assert observed[0].get_header("Accept-encoding") == "identity"
    with pytest.raises(CalendarFailure, match="TOO_LARGE"):
        UrllibTransport().get(CURRENT_URL, timeout=1, max_bytes=10)

    def rejected(*handlers):
        def open_request(request, timeout):
            headers = Message()
            headers["Retry-After"] = "1200"
            raise urllib.error.HTTPError(CURRENT_URL, 429, "DO_NOT_LOG", headers, None)

        return SimpleNamespace(open=open_request)

    monkeypatch.setattr("urllib.request.build_opener", rejected)
    result = UrllibTransport().get(CURRENT_URL, timeout=1, max_bytes=100)
    assert result.status == 429 and result.body == b"" and result.retry_after == 1200


def test_calendar_transport_reports_dns_failure_without_exception_text(monkeypatch):
    from codex_trading.calendar.models import CURRENT_URL

    def fail(*_args, **_kwargs):
        raise urllib.error.URLError(socket.gaierror(-1, "SYNTHETIC_SECRET"))

    monkeypatch.setattr("urllib.request.build_opener", lambda *_args: SimpleNamespace(open=fail))
    with pytest.raises(CalendarFailure) as caught:
        UrllibTransport().get(CURRENT_URL, timeout=1, max_bytes=100)
    assert caught.value.code == "DNS_LOOKUP_FAILED"
    assert "SECRET" not in str(caught.value)


def test_offline_import_redaction_and_explicit_retrospective_coverage(
    tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr("codex_trading.calendar.cli.utc_now", lambda: NOW + timedelta(days=1))
    config = CalendarConfig(
        database=tmp_path / "calendar.sqlite3",
        calendar_timezone="UTC",
        verified_unfiltered_source=True,
        covered_currencies=("USD", "EUR", "ALL"),
    )
    settings = tmp_path / "config.json"
    settings.write_text(config.model_dump_json())
    archive = tmp_path / "archive.json"
    payload = {
        "period_start": "2026-09-27",
        "period_end": "2026-10-03",
        "events": [],
        "event_count": 0,
        "scraped_at": "2026-09-29T12:00:00Z",
        "feed_url": "https://www.forexfactory.com/calendar?week=sep27.2026",
    }
    archive.write_text(json.dumps(payload))
    assert (
        main(
            [
                "import-archive",
                "--config",
                str(settings),
                "--input",
                str(archive),
                "--accept-retrospective-coverage",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["coverage_verified"]
    assert not StoredCalendarSource(config).collect(Symbol.EURUSD, NOW).facts
    payload["feed_url"] = "https://user:DO_NOT_LOG@www.forexfactory.com/calendar"
    archive.write_text(json.dumps(payload))
    assert main(["import-archive", "--config", str(settings), "--input", str(archive)]) == 2
    assert "DO_NOT_LOG" not in capsys.readouterr().out


def test_trading_scan_reads_store_without_network_and_keeps_news_blocked(tmp_path, monkeypatch):
    collector, transport, _ = make(tmp_path, [Response(200, body())])
    collector.collect()
    worker = object.__new__(TradingWorker)
    empty = tmp_path / "fundamentals.json"
    empty.write_text('{"schema_version":1,"facts":[],"feeds":[]}')
    worker.config = SimpleNamespace(
        history_bars=300, fundamentals=empty, execution=SimpleNamespace(mode="PAPER")
    )
    worker.settings = SimpleNamespace(
        mt5=SimpleNamespace(read_only=SimpleNamespace(bar_anchors={tf: NOW for tf in FRAMES}))
    )
    worker.adapter = SimpleNamespace(
        specification=lambda _: SimpleNamespace(tick_size=__import__("decimal").Decimal(".00001")),
        identity=SimpleNamespace(account_ref="synthetic"),
        broker_time_basis=BrokerTimeBasis(),
        history_policy_digest=lambda: "a" * 64,
        mapping=lambda *_: None,
        _schedule=lambda *_: None,
    )
    worker.history = None
    worker.clock = lambda: NOW
    worker.calendar_source = StoredCalendarSource(collector.config)
    worker.analysis = MarketIntelligenceEngine(policy())
    worker.contexts = {}
    worker.report_series = {}
    observations = []
    worker.ops = SimpleNamespace(health=lambda *a, **kw: observations.append(a))
    worker.state = SimpleNamespace(status=lambda *a: None)
    # Progress/management correctness has dedicated worker tests; this case isolates
    # calendar projection and proves scanning never performs public HTTP requests.
    worker.scan_progress = lambda *a: None
    worker._manage = lambda: None
    worker.selector = SimpleNamespace(
        select=lambda *a, **kw: SimpleNamespace(model_dump_json=lambda: "{}", candidates=())
    )
    monkeypatch.setattr(
        "codex_trading.execution.analysis.HistorySynchronizer",
        lambda *a: SimpleNamespace(sync=lambda *a, **kw: None),
    )
    monkeypatch.setattr("codex_trading.execution.analysis.read_series", lambda *a, **kw: None)
    worker.scan(Symbol.EURUSD, NOW)
    context = worker.contexts[Symbol.EURUSD]
    assert FactCategory.NEWS in context.fundamentals.missing_categories and not context.ready
    assert len(transport.calls) == 1
    assert ("analysis:EURUSD", "BLOCKED", "ANALYSIS_INPUTS_UNAVAILABLE", NOW) in observations
