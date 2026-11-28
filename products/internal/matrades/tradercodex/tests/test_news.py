import sqlite3
import ssl
import urllib.error
from contextlib import closing
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from codex_trading.calendar.models import BackfillFailure, BackfillResult, CalendarConfig
from codex_trading.intelligence.fundamental import FOCUS, analyze_fundamentals
from codex_trading.intelligence.models import (
    FactCategory,
    FeedStatus,
    FundamentalBundle,
    IntelligencePolicy,
)
from codex_trading.models import Symbol
from codex_trading.news import (
    ENDPOINTS,
    NewsCollector,
    NewsConfig,
    NewsSource,
    calendar_backfill_status,
    parse_article,
    parse_rates,
    parse_rss,
    public_link,
)
from codex_trading.operations.lock import ProcessLock

NOW = datetime(2026, 10, 20, 12, tzinfo=UTC)


def rss(
    title="SYNTHETIC_PUBLICATION",
    stamp="Tue, 20 Oct 2026 11:00:00 GMT",
    link="https://www.federalreserve.gov/synthetic-release",
):
    return (
        f"<rss><channel><item><title>{title}</title><link>{link}</link>"
        f"<pubDate>{stamp}</pubDate></item></channel></rss>"
    ).encode()


def make(tmp_path, transport, **changes):
    config = NewsConfig(
        enabled=True,
        database=tmp_path / "news.sqlite3",
        output=tmp_path / "news.json",
        sources=(
            NewsSource(source_id="fed", categories=(FactCategory.RATES,), symbols=(Symbol.EURUSD,)),
        ),
        **changes,
    )
    time = [NOW]
    return (
        NewsCollector(
            config, transport=transport, clock=lambda: time[0], lock_directory=tmp_path / "locks"
        ),
        time,
    )


def test_publication_is_timestamped_and_no_future_replay_leak(tmp_path):
    collector, time = make(tmp_path, lambda *_: rss())
    assert collector.collect() == {"fed": "OK"}
    assert not collector.bundle(NOW - timedelta(seconds=1)).facts
    bundle = collector.export()
    fact = bundle.facts[0]
    assert fact.source.observed_at == NOW - timedelta(hours=1)
    assert fact.source.received_at == NOW
    assert "source claim/commentary" in fact.statement
    assert bundle.feeds[0].coverage_kind == "OBSERVATION"
    assert bundle.feeds[0].coverage_start == bundle.feeds[0].coverage_end == NOW
    assert collector.config.output.exists()


def test_duplicate_collector_is_rejected_with_an_isolated_real_process_lock(tmp_path):
    collector, _ = make(tmp_path, lambda *_: rss())
    with (
        ProcessLock("public-news-collector", tmp_path / "locks"),
        pytest.raises(RuntimeError, match="already running"),
    ):
        collector.collect()


def test_unchanged_receipts_are_not_renewed_and_revisions_are_auditable(tmp_path):
    response = [rss()]
    collector, time = make(tmp_path, lambda *_: response[0])
    collector.collect()
    original = collector.bundle(NOW).facts[0]
    time[0] += timedelta(seconds=901)
    collector.collect()
    assert collector.bundle(time[0]).facts[0].source.received_at == NOW
    response[0] = rss("SYNTHETIC_REVISED_PUBLICATION")
    time[0] += timedelta(seconds=901)
    collector.collect()
    current = collector.bundle(time[0]).facts[0]
    assert current.revision == 2 and current.fact_id == original.fact_id
    assert collector.bundle(NOW).facts[0] == original


def test_failed_source_does_not_reuse_success_as_current_coverage(tmp_path):
    fail = [False]

    def transport(*_):
        if fail[0]:
            raise OSError("SYNTHETIC_SECRET_DO_NOT_LOG")
        return rss()

    collector, time = make(tmp_path, transport)
    collector.collect()
    fail[0] = True
    time[0] += timedelta(seconds=901)
    assert collector.collect() == {"fed": "SOURCE_UNAVAILABLE"}
    assert not collector.bundle(time[0]).feeds[0].available
    assert collector.collect() == {"fed": "SOURCE_UNAVAILABLE"}


def test_certificate_failure_is_persisted_without_exception_secrets(tmp_path):
    def fail(*_args):
        raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "SYNTHETIC_SECRET"))

    collector, time = make(tmp_path, fail)
    assert collector.collect() == {"fed": "TLS_CERTIFICATE_VERIFY_FAILED"}
    assert not collector.bundle(time[0]).feeds[0].available
    with closing(sqlite3.connect(collector.config.database)) as db:
        rows = db.execute("SELECT status FROM news_fetches").fetchall()
    assert rows == [("TLS_CERTIFICATE_VERIFY_FAILED",)]


def test_quiet_fresh_feed_preserves_receipt_and_reconfirms_publication_availability(tmp_path):
    collector, time = make(tmp_path, lambda *_: rss())
    collector.collect()
    original = collector.bundle(NOW).facts[0]
    time[0] += timedelta(seconds=901)
    collector.collect()
    time[0] += timedelta(seconds=901)
    collector.collect()
    current = collector.bundle(time[0]).facts[0]
    assert current.source == original.source and current.revision == 1
    assert current.valid_until > original.valid_until
    assert not collector.bundle(time[0] + timedelta(seconds=1800)).feeds[0].available


@pytest.mark.parametrize(
    "raw",
    [
        b"<rss/>",
        rss(stamp="2026-10-20T11:00:00"),
        rss(link="https://evil.invalid/redirect"),
        b'<!DOCTYPE a [<!ENTITY x "boom">]><rss/>',
    ],
)
def test_empty_naive_external_and_entity_feeds_rejected(raw):
    with pytest.raises(ValueError):
        parse_rss(
            raw,
            NewsSource(source_id="fed", categories=(FactCategory.NEWS,), symbols=(Symbol.EURUSD,)),
        )


def test_future_publication_does_not_establish_coverage(tmp_path):
    collector, _ = make(tmp_path, lambda *_: rss(stamp="Tue, 20 Oct 2026 13:00:00 GMT"))
    assert collector.collect() == {"fed": "FUTURE_OR_INCONSISTENT_TIMESTAMP"}
    assert not collector.bundle(NOW).feeds[0].available


def test_octa_relative_timestamp_is_bounded_and_never_claimed_exact():
    article = parse_article(
        b"<h1>SYNTHETIC_OCTA_HEADLINE</h1>",
        ENDPOINTS["octa"] + "view/123/",
        received=NOW,
        requested=NOW - timedelta(seconds=2),
        label="34 minutes ago",
    )
    assert article.publication_precision == "INTERVAL"
    assert article.published_at == NOW - timedelta(minutes=35, seconds=2)
    assert article.published_until == NOW - timedelta(minutes=34)
    with pytest.raises(ValueError):
        parse_article(b"<h1>SYNTHETIC</h1>", article.url, received=NOW, label="unknown")


def test_octa_image_links_do_not_lose_timestamp_or_duplicate_article(tmp_path):
    listing = (
        b'<a href="/markets/news/view/123/">image</a>'
        b'<div class="article-block__time">5 minutes ago</div>'
        b'<h2 class="article-block__title">'
        b'<a href="/markets/news/view/123/">SYNTHETIC</a></h2>'
    )

    def transport(url, _):
        return listing if url == ENDPOINTS["octa"] else b"<h1>SYNTHETIC_OCTA</h1>"

    collector, time = make(tmp_path, transport)
    collector.config = NewsConfig.model_validate(
        {
            **collector.config.model_dump(),
            "sources": [
                {"source_id": "octa", "categories": ["MARKET_NEWS"], "symbols": ["EURUSD"]}
            ],
        }
    )
    assert collector.collect() == {"octa": "OK"}
    first = collector.bundle(NOW).facts[0]
    assert first.publication_precision == "INTERVAL"
    assert first.publication_until is not None
    time[0] += timedelta(seconds=901)
    collector.collect()
    assert collector.bundle(time[0]).facts[0].source.received_at == NOW
    with closing(sqlite3.connect(collector.config.database)) as db:
        assert db.execute("SELECT COUNT(*) FROM news_articles").fetchone()[0] == 1


def test_fresh_news_observations_do_not_promise_future_calendar_coverage():
    feeds = [
        FeedStatus(
            provider="SYNTHETIC",
            categories=tuple(
                category for category in FOCUS[Symbol.EURUSD] if category != FactCategory.CALENDAR
            ),
            symbols=(Symbol.EURUSD,),
            checked_at=NOW,
            valid_until=NOW + timedelta(minutes=30),
            coverage_start=NOW,
            coverage_end=NOW,
            coverage_kind="OBSERVATION",
            available=True,
            reference="SYNTHETIC",
        )
    ]
    policy = IntelligencePolicy()
    result = analyze_fundamentals(Symbol.EURUSD, NOW, policy, FundamentalBundle(feeds=tuple(feeds)))
    assert result.missing_categories == (FactCategory.CALENDAR,)
    feeds.append(
        FeedStatus(
            provider="SYNTHETIC_CALENDAR",
            categories=(FactCategory.CALENDAR,),
            symbols=(Symbol.EURUSD,),
            checked_at=NOW,
            valid_until=NOW + timedelta(hours=1),
            coverage_start=NOW,
            coverage_end=NOW + timedelta(hours=24),
            available=True,
            reference="SYNTHETIC",
        )
    )
    assert analyze_fundamentals(
        Symbol.EURUSD, NOW, policy, FundamentalBundle(feeds=tuple(feeds))
    ).ready
    assert not analyze_fundamentals(
        Symbol.EURUSD, NOW + timedelta(minutes=31), policy, FundamentalBundle(feeds=tuple(feeds))
    ).ready


def test_private_or_credential_bearing_links_are_rejected():
    for url in (
        "https://127.0.0.1/path",
        "https://user:secret@www.federalreserve.gov/path",
        "https://www.federalreserve.gov/path?token=secret",
    ):
        with pytest.raises(ValueError):
            public_link(url, "www.federalreserve.gov")


def test_bea_accepts_only_explicit_official_host_aliases():
    source = NewsSource(
        source_id="bea", categories=(FactCategory.INFLATION,), symbols=(Symbol.XAUUSD,)
    )
    for host in ("bea.gov", "www.bea.gov"):
        assert parse_rss(rss(link=f"https://{host}/synthetic-release"), source)
    with pytest.raises(ValueError):
        parse_rss(rss(link="https://bea.gov.evil.invalid/release"), source)


def rates_page(value="4.25", release="October 19, 2026"):
    return (
        f'<div>Release date: {release}</div><table id="h15table"><tr>'
        '<th id="col1">2026<br>Oct<br>16</th></tr>'
        '<tr><th id="nominal">Nominal</th></tr>'
        f'<tr><th>2-year</th><td headers="nominal col1">{value}</td></tr>'
        f'<tr><th>10-year</th><td headers="nominal col1">{value}</td></tr>'
        '<tr><th>10-year</th><td headers="real col1">2.50</td></tr></table>'
    ).encode()


def test_rates_use_dated_nominal_yields_not_real_yields_or_live_quotes():
    article = parse_rates(rates_page(), NOW)[0]
    assert "2-year 4.25%" in article.title and "10-year 4.25%" in article.title
    assert "2026-10-16" in article.title and "not live quotes" in article.title
    assert article.publication_precision == "INTERVAL"
    assert article.published_at == datetime(2026, 10, 19, 4, tzinfo=UTC)
    assert article.published_until == datetime(2026, 10, 20, 4, tzinfo=UTC)


@pytest.mark.parametrize(
    "raw", [b"<html/>", rates_page("n.a."), rates_page(release="October 21, 2026")]
)
def test_missing_unavailable_or_future_rates_are_rejected(raw):
    with pytest.raises(ValueError):
        parse_rates(raw, NOW)


@pytest.mark.parametrize("reason", ["HTTP_403", "COOLDOWN", "FAILURE_LIMIT", "BATCH_TIME_BUDGET"])
def test_historical_calendar_failure_is_not_hidden_by_pending(reason):
    week = NOW.date()
    outcome = BackfillResult(
        requested_weeks=(week,),
        missing_weeks=(week,),
        failures=(BackfillFailure(week=week, reason=reason),),
    )
    assert calendar_backfill_status(outcome) == reason


def test_calendar_backfill_pending_and_complete_remain_distinct():
    week = NOW.date()
    assert (
        calendar_backfill_status(BackfillResult(requested_weeks=(week,), missing_weeks=(week,)))
        == "PENDING"
    )
    assert (
        calendar_backfill_status(
            BackfillResult(requested_weeks=(week,), reused_weeks=(week,), complete=True)
        )
        == "OK"
    )


@pytest.mark.parametrize("reason", [None, "HTTP_403"])
def test_source_loop_reports_calendar_history_separately_from_current_feed(
    tmp_path, monkeypatch, reason
):
    from codex_trading import news
    from codex_trading.operations.monitoring import OperationsStore

    collector, _ = make(tmp_path, lambda *_: rss())
    news_config = tmp_path / "collector-config.json"
    news_config.write_text(collector.config.model_dump_json())
    calendar = CalendarConfig(
        enabled=True,
        database=tmp_path / "calendar.sqlite3",
        calendar_timezone="UTC",
        verified_unfiltered_source=True,
        covered_currencies=("USD", "EUR"),
        history_days=7,
    )
    calendar_path = tmp_path / "calendar-config.json"
    calendar_path.write_text(calendar.model_dump_json())
    week = NOW.date()
    outcome = BackfillResult(
        requested_weeks=(week,),
        complete=reason is None,
        missing_weeks=(week,) if reason else (),
        failures=(BackfillFailure(week=week, reason=reason),) if reason else (),
    )
    monkeypatch.setattr(news, "NewsCollector", lambda *_: collector)
    monkeypatch.setattr(
        news,
        "CalendarCollector",
        lambda *_: SimpleNamespace(
            config=calendar, collect=lambda: None, backfill=lambda *_: outcome
        ),
    )
    monkeypatch.setattr(
        news,
        "ProcessLock",
        lambda name, directory=None: ProcessLock(name, directory or tmp_path / "locks"),
    )
    assert news.main(
        [
            "--config",
            str(news_config),
            "--calendar-config",
            str(calendar_path),
            "--allow-network",
            "--stop-file",
            str(tmp_path / "STOP"),
        ]
    ) == (2 if reason else 0)
    health = {
        x.component: x for x in OperationsStore(tmp_path / "operations.sqlite3").observations(NOW)
    }
    assert health["source:forex_factory"].status == "OK"
    assert health["source:calendar_backfill"].status == ("BLOCKED" if reason else "OK")
    assert health["source:calendar_backfill"].reason == (reason or "OK")
