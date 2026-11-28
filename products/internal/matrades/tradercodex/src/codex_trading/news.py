"""Bounded public news collection outside the trading worker; no broker imports."""

import argparse
import hashlib
import importlib.metadata
import json
import logging
import os
import re
import signal
import socket
import ssl
import sqlite3
import tempfile
import threading
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Literal, Self
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from codex_trading.calendar.collector import CalendarCollector
from codex_trading.calendar.models import BackfillResult, CalendarConfig
from codex_trading.intelligence.models import (
    FactCategory,
    FeedStatus,
    FundamentalBundle,
    FundamentalFact,
)
from codex_trading.models import Model, Provenance, Symbol, Text, UtcTime, as_utc
from codex_trading.operations.lock import ProcessLock
from codex_trading.operations.monitoring import OperationsStore
from codex_trading.public_http import PublicSourceError, failure_code, public_ssl_context

ENDPOINTS = {
    "fed": "https://www.federalreserve.gov/feeds/press_monetary.xml",
    "ecb": "https://www.ecb.europa.eu/rss/press.html",
    "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss",
    "octa": "https://www.octabroker.com/markets/news/",
    "bls_cpi": "https://www.bls.gov/feed/cpi.rss",
    "bls_jobs": "https://www.bls.gov/feed/empsit.rss",
    "bea": "https://apps.bea.gov/rss/rss.xml",
    "fed_rates": "https://www.federalreserve.gov/releases/h15/",
    "bls_api": "https://api.bls.gov/publicAPI/v1/timeseries/data/",
    "cointelegraph": "https://cointelegraph.com/rss",
    "fxstreet": "https://www.fxstreet.com/rss",
}


def calendar_backfill_status(result: BackfillResult) -> str:
    if result.complete:
        return "OK"
    return result.failures[-1].reason if result.failures else "PENDING"


def public_link(value: str, host: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or url.hostname != host
        or url.username
        or url.password
        or url.port not in {None, 443}
        or url.query
        or url.fragment
    ):
        raise ValueError("public same-publisher HTTPS link required")
    return urlunsplit(("https", url.netloc, re.sub(r"/+", "/", url.path), "", ""))


class NewsSource(Model):
    source_id: Literal["fed", "ecb", "coindesk", "octa", "bls_cpi", "bls_jobs", "bea", "fed_rates", "bls_api", "cointelegraph", "fxstreet"]
    categories: tuple[FactCategory, ...] = Field(min_length=1)
    symbols: tuple[Symbol, ...] = Field(min_length=1)
    enabled: bool = True

    @model_validator(mode="after")
    def no_calendar_claim(self) -> Self:
        if FactCategory.CALENDAR in self.categories:
            raise ValueError("news does not establish economic-calendar coverage")
        if self.source_id == "bls_api" and (
            self.categories != (FactCategory.EMPLOYMENT, FactCategory.INFLATION)
            or self.symbols != (Symbol.EURUSD, Symbol.XAUUSD, Symbol.BTCUSD)
        ):
            raise ValueError("BLS API provides employment and inflation observations only")
        if self.source_id == "cointelegraph" and (
            self.categories != (FactCategory.CRYPTO, FactCategory.NEWS, FactCategory.SENTIMENT)
            or self.symbols != (Symbol.BTCUSD,)
        ):
            raise ValueError("crypto publication coverage must be scoped to BTCUSD")
        if self.source_id == "fxstreet" and (
            self.categories != (FactCategory.NEWS, FactCategory.FX)
            or self.symbols != (Symbol.EURUSD, Symbol.XAUUSD, Symbol.BTCUSD)
        ):
            raise ValueError("FXStreet supplies broad news/FX commentary, not calendar or verified signals")
        return self


class NewsConfig(Model):
    enabled: bool = False
    database: Path = Path("var/news.sqlite3")
    output: Path = Path("var/fundamentals-news.json")
    refresh_seconds: int = Field(default=900, ge=300, le=86400)
    max_age_seconds: int = Field(default=1800, ge=300, le=86400)
    timeout_seconds: int = Field(default=5, ge=1, le=15)
    fxstreet_transport: Literal["urllib", "curl_cffi_chrome120"] = "urllib"
    max_bytes: int = Field(default=2_000_000, ge=1024, le=3_000_000)
    max_articles: int = Field(default=5, ge=1, le=10)
    sources: tuple[NewsSource, ...] = ()

    @model_validator(mode="after")
    def paths_and_sources(self) -> Self:
        if self.max_age_seconds < self.refresh_seconds:
            raise ValueError("news freshness must cover its polling interval")
        if len({s.source_id for s in self.sources}) != len(self.sources):
            raise ValueError("duplicate news source")
        if any("research" in p.resolve().parts for p in (self.database, self.output)):
            raise ValueError("runtime news storage cannot use research output")
        return self


class Article(Model):
    title: Text
    url: Text
    published_at: UtcTime
    attribution: Text
    publication_precision: Literal["EXACT", "INTERVAL"] = "EXACT"
    published_until: UtcTime | None = None
    publication_label: str | None = None
    # This confirms publication of a headline, not the truth of forecasts inside it.
    classification: Literal["SOURCE_PUBLICATION", "SOURCE_DATA_OBSERVATION"] = "SOURCE_PUBLICATION"
    data_category: FactCategory | None = None
    publication_section: Literal["NEWS", "ANALYSIS"] | None = None

    @model_validator(mode="after")
    def publication_interval(self) -> Self:
        if self.publication_precision == "INTERVAL" and (
            self.published_until is None or self.published_until <= self.published_at
        ):
            raise ValueError("bounded publication interval required")
        if (self.classification == "SOURCE_DATA_OBSERVATION") != (self.data_category is not None):
            raise ValueError("data observations require their actual indicator category")
        if self.classification == "SOURCE_DATA_OBSERVATION" and self.publication_section is not None:
            raise ValueError("data observation cannot be publisher technical commentary")
        return self


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        raise PublicSourceError("REDIRECT_DENIED")



def fetch_fxstreet_browser(url: str, config: NewsConfig) -> bytes:
    """Opt-in Chrome120 handshake for the exact public RSS endpoint only."""
    if url != ENDPOINTS["fxstreet"]:
        raise PublicSourceError("ENDPOINT_DENIED")
    try:
        if importlib.metadata.version("curl_cffi") != "0.14.0":
            raise ImportError("reviewed public transport version required")
        import certifi
        from curl_cffi import CurlError, CurlOpt, requests
        from curl_cffi.curl import CURL_WRITEFUNC_ERROR
    except (ImportError, importlib.metadata.PackageNotFoundError):
        raise PublicSourceError("BROWSER_TRANSPORT_UNAVAILABLE") from None
    body = bytearray()
    oversized = False
    invalid = False

    def receive(chunk: bytes) -> int:
        nonlocal oversized, invalid
        if not isinstance(chunk, bytes):
            invalid = True
            return CURL_WRITEFUNC_ERROR
        if len(body) + len(chunk) > config.max_bytes:
            oversized = True
            return CURL_WRITEFUNC_ERROR  # Abort rather than buffering an unbounded response.
        body.extend(chunk)
        return len(chunk)

    try:
        # A new session has no browser cookies, auth or shared connection state.
        with requests.Session(trust_env=False, curl_options={
            CurlOpt.PROXY: "", CurlOpt.NOPROXY: "*",
        }) as session:
            response = session.get(
                url, impersonate="chrome120", default_headers=True,
                headers={"Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
                         "Accept-Language": "en-US,en;q=0.9"},
                # Explicit reviewed CA bundle avoids environment overrides; never verify=False.
                verify=certifi.where(), allow_redirects=False, max_redirects=0,
                timeout=config.timeout_seconds, accept_encoding="identity",
                content_callback=receive, discard_cookies=True,
            )
    except CurlError as error:
        if oversized:
            raise PublicSourceError("RESPONSE_TOO_LARGE") from None
        if invalid:
            raise ValueError("invalid public news response") from None
        code = getattr(error, "code", None)
        if code == 28:
            raise TimeoutError("public news request timed out") from None
        if code == 6:
            raise socket.gaierror("public publisher DNS lookup failed") from None
        if code in {51, 60, 77, 83}:
            raise ssl.SSLCertVerificationError("public publisher certificate rejected") from None
        if code == 35:
            raise ssl.SSLError("public publisher TLS handshake failed") from None
        if code == 7:
            raise ConnectionError("public publisher connection failed") from None
        raise ValueError("public browser transport unavailable") from None
    if oversized:
        raise PublicSourceError("RESPONSE_TOO_LARGE")
    if invalid:
        raise ValueError("invalid public news response")
    if 300 <= response.status_code < 400 or response.url != url:
        raise PublicSourceError("REDIRECT_DENIED")
    if response.status_code != 200:
        raise urllib.error.HTTPError(url, response.status_code, "public source unavailable", {}, None)
    return bytes(body)


def fetch(url: str, config: NewsConfig) -> bytes:
    if url not in ENDPOINTS.values() and not re.fullmatch(
        r"https://www\.octabroker\.com/markets/news/view/\d+/", url
    ):
        raise PublicSourceError("ENDPOINT_DENIED")
    if url == ENDPOINTS["fxstreet"] and config.fxstreet_transport == "curl_cffi_chrome120":
        return fetch_fxstreet_browser(url, config)
    headers = {"User-Agent": "CodexTrading/0.1 (public news)", "Accept-Encoding": "identity"}
    # One credential-free request returns both series within the public BLS quota.
    payload = None
    if url in {ENDPOINTS["bls_cpi"], ENDPOINTS["bls_jobs"], ENDPOINTS["coindesk"]}:
        # Operator-requested browser-style content negotiation; no cookies, proxies,
        # challenge handling, redirects or certificate-validation exceptions.
        headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })
    if url == ENDPOINTS["bls_api"]:
        payload = json.dumps({"seriesid": ["CES0000000001", "CUUR0000SA0"]}).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=payload, headers=headers)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _NoRedirect(),
        urllib.request.HTTPSHandler(context=public_ssl_context()),
    )
    with opener.open(request, timeout=config.timeout_seconds) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError("news source unavailable")
        body = response.read(config.max_bytes + 1)
        if not isinstance(body, bytes):
            raise ValueError("invalid news response")
        if len(body) > config.max_bytes:
            raise PublicSourceError("RESPONSE_TOO_LARGE")
        return body


def timestamp(value: str) -> datetime:
    try:
        return as_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return as_utc(parsedate_to_datetime(value))


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.labels: dict[str, str] = {}
        self.time_label = ""
        self.capture_time = False
        self.heading = ""
        self.in_heading = False
        self.in_article_heading = False
        self.metadata: dict[str, str] = {}
        self.scripts: list[str] = []
        self.in_json = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "div" and values.get("class") == "article-block__time":
            self.capture_time = True
        if tag == "h1":
            self.in_heading = True
        if tag == "h2" and "article-block__title" in (values.get("class") or "").split():
            self.in_article_heading = True
        if (
            tag == "a"
            and self.in_article_heading
            and re.fullmatch(r"/markets/news/view/\d+/", values.get("href") or "")
        ):
            url = urljoin(ENDPOINTS["octa"], values["href"] or "")
            self.links.append(url)
            self.labels.setdefault(url, self.time_label)
        if tag == "meta":
            self.metadata[values.get("property") or values.get("name") or ""] = (
                values.get("content") or ""
            )
        if tag == "script" and values.get("type") == "application/ld+json":
            self.in_json = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.in_json = False
        if tag == "h1":
            self.in_heading = False
        if tag == "h2":
            self.in_article_heading = False
        if tag == "div":
            self.capture_time = False

    def handle_data(self, data: str) -> None:
        if self.in_json:
            self.scripts.append(data)
        if self.capture_time:
            self.time_label = data.strip()
        if self.in_heading:
            self.heading += data


def parse_article(
    raw: bytes,
    url: str,
    *,
    received: datetime | None = None,
    requested: datetime | None = None,
    label: str = "",
) -> Article:
    page = _Page()
    page.feed(raw.decode("utf-8"))
    title = page.metadata.get("og:title") or page.heading.strip()
    published = page.metadata.get("article:published_time", "")
    author = "Octa; secondary market reporting/commentary"
    for script in page.scripts:
        value = json.loads(script)
        nodes = value if isinstance(value, list) else [value]
        for node in nodes:
            if isinstance(node, dict) and node.get("datePublished"):
                published = node["datePublished"]
                title = node.get("headline") or title
                author = str(node.get("author") or author)[:500]
    if title and not published and received is not None:
        match = re.fullmatch(r"(\d+)\s+(second|minute|hour|day|week)s?\s+ago", label)
        if not match:
            raise PublicSourceError("PUBLICATION_TIME_UNAVAILABLE")
        unit = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800}[match[2]]
        upper = as_utc(received) - timedelta(seconds=int(match[1]) * unit)
        return Article(
            title=title[:500],
            url=url,
            published_at=as_utc(requested or received)
            - timedelta(seconds=(int(match[1]) + 1) * unit),
            published_until=upper,
            publication_precision="INTERVAL",
            publication_label=label,
            attribution=author,
        )
    if not title or not published:
        raise PublicSourceError("PUBLICATION_TIME_UNAVAILABLE")
    return Article(
        title=title[:500], url=url, published_at=timestamp(published), attribution=author
    )


def parse_rss(raw: bytes, source: NewsSource) -> tuple[Article, ...]:
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("DTD/entity declarations denied")
    root = ET.fromstring(raw)
    nodes = root.findall(".//item")
    if len(nodes) > 500:
        raise ValueError("unbounded news feed")
    host = urlsplit(ENDPOINTS[source.source_id]).hostname or ""
    articles = []
    for node in nodes:
        title, link, date_text = (
            node.findtext("title", "").strip(),
            node.findtext("link", "").strip(),
            node.findtext("pubDate", "").strip(),
        )
        if not title or not link or not date_text:
            raise ValueError("untimestamped or malformed RSS entry")
        author = node.findtext("{http://purl.org/dc/elements/1.1/}creator") or source.source_id
        article_host = host
        section = None
        if source.source_id == "fxstreet":
            path = urlsplit(link).path
            if path.startswith(("/news/", "/cryptocurrencies/news/")):
                section = "NEWS"
            elif path.startswith("/analysis/"):
                section = "ANALYSIS"
            else:
                raise ValueError("FXStreet news or analysis publication link required")
            author = "FXStreet; " + author
        if source.source_id == "bea":
            # The official feed includes a bare www URL and older apps.bea.gov releases.
            if link.startswith("www.bea.gov/"):
                link = "https://" + link
            article_host = urlsplit(link).hostname or ""
            if article_host not in {"bea.gov", "www.bea.gov", "apps.bea.gov"}:
                raise ValueError("BEA publisher link required")
        if source.source_id == "cointelegraph":
            # Strip only known RSS attribution parameters, retaining strict publisher checks.
            parsed = urlsplit(link)
            if parsed.query:
                if any(k not in {"utm_source", "utm_medium", "utm_campaign"}
                       for k, _ in parse_qsl(parsed.query, keep_blank_values=True)):
                    raise ValueError("unsupported publisher query")
                link = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", parsed.fragment))
        articles.append(
            Article(
                title=title[:500],
                url=public_link(link, article_host),
                published_at=timestamp(date_text),
                attribution=author[:500],
                publication_section=section,
            )
        )
    if not articles:
        raise PublicSourceError("NO_NEWS_ITEMS")
    return tuple(articles)


BLS_SERIES = {
    "CES0000000001": (FactCategory.EMPLOYMENT, "total nonfarm employees, seasonally adjusted", "thousand employees"),
    "CUUR0000SA0": (FactCategory.INFLATION, "CPI-U all items, U.S. city average, not seasonally adjusted", "index 1982-84=100"),
}
# These are hourly macro observations, separate from faster news or broker quotes.
BLS_REFRESH_SECONDS = 3600
BLS_MAX_AGE_SECONDS = 4500  # One hourly collection cycle plus 15 minutes scheduling tolerance.
BLS_MAX_REQUESTS_24H = 25


def source_refresh(source: NewsSource, config: NewsConfig) -> int:
    return max(BLS_REFRESH_SECONDS, config.refresh_seconds) if source.source_id == "bls_api" else config.refresh_seconds


def source_max_age(source: NewsSource, config: NewsConfig) -> int:
    return BLS_MAX_AGE_SECONDS if source.source_id == "bls_api" else config.max_age_seconds


def parse_bls_api(raw: bytes, received: datetime) -> tuple[Article, ...]:
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("status") != "REQUEST_SUCCEEDED" or data.get("message"):
        raise PublicSourceError("BLS_API_RESPONSE_REJECTED")
    results = data.get("Results", {})
    if not isinstance(results, dict):
        raise ValueError("BLS results object required")
    series = results.get("series", [])
    if not isinstance(series, list) or len(series) != len(BLS_SERIES) or {
        item.get("seriesID") for item in series if isinstance(item, dict)
    } != set(BLS_SERIES):
        raise ValueError("exact payroll and CPI series required")
    stamp = as_utc(received)
    articles = []
    for item in sorted(series, key=lambda item: item["seriesID"]):
        identifier = item["seriesID"]
        category, description, units = BLS_SERIES[identifier]
        rows = item.get("data", [])
        if not isinstance(rows, list) or not rows or len(rows) > 1000:
            raise ValueError("bounded monthly indicator data required")
        periods = {}
        for row in rows:
            if not isinstance(row, dict) or not re.fullmatch(r"\d{4}", str(row.get("year", ""))) or not re.fullmatch(
                r"M(?:0[1-9]|1[0-2])", str(row.get("period", ""))
            ):
                raise ValueError("monthly indicator period required")
            period = (int(row["year"]), int(row["period"][1:]))
            if period in periods:
                raise ValueError("duplicate indicator month")
            periods[period] = row
        period = max(periods)
        row = periods[period]
        # v1 does not promise a latest marker; order-independent maximum period is used.
        beginning = datetime(*period, 1, tzinfo=UTC)
        if beginning >= stamp.replace(day=1, hour=0, minute=0, second=0, microsecond=0) or (
            stamp - beginning
        ) > timedelta(days=100):
            raise PublicSourceError("BLS_REFERENCE_PERIOD_STALE_OR_FUTURE")
        try:
            value = Decimal(row["value"])
        except (InvalidOperation, KeyError, TypeError):
            raise ValueError("numeric indicator value required") from None
        if not value.is_finite() or not 0 < value < 1_000_000_000:
            raise ValueError("positive finite indicator value required")
        footnotes = row.get("footnotes", [])
        if not isinstance(footnotes, list) or len(footnotes) > 20 or any(
            not isinstance(note, dict) for note in footnotes
        ):
            raise ValueError("invalid indicator footnotes")
        notes = "; ".join(str(note.get("text", "")) for note in footnotes if note.get("text"))[:100]
        articles.append(Article(
            title=(f"BLS {identifier}: {description}; reference month "
                   f"{period[0]:04d}-{period[1]:02d}; {value} {units}; {notes}; "
                   "API observation; economic release timestamp unavailable")[:500],
            url="https://data.bls.gov/timeseries/" + identifier, published_at=stamp,
            attribution="U.S. Bureau of Labor Statistics; API data observed at collection",
            classification="SOURCE_DATA_OBSERVATION", data_category=category,
        ))
    return tuple(articles)


class _RatesPage(HTMLParser):
    """Read only the explicitly identified H.15 table and its dated column headers."""

    def __init__(self) -> None:
        super().__init__()
        self.text: list[str] = []
        self.rows: list[list[tuple[dict[str, str | None], str]]] = []
        self.table = False
        self.row: list[tuple[dict[str, str | None], str]] = []
        self.cell: dict[str, str | None] | None = None
        self.content: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table" and dict(attrs).get("id") == "h15table":
            self.table = True
        if self.table and tag == "tr":
            self.row = []
        if self.table and tag in {"th", "td"}:
            self.cell, self.content = dict(attrs), []

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self.cell is not None:
            self.content.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.table and tag in {"th", "td"} and self.cell is not None:
            self.row.append((self.cell, " ".join(" ".join(self.content).split())))
            self.cell = None
        if self.table and tag == "tr":
            self.rows.append(self.row)
        if tag == "table":
            self.table = False


def parse_rates(raw: bytes, received: datetime) -> tuple[Article, ...]:
    page = _RatesPage()
    page.feed(raw.decode("utf-8"))
    match = re.search(r"Release date:\s*([A-Za-z]+ \d{1,2}, \d{4})", " ".join(page.text))
    if not match:
        raise ValueError("H.15 release date unavailable")
    local_date = datetime.strptime(match[1], "%B %d, %Y").replace(
        tzinfo=ZoneInfo("America/New_York")
    )
    start = local_date.astimezone(UTC)
    end = min((local_date + timedelta(days=1)).astimezone(UTC), as_utc(received))
    if end <= start:
        raise ValueError("future H.15 release")
    dates: dict[str, datetime] = {}
    for row in page.rows:
        for attributes, value in row:
            column = attributes.get("id") or ""
            if re.fullmatch(r"col\d+", column):
                # An asterisk denotes a closed market day, not a different date.
                dates[column] = datetime.strptime(value.replace("*", "").strip(), "%Y %b %d")
    if not dates or max(dates.values()).date() > local_date.date():
        raise ValueError("H.15 dated observations unavailable")
    latest = max(dates, key=lambda key: dates[key])
    nominal = ""
    values: dict[str, str] = {}
    for row in page.rows:
        if not row:
            continue
        attributes, label = row[0]
        if label.startswith("Nominal"):
            nominal = attributes.get("id") or ""
        if nominal and label in {"2-year", "10-year"}:
            for headers, value in row[1:]:
                identifiers = (headers.get("headers") or "").split()
                if nominal in identifiers and latest in identifiers:
                    if not re.fullmatch(r"\d{1,2}\.\d+", value):
                        raise ValueError("H.15 Treasury yield unavailable")
                    values[label] = value
    if set(values) != {"2-year", "10-year"}:
        raise ValueError("H.15 nominal Treasury observations unavailable")
    # The source publishes a date. Preserve day precision; do not invent a release time.
    return (
        Article(
            title=(
                f"Fed H.15 release {local_date.date()}: nominal Treasury yields on "
                f"{dates[latest].date()}, 2-year {values['2-year']}%, "
                f"10-year {values['10-year']}% per annum; daily observations, not live quotes"
            ),
            url=ENDPOINTS["fed_rates"],
            published_at=start,
            published_until=end,
            publication_precision="INTERVAL",
            publication_label="Release date; America/New_York day, bounded by receipt",
            attribution="Federal Reserve H.15; nominal Treasury constant maturities",
        ),
    )


def read_source(
    source: NewsSource,
    config: NewsConfig,
    *,
    transport: Callable[[str, NewsConfig], bytes] = fetch,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> tuple[bytes, tuple[Article, ...], datetime]:
    """The same bounded read/parse path is used by collection and explicit diagnostics."""
    started = as_utc(clock())
    raw = transport(ENDPOINTS[source.source_id], config)
    received_listing = as_utc(clock())
    try:
        if source.source_id == "octa":
            page = _Page()
            page.feed(raw.decode("utf-8"))
            urls = list(dict.fromkeys(page.links))[: config.max_articles]
            if not urls:
                raise PublicSourceError("NO_NEWS_ITEMS")
            articles = tuple(
                parse_article(
                    transport(url, config),
                    url,
                    received=received_listing,
                    requested=started,
                    label=page.labels.get(url, ""),
                )
                for url in urls
            )
        elif source.source_id == "bls_api":
            articles = parse_bls_api(raw, received_listing)
        elif source.source_id == "fed_rates":
            articles = parse_rates(raw, received_listing)
        else:
            articles = parse_rss(raw, source)
    except PublicSourceError:
        raise
    except (ValueError, ET.ParseError, TypeError, KeyError):
        raise PublicSourceError("DATA_FORMAT_INVALID") from None
    received = as_utc(clock())
    if received < started or any(article.published_at > received for article in articles):
        raise PublicSourceError("FUTURE_OR_INCONSISTENT_TIMESTAMP")
    return raw, articles, received


class NewsCollector:
    def __init__(
        self,
        config: NewsConfig,
        *,
        transport: Callable[[str, NewsConfig], bytes] = fetch,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        lock_directory: Path | None = None,
    ) -> None:
        self.config, self.transport, self.clock = config, transport, clock
        self.lock_directory = lock_directory
        config.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(config.database)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS news_attempts(source TEXT PRIMARY KEY, at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS news_fetches(
                    id INTEGER PRIMARY KEY, source TEXT NOT NULL, at TEXT NOT NULL,
                    status TEXT NOT NULL, digest TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS news_raw(digest TEXT PRIMARY KEY, body BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS news_api_reservations(
                    id INTEGER PRIMARY KEY, source TEXT NOT NULL, at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS news_articles(
                    source TEXT NOT NULL, digest TEXT NOT NULL, url TEXT NOT NULL,
                    received TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(source,digest));
            """)

    def collect(self) -> dict[str, str]:
        if not self.config.enabled:
            raise ValueError("news collection disabled")
        results: dict[str, str] = {}
        with ProcessLock("public-news-collector", self.lock_directory):
            for source in self.config.sources:
                if not source.enabled:
                    results[source.source_id] = "DISABLED"
                    continue
                now = as_utc(self.clock())
                with closing(sqlite3.connect(self.config.database)) as db, db:
                    old = db.execute(
                        "SELECT at FROM news_attempts WHERE source=?", (source.source_id,)
                    ).fetchone()
                    if old and (now - datetime.fromisoformat(old[0])).total_seconds() < (
                        source_refresh(source, self.config)
                    ):
                        results[source.source_id] = "CACHED_OR_COOLDOWN"
                        status = db.execute(
                            "SELECT status FROM news_fetches WHERE source=? "
                            "ORDER BY id DESC LIMIT 1",
                            (source.source_id,),
                        ).fetchone()
                        if not status or status[0] != "OK":
                            results[source.source_id] = status[0] if status else "PENDING"
                        continue
                    db.execute(
                        "INSERT OR REPLACE INTO news_attempts VALUES(?,?)",
                        (source.source_id, now.isoformat()),
                    )
                try:
                    if source.source_id == "bls_api":
                        # Reserve before network access so restart/crash cannot reset the budget.
                        with closing(sqlite3.connect(self.config.database)) as db, db:
                            db.execute("BEGIN IMMEDIATE")
                            count = db.execute(
                                "SELECT count(*) FROM news_api_reservations WHERE source=? AND at>?",
                                (source.source_id, (now - timedelta(days=1)).isoformat()),
                            ).fetchone()[0]
                            if count >= BLS_MAX_REQUESTS_24H:
                                raise PublicSourceError("BLS_DAILY_BUDGET_EXHAUSTED")
                            db.execute("INSERT INTO news_api_reservations(source,at) VALUES(?,?)",
                                       (source.source_id, now.isoformat()))
                    raw, articles, received = read_source(
                        source, self.config, transport=self.transport, clock=self.clock
                    )
                    if received < now:
                        raise PublicSourceError("FUTURE_OR_INCONSISTENT_TIMESTAMP")
                    raw_hash = hashlib.sha256(raw).hexdigest()
                    with closing(sqlite3.connect(self.config.database)) as db, db:
                        db.execute("INSERT OR IGNORE INTO news_raw VALUES(?,?)", (raw_hash, raw))
                        for article in articles:
                            # Compare semantic records before hashing. Adding a default
                            # schema field must not renew an unchanged legacy receipt.
                            previous_records = db.execute(
                                "SELECT payload FROM news_articles WHERE source=? AND url=? "
                                "ORDER BY rowid DESC LIMIT 1", (source.source_id, article.url)
                            ).fetchone()
                            if previous_records and Article.model_validate_json(previous_records[0]) == article:
                                continue
                            if article.classification == "SOURCE_DATA_OBSERVATION":
                                previous = db.execute(
                                    "SELECT payload FROM news_articles WHERE source=? AND url=? "
                                    "ORDER BY rowid DESC LIMIT 1", (source.source_id, article.url)
                                ).fetchone()
                                if previous and Article.model_validate_json(previous[0]).title == article.title:
                                    continue
                            if article.publication_precision == "INTERVAL":
                                previous = db.execute(
                                    "SELECT payload FROM news_articles WHERE source=? AND url=?",
                                    (source.source_id, article.url),
                                ).fetchall()
                                if any(
                                    Article.model_validate_json(row[0]).title == article.title
                                    for row in previous
                                ):
                                    continue
                            payload = article.model_dump_json()
                            digest = hashlib.sha256(payload.encode()).hexdigest()
                            db.execute(
                                "INSERT OR IGNORE INTO news_articles VALUES(?,?,?,?,?)",
                                (
                                    source.source_id,
                                    digest,
                                    article.url,
                                    received.isoformat(),
                                    payload,
                                ),
                            )
                        db.execute(
                            "INSERT INTO news_fetches(source,at,status,digest) VALUES(?,?,?,?)",
                            (source.source_id, received.isoformat(), "OK", raw_hash),
                        )
                    results[source.source_id] = "OK"
                except Exception as error:
                    status = failure_code(error)
                    with closing(sqlite3.connect(self.config.database)) as db, db:
                        db.execute(
                            "INSERT INTO news_fetches(source,at,status,digest) VALUES(?,?,?,?)",
                            (
                                source.source_id,
                                as_utc(self.clock()).isoformat(),
                                status,
                                "",
                            ),
                        )
                    results[source.source_id] = status
        return results

    def bundle(self, as_of: datetime) -> FundamentalBundle:
        cutoff = as_utc(as_of)
        feeds, facts = [], []
        with closing(sqlite3.connect(self.config.database)) as db:
            for source in self.config.sources:
                row = db.execute(
                    "SELECT at,status,digest FROM news_fetches WHERE source=? AND at<=? "
                    "ORDER BY at DESC,id DESC LIMIT 1",
                    (source.source_id, cutoff.isoformat()),
                ).fetchone()
                if not row:
                    continue
                checked = datetime.fromisoformat(row[0])
                maximum_age = source_max_age(source, self.config)
                until = checked + timedelta(seconds=maximum_age)
                feeds.append(
                    FeedStatus(
                        provider=source.source_id,
                        categories=source.categories,
                        symbols=source.symbols,
                        checked_at=checked,
                        valid_until=until,
                        coverage_start=checked,
                        coverage_end=checked,
                        coverage_kind="OBSERVATION",
                        available=self.config.enabled
                        and source.enabled
                        and row[1] == "OK"
                        and cutoff < until,
                        reference=row[2] or "SOURCE_UNAVAILABLE",
                    )
                )
                articles = db.execute(
                    "SELECT digest,received,payload FROM news_articles WHERE source=? "
                    "AND received<=? ORDER BY received DESC,rowid DESC",
                    (source.source_id, cutoff.isoformat()),
                ).fetchall()
                seen = set()
                revisions: dict[str, int] = {}
                for _, _, payload in articles:
                    url = Article.model_validate_json(payload).url
                    revisions[url] = revisions.get(url, 0) + 1
                for content_hash, receipt, payload in articles:
                    article = Article.model_validate_json(payload)
                    if article.url in seen:
                        continue
                    seen.add(article.url)
                    received = datetime.fromisoformat(receipt)
                    expiry = min(
                        # A fresh successful poll can reconfirm publication availability
                        # without changing its original receipt/publication timestamps.
                        (checked if row[1] == "OK" else received)
                        + timedelta(seconds=maximum_age),
                        (checked + timedelta(seconds=maximum_age)
                         if article.classification == "SOURCE_DATA_OBSERVATION"
                         else article.published_at + timedelta(days=14)),
                    )
                    if expiry <= cutoff:
                        continue
                    facts.append(
                        FundamentalFact(
                            fact_id=hashlib.sha256(
                                (source.source_id + article.url).encode()
                            ).hexdigest(),
                            category=article.data_category or source.categories[0],
                            revision=revisions[article.url],
                            symbols=source.symbols,
                            statement=((
                                "BLS API data observation (observation time is receipt; "
                                "release timestamp unavailable): " + article.title
                            ) if article.classification == "SOURCE_DATA_OBSERVATION" else (
                                ("Published technical-analysis commentary (publisher opinion; publication "
                                 if article.publication_section == "ANALYSIS" else
                                 "Published headline (source claim/commentary; publication ")
                                + article.publication_precision + "): " + article.title
                            ))[:500],
                            source=Provenance(
                                provider=source.source_id,
                                dataset_id=("public-bls-api-observations"
                                    if article.classification == "SOURCE_DATA_OBSERVATION"
                                    else "public-technical-analysis-commentary"
                                    if article.publication_section == "ANALYSIS" else "public-headlines"),
                                record_id=content_hash,
                                observed_at=article.published_at,
                                received_at=received,
                                sha256=content_hash,
                            ),
                            source_url=article.url,
                            publication_precision=article.publication_precision,
                            publication_until=article.published_until,
                            confirmed=True,
                            valid_until=expiry,
                        )
                    )
        return FundamentalBundle(facts=tuple(facts), feeds=tuple(feeds))

    def export(self) -> FundamentalBundle:
        bundle = self.bundle(self.clock())
        path = self.config.output
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix=".news-", dir=path.parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(bundle.model_dump_json(indent=2))
            os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return bundle


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Public news/calendar collection; no broker access"
    )
    parser.add_argument("--config", type=Path, default=Path("config/news.json"))
    parser.add_argument("--calendar-config", type=Path)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--stop-file", type=Path, default=Path("var/STOP_REQUESTED"))
    args = parser.parse_args(argv)
    handler: RotatingFileHandler | None = None
    logger = logging.getLogger("codex_trading.public_sources")
    try:
        if not args.allow_network:
            raise ValueError("explicit public-network opt-in required")
        config = NewsConfig.model_validate_json(args.config.read_text(encoding="utf-8"))
        collector = NewsCollector(config)
        log_path = config.database.parent / "logs/sources.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        operations = OperationsStore(config.database.parent / "operations.sqlite3")
        calendar = (
            CalendarCollector(
                CalendarConfig.model_validate_json(args.calendar_config.read_text(encoding="utf-8"))
            )
            if args.calendar_config
            else None
        )
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        with ProcessLock("public-sources-service"):
            while not stop.is_set() and not args.stop_file.exists():
                result = collector.collect()
                if calendar:
                    try:
                        calendar.collect()
                        result["forex_factory"] = "OK"
                        if calendar.config.history_days:
                            current = as_utc(collector.clock())
                            history = calendar.backfill(
                                current - timedelta(days=calendar.config.history_days), current
                            )
                            result["calendar_backfill"] = calendar_backfill_status(history)
                    except Exception as error:
                        from codex_trading.calendar.models import CalendarFailure

                        result["forex_factory"] = (
                            error.code
                            if isinstance(error, CalendarFailure)
                            else failure_code(error)
                        )
                bundle = collector.export()
                availability = {feed.provider: feed.available for feed in bundle.feeds}
                for provider, status in result.items():
                    operations.health(
                        "source:" + provider,
                        "OK"
                        if status in {"OK", "CACHED_OR_COOLDOWN"}
                        and availability.get(
                            provider, provider in {"forex_factory", "calendar_backfill"}
                        )
                        else "BLOCKED",
                        status,
                        collector.clock(),
                        ttl=config.max_age_seconds,
                    )
                payload = json.dumps(
                    {
                        "at": as_utc(collector.clock()).isoformat(),
                        "sources": result,
                        "facts": len(bundle.facts),
                        "trading_enabled": False,
                    }
                )
                logger.info(payload)
                print(payload, flush=True)
                if not args.run:
                    return (
                        0
                        if all(
                            value in {"OK", "DISABLED", "CACHED_OR_COOLDOWN"}
                            for value in result.values()
                        )
                        else 2
                    )
                stop.wait(60)
        return 0
    except Exception:
        print('{"error":"PUBLIC_SOURCES_FAILED","trading_enabled":false}')
        return 2
    finally:
        if handler is not None:
            logger.removeHandler(handler)
            handler.close()


if __name__ == "__main__":
    raise SystemExit(main())
