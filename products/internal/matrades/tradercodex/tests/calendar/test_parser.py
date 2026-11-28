import json
from datetime import date

import pytest

from codex_trading.calendar.parser import parse_html, parse_json
from tests.calendar.test_exported_parser_cases import page


def payload(**changes):
    return json.dumps(
        [
            {
                "title": "SYNTHETIC_TEST_ONLY",
                "country": "USD",
                "impact": "High",
                "date": "2026-09-28T08:30:00-04:00",
                **changes,
            }
        ]
    ).encode()


def test_json_retains_values_and_provider_identity():
    parsed = parse_json(
        payload(id="source-1", forecast="100K", actual="0", previous="90K"),
        date(2026, 9, 27),
        "America/New_York",
    )
    event = parsed.events[0]
    assert event.source_id == "source-1" and event.actual == "0"
    assert event.forecast == "100K" and event.previous == "90K"
    assert not parsed.declared_interval


@pytest.mark.parametrize(
    "raw", [b"[]", b"{}", b"[null]", payload(date="2026-09-28T08:30:00"), payload(impact="garbage")]
)
def test_empty_naive_and_unclassified_responses_fail_closed(raw):
    with pytest.raises(ValueError):
        parse_json(raw, date(2026, 9, 27), "America/New_York")


def test_only_explicit_exact_interval_can_represent_empty_history():
    raw = json.dumps(
        {"period_start": "2026-09-27", "period_end": "2026-10-03", "events": []}
    ).encode()
    assert parse_json(raw, date(2026, 9, 27), "America/New_York").declared_interval
    with pytest.raises(ValueError):
        parse_json(raw, date(2026, 10, 4), "America/New_York")


@pytest.mark.parametrize(
    "week,day,heading,clock",
    [
        (date(2026, 3, 8), "Mar 8", "Mar 8, 2026 - Mar 14, 2026", "2:30am"),
        (date(2026, 11, 1), "Nov 1", "Nov 1, 2026 - Nov 7, 2026", "1:30am"),
    ],
)
def test_dst_gaps_and_folds_are_never_claimed_exact(week, day, heading, clock):
    with pytest.raises(ValueError, match="ambiguous or nonexistent"):
        parse_html(page(week_date=day, heading=heading, event_time=clock), week)


def test_html_values_scope_and_uncertainty_are_retained():
    html = page(event_time="Tentative", heading="Sep 27, 2026 - Oct 3, 2026")
    html = html.replace(
        "</tr>",
        """<td class="calendar__actual">1.5%</td>
        <td class="calendar__forecast">1.0%</td><td class="calendar__previous">
        <span title="Revised From 0.5%">0.6%</span></td></tr>""",
    )
    parsed = parse_html(html + "Filters Off", date(2026, 9, 27))
    event = parsed.events[0]
    assert event.scheduled_until > event.scheduled_at and event.time_precision == "DAY"
    assert (event.actual, event.forecast, event.previous, event.original_previous) == (
        "1.5%",
        "1.0%",
        "0.6%",
        "0.5%",
    )
    assert parsed.unfiltered and parsed.declared_interval
    assert not parse_html(page(), date(2026, 9, 27)).declared_interval


@pytest.mark.parametrize(
    "icon,expected",
    [
        ("icon--ff-impact-red", "HIGH"),
        ("icon--ff-impact-ora", "MEDIUM"),
        ("icon--ff-impact-yel", "LOW"),
        ("icon--ff-impact-gra", "NON_ECONOMIC"),
    ],
)
def test_semantic_cells_and_impact_icons_ported_from_export(icon, expected):
    html = page().replace('class="calendar__', 'class="calendar__cell calendar__')
    html = html.replace('title="High Impact Expected"', f'class="icon {icon}"')
    assert parse_html(html, date(2026, 9, 27)).events[0].impact == expected
