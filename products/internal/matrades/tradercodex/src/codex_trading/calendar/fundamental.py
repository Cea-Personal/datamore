"""Read-only calendar projection into existing intelligence; never claims news coverage."""

import sqlite3
from datetime import datetime, timedelta

from codex_trading.calendar.models import PUBLIC_URL, CalendarConfig, ObservationKind
from codex_trading.calendar.store import CalendarStore
from codex_trading.intelligence.models import (
    FactCategory,
    FeedStatus,
    FundamentalBundle,
    FundamentalFact,
)
from codex_trading.models import Provenance, Symbol, as_utc


def merge_bundles(*bundles: FundamentalBundle) -> FundamentalBundle:
    # Preserve conflicting observations for independent assurance; do not overwrite them.
    return FundamentalBundle(
        facts=tuple(f for bundle in bundles for f in bundle.facts),
        feeds=tuple(f for bundle in bundles for f in bundle.feeds),
    )


class StoredCalendarSource:
    def __init__(self, config: CalendarConfig) -> None:
        self.config = config

    def collect(self, symbol: Symbol, as_of: datetime) -> FundamentalBundle:
        cutoff = as_utc(as_of)
        if not self.config.database.is_file():
            return FundamentalBundle()
        try:
            store = CalendarStore(self.config.database)
            snapshots = store.observations(cutoff)
            health = store.health("CURRENT", cutoff)
            latest = [s for s in snapshots if s.kind == ObservationKind.CURRENT]
            if not latest:
                return FundamentalBundle()
            snapshot = latest[-1]
            required = {"USD", "EUR", "ALL"} if symbol == Symbol.EURUSD else {"USD", "ALL"}
            expires = snapshot.collected_at + timedelta(seconds=self.config.max_age_seconds)
            available = bool(
                snapshot.coverage_verified
                and required.issubset(snapshot.covered_currencies)
                and snapshot.start <= cutoff < snapshot.end
                and cutoff < expires
                and health
                and health.status == "OK"
                and health.snapshot_id == snapshot.snapshot_id
            )
            feed = FeedStatus(
                provider="FOREX_FACTORY",
                categories=(FactCategory.CALENDAR,),
                symbols=(symbol,),
                checked_at=snapshot.collected_at,
                valid_until=expires,
                coverage_start=snapshot.start,
                coverage_end=snapshot.end,
                available=available,
                reference=snapshot.snapshot_id,
            )
            facts = []
            revision = next(
                i for i, item in enumerate(snapshots, 1) if item.snapshot_id == snapshot.snapshot_id
            )
            for event in snapshot.events:
                if event.currency not in required:
                    continue
                statement = (
                    f"Scheduled {event.name[:180]}; currency={event.currency}; "
                    f"actual={str(event.actual)[:45]}; forecast={str(event.forecast)[:45]}; "
                    f"previous={str(event.previous)[:45]}; precision={event.time_precision}"
                )[:500]
                facts.append(
                    FundamentalFact(
                        fact_id=event.event_id,
                        revision=revision,
                        category=FactCategory.CALENDAR,
                        symbols=(symbol,),
                        statement=statement,
                        source=Provenance(
                            provider="FOREX_FACTORY",
                            dataset_id="calendar:" + str(snapshot.week),
                            record_id=snapshot.snapshot_id + ":" + event.event_id,
                            observed_at=snapshot.collected_at,
                            received_at=snapshot.collected_at,
                            sha256=snapshot.raw_sha256,
                        ),
                        source_url=PUBLIC_URL,
                        event_at=event.scheduled_at,
                        event_until=event.scheduled_until,
                        time_precision=event.time_precision.value,
                        impact=event.impact
                        if event.impact in {"HIGH", "MEDIUM", "LOW"}
                        else "UNKNOWN",
                        confirmed=True,
                        valid_until=expires,
                    )
                )
            return FundamentalBundle(facts=tuple(facts), feeds=(feed,))
        except (ValueError, OSError, sqlite3.Error):
            # Corrupt/missing input remains unavailable, not a neutral macro reading.
            return FundamentalBundle()
