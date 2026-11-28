from datetime import UTC, date, datetime

import httpx
import pytest

from adapters.news.forex_factory import fetch_forex_factory_week, parse_forex_factory_week


def page(week_date="Sep 28", event_time="8:30am", impact="High", heading="Sep 27 - Oct 3"):
    return f'''<html><h2>{heading}</h2><table><tr class="calendar__row" data-eventid="1">
    <td class="calendar__date">Mon {week_date}</td>
    <td class="calendar__time">{event_time}</td>
    <td class="calendar__currency">USD</td>
    <td class="calendar__impact"><span title="{impact} Impact Expected"></span></td>
    <td class="calendar__event"><span>Inflation release</span></td>
    </tr></table><footer>Calendar Time Zone: America/New_York (GMT -4)</footer></html>'''


def test_historical_week_uses_explicit_timezone_and_preserves_untimed_events():
    events = parse_forex_factory_week(page(), date(2026, 9, 27))
    assert events[0].scheduled_at == datetime(2026, 9, 28, 12, 30, tzinfo=UTC)
    assert events[0].currency == "USD" and events[0].impact == "HIGH"
    day_event = parse_forex_factory_week(page(event_time="All Day"), date(2026, 9, 27))[0]
    assert day_event.time_precision == "DAY"
    assert day_event.scheduled_until > day_event.scheduled_at


@pytest.mark.parametrize("label", ["Day 1", "Day 3", "Day 4", "Day 10", "day 99", "Day   4"])
def test_any_positive_numbered_day_is_day_precision_not_a_release_hour(label):
    event = parse_forex_factory_week(page(event_time=label), date(2026, 9, 27))[0]
    assert event.time_precision == "DAY"
    assert event.scheduled_at == datetime(2026, 9, 28, 4, tzinfo=UTC)
    assert event.scheduled_until == datetime(2026, 9, 29, 4, tzinfo=UTC)


def test_date_in_time_cell_is_retained_as_unknown_not_falsely_exact():
    event = parse_forex_factory_week(
        page(week_date="Sep 9", event_time="Aug 15th", heading="Sep 6, 2026 - Sep 12, 2026"),
        date(2026, 9, 6),
    )[0]
    assert event.time_precision == "UNKNOWN"
    assert event.source_time_label == "Aug 15th"
    assert event.source_calendar_date == date(2026, 9, 9)
    # These are conservative page-week bounds, NOT the event's release time.
    assert event.scheduled_at == datetime(2026, 9, 6, 4, tzinfo=UTC)
    assert event.scheduled_until == datetime(2026, 9, 13, 4, tzinfo=UTC)


@pytest.mark.parametrize(
    "label", ["Day 0", "Day -1", "Day four", "", "25:00am", "Feb 30th", "garbage"]
)
def test_missing_malformed_and_invalid_time_labels_still_fail_closed(label):
    with pytest.raises(ValueError):
        parse_forex_factory_week(page(event_time=label), date(2026, 9, 27))


def test_blank_time_inherits_within_a_day_but_not_across_days():
    first = page()
    row = first[first.index('<tr class="calendar__row"') : first.index("</tr>") + 5]
    second = row.replace("Mon Sep 28", "").replace("8:30am", "")
    events = parse_forex_factory_week(
        first.replace("</table>", second + "</table>"), date(2026, 9, 27)
    )
    assert len(events) == 2 and events[0].scheduled_at == events[1].scheduled_at
    with pytest.raises(ValueError, match="time is unavailable"):
        parse_forex_factory_week(
            first.replace(
                "</table>",
                second.replace('calendar__date">', 'calendar__date">Tue Sep 29') + "</table>",
            ),
            date(2026, 9, 27),
        )


@pytest.mark.parametrize(
    "week,heading,event_day,expected",
    [
        (
            date(2026, 9, 20),
            "Sep 20, 2026 - Sep 26, 2026",
            "Sep 21",
            datetime(2026, 9, 21, 12, 30, tzinfo=UTC),
        ),
        (
            date(2026, 9, 20),
            "Sep 20, 2026 – Sep 26, 2026",
            "Sep 21",
            datetime(2026, 9, 21, 12, 30, tzinfo=UTC),
        ),
        (date(2026, 9, 20), "Sep 20 - 26", "Sep 21", datetime(2026, 9, 21, 12, 30, tzinfo=UTC)),
        (
            date(2026, 9, 20),
            "Sep 20 – 26, 2026",
            "Sep 21",
            datetime(2026, 9, 21, 12, 30, tzinfo=UTC),
        ),
        (
            date(2026, 9, 27),
            "Sep 27, 2026 - Oct 3, 2026",
            "Sep 28",
            datetime(2026, 9, 28, 12, 30, tzinfo=UTC),
        ),
        (
            date(2026, 8, 30),
            "Aug 30, 2026 - Sep 5, 2026",
            "Aug 31",
            datetime(2026, 8, 31, 12, 30, tzinfo=UTC),
        ),
        (
            date(2026, 12, 27),
            "Dec 27, 2026 - Jan 2, 2027",
            "Dec 28",
            datetime(2026, 12, 28, 13, 30, tzinfo=UTC),
        ),
        (
            date(2026, 12, 27),
            "Dec 27 - Jan 2, 2027",
            "Dec 28",
            datetime(2026, 12, 28, 13, 30, tzinfo=UTC),
        ),
    ],
)
def test_historical_week_accepts_explicit_years_and_compact_ranges(
    week, heading, event_day, expected
):
    events = parse_forex_factory_week(page(week_date=event_day, heading=heading), week)
    assert len(events) == 1
    assert events[0].scheduled_at == expected


@pytest.mark.parametrize(
    "week,heading,event_day",
    [
        (date(2026, 9, 20), "Sep 20, 2025 - Sep 26, 2025", "Sep 21"),
        (date(2026, 9, 20), "Sep 20, 2026 - Sep 26, 2025", "Sep 21"),
        (date(2026, 9, 20), "Sep 20, 2025 - Sep 26, 2026", "Sep 21"),
        (date(2026, 9, 20), "Sep 20 - Sep 26, 2025", "Sep 21"),
        (date(2026, 9, 20), "Sep 21, 2026 - Sep 26, 2026", "Sep 21"),
        (date(2026, 9, 20), "Sep 20, 2026 - Sep 25, 2026", "Sep 21"),
        (date(2026, 9, 20), "Sep 20, 2026", "Sep 21"),
        (date(2026, 12, 27), "Dec 27, 2026 - Jan 2, 2026", "Dec 28"),
        (date(2026, 8, 30), "Aug 30 - 5, 2026", "Aug 31"),
    ],
)
def test_historical_week_rejects_wrong_years_partial_and_ambiguous_ranges(week, heading, event_day):
    with pytest.raises(ValueError, match="does not declare the requested full week"):
        parse_forex_factory_week(page(week_date=event_day, heading=heading), week)


@pytest.mark.parametrize(
    "html",
    [
        "<html>Just a moment... Cloudflare</html>",
        page(week_date="Sep 21"),
        page().replace("America/New_York", "Unknown/Zone"),
        page(impact="Unknown"),
    ],
)
def test_challenges_wrong_dates_or_ambiguous_metadata_cannot_claim_coverage(html):
    with pytest.raises(ValueError):
        parse_forex_factory_week(html, date(2026, 9, 27))


async def test_historical_request_targets_the_requested_week_without_using_thisweek_export():
    urls = []

    def respond(request):
        urls.append(str(request.url))
        return httpx.Response(200, text=page())

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        events = await fetch_forex_factory_week(date(2026, 9, 27), client=client)
    assert len(events) == 1
    assert "week=sep27.2026" in urls[0]
    assert "thisweek" not in urls[0]


async def test_historical_json_template_requires_explicit_coverage_for_empty_weeks():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200, json={"period_start": "2026-09-27", "period_end": "2026-10-03", "events": []}
            )
        )
    ) as client:
        assert (
            await fetch_forex_factory_week(
                date(2026, 9, 27),
                url_template="https://calendar.test/{start}/{end}.json",
                client=client,
            )
            == []
        )
