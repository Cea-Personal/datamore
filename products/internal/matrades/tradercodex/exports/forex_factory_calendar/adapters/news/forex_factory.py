"""Small, provider-owned Forex Factory calendar feed adapter."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from modules.analysis.models import EconomicEvent

DEFAULT_FOREX_FACTORY_FEED = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"


def week_start(day: date) -> date:
    """Forex Factory calendar weeks run Sunday through Saturday."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def historical_week_url(week: date) -> str:
    week = week_start(week)
    # Explicit English month codes are independent of the worker's locale.
    month = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    return (
        f"https://www.forexfactory.com/calendar?week={month[week.month - 1]}{week.day}.{week.year}"
    )


class _CalendarTable(HTMLParser):
    """Read public calendar rows only; no script execution or challenge bypass."""

    def __init__(self):
        super().__init__()
        self.rows, self.text = [], []
        self.row, self.cell = None, None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = attributes.get("class", "").split()
        if tag == "tr" and "calendar__row" in classes:
            self.row = {}
        if self.row is not None:
            if tag == "td":
                self.cell = next(
                    (
                        c.removeprefix("calendar__")
                        for c in classes
                        if c
                        in {
                            "calendar__date",
                            "calendar__time",
                            "calendar__currency",
                            "calendar__impact",
                            "calendar__event",
                        }
                    ),
                    None,
                )
            if self.cell == "impact":
                impact = attributes.get("title") or next(
                    (
                        label
                        for icon, label in {
                            "icon--ff-impact-red": "High Impact Expected",
                            "icon--ff-impact-ora": "Medium Impact Expected",
                            "icon--ff-impact-yel": "Low Impact Expected",
                            "icon--ff-impact-gra": "Non-Economic",
                        }.items()
                        if icon in classes
                    ),
                    "",
                )
                if impact:
                    self.row["impact"] = impact

    def handle_endtag(self, tag):
        if tag == "td":
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row, self.cell = None, None

    def handle_data(self, value):
        self.text.append(value.strip())
        if self.row is not None and self.cell and self.cell != "impact":
            self.row[self.cell] = (self.row.get(self.cell, "") + " " + value).strip()


def parse_forex_factory_week(html: str, week: date) -> list[EconomicEvent]:
    table = _CalendarTable()
    table.feed(html)
    text = " ".join(table.text)
    if not table.rows:
        raise ValueError("Historical calendar contains no verifiable event rows")
    zone_match = re.search(r"Calendar Time Zone:\s*([A-Za-z_]+/[A-Za-z_/-]+|UTC)", text)
    if zone_match is None:
        raise ValueError("Historical calendar timezone is unavailable")
    try:
        zone = ZoneInfo(zone_match[1])
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Historical calendar timezone is invalid") from exc
    week = week_start(week)
    dates = [week + timedelta(days=i) for i in range(7)]
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    # A single day's table is not proof that the entire week was returned.
    # Historical pages include a year on both endpoints; compact headings may omit it.
    # Capture optional years rather than ignoring them, so a different year's page
    # cannot establish coverage merely because its month/day labels happen to match.
    start_label = (
        rf"\b{months[week.month - 1]}\s*{week.day}\b"
        r"(?:\s*,?\s*(?P<start_year>\d{4})\b)?"
    )
    last = dates[-1]
    end_month = rf"{months[last.month - 1]}\s*"
    if week.month == last.month:
        end_month = rf"(?:{end_month})?"
    end_label = rf"{end_month}{last.day}\b" r"(?:\s*,?\s*(?P<end_year>\d{4})\b)?"
    ranges = re.finditer(start_label + r"\s*[-–]\s*" + end_label, text)
    if not any(
        match["start_year"] in {None, str(week.year)}
        and match["end_year"] in {None, str(last.year)}
        for match in ranges
    ):
        raise ValueError("Historical calendar does not declare the requested full week")
    current_day, current_time, events = None, None, []
    for row in table.rows:
        label = row.get("date", "")
        if label:
            match = re.search(
                r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s*(\d{1,2})", label
            )
            if match is None:
                raise ValueError("Historical calendar event date is ambiguous")
            current_day = next(
                (d for d in dates if months[d.month - 1] == match[1] and d.day == int(match[2])),
                None,
            )
            current_time = None
            if current_day is None:
                raise ValueError("Historical calendar returned a different week")
        if not row.get("event") or not row.get("currency"):
            continue
        if current_day is None:
            raise ValueError("Historical event has no date")
        impact_text = row.get("impact", "").upper()
        impact = next((i for i in ("HIGH", "MEDIUM", "LOW") if i in impact_text), None)
        if impact is None and "NON-ECONOMIC" in impact_text:
            impact = "NON_ECONOMIC"
        if impact is None:
            raise ValueError("Historical event impact is unknown")
        current_time = re.sub(r"\s+", " ", row.get("time") or current_time or "").strip()
        timed = re.fullmatch(r"(\d{1,2}):(\d{2})\s*(am|pm)", current_time or "", re.IGNORECASE)
        midnight = datetime.combine(current_day, datetime.min.time(), zone)
        if timed:
            hour, minute = int(timed[1]), int(timed[2])
            if not 1 <= hour <= 12 or not 0 <= minute <= 59:
                raise ValueError("Historical event time is invalid")
            at = midnight.replace(
                hour=hour % 12 + (12 if timed[3].lower() == "pm" else 0), minute=minute
            )
            precision, until = "EXACT", None
        elif current_time.lower() in {"all day", "tentative"} or re.fullmatch(
            r"day\s+[1-9]\d*", current_time, re.IGNORECASE
        ):
            # Retain uncertainty; consumers conservatively block the full local day.
            at, precision, until = midnight, "DAY", midnight + timedelta(days=1)
        else:
            date_label = re.fullmatch(
                r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+"
                r"(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?",
                current_time,
                re.IGNORECASE,
            )
            if date_label is None:
                raise ValueError(
                    f"Historical event time is unavailable: {current_day.isoformat()} "
                    f"{row['event'][:120]!r}, label={current_time[:80]!r}"
                )
            # Validate the marker but do not guess its year or treat it as a
            # timed release on the row's date. Historical pages can display a
            # different date in this cell (e.g. Aug 15th under Sep 9).
            month = next(
                i for i, name in enumerate(months, 1) if name.lower() == date_label[1].lower()
            )
            date(int(date_label[3] or 2000), month, int(date_label[2]))
            at = datetime.combine(week, datetime.min.time(), zone)
            precision, until = "UNKNOWN", at + timedelta(days=7)
        currency = row["currency"].strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("Historical event currency is invalid")
        events.append(
            EconomicEvent(
                name=row["event"],
                currency=currency,
                impact=impact,
                scheduled_at=at.astimezone(UTC),
                source="FOREX_FACTORY",
                time_precision=precision,
                scheduled_until=until.astimezone(UTC) if until else None,
                source_time_label=current_time,
                source_calendar_date=current_day,
            )
        )
    if not events:
        raise ValueError("Historical calendar contains no normalized events")
    return events


async def fetch_forex_factory_week(
    week: date, *, url_template: str | None = None, client: httpx.AsyncClient | None = None
) -> list[EconomicEvent]:
    week = week_start(week)
    end = week + timedelta(days=6)
    url = (
        url_template.format(week=week.isoformat(), start=week.isoformat(), end=end.isoformat())
        if url_template
        else historical_week_url(week)
    )
    owns = client is None
    http = client or httpx.AsyncClient(
        timeout=20, follow_redirects=True, headers={"User-Agent": "Matrades/1"}
    )
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        # HTTPX advertises br only when its optional Brotli decoder is installed.
        "Accept-Encoding": http.headers.get("Accept-Encoding", "gzip, deflate"),
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Upgrade-Insecure-Requests": "1",
    }
    try:
        response = await http.get(url, headers=headers if not url_template else None)
        response.raise_for_status()
        if "json" in response.headers.get("content-type", ""):
            payload = response.json()
            if (
                not isinstance(payload, dict)
                or payload.get("period_start") != week.isoformat()
                or payload.get("period_end") != end.isoformat()
            ):
                raise ValueError("Historical feed must declare the exact requested week's coverage")
            rows = payload.get("events")
            if not isinstance(rows, list):
                raise ValueError("Historical feed events must be a list")
            events = parse_forex_factory_payload(payload)
            if len(events) != len(rows):
                raise ValueError("Historical feed contains malformed events")
            if any(
                e.impact not in {"HIGH", "MEDIUM", "LOW", "NON_ECONOMIC", "HOLIDAY"} for e in events
            ):
                raise ValueError("Historical feed contains unclassified impact")
        else:
            events = parse_forex_factory_week(response.text, week)
        # UTC dates may straddle a local-day boundary by at most one day.
        if any(
            not week - timedelta(days=1) <= e.scheduled_at.date() <= end + timedelta(days=1)
            for e in events
        ):
            raise ValueError("Historical events are outside the requested week")
        return events
    finally:
        if owns:
            await http.aclose()


def _scheduled_at(value: Any) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def parse_forex_factory_payload(
    payload: Any, *, source: str = "FOREX_FACTORY"
) -> list[EconomicEvent]:
    rows = payload.get("events", []) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    events: list[EconomicEvent] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = row.get("title") or row.get("event") or row.get("name")
        country = row.get("country") or row.get("currency")
        timestamp = row.get("date") or row.get("datetime") or row.get("scheduled_at")
        if not name or not country or not timestamp:
            continue
        try:
            events.append(
                EconomicEvent(
                    name=str(name),
                    currency=str(country).upper(),
                    impact=str(row.get("impact") or "UNKNOWN").upper(),
                    scheduled_at=_scheduled_at(timestamp),
                    source=source,
                    time_precision=row.get("time_precision", "EXACT"),
                    scheduled_until=_scheduled_at(row["scheduled_until"])
                    if row.get("scheduled_until")
                    else None,
                    source_time_label=row.get("source_time_label"),
                    source_calendar_date=row.get("source_calendar_date"),
                )
            )
        except (TypeError, ValueError):
            continue
    return events


async def fetch_forex_factory_events(
    feed_url: str = DEFAULT_FOREX_FACTORY_FEED,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[EconomicEvent]:
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=10, headers={"User-Agent": "Matrades/1"})
    try:
        response = await http.get(feed_url)
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("events") if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            raise ValueError("Calendar feed must return an event list")
        events = parse_forex_factory_payload(payload)
        if len(events) != len(rows) or any(e.impact == "UNKNOWN" for e in events):
            raise ValueError("Calendar feed contains malformed or unclassified events")
        return events
    finally:
        if owns_client:
            await http.aclose()
