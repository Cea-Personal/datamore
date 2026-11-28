"""Timestamped fact/coverage interfaces. No missing-source => no-risk substitution."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

from codex_trading.intelligence.models import (
    FactCategory,
    FundamentalBundle,
    FundamentalContext,
    FundamentalFact,
    IntelligencePolicy,
)
from codex_trading.models import Symbol, as_utc


class FundamentalSource(Protocol):
    """Provider adapters must return point-in-time facts AND explicit coverage/health."""

    def collect(self, symbol: Symbol, as_of: datetime) -> FundamentalBundle: ...


class FileFundamentalSource:
    """Validated, operator-ingested public-source records; never fetches a fabricated feed."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def collect(self, symbol: Symbol, as_of: datetime) -> FundamentalBundle:
        return FundamentalBundle.model_validate_json(self.path.read_text(encoding="utf-8"))


FOCUS = {
    Symbol.EURUSD: (
        FactCategory.CALENDAR,
        FactCategory.CENTRAL_BANK,
        FactCategory.INFLATION,
        FactCategory.EMPLOYMENT,
        FactCategory.RATES,
        FactCategory.FX,
        FactCategory.NEWS,
    ),
    Symbol.XAUUSD: (
        FactCategory.CALENDAR,
        FactCategory.RATES,
        FactCategory.YIELDS,
        FactCategory.FX,
        FactCategory.INFLATION,
        FactCategory.GEOPOLITICAL,
        FactCategory.NEWS,
    ),
    Symbol.BTCUSD: (
        FactCategory.CALENDAR,
        FactCategory.CRYPTO,
        FactCategory.SENTIMENT,
        FactCategory.RATES,
        FactCategory.NEWS,
    ),
}


def analyze_fundamentals(
    symbol: Symbol, as_of: datetime, policy: IntelligencePolicy, bundle: FundamentalBundle | None
) -> FundamentalContext:
    as_of = as_utc(as_of)
    bundle = bundle or FundamentalBundle()
    bundle = FundamentalBundle.model_validate(bundle.model_dump())
    horizon = as_of + timedelta(hours=24)
    covered = {
        category
        for feed in bundle.feeds
        if symbol in feed.symbols and feed.available and feed.checked_at <= as_of < feed.valid_until
        for category in feed.categories
        if (
            feed.coverage_kind == "SCHEDULE"
            and feed.coverage_start <= as_of
            and feed.coverage_end >= horizon
        )
        or (
            category != FactCategory.CALENDAR
            and feed.coverage_kind == "OBSERVATION"
            and feed.coverage_start <= feed.checked_at <= feed.coverage_end
        )
    }
    missing = tuple(category for category in FOCUS[symbol] if category not in covered)
    groups: dict[str, list[FundamentalFact]] = {}
    for fact in bundle.facts:
        if symbol in fact.symbols and fact.source.received_at <= as_of:
            groups.setdefault(fact.fact_id, []).append(fact)
    conflicts: list[str] = []
    expired: list[str] = []
    facts = []
    for fact_id, versions in sorted(groups.items()):
        revision = max(item.revision for item in versions)
        latest = [item for item in versions if item.revision == revision]
        if any(item.valid_until <= as_of for item in latest):
            expired.append(fact_id)
        elif (
            len(
                {
                    (
                        item.statement,
                        item.confirmed,
                        item.event_at,
                        item.event_until,
                        item.time_precision,
                        item.impact,
                    )
                    for item in latest
                }
            )
            > 1
        ):
            conflicts.append(fact_id)
        else:
            facts.append(sorted(latest, key=lambda item: item.source.received_at)[-1])
    window = timedelta(minutes=policy.event_window_minutes)
    event_risk = (
        "UNKNOWN" if missing or conflicts or expired else "NO_PROHIBITED_EVENT_IN_COVERED_WINDOW"
    )
    if any(
        item.event_at is not None
        and item.event_at - window <= as_of <= (item.event_until or item.event_at) + window
        and item.impact in {"HIGH", "UNKNOWN"}
        for item in facts
    ):
        event_risk = "PROHIBITED_EVENT_WINDOW"
    if any(not item.confirmed for item in facts):
        event_risk = "UNKNOWN" if event_risk != "PROHIBITED_EVENT_WINDOW" else event_risk
    untrusted = [
        fact.fact_id
        for fact in facts
        if not any(
            urlsplit(fact.source_url).hostname == host
            or str(urlsplit(fact.source_url).hostname).endswith("." + host)
            for host in policy.trusted_source_hosts
        )
    ]
    if untrusted and event_risk != "PROHIBITED_EVENT_WINDOW":
        event_risk = "UNKNOWN"
    deadlines = [
        as_of + timedelta(minutes=policy.validity_minutes),
        *[item.valid_until for item in facts],
        *[
            item.event_at - window
            for item in facts
            if item.event_at is not None
            and item.impact in {"HIGH", "UNKNOWN"}
            and item.event_at - window > as_of
        ],
        *[feed.valid_until for feed in bundle.feeds if feed.checked_at <= as_of < feed.valid_until],
    ]
    return FundamentalContext(
        as_of=as_of,
        valid_until=min(deadlines),
        symbol=symbol,
        facts=tuple(facts),
        interpretations=(
            "Facts do not establish a price forecast; missing sources imply unknown event risk.",
        ),
        missing_categories=missing,
        conflicting_fact_ids=tuple(conflicts),
        event_risk=event_risk,
        issues=tuple(
            [
                *("untrusted_source:" + fact_id for fact_id in untrusted),
                *("expired_fact:" + fact_id for fact_id in expired),
            ]
        ),
        ready=not missing
        and not conflicts
        and not untrusted
        and not expired
        and all(item.confirmed for item in facts),
    )
