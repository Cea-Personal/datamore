"""Adapted from the exported Matrades Forex Factory parser; no runtime Matrades imports."""

import json
import re
from datetime import UTC, date, datetime, time, timedelta
from html.parser import HTMLParser
from typing import Any, Never
from zoneinfo import ZoneInfo

from codex_trading.calendar.models import CalendarEvent, Precision, calendar_zone, week_start
from codex_trading.models import Model, as_utc

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class ParsedCalendar(Model):
    events: tuple[CalendarEvent, ...]
    calendar_timezone: str
    declared_interval: bool
    unfiltered: bool = False


def historical_week_url(week: date) -> str:
    week = week_start(week)
    return (
        f"https://www.forexfactory.com/calendar?week="
        f"{MONTHS[week.month - 1].lower()}{week.day}.{week.year}"
    )


def aware(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("calendar timestamp must have an explicit UTC offset")
    return as_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


def local_time(day: date, clock: time, zone: ZoneInfo) -> datetime:
    """Round-trip both folds; never silently accept a DST gap or repeated local hour."""
    naive = datetime.combine(day, clock)
    choices = {
        candidate.astimezone(UTC)
        for fold in (0, 1)
        if (candidate := naive.replace(tzinfo=zone, fold=fold))
        .astimezone(UTC)
        .astimezone(zone)
        .replace(tzinfo=None)
        == naive
    }
    if len(choices) != 1:
        raise ValueError("ambiguous or nonexistent calendar local time")
    return choices.pop()


def parse_json(raw: bytes, week: date, timezone: str) -> ParsedCalendar:
    def invalid_constant(value: str) -> Never:
        raise ValueError("nonstandard JSON constant")

    payload = json.loads(raw, parse_constant=invalid_constant)
    declared = isinstance(payload, dict)
    if declared and (
        payload.get("period_start") != week.isoformat()
        or payload.get("period_end") != (week + timedelta(days=6)).isoformat()
    ):
        raise ValueError("historical JSON must declare the exact requested week")
    rows = payload.get("events") if isinstance(payload, dict) else payload
    if not isinstance(rows, list) or (not rows and not declared):
        raise ValueError("unexplained empty or malformed current calendar")
    events = []
    zone = calendar_zone(timezone)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid calendar row")
        at = aware(row.get("date") or row.get("datetime") or row.get("scheduled_at"))
        name = row.get("title") or row.get("event") or row.get("name")
        currency = row.get("country") or row.get("currency")
        impact = row.get("impact")
        if (
            not isinstance(name, str)
            or not name.strip()
            or not isinstance(currency, str)
            or not currency.strip()
            or not isinstance(impact, str)
            or not impact.strip()
        ):
            raise ValueError("missing calendar identity or impact")
        fields: dict[str, Any] = {
            "name": name.strip(),
            "currency": currency.strip().upper(),
            "impact": impact.upper().replace("-", "_"),
            "scheduled_at": at,
            "time_precision": row.get("time_precision", "EXACT"),
            "scheduled_until": aware(row["scheduled_until"])
            if row.get("scheduled_until")
            else None,
            "source_calendar_date": row.get("source_calendar_date") or at.astimezone(zone).date(),
            "source_id": str(row["id"]) if row.get("id") is not None else row.get("source_id"),
            "source_time_label": row.get("source_time_label"),
        }
        for key in ("actual", "forecast", "previous", "revised_previous", "original_previous"):
            value = row.get(key)
            fields[key] = str(value).strip() if value is not None and str(value).strip() else None
        events.append(CalendarEvent.model_validate(fields))
    return ParsedCalendar(
        events=tuple(events), calendar_timezone=timezone, declared_interval=declared
    )


class _CalendarTable(HTMLParser):
    """Semantic cells/impact icons reused from the export; scripts are never executed."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict[str, str]] = []
        self.text: list[str] = []
        self.row: dict[str, str] | None = None
        self.cell: str | None = None
        self.source_url: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "meta" and attributes.get("property") == "og:url":
            self.source_url = attributes.get("content")
        classes = (attributes.get("class") or "").split()
        if tag == "tr" and "calendar__row" in classes:
            self.row = {}
            modern, legacy = attributes.get("data-event-id"), attributes.get("data-eventid")
            if modern and legacy and modern != legacy:
                raise ValueError("conflicting provider event identifiers")
            if identifier := modern or legacy:
                self.row["source_id"] = identifier
        if self.row is not None:
            if tag == "td":
                self.cell = next(
                    (
                        c.removeprefix("calendar__")
                        for c in classes
                        if c
                        in {
                            "calendar__" + field
                            for field in (
                                "date",
                                "time",
                                "currency",
                                "impact",
                                "event",
                                "actual",
                                "forecast",
                                "previous",
                            )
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
            if self.cell == "previous" and (title := attributes.get("title")):
                match = re.fullmatch(r"Revised From\s+(.+)", title, re.IGNORECASE)
                if match:
                    self.row["original_previous"] = match[1].strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "td":
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row, self.cell = None, None

    def handle_data(self, value: str) -> None:
        self.text.append(value.strip())
        if self.row is not None and self.cell and self.cell != "impact":
            self.row[self.cell] = (self.row.get(self.cell, "") + " " + value).strip()


def parse_html(html: str, week: date) -> ParsedCalendar:
    table = _CalendarTable()
    table.feed(html)
    text = " ".join(table.text)
    if not table.rows:
        raise ValueError("historical calendar contains no verifiable event rows")
    zone_match = re.search(r"Calendar Time Zone:\s*([A-Za-z_]+/[A-Za-z_/-]+|UTC)", text)
    if not zone_match:
        raise ValueError("historical calendar timezone is unavailable")
    zone = calendar_zone(zone_match[1])
    week = week_start(week)
    dates = [week + timedelta(days=i) for i in range(7)]
    last = dates[-1]
    start_label = rf"\b{MONTHS[week.month - 1]}\s*{week.day}\b(?:\s*,?\s*(?P<a>\d{{4}})\b)?"
    end_month = rf"{MONTHS[last.month - 1]}\s*"
    if week.month == last.month:
        end_month = rf"(?:{end_month})?"
    end_label = rf"{end_month}{last.day}\b(?:\s*,?\s*(?P<b>\d{{4}})\b)?"
    ranges = [
        m
        for m in re.finditer(start_label + r"\s*[-–]\s*" + end_label, text)
        if m["a"] in {None, str(week.year)} and m["b"] in {None, str(last.year)}
    ]
    if not ranges:
        raise ValueError("historical calendar does not declare the requested full week")
    current_day: date | None = None
    current_time = ""
    events = []
    for row in table.rows:
        if label := row.get("date"):
            match = re.search(
                r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s*(\d{1,2})", label
            )
            if not match:
                raise ValueError("ambiguous calendar date")
            current_day = next(
                (d for d in dates if MONTHS[d.month - 1] == match[1] and d.day == int(match[2])),
                None,
            )
            current_time = ""
            if not current_day:
                raise ValueError("historical calendar returned a different week")
        if not row.get("event") and not row.get("currency"):
            continue
        if not row.get("event") or not row.get("currency"):
            raise ValueError("incomplete calendar event row")
        if not current_day:
            raise ValueError("event has no date")
        impact_text = row.get("impact", "").upper()
        impact = next((v for v in ("HIGH", "MEDIUM", "LOW") if v in impact_text), None)
        if not impact:
            impact = "NON_ECONOMIC" if "NON-ECONOMIC" in impact_text else None
        if not impact:
            raise ValueError("unknown calendar impact")
        current_time = re.sub(r"\s+", " ", row.get("time") or current_time).strip()
        timed = re.fullmatch(r"(\d{1,2}):(\d{2})\s*(am|pm)", current_time, re.IGNORECASE)
        until = None
        if timed:
            hour, minute = int(timed[1]), int(timed[2])
            if not 1 <= hour <= 12 or not 0 <= minute <= 59:
                raise ValueError("invalid historical event time")
            at = local_time(
                current_day, time(hour % 12 + (12 if timed[3].lower() == "pm" else 0), minute), zone
            )
            precision = Precision.EXACT
        elif current_time.lower() in {"all day", "tentative"} or re.fullmatch(
            r"day\s+[1-9]\d*", current_time, re.IGNORECASE
        ):
            at = local_time(current_day, time(), zone)
            until = local_time(current_day + timedelta(days=1), time(), zone)
            precision = Precision.DAY
        else:
            marker = re.fullmatch(
                r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+"
                r"(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?",
                current_time,
                re.IGNORECASE,
            )
            if not marker:
                raise ValueError("historical event time is unavailable")
            month = next(i for i, name in enumerate(MONTHS, 1) if name.lower() == marker[1].lower())
            date(int(marker[3] or 2000), month, int(marker[2]))
            at = local_time(week, time(), zone)
            until = local_time(week + timedelta(days=7), time(), zone)
            precision = Precision.UNKNOWN
        events.append(
            CalendarEvent.model_validate(
                {
                    "name": row["event"],
                    "currency": row["currency"].upper(),
                    "impact": impact,
                    "scheduled_at": at,
                    "scheduled_until": until,
                    "time_precision": precision,
                    "source_id": row.get("source_id"),
                    "source_calendar_date": current_day,
                    "source_time_label": current_time,
                    **{
                        key: (row.get(key) or "").strip() or None
                        for key in ("actual", "forecast", "previous", "original_previous")
                    },
                }
            )
        )
    if not events:
        raise ValueError("historical calendar contains no normalized events")
    declared_metadata = False
    if table.source_url == historical_week_url(week):
        for match in re.finditer(r"\bsettings:\s*(\{[^\r\n]*\})", html):
            try:
                settings = json.loads(match[1])
                declared_metadata = (
                    datetime.strptime(settings["begin_date"], "%B %d, %Y").date() == week
                    and datetime.strptime(settings["end_date"], "%B %d, %Y").date() == last
                )
            except (ValueError, TypeError, KeyError):
                continue
            if declared_metadata:
                break
    return ParsedCalendar(
        events=tuple(events),
        calendar_timezone=str(zone),
        declared_interval=declared_metadata
        or any(
            (m["a"] == str(week.year) and m["b"] == str(last.year))
            or (week.year == last.year and m["a"] is None and m["b"] == str(last.year))
            for m in ranges
        ),
        unfiltered="Filters Off" in text and "Filters On" not in text,
    )


def parse_forex_factory_week(html: str, week: date) -> list[CalendarEvent]:
    """Compatibility boundary for the exported parser's deterministic test cases."""
    return list(parse_html(html, week).events)
