from datetime import timedelta

from codex_trading.calendar.collector import Response
from codex_trading.calendar.fundamental import StoredCalendarSource, merge_bundles
from codex_trading.intelligence.fundamental import analyze_fundamentals
from codex_trading.intelligence.models import FactCategory, FundamentalBundle, IntelligencePolicy
from codex_trading.models import Symbol
from tests.calendar.test_collector import NOW, body, make


def policy():
    return IntelligencePolicy(trusted_source_hosts=("www.forexfactory.com",))


def test_calendar_is_not_complete_fundamental_or_news_coverage(tmp_path):
    collector, _, _ = make(tmp_path, [Response(200, body())])
    collector.collect()
    source = StoredCalendarSource(collector.config)
    bundle = source.collect(Symbol.EURUSD, NOW)
    context = analyze_fundamentals(Symbol.EURUSD, NOW, policy(), bundle)
    assert context.event_risk == "UNKNOWN" and not context.ready
    assert FactCategory.CALENDAR not in context.missing_categories
    assert FactCategory.NEWS in context.missing_categories
    assert bundle.feeds[0].categories == (FactCategory.CALENDAR,)
    assert not source.collect(Symbol.EURUSD, NOW - timedelta(seconds=1)).feeds


def test_source_must_be_explicitly_trusted(tmp_path):
    collector, _, _ = make(tmp_path, [Response(200, body())])
    collector.collect()
    bundle = StoredCalendarSource(collector.config).collect(Symbol.EURUSD, NOW)
    context = analyze_fundamentals(Symbol.EURUSD, NOW, IntelligencePolicy(), bundle)
    assert context.issues and not context.ready


def test_uncertain_all_day_and_global_events_block_entire_window(tmp_path):
    collector, _, _ = make(
        tmp_path,
        [
            Response(
                200,
                body(
                    country="ALL",
                    date="2026-09-29T00:00:00-04:00",
                    time_precision="DAY",
                    scheduled_until="2026-09-30T00:00:00-04:00",
                ),
            )
        ],
    )
    collector.collect()
    source = StoredCalendarSource(collector.config)
    for symbol in Symbol:
        bundle = source.collect(symbol, NOW)
        assert bundle.facts[0].event_until > NOW
        assert (
            analyze_fundamentals(symbol, NOW, policy(), bundle).event_risk
            == "PROHIBITED_EVENT_WINDOW"
        )


def test_reschedule_replaces_week_view_and_old_replay_retains_old_observation(tmp_path):
    collector, _, now = make(
        tmp_path, [Response(200, body()), Response(200, body(date="2026-09-29T09:30:00-04:00"))]
    )
    collector.collect()
    source = StoredCalendarSource(collector.config)
    before = source.collect(Symbol.EURUSD, NOW)
    now[0] += timedelta(hours=1)
    collector.collect()
    after = source.collect(Symbol.EURUSD, now[0])
    assert len(after.facts) == 1 and after.facts[0].fact_id == before.facts[0].fact_id
    assert after.facts[0].revision > before.facts[0].revision
    assert after.facts[0].event_at != before.facts[0].event_at
    assert source.collect(Symbol.EURUSD, NOW) == before
    assert (
        analyze_fundamentals(Symbol.EURUSD, now[0], policy(), after).event_risk
        == "PROHIBITED_EVENT_WINDOW"
    )


def test_failed_refresh_and_staleness_never_renew_checked_at(tmp_path):
    import pytest

    from codex_trading.calendar.models import CalendarFailure

    collector, _, now = make(tmp_path, [Response(200, body()), Response(403, b"")])
    collector.collect()
    source = StoredCalendarSource(collector.config)
    now[0] += timedelta(hours=1)
    with pytest.raises(CalendarFailure):
        collector.collect()
    bundle = source.collect(Symbol.EURUSD, now[0])
    assert not bundle.feeds[0].available and bundle.feeds[0].checked_at == NOW
    assert source.collect(Symbol.EURUSD, NOW).feeds[0].available
    assert not source.collect(Symbol.EURUSD, NOW + timedelta(hours=3)).feeds[0].available


def test_missing_currency_scope_and_week_boundary_are_visible(tmp_path):
    collector, _, now = make(tmp_path, [Response(200, body())])
    collector.collect()
    source = StoredCalendarSource(collector.config)
    # A current-week feed cannot establish the next week's event coverage.
    cutoff = NOW + timedelta(days=4)
    context = analyze_fundamentals(
        Symbol.EURUSD, cutoff, policy(), source.collect(Symbol.EURUSD, cutoff)
    )
    assert FactCategory.CALENDAR in context.missing_categories
    config = collector.config.model_copy(update={"database": tmp_path / "missing.sqlite3"})
    assert StoredCalendarSource(config).collect(Symbol.EURUSD, NOW) == FundamentalBundle()


def test_conflicting_intervals_are_preserved_for_assurance(tmp_path):
    collector, _, _ = make(
        tmp_path,
        [
            Response(
                200,
                body(
                    time_precision="DAY",
                    date="2026-09-29T00:00:00-04:00",
                    scheduled_until="2026-09-30T00:00:00-04:00",
                ),
            )
        ],
    )
    collector.collect()
    bundle = StoredCalendarSource(collector.config).collect(Symbol.EURUSD, NOW)
    conflicting = bundle.facts[0].model_copy(update={"event_until": NOW + timedelta(hours=1)})
    merged = merge_bundles(bundle, FundamentalBundle(facts=(conflicting,)))
    context = analyze_fundamentals(Symbol.EURUSD, NOW, policy(), merged)
    assert context.conflicting_fact_ids and not context.ready


def test_atomic_export_is_calendar_only_and_keeps_receipt_timestamps(tmp_path, capsys):
    from codex_trading.calendar.cli import main

    collector, _, _ = make(tmp_path, [Response(200, body())])
    collector.collect()
    config = tmp_path / "config.json"
    config.write_text(collector.config.model_dump_json())
    output = tmp_path / "calendar.json"
    assert (
        main(
            ["export", "--config", str(config), "--as-of", NOW.isoformat(), "--output", str(output)]
        )
        == 0
    )
    bundle = FundamentalBundle.model_validate_json(output.read_text())
    assert len(bundle.feeds) == 3 and all(f.source.received_at == NOW for f in bundle.facts)
    assert "calendar_only" in capsys.readouterr().out
