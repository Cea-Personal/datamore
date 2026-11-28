import gzip
import json
from datetime import UTC, date, datetime, timedelta

import pytest

from codex_trading.calendar.collector import (
    CalendarCollector,
    Response,
    UrllibTransport,
    _NoRedirect,
    decode_body,
    retry_seconds,
)
from codex_trading.calendar.models import CalendarConfig, CalendarFailure
from codex_trading.calendar.store import CalendarStore
from tests.calendar.test_exported_parser_cases import page

NOW = datetime(2026, 9, 29, 12, tzinfo=UTC)


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def body(**changes):
    return json.dumps(
        [
            {
                "title": "SYNTHETIC_TEST_ONLY",
                "country": "USD",
                "impact": "High",
                "date": "2026-09-30T08:30:00-04:00",
                "id": "release-1",
                **changes,
            }
        ]
    ).encode()


def make(tmp_path, responses, **changes):
    config = CalendarConfig(
        database=tmp_path / "calendar.sqlite3",
        enabled=True,
        calendar_timezone="America/New_York",
        verified_unfiltered_source=True,
        covered_currencies=("USD", "EUR", "ALL"),
        **changes,
    )
    transport = FakeTransport(responses)
    now = [NOW]
    collector = CalendarCollector(
        config,
        transport=transport,
        clock=lambda: now[0],
        rate_store=CalendarStore(tmp_path / "rate.sqlite3"),
    )
    return collector, transport, now


def test_fresh_cache_then_new_generation_records_reschedule(tmp_path):
    collector, transport, now = make(
        tmp_path, [Response(200, body()), Response(200, body(date="2026-09-30T10:00:00-04:00"))]
    )
    first = collector.collect()
    now[0] += timedelta(seconds=100)
    assert collector.collect() == first and len(transport.calls) == 1
    now[0] += timedelta(seconds=3600)
    second = collector.collect()
    assert first.events[0].event_id == second.events[0].event_id
    assert first.events[0].scheduled_at != second.events[0].scheduled_at
    assert len(collector.store.observations(now[0])) == 2
    assert collector.store.health("CURRENT", now[0]).status == "OK"


@pytest.mark.parametrize(
    "response",
    [
        Response(200, b"[]"),
        Response(200, b"<html>challenge</html>", "text/html"),
        Response(200, body(date="2026-09-30T08:30:00")),
        Response(200, body(date="2025-09-30T08:30:00Z")),
        Response(200, body() + b"garbage"),
        Response(200, body(impact="UNKNOWN")),
    ],
)
def test_bad_current_feed_cannot_establish_coverage(tmp_path, response):
    collector, _, _ = make(tmp_path, [response])
    # Unknown impact is retained conservatively, never treated as low-risk.
    if b'"UNKNOWN"' in response.body:
        assert collector.collect().events[0].impact == "UNKNOWN"
        return
    with pytest.raises(CalendarFailure):
        collector.collect()
    assert not collector.store.observations(NOW)
    assert collector.store.health("CURRENT", NOW).status == "FAILED"


def test_http_cooldown_and_failure_survive_restart_and_new_checkout(tmp_path):
    collector, transport, now = make(tmp_path, [Response(429, b"secret", retry_after=1200)])
    with pytest.raises(CalendarFailure, match="HTTP_429"):
        collector.collect()
    now[0] += timedelta(seconds=500)
    restarted = CalendarCollector(
        collector.config,
        transport=transport,
        clock=lambda: now[0],
        rate_store=CalendarStore(collector.rate_store.path),
    )
    with pytest.raises(CalendarFailure, match="COOLDOWN"):
        restarted.collect()
    other = CalendarCollector(
        collector.config.model_copy(update={"database": tmp_path / "other.sqlite3"}),
        transport=transport,
        clock=lambda: now[0],
        rate_store=collector.rate_store,
    )
    with pytest.raises(CalendarFailure, match="COOLDOWN"):
        other.collect()
    assert len(transport.calls) == 1
    assert collector.store.next_request() >= NOW + timedelta(seconds=1200)


def test_history_html_uses_unfiltered_interval_and_resumes(tmp_path):
    html = (page(heading="Sep 27, 2026 - Oct 3, 2026") + "Filters Off").encode()
    collector, transport, now = make(tmp_path, [Response(200, html, "text/html")])
    result = collector.backfill(
        datetime(2026, 9, 29, 8, tzinfo=UTC), datetime(2026, 9, 30, 8, tzinfo=UTC)
    )
    assert result.complete and "week=sep27.2026" in transport.calls[0][0]
    again = collector.backfill(
        datetime(2026, 9, 29, 8, tzinfo=UTC), datetime(2026, 9, 30, 8, tzinfo=UTC)
    )
    assert again.complete and not again.downloaded_weeks and len(transport.calls) == 1


def test_history_partial_or_filtered_heading_cannot_claim_coverage(tmp_path):
    collector, _, _ = make(tmp_path, [Response(200, page().encode(), "text/html")])
    assert not collector.collect(date(2026, 9, 27)).coverage_verified


def test_bounded_failures_require_operator_reset_without_erasing_cooldown(tmp_path):
    collector, transport, now = make(tmp_path, [Response(403, b"")] * 3, max_consecutive_failures=2)
    for _ in range(2):
        with pytest.raises(CalendarFailure, match="HTTP_403"):
            collector.collect()
        now[0] += timedelta(hours=1)
    with pytest.raises(CalendarFailure, match="FAILURE_LIMIT"):
        collector.collect()
    assert len(transport.calls) == 2
    old_next = collector.store.next_request()
    collector.reset_failures()
    assert collector.store.next_request() == old_next
    assert collector.store.health("CURRENT", now[0]).snapshot_id is None


def test_collector_stays_disabled_without_changing_configuration(tmp_path):
    collector = CalendarCollector(CalendarConfig(database=tmp_path / "calendar.sqlite3"))
    with pytest.raises(CalendarFailure, match="DISABLED"):
        collector.collect()


def test_public_transport_rejects_redirects_and_unsupported_compression():
    with pytest.raises(CalendarFailure, match="REDIRECT"):
        _NoRedirect().redirect_request(None, None, 302, "", None, "http://127.0.0.1")
    with pytest.raises(ValueError):
        UrllibTransport().get("https://127.0.0.1", timeout=1, max_bytes=100)
    assert decode_body(gzip.compress(b"synthetic"), "gzip", 100) == b"synthetic"
    for body, encoding in [(gzip.compress(b"a" * 10000), "gzip"), (b"x", "br"), (b"x", "gzip")]:
        with pytest.raises(CalendarFailure):
            decode_body(body, encoding, 100)


def test_retry_after_supports_http_date_and_bounded_seconds():
    assert retry_seconds("Tue, 29 Sep 2026 12:10:00 GMT", NOW) == 600
    assert retry_seconds("bad", NOW) == 300
    assert retry_seconds("999999999", NOW) == 604800


def test_cli_network_opt_in_and_offline_configuration(tmp_path, capsys):
    from codex_trading.calendar.cli import main

    assert main(["check"]) == 0
    assert '"network_used": false' in capsys.readouterr().out
    assert main(["collect"]) == 2
    assert "OPT_IN_REQUIRED" in capsys.readouterr().out
    config = tmp_path / "config.json"
    config.write_text(CalendarConfig(database=tmp_path / "calendar.sqlite3").model_dump_json())
    assert main(["status", "--config", str(config)]) == 0
    assert main(["backfill", "--config", str(config), "--allow-network"]) == 2
    assert not CalendarStore(tmp_path / "calendar.sqlite3").observations(NOW)
