from datetime import date

import pytest

from codex_trading.calendar.models import CalendarSnapshot
from codex_trading.calendar.parser import parse_html
from tests.calendar.test_collector import Response, make
from tests.calendar.test_exported_parser_cases import page


def synthetic_page(**changes):
    body = page(**changes)
    return (
        '<meta property="og:url" content="https://www.forexfactory.com/calendar?week=sep27.2026">'
        '<script>settings: {"begin_date":"September 27, 2026",'
        '"end_date":"October 3, 2026"},\n</script>' + body + " Filters Off"
    )


def test_static_json_metadata_declares_year_without_executing_scripts():
    parsed = parse_html(synthetic_page(), date(2026, 9, 27))
    assert parsed.declared_interval and parsed.unfiltered
    assert not parse_html(
        synthetic_page().replace("week=sep27.2026", "week=sep27.2025"), date(2026, 9, 27)
    ).declared_interval
    assert not parse_html(
        synthetic_page().replace("September 27, 2026", "September 27, 2025"), date(2026, 9, 27)
    ).declared_interval


def test_empty_history_release_columns_are_missing_not_invalid_strings():
    body = synthetic_page().replace(
        "</tr>", '<td class="calendar__actual"> </td><td class="calendar__previous"></td></tr>'
    )
    event = parse_html(body, date(2026, 9, 27)).events[0]
    assert event.actual is None and event.previous is None


def test_source_declared_history_zone_requires_full_unfiltered_interval(tmp_path):
    body = synthetic_page().replace("America/New_York", "Africa/Harare")
    collector, _, _ = make(
        tmp_path, [Response(200, body.encode(), "text/html")], accept_declared_history_timezone=True
    )
    snapshot = collector.collect(date(2026, 9, 27))
    assert snapshot.calendar_timezone == "Africa/Harare" and snapshot.coverage_verified
    assert snapshot.kind.value == "RETROSPECTIVE_SCHEDULE_NOT_VINTAGE"


def test_modern_event_ids_keep_repeated_same_day_speeches_distinct():
    body = synthetic_page().replace("data-eventid", "data-event-id")
    start = body.index('<tr class="calendar__row"')
    row = body[start : body.index("</tr>", start) + 5]
    second = row.replace('data-event-id="1"', 'data-event-id="2"').replace("8:30am", "10:30am")
    parsed = parse_html(body.replace("</table>", second + "</table>"), date(2026, 9, 27))
    assert [event.source_id for event in parsed.events] == ["1", "2"]
    snapshot = CalendarSnapshot(
        week=date(2026, 9, 27),
        calendar_timezone=parsed.calendar_timezone,
        collected_at="2026-10-20T12:00:00Z",
        source_url="https://www.forexfactory.com/calendar?week=sep27.2026",
        raw_sha256="a" * 64,
        kind="RETROSPECTIVE_SCHEDULE_NOT_VINTAGE",
        events=parsed.events,
    )
    assert len({event.event_id for event in snapshot.events}) == 2


def test_conflicting_modern_and_legacy_source_identifiers_are_rejected():
    with pytest.raises(ValueError, match="conflicting provider"):
        parse_html(
            synthetic_page().replace('data-eventid="1"', 'data-eventid="1" data-event-id="2"'),
            date(2026, 9, 27),
        )
