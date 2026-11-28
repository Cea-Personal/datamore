import json
from datetime import timedelta

import pytest
from pydantic import ValidationError

from codex_trading.intelligence.cli import main
from codex_trading.intelligence.data import read_series
from codex_trading.intelligence.fundamental import FileFundamentalSource, analyze_fundamentals
from codex_trading.intelligence.models import FactCategory, FundamentalFact, IntelligencePolicy
from codex_trading.models import Provenance, Symbol
from codex_trading.mt5.history import HistoryStore
from codex_trading.mt5.schemas import (
    BrokerIdentity,
    CandleBatch,
    Completeness,
    SymbolMapping,
    Timeframe,
)


def fact(now, **updates):
    fields = dict(
        fact_id="SYNTHETIC_RELEASE",
        category=FactCategory.CALENDAR,
        symbols=(Symbol.EURUSD,),
        statement="SYNTHETIC_TEST_ONLY: calendar fixture",
        source=Provenance(
            provider="SYNTHETIC_TEST_ONLY",
            dataset_id="test",
            record_id="test",
            observed_at=now - timedelta(hours=1),
            received_at=now - timedelta(minutes=1),
            sha256="b" * 64,
        ),
        source_url="https://www.federalreserve.gov/",
        event_at=now + timedelta(hours=1),
        impact="HIGH",
        confirmed=True,
        valid_until=now + timedelta(days=1),
    )
    fields.update(updates)
    return FundamentalFact(**fields)


def test_facts_coverage_and_event_windows(now, covered_fundamentals):
    policy = IntelligencePolicy()
    empty = analyze_fundamentals(Symbol.EURUSD, now, policy, covered_fundamentals)
    assert empty.ready and empty.event_risk == "NO_PROHIBITED_EVENT_IN_COVERED_WINDOW"
    bundle = covered_fundamentals.model_copy(update={"facts": (fact(now, event_at=now),)})
    result = analyze_fundamentals(Symbol.EURUSD, now, policy, bundle)
    assert result.ready and result.event_risk == "PROHIBITED_EVENT_WINDOW"
    assert result.facts[0].confirmed and result.interpretations


def test_later_revisions_do_not_leak(now, covered_fundamentals):
    older = fact(now)
    later = fact(
        now,
        revision=2,
        statement="SYNTHETIC_FUTURE_REVISION",
        source=older.source.model_copy(
            update={
                "observed_at": now + timedelta(hours=1),
                "received_at": now + timedelta(hours=1),
            }
        ),
    )
    bundle = covered_fundamentals.model_copy(update={"facts": (older, later)})
    result = analyze_fundamentals(Symbol.EURUSD, now, IntelligencePolicy(), bundle)
    assert result.facts == (older,)


def test_expired_revision_does_not_resurrect_older_fact(now, covered_fundamentals):
    old = fact(now)
    recent = fact(now, revision=2, valid_until=now - timedelta(seconds=1))
    result = analyze_fundamentals(
        Symbol.EURUSD,
        now,
        IntelligencePolicy(),
        covered_fundamentals.model_copy(update={"facts": (old, recent)}),
    )
    assert not result.ready and result.facts == ()
    assert result.event_risk == "UNKNOWN"


def test_conflicting_unconfirmed_and_untrusted_sources(now, covered_fundamentals):
    policy = IntelligencePolicy()
    variants = [
        (fact(now), fact(now, statement="SYNTHETIC_CONFLICT")),
        (fact(now, confirmed=False),),
        (fact(now, source_url="https://untrusted.example/"),),
        (fact(now, impact="LOW"), fact(now, impact="HIGH")),
    ]
    for facts in variants:
        result = analyze_fundamentals(
            Symbol.EURUSD, now, policy, covered_fundamentals.model_copy(update={"facts": facts})
        )
        assert not result.ready and result.event_risk == "UNKNOWN"


@pytest.mark.parametrize("state", ["unavailable", "stale", "future", "short_coverage"])
def test_feed_failures_remain_unknown(now, covered_fundamentals, state):
    feed = covered_fundamentals.feeds[0]
    change = (
        {"available": False}
        if state == "unavailable"
        else (
            {"valid_until": now}
            if state == "stale"
            else (
                {"checked_at": now + timedelta(seconds=1)}
                if state == "future"
                else {"coverage_end": now + timedelta(hours=1)}
            )
        )
    )
    bundle = covered_fundamentals.model_copy(update={"feeds": (feed.model_copy(update=change),)})
    result = analyze_fundamentals(Symbol.EURUSD, now, IntelligencePolicy(), bundle)
    assert not result.ready and result.missing_categories and result.event_risk == "UNKNOWN"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "https://secret@example.com",
        "https://example.com/?token=secret",
        "https://example.com/#secret",
    ],
)
def test_credentials_cannot_be_embedded_in_fact_urls(now, url):
    with pytest.raises(ValidationError):
        fact(now, source_url=url)


def test_validated_file_source_and_empty_example(now, covered_fundamentals, tmp_path):
    path = tmp_path / "facts.json"
    path.write_text(covered_fundamentals.model_dump_json())
    assert FileFundamentalSource(path).collect(Symbol.EURUSD, now) == covered_fundamentals
    empty = FileFundamentalSource(
        __import__("pathlib").Path("config/fundamentals.example.json")
    ).collect(Symbol.EURUSD, now)
    assert not analyze_fundamentals(Symbol.EURUSD, now, IntelligencePolicy(), empty).ready


def save_history(store, data, now, collected_at=None):
    identity = BrokerIdentity(
        broker="SYNTHETIC_TEST_BROKER", account_ref="d" * 64, server_ref="e" * 64
    )
    batch = CandleBatch(
        identity=identity,
        mapping=SymbolMapping(
            symbol=data.symbol,
            broker_symbol="SYNTHETIC_SYMBOL",
            base_currency="EUR",
            profit_currency="USD",
        ),
        timeframe=data.timeframe,
        requested_start=data.candles[0].time,
        requested_end=now,
        collected_at=collected_at or now,
        candles=data.candles,
        raw_sha256="f" * 64,
        completeness=Completeness.COMPLETE,
    )
    return store.save(batch, "a" * 64)


def test_stage1_storage_reuse_and_lookahead_filter(intelligence_series, now, tmp_path):
    store = HistoryStore(tmp_path)
    save_history(store, intelligence_series, now)
    data = read_series(store, "d" * 64, Symbol.EURUSD, Timeframe.H1, now)
    assert data.candles == intelligence_series.candles
    assert data.source.provider == "MetaTrader5/Stage1/Parquet"
    assert (
        read_series(store, "d" * 64, Symbol.EURUSD, Timeframe.H1, now - timedelta(seconds=1))
        is None
    )
    assert (
        read_series(
            store, "d" * 64, Symbol.EURUSD, Timeframe.H1, now - timedelta(seconds=1), replay=True
        )
        is not None
    )


def test_newest_overlapping_generation_selected(intelligence_series, now, tmp_path):
    store = HistoryStore(tmp_path)
    save_history(store, intelligence_series, now)
    shorter = intelligence_series.model_copy(update={"candles": intelligence_series.candles[-2:]})
    changed = shorter.candles[-1].model_copy(update={"tick_volume": 999})
    shorter = shorter.model_copy(update={"candles": (*shorter.candles[:-1], changed)})
    save_history(store, shorter, now, now + timedelta(minutes=1))
    data = read_series(store, "d" * 64, Symbol.EURUSD, Timeframe.H1, now + timedelta(minutes=1))
    assert len(data.candles) == len(intelligence_series.candles)
    assert data.candles[-1].tick_volume == 999


def test_cli_offline_reports_unknown_without_invented_data(now, tmp_path, capsys):
    args = [
        "--account-ref",
        "d" * 64,
        "--history-root",
        str(tmp_path / "history"),
        "--as-of",
        now.isoformat(),
        "--output-root",
        str(tmp_path / "reports"),
    ]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert len(result["reports"]) == 3
    assert all(not item["ready"] for item in result["reports"])
    for item in result["reports"]:
        data = json.loads(
            (__import__("pathlib").Path(item["directory"]) / "outlook.json").read_text()
        )
        assert not data["frames"] and data["fundamentals"]["event_risk"] == "UNKNOWN"


def test_cli_invalid_inputs_suppress_raw_errors(now, tmp_path, capsys):
    assert (
        main(["--account-ref", "invalid", "--as-of", "2026-01-01", "--output-root", str(tmp_path)])
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"] == "intelligence_report_failed"


def test_event_window_caps_report_validity(now, covered_fundamentals):
    event = fact(now, event_at=now + timedelta(minutes=40))
    bundle = covered_fundamentals.model_copy(update={"facts": (event,)})
    context = analyze_fundamentals(Symbol.EURUSD, now, IntelligencePolicy(), bundle)
    assert context.valid_until == now + timedelta(minutes=10)
    assert context.event_risk == "NO_PROHIBITED_EVENT_IN_COVERED_WINDOW"


def test_known_forming_tail_does_not_poison_closed_history(intelligence_series, now, tmp_path):
    store = HistoryStore(tmp_path)
    manifest = save_history(store, intelligence_series, now)
    batch = CandleBatch(
        identity=BrokerIdentity(
            broker=manifest.broker, account_ref=manifest.account_ref, server_ref=manifest.server_ref
        ),
        mapping=manifest.mapping,
        timeframe=manifest.timeframe,
        requested_start=manifest.interval_start,
        requested_end=now + timedelta(minutes=1),
        collected_at=now + timedelta(minutes=1),
        candles=intelligence_series.candles,
        raw_sha256="a" * 64,
        completeness=Completeness.INCOMPLETE,
        excluded_incomplete=1,
        issues=("incomplete_candles_excluded",),
    )
    # Replace identical interval only by using a new store: this case has no actual missing bars.
    isolated = HistoryStore(tmp_path / "closed-only")
    isolated.save(batch, "a" * 64)
    loaded = read_series(
        isolated, "d" * 64, Symbol.EURUSD, Timeframe.H1, now + timedelta(minutes=1)
    )
    assert loaded.completeness == Completeness.COMPLETE
