import gzip
import zlib
from datetime import date

import httpx
import pytest

from adapters.news.forex_factory import fetch_forex_factory_week
from tests.contract.test_forex_factory_history import page


@pytest.mark.parametrize("encoding", ["gzip", "deflate"])
async def test_browser_headers_and_supported_compression(encoding):
    body = page().encode()
    compressed = gzip.compress(body) if encoding == "gzip" else zlib.compress(body)
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200,
            content=compressed,
            headers={"content-type": "text/html", "content-encoding": encoding},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        supported_encoding = client.headers["Accept-Encoding"]
        events = await fetch_forex_factory_week(date(2026, 9, 27), client=client)

    headers = requests[0].headers
    assert headers["User-Agent"] == (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
    )
    assert headers["Accept"] == (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    )
    assert headers["Accept-Language"] == "en-US,en;q=0.9"
    assert headers["Accept-Encoding"] == supported_encoding
    assert headers["Cache-Control"] == "no-cache"
    assert headers["Pragma"] == "no-cache"
    assert headers["Upgrade-Insecure-Requests"] == "1"
    assert len(events) == 1 and events[0].name == "Inflation release"


async def test_browser_headers_do_not_turn_http_rejection_into_calendar_coverage():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(403, text="Forbidden"))
    ) as client:
        with pytest.raises(httpx.HTTPStatusError) as error:
            await fetch_forex_factory_week(date(2026, 9, 27), client=client)
    assert error.value.response.status_code == 403


async def test_custom_history_feed_retains_its_client_headers_and_json_contract():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200, json={"period_start": "2026-09-27", "period_end": "2026-10-03", "events": []}
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(respond),
        headers={"User-Agent": "CustomCalendar/1", "Accept": "application/json"},
    ) as client:
        assert await fetch_forex_factory_week(
            date(2026, 9, 27),
            url_template="https://calendar.test/{start}/{end}.json",
            client=client,
        ) == []
    assert requests[0].headers["User-Agent"] == "CustomCalendar/1"
    assert requests[0].headers["Accept"] == "application/json"


async def test_generic_calendar_cell_class_does_not_hide_event_fields():
    html = page().replace('class="calendar__', 'class="calendar__cell calendar__')
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, text=html, headers={"content-type": "text/html"})
        )
    ) as client:
        events = await fetch_forex_factory_week(date(2026, 9, 27), client=client)
    assert len(events) == 1 and events[0].impact == "HIGH"


@pytest.mark.parametrize(
    ("icon_class", "impact"),
    [
        ("icon--ff-impact-red", "HIGH"),
        ("icon--ff-impact-ora", "MEDIUM"),
        ("icon--ff-impact-yel", "LOW"),
        ("icon--ff-impact-gra", "NON_ECONOMIC"),
    ],
)
async def test_live_impact_icon_classes_without_title_attributes(icon_class, impact):
    html = page().replace('class="calendar__', 'class="calendar__cell calendar__')
    html = html.replace('title="High Impact Expected"', f'class="icon {icon_class}"')
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, text=html, headers={"content-type": "text/html"})
        )
    ) as client:
        events = await fetch_forex_factory_week(date(2026, 9, 27), client=client)
    assert len(events) == 1 and events[0].impact == impact
